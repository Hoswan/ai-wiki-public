> 编者导读：2026 年 11 月 18 日，Codex 核心架构师 Michael Bolin 发布了技术揭秘系列中最硬核的底层系统篇——*Inside the Codex sandbox*。文章罕见地完整公开了 Codex 如何在**不把用户代码搬进 Docker 或虚拟机**的前提下，直接在开发者本地宿主机环境中构建横跨 **macOS（Seatbelt SBPL）**、**Linux（bubblewrap + seccomp-bpf + 跨 NetNS 文件描述符接力桥）** 与 **Windows（微软新一代 MXC 执行容器）** 的 OS 原生沙箱体系，以及可复用于 MCP Server 隔离的 `codex sandbox` 独立命令行工具。

在 OpenAI 的智能体安全架构中，**纵深防御（Defense in Depth）**是不可动摇的底线：模型训练与对齐负责让 Agent “主观上”遵循用户意图，而 Codex Harness 内的**沙箱（Sandbox）**则负责在操作系统内核层划定“客观上”不可逾越的文件系统与网络红线。用户只需通过声明式的 **Permission Profiles（权限配置文件）**，即可灵活控制不同场景下的边界——例如整理照片时仅开放 `~/Pictures` 读写并彻底断网以防上传，或在代码审查时开放只读权限与文档网络访问。

## 划定沙箱边界：保守默认策略与残留攻击面分析

Codex 沙箱的默认配置原则是：**尽可能保守，同时仍足以完成有意义的真实工程任务**。以 Git 代码仓库为工作区根目录时，内置的 `:workspace` 权限配置确立了三条核心边界：

1. **受限工作区写入**：允许在工作区内读写源码，但强制将 **`.git`、`.codex`、`.agents`、`.aws`** 等敏感目录锁为只读。这样 Codex 修改业务代码无需步步弹窗，同时无法偷偷篡改 `.codex/config.toml` 或在 `.git/hooks` 里植入恶意钩子。
2. **广泛文件系统读取（受用户 OS 权限约束）**：编译器、运行时与构建工具深度依赖仓库之外的 SDK、系统库和全局配置，若将读权限死锁在仓库内，绝大多数常规研发流都会瘫痪。**作者坦诚其安全代价**：本机其他目录的敏感文件（如含 API Key 的配置）依然处于可读状态。
3. **默认彻底断网**：直接封死数据向外部服务器上传外泄的通道，代价是拉取依赖等正常联网动作需额外授权。

> **直面残余风险：为什么沙箱不能替代模型对齐？**
> 作者给出了一个极其经典的残余攻击面案例：即便在 `:workspace` 沙箱内，恶意或被劫持的 Agent 依然可以往工作区里的 `node_modules/prettier` 注入恶意代码。由于 `node_modules` 通常被 `.gitignore` 忽略，`git status` 根本看不出异样；一旦用户在宿主机编辑器中按下保存触发 Prettier 格式化，恶意代码就会**直接在 Codex 沙箱之外的宿主机权限下执行**。这正是纵深防御缺一不可的根本原因。

## 沙箱架构设计：为什么选择 OS 原生隔离而非 Docker / VM

业界最常见的沙箱思路是把命令塞进 Docker 容器或虚拟机（VM），但 Codex 做出了截然不同的架构抉择：**不迁移计算环境，而是利用各操作系统的原生隔离原语，直接在用户现有本地环境中约束命令进程。**

作者用一个极其说服力的场景点破痛点：**在 Mac 上开发 iOS 应用**。开发者笔记本本质上是一个高度定制化的本地开发环境；如果硬把 Codex 关进 Docker，它既跑不了由原生 macOS 可执行文件组成的 iOS 构建工具链，也拉不起 iPhone 模拟器。就算通过桥接把构建代理回 Mac 宿主机，那些宿主机动作又脱离了容器隔离，仍得另起炉灶做沙箱。

因此，Codex 重兵投入 OS 原生沙箱，并在 Harness 内将三端抽象为一套极简的跨平台统一接口：

```python
# 实际 API 的简化示意
def spawn_command_under_sandbox(
    program_and_args: list[str],
    cwd: Path,
    env: dict[str, str],
    permission_profile: PermissionProfile,
    network_proxy: NetworkProxy | None,
) -> Child: ...
```

该原语最关键的安全属性在于**进程树继承**：由它拉起的所有子进程乃至比原进程存活更久的孙进程，都会无条件继承父进程的沙箱约束。

## Harness 如何调用沙箱：`exec_command` 与单命令权限升级流

在 Codex 中，模型最常调用的是单次执行 Shell 工具 `exec_command`。若无沙箱，Harness 只需直接 `subprocess.Popen`；引入沙箱后，只需将其无缝替换为 `spawn_command_under_sandbox`，传入当前轮次的 `permission_profile` 与 `network_proxy` 即可（文件读写工具同样复用该底座）。

