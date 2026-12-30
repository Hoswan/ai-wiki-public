## 1. 无人值守 Coding Agent 的“登录死结”

2026 年 12 月 29 日，AWS Machine Learning Blog 发布 **《No human, no browser, no problem: governed model access with Amazon Bedrock AgentCore》**（作者：Roger Thant、David Sauerwein、Georgios Tsoukas），聚焦一个越来越高频的生产难题：当 **Claude Code** 等编码智能体走出开发者笔记本，进入 CI 流水线、漏洞自动修复或工单驱动的无人值守软件工厂时，**现场既没有人，也没有浏览器去点单点登录（SSO）页，但企业安全团队仍要求每一次模型调用都走中央 LLM 网关、可归因、可快速停用发证并缩短暴露窗口（无状态 JWT 在到期前仍有效），且容器内不得持有云厂商大模型权限**。

> **30 秒大白话速懂**：以前员工打开编辑器用 AI，相当于上班时自己刷工牌（浏览器登录）进机房。现在半夜三点自动跑起来的修 Bug 机器人，没法自己开浏览器输验证码。如果图省事把“总闸门钥匙”（长期静态 API Key 或 AWS `bedrock:*` 权限）直接塞进机器人裤兜里，一旦机器人被恶意提示词忽悠执行了 `Bash` 命令，钥匙就能被整把偷走。AWS 的解法是**给机器人发一张“例如几分钟到一小时到期作废、只能敲网关大门的短期通行证”**：凭据保管员（AgentCore Identity）在沙箱外替它向企业身份系统换短期 JWT，网关验完票后，再**用网关自己的 IAM 身份**去后台调用 Bedrock。

> **核心结论速览**：【官方披露】该方案通过 **OAuth 2.0 `client_credentials`（客户端凭据授权）** 将机器身份、网关推理目标（`bedrock-mantle` 连接器）与无头 Claude Code 运行时解耦：智能体执行角色**零 Bedrock 权限**，仅凭短期 JWT 请求网关的 Anthropic Messages API 兼容端点。【独立证据】对照 `awslabs/agentcore-samples` 公开 Issue 讨论（`#2149`、`#2271`）与 Claude Code 官方文档（`llm-gateway-connect`、`llm-gateway-protocol` 及变更日志），2026-12-29 博客已吸收早期社区反馈，将示例从自管 Secrets Manager 升级为 AgentCore Identity + `aws:CalledVia`；官方网关连接文档亦证实 `apiKeyHelper` 会同时发送 `Authorization` 与 `x-api-key` 双头。本文未在真实 AWS 账号运行部署脚本，**无独立性能或安全性实测**。

---

## 2. 端到端控制流与信任边界：四重身份解耦

在无人值守场景下，真正的架构关键不是“怎么跑通 API”，而是**“把谁能拿到哪份秘密”切分到最小半径**。以下 Mermaid 图还原了从调用方发起请求到 Bedrock 推理返回的控制流与权限隔离墙：

```mermaid
flowchart LR
    U["调用方 (CI / 管理员)<br/>传 IAM ARN 作 runtimeUserId"] --> RT["AgentCore Runtime<br/>ARM64 容器 (无 Bedrock 权限)<br/>持内部 Workload Access Token"]
    subgraph ID["身份与凭据平面 (沙箱外)"]
        IDP["企业 IdP / Cognito<br/>仅启 client_credentials"]
        ACI["AgentCore Identity<br/>OAuth2 Provider 保管 Secret"]
        SM["Secrets Manager<br/>执行角色 IAM 条件 aws:CalledVia"]
    end
    RT -- "1. 凭工作负载令牌换票<br/>(无 client_secret 进 env)" --> ACI
    ACI -- "2. 受限读取 Secret" --> SM
    ACI -- "3. M2M 换短期 JWT" --> IDP
    RT -- "4. claude -p + Bearer JWT<br/>(ANTHROPIC_BASE_URL)" --> GW["AgentCore Gateway<br/>CUSTOM_JWT 验签/client/scope"]
    GW -- "5. 网关 IAM 角色 SigV4<br/>bedrock-mantle:ListModels<br/>+ CreateInference" --> BM["Amazon Bedrock<br/>(bedrock-mantle 推理端点)"]
```

【官方披露】整套架构带来了四个可审计的治理属性（博客未提供量化对比数据）：

