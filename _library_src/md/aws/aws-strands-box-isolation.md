## 背景与发布背景：把“纵深防御”装进几条 CLI 命令

AI Agent 最具生产力的时刻，往往也是它最难被信任的时刻——当它能够执行 Shell 命令、编写并运行代码、调用外部 API 以及修改生产系统时，一旦推理出错或遭遇提示词注入劫持，就可能越权读取敏感文件、向恶意主机外泄数据，甚至窃取凭证并在别处滥用。真正遏制一个失控 Agent，意味着**即使 Agent 主动试图绕过防线，边界依然牢不可破**。

此前，AWS 于 2026 年 10 月推出了开源沙箱 **Strands Box**（开发者预览版），将操作系统级隔离与面向 Agent 及工具设计的开源治理语言 **Dogwood** 深度融合；11 月初 Strands Box 正式登陆 Linux，支持在 AgentCore Runtime 与 Amazon EKS 上运行，但彼时开发者仍需手工打包镜像、拼接并编排一系列 AWS 云资源。

在 **AWS re:Invent 2026** 上，AWS 正式发布了通过 **AgentCore CLI** 一键将 Strands Box 部署到 **Amazon Bedrock AgentCore Runtime** 的原生能力。它构建出一套**纵深防御（Defense in Depth）**架构：Agent 运行在 Box 沙箱之内、Box 运行在会话专属的 Firecracker MicroVM 之内、全部出站流量经由 **AgentCore Gateway** 在 MicroVM 外部完成真实凭证注入，且可选将整个运行时锁死在**无公网路由的私有 VPC（private-vpc）**中。开发者只需几条 CLI 命令，就能在本地笔记本上以完全一致的 Dogwood 策略调试 Agent，再一键部署至云端生产环境。

## 分层策略治理隔离架构解析

隔离 Agent 本质上是一场精准的平衡术：划得太紧，Agent 干不了活；放得太松，就会酿成越权事故。之所以必须叠层，是因为**每一层安全技术所“看见”的维度完全不同，没有任何单一机制能看见全部风险**。正如 AWS 杰出工程师 Marc Brooker 在 *Strands Box: The Big Picture* 中所建议，多租户云部署应当把 Box 与每会话专属 MicroVM 配对使用——而本文发布的方案在此之上进一步补齐了 MicroVM 之外的凭证隔离与网络封锁层。

### 四层纵深防御分工全景

| 防御层级 | 核心组件 | 看见并管控什么 | 独立存在时的盲区 |
| :--- | :--- | :--- | :--- |
| **L1：进程与语义策略层** | **Strands Box + Dogwood 引擎**（Linux namespaces + seccomp） | 逐动作裁决文件路径、Shell 命令、HTTP 请求（Host / Method / Path）、MCP 工具调用，以及**跨步状态依赖规则**（如“读取客户数据后禁止外发邮件”） | 与 MicroVM 共享 Linux 内核，若策略写得过宽、批准工具有漏洞或存在内核缺陷，存在逃逸可能 |
| **L2：硬件级会话隔离层** | **AgentCore Runtime (Firecracker MicroVM)** | 为每个会话提供独立硬件边界与极小可信计算基（TCB），杜绝跨会话污染 | MicroVM 之外的出站流量通常已 TLS 加密，网络层分不清合法 API 调用与数据外泄 |
| **L3：凭证零接触代理层** | **AgentCore Gateway + AgentCore Identity** | 完全位于 MicroVM 外部，保管 API Key、OAuth Token 与 Bedrock IAM 权限并在出站时注入，**Agent 与 MicroVM 全程拿不到真实密钥** | 本身不执行 Dogwood 细粒度状态策略（除非单独配置 Gateway 规则） |
| **L4：零公网网络围栏层** | **Private VPC + VPC Endpoints + Route 53 DNS Firewall** | 彻底切断公网路由，所有出站唯一出口为受账户与角色限定的 Gateway VPC Endpoint，阻断 DNS 隧道外泄 | 需配合最小权限执行角色与 DNS 白名单方能严丝合缝 |

### 端到端请求流转路径

```text
[Client 调用]
     │
     ▼
┌─────────────────────── Firecracker MicroVM (单会话硬件隔离) ───────────────────────┐
│  ┌────────────────────── Strands Box (OS 沙箱 + Dogwood 引擎) ──────────────────┐  │
│  │  Agent 代码像往常一样请求真实目标 (如 api.github.com / Bedrock)，              │  │
│  │  请求头仅携带占位符 Token (Placeholder)，绝不接触真实密钥                      │  │
│  └──────────────────────────────┬───────────────────────────────────────────────┘  │
│                                 ▼ (Box Egress Proxy 拦截)                          │
│        Dogwood 策略判定：未显式允许一律 DENY；允许则改道指向 Gateway 透传目标      │
│        并使用 Runtime IAM Role 签名（注：AgentCore Memory 直连专属 Memory 端点）    │
└─────────────────────────────────┬──────────────────────────────────────────────────┘
                                  ▼ (Private VPC 内唯一出站通道：Gateway VPC Endpoint)
┌──────────────────────── AgentCore Gateway (MicroVM 外部) ──────────────────────────┐
│  从 AgentCore Identity 拉取真实密钥（GitHub Token/OAuth）或以 Gateway 自身 IAM      │
│  Role 签名调用 Amazon Bedrock，再将请求转发至真实目标                               │
└────────────────────────────────────────────────────────────────────────────────────┘
```