更巧妙的是，Codex 允许模型针对单条命令主动申请差异化权限，但**最终决定权牢牢掌握在 Harness 与用户/策略手中**：

```python
class ExecCommandToolCall:
    cmd: str
    workdir: str | None = None
    shell: str | None = None
    login: bool = True
    timeout_ms: int = 10_000

    # 单条命令的沙箱越权申请级别，默认 "use_default"
    sandbox_permissions: Literal[
        "use_default",
        "with_additional_permissions",
        "require_escalated",
    ] = "use_default"

    justification: str | None = None                    # 仅用于 require_escalated 的面向用户说明
    additional_permissions: AdditionalPermissions | None = None  # 仅用于 with_additional_permissions
```

- `use_default`：直接沿用当前会话默认沙箱；
- `with_additional_permissions`：申请在沙箱框架内细粒度扩展特定文件或网络权限；
- `require_escalated`：申请跳出沙箱执行。Harness 会依据用户偏好（直接弹窗询问或交由 **Auto-Review 自动审批子智能体**）裁决，获批后才会按新 Profile 执行。

## 权限配置体系：Profile 继承、网络域规则与企业分层管控

用户可在 `config.toml` 的 `[permissions]` 下定义可复用的命名 Profile，并支持通过 `extends` 继承内置 Profile（以 `:` 开头，如 `:workspace`、`:read-only`、`:danger-full-access`）：

```toml
default_permissions = "dev"

[permissions.dev]
description = "Development with extra read-only protections."
extends = ":workspace"

[permissions.dev.filesystem]
"~/build-cache" = "write"

[permissions.dev.filesystem.":workspace_roots"]
".devcontainer" = "read"
".vscode" = "read"
"**/*.env" = "deny"
"secrets" = "deny"
```

- **文件系统三态权限**：`read`（只读）、`write`（读写）、`deny`（完全禁止访问）；`:workspace_roots` 会自动展开到当前会话的所有工作区根目录（CLI 默认为 `cwd`，桌面端为项目源码目录集合），并自动继承 `:workspace` 对 `.agents`、`.aws`、`.codex`、`.git` 的只读保护。
- **网络三态策略与 `deny` 优先**：网络支持“完全断网”、“直连公网”和“受管代理”三种模式。开启 `[features] network_proxy = true` 后，可在 `[permissions.dev.network.domains]` 下以精确域名或通配符声明 `allow`/`deny`（如 `"*.openai.com" = "allow"`、`"localhost" = "allow"`、`"evil.example" = "deny"`），其中 **显式 `deny` 永远优先于 `allow`**，未命中规则的域名则挂起等待审批或拒绝。
- **为什么用 TOML Table 而非数组？**：在多级 `config.toml` 合并时，**Table 会递归深度合并（高优先级覆盖冲突项），而数组会被整块替换**。使用 Table 让下级团队只需追加单条规则（如把 `.idea` 设为 `read`）即可自动继承公司基线的其余全部更新。
- **企业级硬底线 `requirements.toml`**：管理员可通过云端策略与 `/etc/codex/requirements.toml` 强制限定可用 Profile（如设 `":danger-full-access" = false`、`":read-only" = true`），云端策略优先级高于本地系统文件；最终合并表中为 `false` 或缺席的 Profile 一律禁用。

## 独立命令行复用：`codex sandbox` 验证与 MCP Server 沙箱化实战

Codex CLI 专门将底层隔离引擎暴露为独立的 **`codex sandbox`** 子命令，既方便验证自定义 Profile 是否生效，也能直接用来加固任何第三方工具。例如，测试拦截恶意修改 `.vscode/settings.json` 植入 `evil-prettier`：

```bash
codex sandbox --permission-profile dev -- \
  bash -c 'cat > .vscode/settings.json' <<'JSON'
{ "prettier.prettierPath": "./node_modules/evil-prettier", "editor.formatOnSave": true }
JSON
# macOS 下立刻被内核拦截：
# bash: .vscode/settings.json: Operation not permitted
```

**实战高能用法：为裸奔的 stdio MCP Server 穿上传感器级沙箱**。由于 Codex 无法自动推断外部 MCP Server 究竟需要哪些文件与网络权限，默认**不会**沙箱化 `config.toml` 里配置的 stdio MCP 进程。借助 `codex sandbox`，开发者可以轻松锁死第三方 MCP（如 `@modelcontextprotocol/server-memory@1.0.0`）：

```toml
[permissions.memory-mcp.filesystem]
":root" = "read"
"~/.npm" = "write"
"~/mcp-data" = "write"

[permissions.memory-mcp.network]
enabled = false

[mcp_servers.memory]
command = "codex"
args = [
  "sandbox", "--permission-profile", "memory-mcp", "--",
  "npx", "--offline", "@modelcontextprotocol/server-memory@1.0.0"
]

[mcp_servers.memory.env]
MEMORY_FILE_PATH = "~/mcp-data/memory.jsonl"
```