| 治理维度 | 传统方案（长期静态 Key / 直连 IAM） | OAuth `client_credentials` + 网关目标 | 安全收益与残留边界 |
| :--- | :--- | :--- | :--- |
| **交互依赖** | 依赖人类浏览器 OAuth 登录或手动轮转 Key | 单次 HTTPS 机器对机器（M2M）换票，启动即用 | 适配 CI、定时任务与事件触发流水线 |
| **身份平面** | 散落的 API Key 与云账号并存 | 统一收口于 Okta / Ping / Cognito | 审计、Scope 与停用集中在同一 IdP |
| **沙箱凭证面** | Agent 容器持有 `bedrock:*` 或明文 Secret | **执行角色零 Bedrock 权限**；读取 Secret 绑定 `aws:CalledVia` 条件 | 防止容器内 `Bash` 工具直接调 `GetSecretValue` 偷密钥 |
| **爆破半径与停用** | 吊销需修改 IAM 或跨服务换 Key | 在 IdP 禁用单个 OAuth Client，已签发 JWT 到期失效 | 单次暴露面收窄至一个 Agent 类型或团队；但 **JWT 有效期内仍可重放** |

这里必须区分**两张不同的令牌**，避免混淆：【官方披露】① **工作负载访问令牌（Workload Access Token）** 由 AgentCore Runtime 仅在调用方显式传入 `runtimeUserId`（例如调用方 IAM ARN）时签发给容器，用于向 AgentCore Identity 换票（要求调用方兼备 `InvokeAgentRuntime` 与 `InvokeAgentRuntimeForUser` 权限）；② **OAuth 2.0 短期 JWT** 则由 IdP 返回，用于向网关发起模型推理请求。此外，任何拥有 `bedrock-agentcore:GetAgentRuntime` 权限的主体都能直接读取容器环境变量，因此示例**绝不把 OAuth `client_secret` 放进 env，只传 Provider 名称**。

---

## 3. 核心源码拆解与五个高频工程坑

### 3.1 网关与目标的最小配置（官方代码简化节选）

下面摘编自博客展示的 Python `boto3` 关键配置（**官方代码简化节选，本文未在真实 AWS 账号执行**；其中 `mint_token` 为容器内调用 AgentCore Identity 换票的未展开辅助函数，`ANTHROPIC_BASE_URL` 形如 `https://<gateway-id>.gateway.bedrock-agentcore.<region>.amazonaws.com/inference`）：

```python
# 1. 创建仅允许指定 OAuth Client 与 Scope 的网关（官方示例简化）
gw = agc.create_gateway(
    name=f"{prefix}-gateway",
    roleArn=role["Arn"],
    authorizerType="CUSTOM_JWT",
    authorizerConfiguration={
        "customJWTAuthorizer": {
            "discoveryUrl": discovery_url,
            "allowedClients": [client_id],   # Cognito client_credentials 无 aud claim
            "allowedScopes": [scope],        # 例: bedrock-gateway/invoke
        }
    },
)

# 2. 挂载 bedrock-mantle 推理目标，使用网关自身 IAM 角色出站
agc.create_gateway_target(
    gatewayIdentifier=gateway_id,
    name="mantle",
    targetConfiguration={
        "inference": {"connector": {"source": {"connectorId": "bedrock-mantle"}}}
    },
    credentialProviderConfigurations=[{"credentialProviderType": "GATEWAY_IAM_ROLE"}],
)
```

而在容器内，每次收到调用才临时换取短期 JWT，并以无头模式拉起 `claude -p` 子进程：

```python
# 每次请求注入短期 Token 并禁用不兼容实验性 Beta 标头（官方示例简化）
def run_claude(prompt: str, workload_token: str) -> tuple[bool, str]:
    env = dict(os.environ)
    env["ANTHROPIC_AUTH_TOKEN"] = mint_token(workload_token)  # 未展开辅助函数
    env["CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS"] = "1"
    proc = subprocess.run(
        ["claude", "-p", prompt, "--allowedTools", "Read,Write,Bash"],
        cwd=WORKSPACE, env=env, capture_output=True, text=True, timeout=1800,
    )
    ...
```

【编辑推演】注意上面示例里的 `timeout=1800`（30 分钟）潜在撞车：如果企业 IdP 签发的 JWT TTL 短于 30 分钟（例如 5–15 分钟），由于 Claude Code 只在启动时读取一次 `ANTHROPIC_AUTH_TOKEN`，单轮长耗时任务仍会在中途撞上 HTTP 401，生产上线前须将任务超时严格限制在 TTL 之内或挂载本地刷新代理。

### 3.2 五个高频踩坑对照（含 Claude Code 官方文档补充）

