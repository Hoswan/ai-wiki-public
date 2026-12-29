## 1. 受监管金融科技企业的生产答案：给近 6,500 人与 Agent 建同一座 MCP 网关

2026 年 12 月 28 日，AWS 与支付金融科技公司 WEX 联合发布 **《How WEX built a shared, identity-aware MCP Gateway for people and agents with Amazon Bedrock AgentCore》**（注：原文顶栏署名 `Dan DeLauro、Ram Konchada、Sebastian Salomon`，文末作者简介为 `Dan DeLauro、Vladi Salomon、Ram Konchada`，本文如实并列该署名差异）。【官方披露】

> **30 秒大白话速懂**：以前公司里每个部门想让 AI 帮忙查工单、翻邮件、看日志，都各自配一把“万能钥匙”连到公司后台——钥匙丢在笔记本上，真出了事审计也只看到“机器人改的”，不知道是谁干的。WEX 的办法是**在大楼门口统一建一组“分业务大厅的刷卡闸机”（每个业务域一座 MCP 网关）**：人进来刷自己的 Okta 工牌，替人干活的 AI 必须拿这个人签发的临时“代办条”（OAuth Token Exchange），独立跑定时任务的 AI 也有自己专属工牌；闸机核完身份后，再去内部保险库拿对应系统的钥匙替你办事，后台账单清清楚楚写着“谁让它干的”。

> **核心结论速览**
> 1. 【官方披露】生产规模（2026 年 5 月投产；统计窗为截至 2026-12-01 的 90 天）：覆盖近 6,500 名员工及分散自建的 Agent，运行超 20 座生产网关（涵盖 Atlassian、GitHub、Google Workspace、Splunk、Grafana、Workday、Snowflake、LaunchDarkly 等），累计处理约 1,420 万次 MCP 请求与约 99.4 万次工具调用（近 30 天独占约 69.1 万次）。
> 2. 【官方披露】稳定性与效率：90 天窗口内 AgentCore Gateway 记录 **0 次系统错误**，客户端错误（令牌过期、参数非法等）约占总请求的 **2.6%**；新服务在负责人签字确认范围后，通过 Terraform 模板可在数小时内上线。
> 3. 【官方披露】关键架构原则：**严格拆分“入站身份（Okta JWT）”与“下游凭证（AgentCore Identity Vault / Secrets Manager）”**；按业务域早期拆分多座网关，避免单点爆炸与工具列表膨胀；原文称 Cedar 策略目前处于只记录模式（`log-only mode`），正按业务域逐个开启强制拦截。
> 4. 【官方披露】证据边界：该数据为 WEX 与 AWS 联合发布的单客户生产报告，未披露网关 P50/P99 附加延迟、单体运营成本、2.6% 客户端错误的细分原因、非工具调用流量的精确方法构成，或切至强制拦截后的误拦率。

当企业内部从“只读问答助手”（如 WEX 的 ChatGTS 与 Finn）演进为“能替员工提 Jira 单、改 GitHub、查 Splunk 与 Workday 的行动型 Agent”时，真正卡脖子的往往不是单个 Agent 够不够聪明，而是**“如何用可追溯的真实身份安全访问几十套内部系统”**。对受监管的金融科技企业而言，**共享机器人账号（shared service account）和散落在开发机上的个人访问令牌（PAT）都是不可接受的风险**。在搭建共享网关前，WEX 与 AWS Professional Services 先验证了两类压测模式——**Pattern 1（确定性运维工作流）**经由 EC2 维护告警、Runbook、SSM 到扩容 EBS 盘，**Pattern 2（非确定性多 Agent 工作流）**让协调者、规格与开发智能体跨源码库和工单系统传播真实用户身份——并以此推动 AWS 验证了 AWS Agent Registry 与 AgentCore Identity 的 OBO（on-behalf-of）令牌交换能力，自 2026 年 5 月起投产支撑近 6,500 名员工的大规模企业 MCP 网关。

---

## 2. 端到端架构与单次受控工具调用链路

