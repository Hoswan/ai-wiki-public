## 阅读导引

> **30 秒大白话速懂**　看到一条异常命令时，值班人员还想知道谁发起了任务、先前批准了什么。把会话记录和终端告警放到一起，有助于判断是否需要介入。实际能节省多少人工仍待测量。

> 编者导读：当企业全面普及编程智能体，安全团队面临的核心矛盾变成了“既不能用繁琐弹窗把研发效率卡死，又绝不能给 Agent 裸奔的权限”。2026 年 5 月，OpenAI 公开了自家内部大规模生产部署 Codex 的全套安全治理手册——涵盖 **Auto-Review 自动审批子智能体**、受控网络代理、OS Keyring 凭证与工作区强制绑定、**Starlark 命令规则引擎**、分层托管配置，以及用 **OpenTelemetry + AI 安全分诊智能体**打造的 Agent 原生审计闭环。

随着 AI 编程智能体越来越多地代替人类审查代码库、运行命令和操作开发工具，企业安全团队亟需一套专为智能体时代设计的治理基线：既要清晰界定它能访问什么、何时必须人工拍板、能连接哪些外部系统，也要留存足以解释“智能体为什么这么做”的高保真遥测数据。

在 OpenAI 内部，安全团队围绕四大目标部署 Codex：**把 Agent 锁在明确的技术边界内、让开发者在低风险常规动作上零摩擦高效推进、让高风险越界动作显式停下接受审查、以及保留完整的 Agent 原生审计轨迹**。

## 核心治理原则：有界高效，风险分层

OpenAI 内部运维 Codex 遵循一条极简而务实的安全原则：

> **智能体应在有界环境中保持高生产力：低风险的日常开发操作应当顺滑无阻，而高风险动作必须明确停下来接受审查。**

这一原则在落地时拆解为五大技术控制面：沙箱与审批、网络出站策略、身份与凭证绑定、命令规则引擎与分层托管配置，最后辅以 Agent 原生遥测形成事后可解释的闭环。

## 沙箱边界与审批策略：引入 Auto-Review 自动审批子智能体

在 Codex 中，**沙箱（Sandbox）**与**审批策略（Approval Policy）**构成双保险：
- **沙箱**负责定义硬性的技术执行边界——包括 Codex 可以向哪些路径写入、能否访问网络、哪些敏感目录保持只读或保护状态；
- **审批策略**则决定当 Agent 试图跨越沙箱边界时何时必须弹窗询问（用户可选择仅批准本次，或在本会话内放行同类操作）。

为了消除频繁人工审批带来的“审批疲劳”，OpenAI 内部在跨边界请求中启用了 **Auto-Review（自动审查）模式**。开启后，Codex 会把计划执行的动作与近期上下文发送给一个专用的 **auto-approval subagent（自动审批子智能体）**——对于低风险动作，或在已获得足够级别用户授权的高风险动作，该子智能体直接自动放行；一旦涉及高危操作或可能引发意外副作用的指令，则果断拦截并转交人工审核。

OpenAI 给出的内部参考配置（将可写目录限定在开发目录，并通过管理员不可覆盖的 `requirements.toml` 锁死沙箱模式）如下：

```toml
# config.toml

# 开启自动审批子智能体
approvals_reviewer = "auto_review"
# 自动将已知开发目录加入沙箱可写根目录
sandbox_workspace_write.writable_roots = ["~/development"]

# requirements.toml（管理员强制约束）

# 强制要求 Codex 只能在受限沙箱模式下运行，禁止无沙箱裸跑
allowed_sandbox_modes = ["read-only", "workspace-write"]
```

## 网络出站管控：缓存搜索与域名级代理白/黑名单

OpenAI **绝不允许 Codex 拥有无限制的公网出站权限**。通过托管网络策略与内置网络代理，安全团队实现了精细化的三态分流：
1. **自动放行**预期内的可信域名（如微软 SSO 登录与公司内部域名）；
2. **硬性阻断**高风险外泄站点（如 `pastebin.com`）；
3. **未命中规则的陌生域名**一律暂停并触发审批流程。

同时，在网页检索层面强制要求仅从 OpenAI 缓存获取（`cached`），既支持常规研发查资料，又封堵了通过任意 URL 抓取构造外泄信道的可能：

```toml
# requirements.toml

# 强制 Web 检索仅使用 OpenAI 侧缓存，禁用任意实时外网抓取
allowed_web_search_modes = ["cached"]

[experimental_network]
# 开启受管网络代理
enabled = true
# 允许 Codex 与本地环回服务（localhost）交互以调试本地进程
allow_local_binding = true
# 硬性封禁高风险外泄域名
denied_domains = ["pastebin.com"]
# 自动放行可信域名与通配符域
allowed_domains = ["login.microsoftonline.com", "*.openai.com"]
```

## 身份与凭证治理：系统密钥链存储与企业工作区绑定

针对企业最头疼的凭证泄漏与“影子 IT（员工用个人账号跑公司代码）”风险，OpenAI 通过 `config.toml` 实施了四项硬性身份管控：
- 将 CLI 登录凭证与 MCP Server 的 OAuth 凭证统一强制存入操作系统安全密钥链（OS Keyring / Keychain），避免明文落盘；
- 强制仅允许通过 **ChatGPT 登录**，且精准锁定到公司专属的 **ChatGPT Enterprise Workspace UUID**。