| 工程坑点 | 具体现象 / 报错 | 根因与官方修法 | 证据与说明 |
| :--- | :--- | :--- | :--- |
| **1. `bedrock:*` 不覆盖 Mantle** | 网关目标创建成功，但随后模型发现失败 | `bedrock-mantle` 是 Bedrock 独立于传统 `bedrock-runtime` 的推理端点命名空间，须显式授予 **`bedrock-mantle:ListModels`** 与 `CreateInference` | 【官方披露】AWS 博客 Step 1 |
| **2. `apiKeyHelper` 触发 HTTP 401** | 网关拒绝认证请求 | AWS 博客指 `apiKeyHelper` 同时发 `Authorization` 与 `x-api-key`，要求改用 `ANTHROPIC_AUTH_TOKEN` | 【官方披露】Claude Code `llm-gateway-connect` 确认 `apiKeyHelper` 发双头；据 `2.1.353` 变更日志（2026-12-18），自定义 `ANTHROPIC_BASE_URL` 下 `ANTHROPIC_AUTH_TOKEN` 不再附带 `x-api-key`，仍建议按版本抓包确认 |
| **3. 实验性 Beta 标头报 HTTP 400** | Bedrock 返回 `400 invalid beta flag` | 自定义网关模式下 Claude Code 默认发全量标头；须设 `CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1` | 【官方披露】兼容指南补充：该变量可移除部分格式与任务预算设置，但**不移除**每轮 `effort`（`output_config.effort`）、扩展上下文、交错思考、会话中 `role:"system"` 及 Auto Mode 服务端审核（`dangerous-tool-use-2026-09-03`） |
| **4. 进程级 Token 生命周期失配** | 超长会话中途认证失效 | Claude Code 每进程启动时仅读一次 `ANTHROPIC_AUTH_TOKEN`；短轮次靠 `claude -p` 规避，长会话须在容器内挂本地刷新代理 | 【官方披露】AWS 博客生产建议；未公开 Cognito / IdP 默认 TTL 推荐值 |
| **5. Digest 锁死 + 日志明文** | 推送新 `:latest` 无效；Prompt 留存 CloudWatch | Runtime 创建时锁死镜像摘要，须跑 `update.py` 滚动更新；`/aws/bedrock-agentcore/runtimes/<id>-DEFAULT` 默认记录完整 Prompt | 【官方披露】AWS 博客 Step 5–6 |

---

## 4. 开源示例仓库的历史 Issue 核验

【独立证据】检索 `awslabs/agentcore-samples` 公开 Issue 讨论，可见该参考实现经历过至少两轮重要修正（注：**当前两项 Issue 的关单状态及仓内代码是否已完全合入 PR 本文未直接核实**，仅比对公开 Issue 描述与 2026-12-29 博客正文）：

1. **Issue `#2271`（2026-11-04）指出自管 Secret 隐患**：早期样本由 `deploy.py` 直接把 Cognito Client Secret 写进自定义 Secrets Manager，`agent_server.py` 复用执行角色自行读取——这意味着容器内任意 `Bash` 工具调用理论上都能读走同一 Secret。2026-12-29 博客已吸收该提案，改为托管在 AgentCore Identity OAuth2 Credential Provider 中，并在**执行角色读取该 Secret 的 IAM 策略**上添加 `aws:CalledVia` 条件（具体目标服务值须设为 `bedrock-agentcore.amazonaws.com` 并收窄至单个 Secret ARN；如另配资源策略须保持条件一致）。
2. **Issue `#2149`（2026-10-04）指出构建与 IaC 文档脱节**：仓库根 `.gitignore` 曾屏蔽 `**/Dockerfile` 且漏加例外，导致原 PR 合并缺失 `Dockerfile` 使 `docker buildx build` 失败；同时旧说明误称 CloudFormation 不支持 Inference Target，而 `AWS::BedrockAgentCore::GatewayTarget` 已支持 `Inference` 配置（博客现已同步更正）。

---

## 5. 成本框架、横向对照与五层评估

【官方披露】博客属于架构与部署指南，**未披露端到端延迟、并发吞吐、Gateway 推理目标是否有附加单价、区域可用矩阵及并发速率上限**。可核验的成本与架构要点如下：