开发者无需修改业务代码去手动适配代理：本地开发与云端生产共享同一份 Box 配置文件 `.box/agent/local/profile.toml`。执行 `agentcore deploy` 时，CLI 会自动据此派生出云端运行时的配置文件——保留一模一样的 Agent、Dogwood 策略与工具授权，仅将路径与出站路由无缝重定向至云端 AgentCore Gateway。

## 端到端实战演练：从本地沙箱到私有 VPC 生产部署

### 前置依赖与成本提示

- AWS 账号（开通 `us-west-2` 的 Amazon Bedrock Anthropic Claude Sonnet 5.5 访问权限）及已配置的 AWS CLI；
- `AgentCore CLI >= 1.5.0`（`npm install -g @aws/agentcore`）与 `Box CLI >= 0.3.3`（支持 Apple Silicon macOS 与 ARM64 Linux；默认开启遥测，可用 `box telemetry off` 关闭）；
- Python 3.10+、`uv` 以及 Docker / Finch / Podman（若在 macOS 使用 Colima，需以 `TMPDIR=$HOME/.agentcore/tmp agentcore dev` 启动，并在每次 `colima start` 后执行 `colima ssh -- sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0` 放开非特权用户命名空间）；
- 一个仅具备公开仓库只读权限的 GitHub Fine-Grained Personal Access Token。

> **费用提醒**：演练资源在部署期间会产生持续计费。本文使用的容器模板搭配 Private VPC 每月成本约 **$88**（若采用代码 zip 部署形态则约为 **$58**），测试完毕请务必按步骤清理。

### Step 1：创建带 `private-vpc` 隔离级别的 Box 项目

```bash
agentcore create --name cliDemo \
  --template agent-python-strands-box-container \
  --containment private-vpc
```

该命令会自动生成 Strands Agent 代码（`app/agent/`）、本地 Box 配置（`.box/agent/local/profile.toml`）和项目清单（`agentcore/agentcore.json`）。默认的 `contained` 隔离级别仅强制出站经过专属 Box Gateway；指定 `--containment private-vpc` 后，部署时会自动构建**无公网路由的私有 VPC**，模型与工具调用仅经 Gateway 出站，Memory 调用则走仅限 Runtime 角色访问的专属端点。

### Step 2：在本地容器的 Box 沙箱内运行与测试

```bash
agentcore dev
agentcore invoke --runtime agent --local --payload '{"prompt":"What is 17 times 23?"}'
```

本地运行同样受 `.box/agent/local/profile.toml` 中的 Dogwood 策略约束（仅跳过 VPC，允许的请求直连目标），Agent 正确返回 `17 × 23 = 391`。

### Step 3：赋予 Agent GitHub 工具，但绝不把 Token 交给它

先在 `.box/agent/local/profile.toml` 中声明一条出站规则，精准限定该 Token 仅能发往 `api.github.com`：

```toml
[egress.github]
destinations = ["api.github.com"]
secret.ref = "env://GITHUB_TOKEN"
```

随后在 `app/agent/main.py` 中替换示例工具为 `github_get`：

```python
@tool
def github_get(path: str) -> str:
    """Call the GitHub REST API with a GET request."""
    headers = {"Accept": "application/vnd.github+json"}
    placeholder = os.environ.get("GITHUB_TOKEN")
    if placeholder:
        headers["Authorization"] = f"Bearer {placeholder}"
    response = httpx.get("https://api.github.com" + path, headers=headers, timeout=20)
    return f"HTTP {response.status_code}\n{response.text[:6000]}"

tools.append(github_get)
```

安装依赖、导出环境变量并在本地调用 `/rate_limit` 验证：

```bash
(cd app/agent && uv add httpx)
export GITHUB_TOKEN=<your token>
agentcore dev
agentcore invoke --runtime agent --local --payload '{"prompt":"Use github_get to call /rate_limit."}'
```

关键之处在于：**在 Box 沙箱内部，环境变量 `GITHUB_TOKEN` 拿到的只是一个占位符**；真实 Token 由 Box 在请求离境时动态注入。返回结果显示每小时限额为 **5,000 次请求**（GitHub 已认证用户配额），证明鉴权生效且密钥未暴露给 Agent 进程。

### Step 4：一键部署至 AgentCore Runtime（云端免本地 Docker 构建）

```bash
agentcore deploy
agentcore invoke --runtime agent --payload '{"prompt":"Use github_get to call /rate_limit."}'
```

`agentcore deploy` 会自动把 Box 配置编译为全套云资源：将 Token 存入 **AgentCore Identity**、为每个目标创建 **AgentCore Gateway Target**，并部署包含 VPC、Runtime、Memory 与 IAM 角色的完整栈（容器镜像由 **AWS CodeBuild** 云端构建，本地甚至无需 Docker）。云端调用同样返回 5,000 次/小时配额——此时请求经由私有 VPC 抵达 Gateway，在 MicroVM 之外完成 Token 注入。