WEX 的痛点源自三个现实摩擦：**重复集成**（各团队私连系统且鉴权不一）、**调用者异构**（IDE 开发者、Web 应用、代人行事的 Agent、独立运行的定时 Agent）以及**非集中管控的 Agent 群体**（各部门在不同平台自建 Agent，因此治理必须落在共享控制点而非塞进每个 Agent 代码里）。

为此，WEX 在边缘层到下游系统之间建立了一条八步标准化流水线：

```mermaid
flowchart LR
    Caller["三类调用方<br/>员工(OIDC+PKCE) / 代办Agent(OBO) / 独立Agent"] -->|"短期 Okta JWT"| CF["CloudFront + AWS WAF<br/>(每环境一分发)<br/>Lambda@Edge 在边缘响应 OAuth 元数据"]
    CF -->|"按域名路由"| GW["分业务域 AgentCore Gateway<br/>(Jira / GitHub / Splunk 等 20+ 座)"]
    GW --> Val["1. 校验 JWT 签名/签发方/受众/client<br/>2. (可选) REQUEST 拦截器写入可信头<br/>(丢弃客户端伪造身份头)"]
    Val --> Pol["3. Cedar 策略评估<br/>(log-only → 按域逐个强制拦截)"]
    Pol --> Id["4. AgentCore Identity 取凭证<br/>(用户授权 Vault / 只读 Secrets Manager)"]
    Id -->|"首次未授权返回 Consent URL<br/>RESPONSE 拦截器透传"| Caller
    Id --> Target["5. 调用后端 Target<br/>(FastMCP / 厂商 MCP / OpenAPI / VPC Lattice)"]
    Target --> Down["企业下游系统<br/>(写入类按个人身份归因；<br/>只读类用共享凭证、网关记调用人)"]
    GW -.->|"内置指标与日志"| Obs["CloudWatch → Grafana Cloud"]
```

追踪一次具体的 `tools/call` 写操作（如在 Jira 建单或向 GitHub 提操作），有三个极为实用的工程细节：【官方披露】

1. **客户端头净化防伪造（Header Stripping）**：可选的 `REQUEST` Lambda 拦截器只信任经网关验签通过的 Okta claims（如 `subject`），将其映射为可信下游头，并**显式丢弃客户端自行传入的任何身份头**，堵死身份冒用旁路。
2. **首次交互式授权透传（One-Time Consent）**：面向需要按自然人归因的系统（Atlassian、GitHub、Google Workspace、Workday、Snowflake、Splunk），用户首次调用时由 AgentCore Identity 返回授权链接（consent URL），经 `RESPONSE` 拦截器回传给客户端；**每个用户对每个外部系统只需完成一次授权**，后续令牌存入 Vault 并自动刷新，所有共享该 Okta 身份的客户端（IDE、聊天框等）均免再次弹窗。
3. **自动服务发现（OAuth Metadata）**：每环境维护一个 CloudFront 分发与一个 Okta Audience，配合 `Lambda@Edge` 直接在 CDN 边缘响应 OAuth 元数据发现请求，让各种 MCP 客户端连上对应子域名就能自动拉起 Okta 登录。

---

## 3. 五项核心设计决策与双层凭证模型

WEX 没有图省事建一座大一统的“超级网关”，而是坚持了五条可直接复用的平台工程决策：

| 设计决策 | 具体做法 | 解决的现实隐患 | 代价或仍存局限 |
| :--- | :--- | :--- | :--- |
| 按业务域拆分网关 | 为 Atlassian、GitHub、Google Workspace、Splunk 等各建独立网关（20+ 座） | 隔离故障域与策略变更，收窄每座网关的工具列表长度，支持独立发布 | 需维护更多网关实例（靠统一域名模式 + 单环境 Okta Audience 抵消复杂度） |
| 入站与下游凭证解耦 | Okta JWT 只证“谁在调用网关”；下游系统令牌由 AgentCore Identity 独立签发 | 防止假设“网关认的令牌下游也认”，新增独立 Agent 身份时无需改造下游授权链路 | 增加一次凭证映射与 Vault 运维依赖 |
| 凭证模型匹配业务风险 | 需归因/写入系统走**每用户 Vault 授权**；只读可观测与目录查询走 **Secrets Manager 受控凭证** | 兼顾审计可归因与日常只读效率（即使用共享只读凭证，调用方 Okta 身份仍会被校验并记录在网关侧） | 首次授权提示在聊天/IDE 窗口里容易被用户忽略，需引导提前一次性完成 |
| Everything as Code | 网关、凭证提供方、目标、拦截器与 Cedar 策略全用 Terraform 收纳在单仓 | 新增工具与其访问策略必须在同一个 PR 内同步评审上线 | 组织沟通（确认负责人、Scope、边界）仍是大头，“PR 只是最后一公里” |
| 灰度策略切流 | 原文称 Cedar 策略先运行于 `log-only` 模式，补齐 Okta 自定义 Scope 后按业务域逐步开启强制拦截 | 避免策略上线第一天就大面积误杀日常办公流量 | **截至博客发布日（2026-12-28）尚未全面强制拦截**，真实拦截效力仍待验证 |