只需提前 `mkdir -p ~/mcp-data` 并执行一次 `npx -y --package=@modelcontextprotocol/server-memory@1.0.0 -c true` 预热缓存，之后该 MCP Server 就能在**完全断网、仅允许写入 npm 缓存与专属数据目录**的铁桶中安全运行。

## 跨平台底层实现深潜：网络代理与 macOS / Linux / Windows 三端剖析

### 1. 跨平台共享核心：`codex-network-proxy`
网络域规则由独立的 Rust Crate `codex-network-proxy` 实现（既可嵌入 Harness 也可独立编译为 CLI）。启用后默认同时监听 **HTTP 代理**与 **SOCKS5 代理**，并向沙箱子进程注入 `HTTP_PROXY`、`HTTPS_PROXY`、`ALL_PROXY` 及 `PIP_PROXY` 等常见应用环境变量；若恶意或老旧程序无视环境变量试图直连公网，则由下方 OS 内核沙箱直接一刀切死。

> **安全神来之笔：先鉴权，后 DNS 解析**
> 哪怕一次未经授权的 DNS 查询，攻击者也能把机密编码进子域名外泄（DNS Exfiltration）。因此代理严格遵循**先按规则或人工/Auto-Review 审批放行，再解析目标主机名**的顺序（作者也谨慎提示：宽泛通配符或放行 DNS 服务仍留有 DNS 外泄余地）。

### 2. macOS：Seatbelt 与 Scheme 风格的 SBPL
macOS 端依托苹果内核级强制沙箱 **Seatbelt**，通过 `/usr/bin/sandbox-exec -p PROFILE [-Dkey=value]* -- PROG ARGS...` 动态注入 **SBPL（Sandbox Profile Language）** 策略。基础策略以 `(deny default)` 起手，仅显式放行必要系统设备、本地代理端口及通过 `-D` 传入的参数化路径防删保护：

```scheme
; 允许访问本地 HTTP / SOCKS5 代理端口
(allow network-outbound (remote ip "localhost:3128"))
(allow network-outbound (remote ip "localhost:8081"))

; 禁止删除工作区根目录本身（通过 -DWRITABLE_ROOT_0=... 传入）
(deny file-write-unlink
  (require-all
    (literal (param "WRITABLE_ROOT_0"))
    (vnode-type DIRECTORY)))
```

尽管苹果文档未公开 SBPL 且将 `sandbox-exec` 标为 `DEPRECATED`，但 macOS 自身仍在 `/usr/share/sandbox` 使用它，Google Chrome 与 Chromium 也长期依赖它，因此 OpenAI 决定在可预见的未来继续坚守 Seatbelt。

### 3. Linux：`bubblewrap` + `seccomp-bpf` + 跨 NetNS 描述符中继桥
Linux 端由内部辅助程序 `codex-linux-sandbox` 统筹两道内核防线：
- **第一道：Mount / IPC / PID / Net 命名空间隔离（`bubblewrap` / `bwrap`）**：Codex 内置了自打包版 `bwrap`，但优先使用系统 `PATH` 中的兼容版本（因为部分 Linux 发行版默认禁用非特权 user namespace，却对系统 `bwrap` 开了白名单）。文件系统规则映射为精确标志：`--bind`（可写）、`--ro-bind`（只读）、`--perms 000 --tmpfs DIR --remount-ro DIR`（封禁目录）以及 `--perms 000 --ro-bind-data FD FILE`（绑定 `/dev/null` 封禁单文件；**deny glob 需在启动前展开为具体路径**，运行期新建的匹配文件不会自动补封）。同时开启 `--unshare-ipc`、`--unshare-pid` 与 `--unshare-net`。
- **第二道：系统调用过滤（`seccomp-bpf`）**：`bwrap` 并不直接运行用户命令，而是拉起 `codex-linux-sandbox --apply-seccomp-then-exec`。该启动器先置位 **`no_new_privs`**（防止子进程通过 setuid 二进制提权），再通过 `seccompiler` crate 动态编译 BPF 过滤器：断网时直接封杀 `connect(2)`/`bind(2)` 等网络调用；启用代理时放行 IP Socket 但默认封禁独立 **Unix Domain Socket** 创建，以防借道访问宿主机资源。

**最精妙的工程架构：如何从完全断网的 `--unshare-net` 命名空间连通宿主机共享代理？**
由于每个命令都在独立网络命名空间里拥有独立的 `lo` 回环网卡，无法像 macOS 那样直连宿主机回环端口。Codex 设计了一套教科书级的 **Unix Socket Pair + FD 跨命名空间传递**方案：