这一设计一举两得：既确保所有 Codex 会话均受企业工作区统一策略管辖，又自动将全部 Codex 活动无缝汇入企业级 **ChatGPT Compliance Logs Platform（合规日志平台）**。

```toml
# config.toml

# 将 CLI 认证凭证存入 OS Keychain
cli_auth_credentials_store = "keyring"
# 将 MCP OAuth 凭证存入 OS Keychain
mcp_oauth_credentials_store = "keyring"
# 强制要求使用 ChatGPT 登录方式
forced_login_method = "chatgpt"
# 强制绑定至指定企业 ChatGPT 工作区
forced_chatgpt_workspace_id = "<workspace-uuid>"
```

## 细粒度命令规则：用 Starlark 区分安全只读与高危操作

并非所有需要越出沙箱执行的 Shell 命令都具有同等风险——例如工程师日常高频使用的 `gh pr view` 或 `kubectl logs` 本质上是无害的只读排障动作。为了避免安全策略“一刀切”，Codex 引入了基于 **Starlark** 语法的命令前缀规则文件（`default.rules`）：

```python
# default.rules (Starlark)

prefix_rule(
    pattern = ["gh", "pr", ["view", "list"]],
    decision = "allow",
    justification = "Allows read-only GitHub PR inspection via gh CLI.",
)

prefix_rule(
    pattern = ["kubectl", ["get", "describe", "logs"]],
    decision = "allow",
    justification = "Allows Kubernetes resource inspection for debugging.",
)
```

借助这类声明式规则，常见无害的只读开发命令可以直接在沙箱外自动放行，保持开发流丝滑；而特定破坏性或写操作命令则可以被精准拦截或强制触发人工复核，且每条放行规则都附带 `justification` 字段用于安全审计溯源。

## 分层托管配置：云端策略、macOS 托管偏好与本地规则协同

为了在大型研发组织中实现“统一底线 + 灰度试错”，OpenAI 采用三层叠加的托管配置分发架构：
- **云端托管要求（Cloud-Managed Requirements）**：全公司级硬底线，由管理员下发，普通用户无法自行覆盖；
- **macOS 托管偏好（Managed Preferences / MDM）与本地 `requirements.toml`**：便于安全团队在维持统一基线的前提下，按不同团队、用户分组或运行环境灵活灰度测试新策略。

更重要的是，这套托管配置并非只管命令行，而是**跨终端统一生效**——无论是 Codex 桌面应用、CLI 终端还是 IDE 扩展，都会强制执行同一套安全态势。

## Agent 原生遥测与审计追踪：OpenTelemetry 与 AI 安全分诊智能体

文章特别强调：**事前控制只完成了一半工作，事后可观测性与意图还原同样关键**。

传统终端安全工具（EDR）虽然能捕捉“某进程被拉起、某文件被修改、某外网连接被发起”，但它只能回答 **“发生了什么（What）”**，面对 AI 智能体时，安全防御者最头疼的是无法判断 **“智能体为什么这么做（Why）”** 以及 **“用户的原始意图是什么”**。

为此，Codex 原生支持将全套 **Agent-Aware 事件**通过 **OpenTelemetry（OTLP）** 导出，覆盖用户 Prompt、工具审批决策、工具执行结果、MCP Server 调用以及网络代理放行/拦截日志（企业与教育版客户亦可直接通过 OpenAI Compliance Platform 获取）：

```toml
# config.toml

[otel]
log_user_prompt = true
environment = "prod"

[otel.exporter.otlp-http]
endpoint = "http://localhost:14318/v1/logs"
protocol = "binary"
```

在 OpenAI 内部安全运营（SecOps）中，这些日志直接与自研的 **AI 驱动安全分诊智能体（AI-Powered Security Triage Agent）** 联动，形成了一条完整的自动化研判流水线：

| 环节 | 负责组件 | 提供的关键信息与判断 |
| :--- | :--- | :--- |
| **1. 异常触发** | 传统终端安全工具（EDR） | 捕捉底层进程/文件/网络异常，拉响告警：“Codex 做了可疑动作” |
| **2. 意图取证** | Codex OpenTelemetry 日志 | 还原完整上下文：用户原始 Prompt、工具调用链、审批决策、执行输出及网络代理拦放记录 |
| **3. 智能分诊** | AI 安全分诊智能体 | 交叉比对 EDR 告警与 Codex 轨迹，向人类安全团队输出研判结论，区分**预期内正常行为**、**无害误操作**与**真正需升级处置的威胁** |
| **4. 运营调优** | 集中式 SIEM / 合规日志系统 | 宏观分析内部采用趋势、高频工具与 MCP 使用分布、网络沙箱拦截/弹窗率，指导策略持续调优 |

## 结语与企业落地展望

随着编程智能体深度融入日常软件研发，企业安全治理不能再停留在“要么全禁、要么全放”的二元困境。OpenAI 这套内部最佳实践证明，通过将**硬件级/OS 级沙箱、Auto-Review 智能审批、Starlark 命令规则、受管网络代理、Keychain 企业工作区绑定**与 **OpenTelemetry + AI 安全分诊**有机串联，组织完全可以在释放极高开发生产力的同时，牢牢守住企业级可见性与可控性底线。

## 原文出处与阅读延伸

- **原文标题**：*Running Codex safely at OpenAI*
- **发布日期**：2026 年 5 月 8 日
- **作者 / 团队**：OpenAI Security / Safety & Alignment
- **原文直链**：https://openai.com/index/running-codex-safely/