### Step 5：在 CloudWatch Logs 审计 Box 的每一条放行与拦截裁决

Box 默认将全部 `permit` / `deny` 裁决写入运行时专属的 CloudWatch 日志组（独立于 Agent 自身日志，**Agent 无法篡改或伪造 Box 的裁决记录**）：

```bash
# 查看最近 15 分钟全部策略裁决（含动作、资源、裁决结果与命中规则）
agentcore logs runtime --name agent --since 15m \
  --query '"strands.box.policy.verdict" "severityNumber"'

# 仅排查被 Box 拦截的违规尝试
agentcore logs runtime --name agent --since 15m \
  --query '"deny" "severityNumber"'
```

日志中会清晰呈现类似 `permit http:request api.github.com:443/rate_limit` 的审计条目（追加 `"severityNumber"` 用于过滤掉同组内的 Trace Spans）。此外，AgentCore Gateway 也会将转发记录写入 `/aws/vendedlogs/bedrock-agentcore/gateway/APPLICATION_LOGS/<gateway-id>`；若需将 Box 裁决分流至独立日志组，可在配置中增加 `[telemetry.logs]` 目标。

### 资源清理要点

执行 `agentcore remove all --yes && agentcore deploy --yes` 删除主资源。需特别注意：**由于 AgentCore 最长可持有运行时网卡（ENI）达 8 小时**，VPC、子网、路由表与安全组会暂时保留，需 8 小时后手动清理；同时别忘删除 `agentcore identity api-key-credential-provider delete --name cliDemo_default_github`、所有含 `cliDemo` 的 CloudWatch 日志组（Runtime、CodeBuild 与启动 Lambda），并吊销临时 GitHub Token。

## 生产落地六大安全最佳实践

作者格外坦诚地指出：**Strands Box 并未改变云安全责任共担模型**，且因基于 Linux namespaces 和 seccomp，逃逸风险在极端情况下（过宽策略、高危工具漏洞或未修补内核缺陷）仍需外部防线兜底。生产部署务必落实以下六条硬措施：

1. **执行角色坚持最小权限（Least-Privilege Execution Role）**：Box 使用 Runtime Execution Role 签名调用 Gateway，一旦 Agent 逃出 Box 便能继承该角色全部权限。应通过 `agentcore/agentcore.json` 的 `additionalPolicies` 添加显式 `Deny` 规则，或替换为自定义 `executionRoleArn`，并在每次部署前结合 **IAM Access Analyzer** 扫描。
2. **强制凭证仅在私有 VPC 内有效**：默认的 `contained` 模式没有网络来源限制，生产环境务必选用 `private-vpc`，确保 Gateway 仅接受来自该 VPC 的请求，且 VPC Endpoint 策略严格锁定为当前账号与 Runtime 执行角色。
3. **以“默认拒绝”编写极简 Dogwood 策略**：始终从 Default Deny 起步，仅按需逐条放行必要的目标域名、命令与文件路径。
4. **清醒认知“Box 逃逸后什么防线依然有效”**：在 CLI 默认架构中，**只有 Box 执行 Dogwood 规则，Gateway 不会自动同步这些规则**。但即便 Agent 逃逸出 Box，仍被三道外墙死锁：Gateway 仅存在配置允许的目标且密钥绝不离开 Gateway、Private VPC 断绝公网路由、最小权限角色封死横向越权。需要更强兜底时，可在 Gateway 上单独追加 URI 级策略。
5. **彻底封死 DNS 数据外泄隐蔽通道**：即使断了公网路由的 VPC 仍能解析公网域名，恶意 Agent 可通过查询 `<窃取数据>.attacker.example` 偷偷把数据带出。务必启用 **Amazon Route 53 Resolver DNS Firewall 白名单与查询日志**（CLI 自动生成的 Private VPC 已默认内置）。
6. **立体监控与应急熔断预案**：警惕 Gateway 日志可能包含完整 Prompt 与模型回复（按敏感数据分级管控）；开启 **Amazon GuardDuty AI Protection**（监测异常模型调用、成本盗刷，配合 Bedrock Guardrails 捕捉直接提示词注入，注意排查时需关注发起模型调用的 **Gateway IAM Role**）；一旦发现异常，**第一时间切断访问**——立刻终止会话或在 AgentCore Identity 中吊销对应工具凭证，交由人工审批后再恢复。

## 原文出处与阅读延伸

- **原文标题**：Deploy AI agents with layered, policy-governed isolation using Strands Box on Amazon Bedrock AgentCore runtime
- **发布日期**：2026 年 12 月 8 日
- **作者与团队**：Brent Rabowsky、Mahesh Cherukumilli、Abhilash Panigrahi、Rui Cardoso、Varun Gunda（AWS Amazon Bedrock AgentCore & Strands Box 团队）
- **原文直链**：https://aws.amazon.com/blogs/machine-learning/deploy-ai-agents-with-layered-policy-governed-isolation-using-strands-box-on-amazon-bedrock-agentcore-runtime/