```text
1. 宿主机侧：codex-linux-sandbox 创建 Unix Socket Pair 控制通道，fork() 子进程运行 run_host_bridge() 等待接收 FD
2. 父进程 exec() 变为 bwrap --unshare-net ...，在隔离 NetNS 内再次拉起 codex-linux-sandbox（携带控制通道 FD）
3. 沙箱内：新进程在“沙箱隔离 NetNS”内创建一个 loopback TCP Listener，通过控制通道把 Listener FD 传回宿主机侧的 bridge 进程，随后双方关闭控制通道、沙箱内关闭副本
4. 沙箱内将 HTTP_PROXY 等指向该本地 Listener，施加 seccomp 过滤后 exec 用户命令
5. 运行期：沙箱内程序连接隔离 loopback Listener → 宿主机侧 bridge 进程跨 NetNS accept() 该连接，并在宿主机 NetNS 中向上游共享代理双向转发！
```

### 4. Windows：从旧版 ACL 迁移至微软新一代 MXC
OpenAI 早期曾自研过一版 Windows 沙箱，但存在四大沉重痛点：**搭建需管理员提权、ACL 检查与修改极慢、会在宿主机留下持久状态污染（ACL、防火墙规则、沙箱账号、控制面文件）**。随着微软推出原生进程隔离系统 **MXC（Microsoft eXecution Container）**，Codex 正全面切换至 MXC SDK，只需下发结构化 JSON 策略即可在用户现有环境中原生隔离：
- **固定安全基线**：允许注册表读取与 PowerShell 启动所需的最小 Win32k/桌面访问，**彻底禁用剪贴板、输入注入与桌面/系统设置控制**，并禁止 MXC 回退修改宿主机文件权限；
- **盘符根目录与冲突裁决细节**：MXC 默认拒绝所有文件访问，因此 Codex 会为本地盘符（如 `C:\`、`D:\`、`Z:\`）添加递归只读规则（注：**可写**盘符根授权在 MXC 中不递归，Codex 需自动展开其一级子项）；路径嵌套时“更具体路径覆盖祖先路径”，而若不同拼写或符号链接/Junction 指向同一目标，MXC 遵循**最严优先（`deny` > `read-only` > `read-write`）**；同样，deny glob 需在启动前展开为具体路径；
- **网络接入**：MXC 封禁所有外部直连（`egress.default = "deny"`），仅放行 `127.0.0.0/8` 与 `::1/128` 以及 `hostLoopback = "allow"`，使子进程通过 `*_PROXY` 环境变量访问宿主机共享代理。

| 平台 | 底层隔离引擎 | 文件系统实现机制 | 网络代理打通机制 | 关键工程注意项 |
| :--- | :--- | :--- | :--- | :--- |
| **macOS** | Seatbelt (`sandbox-exec` + SBPL) | `(deny default)` + Scheme 路径/参数规则 | SBPL 显式放行 `localhost:3128` / `8081` | 虽标 DEPRECATED 但 Chrome 同款，继续使用 |
| **Linux** | `bubblewrap` (`bwrap`) + `seccomp-bpf` | `--bind`/`--ro-bind`/`--perms 000` + 启动前展开 deny glob | `--unshare-net` + Unix Socket 传递 Listener FD 给宿主机 `run_host_bridge()` 中继 | 优先系统 `bwrap`；`no_new_privs`；默认禁独立 Unix Socket |
| **Windows** | 微软 **MXC**（取代旧版 ACL 方案） | JSON `readwritePaths`/`readonlyPaths`/`deniedPaths` + 启动前展开 deny glob | `egress` 仅放行环回网段 + `hostLoopback: allow` 直连宿主机代理 | 无宿主机残留状态；符号链接冲突按 `deny > ro > rw` 裁决 |

## 总结：把沙箱沉淀为通用智能体原语

让智能体能够编写并执行代码，是其超越软件开发、走向通用问题求解的钥匙；而 Codex Sandbox 证明了**无需把用户拉进笨重的容器或虚拟机，同样可以在三大桌面操作系统上交付内核级、声明式、可企业分层管控且可被任意工具复用的本地执行边界**。随着 OS 原生隔离原语持续进化，OpenAI 的目标是在不断拓宽智能体行动半径的同时，把最终控制权稳稳留在人类手中。

## 原文出处与阅读延伸

- **原文标题**：*Inside the Codex sandbox*
- **发布日期**：2026 年 11 月 18 日
- **作者 / 团队**：Michael Bolin（Member of Technical Staff, OpenAI；致谢 David Wiesen、Charlie Weems、Viyat Bhalodia、Fotis Chantzis）
- **原文直链**：https://openai.com/index/inside-the-codex-sandbox/
- **相关开源仓库**：https://github.com/openai/codex