在具体接入流程上，WEX 将新增服务标准化为四步：**创建 AgentCore Identity 凭证提供方 → 通过共享 Terraform 模块部署网关 → 注册后端 Target → 配置域名路由与冒烟测试**，并把这份清单封装成 **Coding Agent Skill**，让工程师用提示词即可生成合规 PR 脚手架（例如接入 WEX Copilot Engagement Dashboard 时，仅新增了按用户授权的凭证提供方、走 VPC Lattice 的目标和一条路由，业务团队**一行鉴权代码都不用写**）。同时，最常被调用的工具并非纯粹的研发写代码工具，而是**目录查询（directory lookup）、Google Chat、Jira 搜索与 Gmail**——表明统一身份 MCP 网关落地后已覆盖全员日常办公入口。

---

## 4. 生产数据复算、口径剖析与演进蓝图（WEX AI Directory）

我们对 WEX 公开的 90 天运行指标（统计窗约 2026 年 9 月初至 12 月 1 日；网关自 2026 年 5 月投产）做一次独立复算与边界核查（注：原文全部数字均带 `about` 近似修饰，下方衍生值均标注舍入不确定区间）：【官方披露】【编辑推演】

| 指标 | 官方原值 | 复算与区间拆解 | 口径限制与未披露项 |
| :--- | :--- | :--- | :--- |
| 90 天总 MCP 请求 | 约 14,200,000 次 | 含工具调用及其他 MCP 协议请求 | 未拆分各业务域分布、峰值 QPS 及非 `tools/call` 方法明细 |
| 90 天工具调用数 | 约 994,000 次 | 占总 MCP 请求比例 **`7.0%`**（`994K / 14.2M`） | 其余约 93% 为非工具调用流量，**原文未公开具体构成** |
| 近 30 天工具调用数 | 约 691,000 次 | 占 90 天总量 **`69.5%`**；推算前 60 天共约 30.3 万（月均约 15.15 万），**约 `4.6×`**（按原值复算 `4.56×`） | 增长可能叠加了新部门接入与单用户高频使用，不能直接等同于单团队提效倍数 |
| 系统错误 / 客户端错误 | **0 次系统错误** / **约 2.6% 客户端错误** | 若按 `14.2M` 估算约 **36.9 万次**（舍入区间 **`36.1 万～37.8 万`**） | 分母为总 MCP 请求而非 `tools/call`，**不可**直接拿 `36.9 万 / 99.4 万` 推算工具失败率 |
| 覆盖规模与上线速度 | 近 6,500 员工；20+ 网关；数小时上线 | 负责人签字确认访问范围与 Scope 后的模板化部署耗时 | **不包括前期跨部门安全与权责谈判工时**（文中自己提醒 PR 只是最后一公里） |

这里有两条极有价值的工程观察：**其一，在真实生产 MCP 网关里，工具调用（`tools/call`）只占总请求约 7%**，剩余约 93% 虽未由官方明细拆分，但通常可能涵盖列表查询（`tools/list`）、初始化握手、健康检查、`resources/*` 或鉴权失败重试等非执行流量（注：OAuth 元数据发现由 CloudFront `Lambda@Edge` 在边缘直接响应，不计入网关 MCP 请求数），因此切忌按“总请求数”粗暴预估工具后端压力。**其二，按总请求约 2.6% 估算客户端错误体量不可忽视（约 36.1 万～37.8 万次）**，提示在 Agent 场景下，令牌过期自动刷新与参数 Schema 报错引导对真实体验有直接影响。