- **验证脚本 `verify.py` 的开销**：【官方披露】该脚本不靠 HTTP 200 误判健康，而是逐项检验 `cache_creation_input_tokens > 0` / `cache_read_input_tokens > 0`（Prompt Caching）、非零 thinking tokens（Extended Thinking，非自适应思考模型须显式传 `--thinking-form enabled`）、内嵌 PNG 颜色识别（视觉）与 `tool_use` 块（工具调用），共约需 **6 次模型调用**（本文未取得 `verify.py` 源码，不猜测具体哪一项多发了 1–2 次探测）。
- **总拥有成本（TCO）拆解公式**：【编辑推演】`单任务总成本 = 模型推理费 + AgentCore Runtime ARM64 运行时费 + Gateway/Identity/Secrets Manager 调用与托管费 + CloudWatch 日志存储费（含完整 Prompt，长上下文场景需评估脱敏与留存期）+ 本地刷新代理维护人力`。
- **与替代方案横向对照**：【编辑推演】相比 EKS 生态的 IRSA / Pod Identity（更适合容器直连同云 IAM 服务的场景），`OAuth client_credentials` + 网关模式把“身份”彻底从云 IAM 解耦至企业 IdP，方便跨云或统一审计；相比团队自建 LiteLLM / Envoy 网关，AgentCore Gateway 省去网关本身的高可用运维，但牺牲了对自定义路由插件、细粒度提示词重写及非托管模型扩展的掌控力。
- **跨五层关键检查**：
  - **Runtime 层**：强制 ARM64 镜像（x86_64 开发机需 QEMU 模拟构建）、按 `session-id` 保持跨回合工作区。
  - **Harness 层**：模型 ID 采用 `<target>/<model-id>`（如 `mantle/anthropic.claude-sonnet-5`），并把默认后台 Haiku 钉死至 `ANTHROPIC_DEFAULT_HAIKU_MODEL`。据 Claude Code 兼容指南提示，**2027 年 2 月 16 日**起客户端内置 Auto Mode 分类器请求将停用，经由网关时必须原样透传 `safeguards` 与 `safeguard_results`（即 Auto Mode 服务端安全分类器审校标记与结果）。
  - **Safety & Limits 层**：【官方披露】若网关角色未按模型 ARN 收窄 IAM 策略，`bedrock-mantle` 连接器会暴露该角色可见的全部模型；需按 Agent 类别收窄白名单时应改用显式 Provider 配置。同时，`aws:CalledVia` 防住了 `Bash` 直读 Secret，但**未阻止**容器内受污染代码拿环境变量里已注入的短期 `ANTHROPIC_AUTH_TOKEN` 在有效期内盗用配额。

---

## 6. 工程迁移指南：何时用、怎么避坑、什么还没解决

1. **最值得直接借鉴**：① 把“模型访问身份”与“业务工具权限”拆到两张独立令牌；② 用**响应语义信号**（缓存命中、思考 Token、图片识别、工具调用）而非 HTTP 200 做冒烟验通；③ 在执行角色 IAM 策略上加 `aws:CalledVia` 封堵子进程偷读 Secret。
2. **适合采用**：已有 Okta / Ping / Cognito 体系、需在 CI/CD 或后台无人值守运行编码 Agent、且合规禁止容器直持长期静态密钥或宽泛 `bedrock:*` 权限的中大型团队。
3. **不适合采用**：单人本地开发、低频无状态脚本，或强依赖 Anthropic 官方直连独占实验性 `anthropic-beta` 特性的业务。
4. **自建最容易踩的坑**：① 把 `client_secret` 放进 Runtime 环境变量；② 漏配 `bedrock-mantle:ListModels`；③ 忽略 Cognito `client_credentials` 令牌**不含 `aud` claim** 而漏配 `allowedClients`；④ 任务 `timeout` 大于 JWT TTL 导致长轮次中途 401；⑤ 忘记默认日志组会落盘完整 Prompt 文本。
5. **仍未解决的公开缺口**：① 单回合超长会话的容器内 Token 刷新代理无官方参考代码；② `claude -p --allowedTools Read,Write,Bash` 仍属工具级白名单，需配合 MicroVM 等外部硬沙箱防提示注入越权；③ 缺多租户生产延迟 P95、网关限流行为与单位调用成本基准。

---

## 原文出处与阅读延伸

- **AWS 官方技术博客**：[No human, no browser, no problem: governed model access with Amazon Bedrock AgentCore](https://aws.amazon.com/blogs/machine-learning/no-human-no-browser-no-problem-governed-model-access-with-amazon-bedrock-agentcore/)（2026-12-29，Roger Thant、David Sauerwein、Georgios Tsoukas）
- **公开仓库 Issue 讨论**：`awslabs/agentcore-samples` — [Issue #2271](https://github.com/awslabs/agentcore-samples/issues/2271) · [Issue #2149](https://github.com/awslabs/agentcore-samples/issues/2149)
- **Claude Code 官方文档**：[Gateway compatibility guide](https://code.claude.com/docs/en/llm-gateway-protocol)（2026-12-22 更新） · [将 Claude Code 连接到 LLM 网关](https://code.claude.com/docs/zh-CN/llm-gateway-connect)（`apiKeyHelper` 双头说明） · [Changelog (`2.1.353`)](https://code.claude.com/docs/en/changelog)
- **站内延伸**：[Harness Engineering 词条](../../../concepts/harness-engineering/) · [Strands Box 四层纵深隔离与 Dogwood 策略](../aws-strands-box-isolation/) · [AgentCore 下一代 Firecracker 运行时](../aws-agentcore-nextgen/) · [Anthropic 大脑与双手解耦 Managed Agents](../../anthropic/anthropic-managed-agents/)