至于下一阶段，WEX 指出了网关之后的第二个大问题：**“网关解决了怎么连，但没解决全公司到底有哪些 Agent、工具、Skill 和 MCP Server、归谁管、谁能发现。”** 他们正在构建作为“注册中心的注册中心（registry of registries）”的 **WEX AI Directory**：通过 Amazon EventBridge 监听资源发布到 AWS Agent Registry 的事件，触发摄取函数写入目录 API，保留事实来源并经**资格评审（Directory qualification）**后才允许跨企业发现——区分了“本地批准（能用）”与“目录合规认证（全员可发现）”。

---

## 5. 五层视角对照与工程迁移建议

将 WEX 实践放到五层架构中，它重点夯实的是 **Harness（MCP 协议路由 + 身份头净化）**、**Runtime（CloudFront + VPC Lattice + 私有目标隔离）** 与 **Safety & Limits（Okta OBO 身份传播 + Vault + Cedar 灰度策略）**，并与 Anthropic Managed Agents 的外部 Vault 代理以及 AWS AgentCore Policy 第三方护栏分别解决“身份与凭证解耦”和“内容风险裁决”两个正交问题。

**值得直接借鉴**：① 用“入站身份 ≠ 下游凭证”解耦人与 Agent 授权；② 按业务域拆网关而非建单一巨型 MCP 聚合器，既隔离故障又减少 LLM 工具列表 Token 污染；③ 先跑 `log-only` 验证 Cedar 策略影响面再逐域切换强制拦截；④ 用 Terraform + 编码 Skill 把安全接入门槛压到“填配置”。

**适合采用 / 不适合采用**：非常适合拥有 Okta/Entra 等统一 IdP、多套 SaaS 与自建内网系统、受合规审计要求的中大型企业。但若是十人以内初创团队仅接入两三个工具，这套 CloudFront + WAF + Lambda@Edge + 多网关 + VPC Lattice + Terraform + Cedar 架构明显过重，先用轻量网关或平台自带 OAuth 代理即可。

**最容易踩的坑与未解问题**：① 忽略“首次 OAuth 授权提示在聊天 UI 中易丢失”的体验断点，导致用户以为工具坏了；② 混淆 `log-only` 与真实防线——在强制模式全面开启前，网关仅做了身份校验与日志记录，并未对细粒度参数执行拦截；③ **缺乏对 IdP（Okta）、Vault 或 VPC Lattice 局部故障时的降级传播说明**，也未公开多 Agent 级联委托（A 调 B 调 C）与工具返回值间接入侵（IPI）的定量数据；④ 未披露网关引入后的额外端到端延迟与全栈月度运营成本。

---

## 原文出处与阅读延伸

- **AWS 官方技术博客**：*How WEX built a shared, identity-aware MCP Gateway for people and agents with Amazon Bedrock AgentCore*（2026-12-28；顶栏署名 Dan DeLauro、Ram Konchada、Sebastian Salomon，文末作者简介为 Dan DeLauro、Vladi Salomon、Ram Konchada）— [英文原文](https://aws.amazon.com/blogs/machine-learning/how-wex-built-a-shared-identity-aware-mcp-gateway-for-people-and-agents-with-amazon-bedrock-agentcore/)
- **证据说明**：本文基于 AWS 与 WEX 联合发布的博客全文核验，所有生产请求量与错误率均属单企业官方披露，未经独立第三方审计；原文数字带 `about` 近似修饰，`7.0%`、`69.5%`、`约 4.6×（4.56×）` 与 `36.1 万～37.8 万` 均为依据原值复算的派生值。
- **站内延伸**：[CUA 安全治理与加固](../../../playbooks/cua-governance-and-hardening/) · [Strands Box 四层纵深隔离与 Dogwood 策略](../aws-strands-box-isolation/) · [AgentCore 接入第三方安全护栏](../aws-bedrock-third-party-guardrails/) · [OpenAI 内部安全运行 Codex 治理蓝图](../../openai/openai-running-codex-safely/)
