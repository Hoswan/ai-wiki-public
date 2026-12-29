## 1. 把安全厂商检测接进确定性闸门：概率检测与确定性执法的解耦

2026 年 12 月 23 日，AWS 在 Machine Learning Blog 发布 **《Bring third-party guardrails to your AI agents in Amazon Bedrock AgentCore》**，详解在 re:Invent 2026 宣布全面可用（GA）的第三方安全护栏集成。【官方披露】

> **30 秒大白话速懂**：以前每支业务团队做一个 AI 机器人，都得自己写代码去问安检公司“这句话有没有毒”。安检公司有五家，每家说话格式还不一样，更糟的是万一机器人被骗了，自己就能绕过安检代码。AWS 的新做法是**把五家主流安检机统一装在公司大门（AgentCore Gateway）上**，用一套固定门禁规则语言（Cedar）写清楚：“只要某家安检机给出高风险评分，或者安检机死机联系不上，大门一律自动落锁返回 `403`。”业务机器人连安检 API Key 都碰不到，也没法自己修改门禁判决。

> **核心结论速览**
> 1. 【官方披露】首发支持 **5 家第三方护栏厂商**（Check Point AI Guardrails、Netskope AI Guardrails、Rubrik Agent Cloud、SentinelOne Prompt Security、Zscaler AI Guard），并预告计划接入 CrowdStrike；覆盖除 GovCloud (US) 外所有已支持 AgentCore Policy 的 AWS 区域。
> 2. 【官方披露】确定性网关外置架构：基于 Cedar 的 `forbid ... when guardrails { ... }` 语句同时评估 Amazon Bedrock Guardrails 与第三方检测器；**严格 Fail-Closed（故障封闭）**——只要厂商超时、不可达、拒收密钥或报错，请求一律被拒并返回 HTTP `403`。
> 3. 【官方披露】两种接入粒度与灰度上线：支持直接引用安全团队在厂商控制台维护的 **Profile**（调阈值无需改 Cedar 策略），也可在策略内直写单检测器阈值；官方建议先挂 **`LOG_ONLY`**（`Emits logs only`）观察 CloudWatch `AllowDecisions`/`DenyDecisions` 计数，确认边界样本无误后再切 **`ENFORCE`**。
> 4. 【官方披露】关键成本与延迟陷阱：所有护栏均为**同步调用**，直接叠加请求延迟；**流式响应（streamed responses）可能触发多次厂商检测**，成倍推高延迟、限流撞顶与第三方调用账单。此外本篇未披露各厂商检测延迟、准确率/误报率或第三方独立评测。

该文由 Dhanil Parwani、Veena Vasudevan、Vinit Anshuman 撰写（此前 AWS 于 2026 年 6 月先支持了内置 Amazon Bedrock Guardrails 并预告第三方接入）。企业安全团队若已在用 Check Point、Netskope、Zscaler 等厂商拦截提示词注入与敏感数据外泄，过去只能让每个 Agent 研发团队各自对接不同 API、密钥、返回值与重试逻辑，策略散落在智能体代码内部难以统一审计。AWS 给出的设计主张非常凝练：**“检测可以是概率性的，但执法必须是确定性的（Detection can be probabilistic, but enforcement is deterministic）。”** 它把外部安全厂商封装为 Cedar 策略引擎里可插拔的命名空间函数，在 Agent 代码之外的网关控制面统一裁决放行、阻断或输出脱敏（注：本文 §3 示例仅展示 `forbid → 403`，原文未给出输出脱敏/压制语法）。

---

## 2. 请求流拓扑、三步落地流程与 Fail-Closed 裁决

每座 AgentCore Gateway **最多绑定一个 Policy Engine**，受控请求会经由网关送入该引擎统一裁决。具体到官方演练的客服 Agent 场景，工程落地只有三步——在策略引擎上注册护栏厂商、编写基础放行与禁用规则、先以只记录模式压测边界样本再开启强制拦截（测试后策略、凭证及网关/运行时资源须分别清理）。【官方披露】

```mermaid
flowchart LR
    Client["用户 / 客户端应用"] --> GW["AgentCore Gateway<br/>(每个网关绑唯一 Policy Engine)"]
    GW --> PE["AgentCore Policy<br/>(Cedar 策略评估引擎)"]
    PE -->|"从 Identity 读取 API Key<br/>(同步外发受控字段)"| G1["Amazon Bedrock Guardrails<br/>(默认内置)"]
    PE -->|"BYOL 许可证 +<br/>可选租户专属端点"| G2["第三方护栏厂商 (5 家首发)<br/>Check Point / Netskope / Rubrik<br/>SentinelOne / Zscaler"]
    G1 -.->|"概率性等级或置信分"| PE
    G2 -.->|"超时 / 断联 / 报错 → Fail-Closed"| PE
    PE -- "命中 forbid 或故障" --> Deny["HTTP 403 拒绝<br/>(返回命中策略 ID)"]
    PE -- "允许 / 脱敏" --> Target["网关后端 Target<br/>(AgentCore Runtime / 工具)"]
    PE -.->|"ENFORCE 模式写入 Span"| Obs["CloudWatch GenAI Observability<br/>(分厂商 latency_ms 与裁决原因)"]
```

配置侧有三个极易踩坑的硬规定：① **API Key 隔离与双重权限**：第三方密钥托管在 AgentCore Identity（或打了 `BedrockAgentCoreThirdPartyGuardrailsSecret` 标签的 Secrets Manager 密钥），注册时会立刻校验密钥有效性，但**网关执行角色（execution role）也必须具备读取该凭证的 IAM 权限**，否则运行期报错直接触发 Fail-Closed；② **租户专属端点**：部分厂商支持默认检测端点，若厂商要求独立租户 URL，须在注册时显式填入；③ **默认拒绝（Deny-by-Default）**：AgentCore Policy 支持用自然语言 Prompt、表单 Form 或直接写 Code 创建规则，但必须先存在一条覆盖同一网关与 Target 的 `permit` 基础策略，`forbid` 规则才会生效并通过默认的 `Strict` 校验模式。演示策略中的通配 `permit` 因覆盖全部调用方需临时切换 `Permissive` 校验模式，**生产部署时必须收窄 `principal` 范围**。

---

## 3. 五大首发厂商 Cedar DSL 语法、阈值与宣称能力对照

最有工程参考价值的是 AWS 公开的统一策略写法。第三方厂商返回的检测结果分为**离散等级（Level）**和**连续置信分数（Score）**两类，在 Cedar 里分别对应集合包含检查与十进制阈值比较：【官方披露】

| 厂商名称 | 返回形态 | 提示词注入单检测器写法（`when guardrails` 内） | 引用厂商控制台既有 Profile 写法 | `profile` 参数语义 |
| :--- | :---: | :--- | :--- | :--- |
| **Check Point AI Guardrails** | Level | `["l1_confident", "l2_very_likely"].contains(CheckPoint::PromptAttack([context.input.prompt]).level)` | `!CheckPoint::Custom("<project-id>", [context.input.prompt]).allowed()` | Check Point 项目 ID |
| **Netskope AI Guardrails** | Level | `["high"].contains(Netskope::PromptInjectionAndJailbreaking([context.input.prompt]).level)` | `!Netskope::Custom("<profile-name>", [context.input.prompt]).allowed()` | Netskope Profile 名 |
| **Rubrik Agent Cloud** | Score | `Rubrik::PromptInjectionDirect([context.input.prompt]).confidenceScore.greaterThanOrEqual(decimal("0.75"))` | `!Rubrik::Custom("<policy-uuid>", [context.input.prompt]).allowed()` | Rubrik 策略 UUID |
| **SentinelOne Prompt Security** | Score | `PromptSecurity::Security::PromptInjectionEngine(["CLASSIFIER"], [context.input.prompt]).CLASSIFIER.confidenceScore.greaterThanOrEqual(decimal("0.8"))` | `!PromptSecurity::Custom("<policy-name>", [context.input.prompt]).allowed()` | Prompt Security 策略名 |
| **Zscaler AI Guard** | Score | `Zscaler::PromptInjection([context.input.prompt]).confidenceScore.greaterThanOrEqual(decimal("0.9"))` | `!Zscaler::Custom("<ai-guard-user>", [context.input.prompt]).allowed()` | Zscaler `ai-guard-user` |

【编辑推演】**警惕示例阈值不可直接横比**：表里 `0.75`、`0.8`、`0.9` 是各家示例采用的截断值，不同厂商分类器的分数校准曲线完全不同，`0.9` 并不代表比 `0.75` 更宽松或更严格，更不能据此推导哪家漏报率或误报率更低。同样，原文列出了五家合作方的能力自述，并明确附注 **“合作厂商声明仅代表其自身观点，AWS 未独立验证合作伙伴性能指标”**：

- **Check Point**：宣称覆盖越狱、工具响应里的间接提示词注入、敏感数据暴露与有害内容；
- **Netskope**：主打在决策到执行路径上提供“确定性 + 语义”双闸门治理；
- **Rubrik**：强调向策略注入意图感知信号（intent-aware signals）；
- **SentinelOne Prompt Security**：覆盖提示词注入检测、敏感数据暴露与数据防泄漏（DLP）；
- **Zscaler AI Guard**：宣称可治理 Agent 行为且无需在 AI Guard 内单独新建策略（直接按 `ai-guard-user` 关联既有策略）。

下面给出基础 `permit` 与调用厂商 Profile 的 `forbid` 策略组合示例（**源自官方博客示例，未在真实环境执行**）：

```text
permit (
  principal,
  action == AgentCore::Action::"<TargetName>___POST:/invocations",
  resource == AgentCore::Gateway::"<gateway-arn>"
);

forbid (
  principal,
  action == AgentCore::Action::"<TargetName>___POST:/invocations",
  resource == AgentCore::Gateway::"<gateway-arn>"
) when guardrails {
  !<Namespace>::Custom("<profile>", [context.input.prompt]).allowed()
};
```

在灰度验证阶段，先在 `Emits logs only`（`LOG_ONLY`）模式下混合注入正常样本、明确违规样本以及贴近规则边界的模糊样本（edge cases），比对 CloudWatch 控制台里 `AllowDecisions` 与 `DenyDecisions`（筛选 `Mode = LOG_ONLY`）是否符合预期；若数量偏差较大，直接去厂商控制台微调 Profile 即可，无需改动网关策略。切换至 `ENFORCE`（`Enable enforcement`）后，被拦请求会直接收到 HTTP `403` JSON（含命中策略名），同时 **CloudWatch GenAI Observability** 的 `AgentCore.Policy.AuthorizeAction` Span 会写入可排障属性（**注：官方明确说明 `LOG_ONLY` 模式不会向单次 Trace 写入策略明细，且“具体是哪一条子检测器标红了该提示词”须回到第三方厂商控制台查看**）：

```json
{
  "name": "AgentCore.Policy.AuthorizeAction",
  "attributes": {
    "aws.agentcore.gateway.policy.arn": "arn:aws:bedrock-agentcore:us-east-1:111122223333:policy-engine/<policy-engine-id>",
    "aws.agentcore.gateway.policy.mode": "ENFORCE",
    "aws.agentcore.gateway.policy.target_resource.id": "<gateway-id>",
    "aws.agentcore.gateway.policy.authorization_decision": "DENY",
    "aws.agentcore.gateway.policy.authorization_reason": "Policy evaluation denied due to deny_profile_violations-a1b2c3d4e5",
    "aws.agentcore.gateway.policy.determining_policies": ["deny_profile_violations-a1b2c3d4e5"],
    "aws.agentcore.gateway.policy.effects": [["deny_profile_violations-a1b2c3d4e5", "FORBID"]],
    "aws.agentcore.gateway.policy.guardrails.<provider>.latency_ms": "<milliseconds>",
    "aws.agentcore.gateway.policy.guardrails.latency_ms": "<milliseconds>",
    "aws.agentcore.gateway.policy.mismatched_policies": []
  }
}
```

这里有一个很实用的自检字段：**`mismatched_policies: []`**——只有它为空，才证明该策略引用的工具/路径确实存在于当前关联的 Gateway 上，没出现“策略写错名导致静默失效”。

---

## 4. 成本模型、延迟陷阱与横向安全架构对照

在成本结构上，第三方护栏采用 **BYOL（自带许可证）** 模式，部分厂商也支持通过 AWS Marketplace 采购：【官方披露】
`单请求安全总成本 = AgentCore Policy 授权费 + (若启用) Bedrock Guardrails 调用费 + 第三方厂商 BYOL 合同费用（按双方协议，流式多次评估可能放大计费）`。

这里暗藏三个生产级风险，上线前不做压测很容易踩雷：
1. **流式响应放大倍数（Streaming Amplification）**：AWS 明确提示流式输出可能触发**多次**厂商检测。【编辑推演】举例而言，假设各次同步检测耗时与单价相近，若某次长回答在流式吐字期间被触发 `k = 5` 次检测而非收尾一次性检测 `1` 次，第三方配额消耗与累积等待开销就会按 `5×` 规模放大（原文未披露实际分块频率）。
2. **同步 Fail-Closed 的可用性耦合**：因为每次匹配请求都会**同步等待外部 SaaS 护栏返回**，第三方厂商的一次区域抖动、超时或 API 限流会导致**命中该策略路径的请求大面积乃至全部被 Fail-Closed 拒绝（`403`）**。应对方法是把护栏精确限定到高风险 `action` 与必要数据路径，而不是无差别全量挂在所有低风险读请求上。
3. **数据出境与隐私合规**：策略中引用的 `[context.input.prompt]`（或工具返回值）会被原样外发给外部安全厂商，团队必须先审阅厂商的数据保留与训练条款，并最小化外发字段，避免为了合规审查反而引入新的数据泄露面。

若把 AWS 这套机制与 **Google DeepMind 的有状态神经符号安全监督代理**（2026-12-21）和 **AWS 自己的 Dogwood 有状态时序策略**（2026-12-22）横向对照，三者的分工非常清晰（**注：三者部署位置、负载与工具集不同，下表仅做架构定位对比，延迟数字不可直接横比**）：

| 防线维度 | AWS 第三方护栏（2026-12-23） | AWS Dogwood（2026-12-22） | Google 安全监督代理（2026-12-21） |
| :--- | :--- | :--- | :--- |
| 核心优势 | 复用企业既有安全厂商 Profile 与阈值，零 Agent 代码改动 | 跨回合有状态时序约束（如“1h 限 2 次”“读隐私禁外发”） | 三级级联（<1ms 规则 → 环境核查 → LLM），65.5% 请求免 LLM |
| 状态记忆 | 主要针对当前匹配内容做无状态检测（依赖厂商自身策略） | 会话级 `::request` / `::response` 历史 | 上下文外独立 `Security State` + 时序知识图谱 TKG |
| 延迟与故障策略 | 托管网关同步外部调用，**Fail-Closed**（未披露延迟分布） | AgentCore 托管网关侧评估（`Strands Box` 版方为沙箱内本地评估）；2026-12-22 文未披露运行时延迟与故障策略 | `<1 ms` p50、均值 `1.20 s`（内部 7 天 `>3,000 万` 次真实调用） |

在生产里，两者其实可以互补叠加：用 **Dogwood 有状态时序策略**卡住“先读隐私再外发”与频率上限，再对外部不可信文本或高危参数调用**第三方护栏**做语义级注入检测。

---

## 5. 工程迁移建议

**值得直接借鉴**：① 用统一声明式 DSL（Cedar）把异构安全检测器抽象成标准布尔/分数接口，做到“安全调优归安全团队（改 Profile），执法权归平台网关（零改 Agent）”；② `LOG_ONLY` 汇总计数验证 → 核查 `mismatched_policies` 为空 → 切换 `ENFORCE` 并保留分厂商 `latency_ms` Trace 指标的三步上线法；③ 严格 Fail-Closed 杜绝安检失效时裸奔放行。

**适合采用 / 不适合采用**：非常适合已经采购 Check Point、Netskope、Rubrik、SentinelOne 或 Zscaler 许可证且运行在 Bedrock AgentCore 上的中大型企业，能迅速把传统安全合规栈延伸到 AI Agent。不适合没有上述 BYOL 订阅、对首字/工具调用延迟极端敏感、或无法承受核心业务数据外发至第三方安全 SaaS 的场景。

**最容易踩的坑与未解问题**：本篇未提供 5 家厂商在真实 Agent 间接提示词注入（IPI）上的对比召回率、误拦率与 P95/P99 延迟，也未说明多厂商串联时是“串行”还是“并行”调用、单次检测超时上限多少秒以及触发 Fail-Closed 是否提供降级只读模式；同时 `LOG_ONLY` 不出单请求 Trace 明细意味着排障边界样本仍需借助厂商日志。在切入 `ENFORCE` 之前，团队必须拿真实边界样本与故障注入在 `LOG_ONLY` 和预发环境自己跑完一轮压测。

---

## 原文出处与阅读延伸

- **AWS 官方技术博客**：*Bring third-party guardrails to your AI agents in Amazon Bedrock AgentCore*（2026-12-23，Dhanil Parwani、Veena Vasudevan、Vinit Anshuman）— [英文原文](https://aws.amazon.com/blogs/machine-learning/bring-third-party-guardrails-to-your-ai-agents-in-amazon-bedrock-agentcore/)
- **证据说明**：本文依据 AWS 官方博客全文（含五家厂商 Cedar 策略表、HTTP 403 响应及 CloudWatch Span JSON）整理核验，未在真实 AWS 网关或第三方安全租户中运行验证；各厂商检测能力声明未获 AWS 或本文独立核实。
- **站内延伸**：[实时 Agent 同步两级安全闸门](../../../patterns/realtime-agent-safeguards/) · [用编码助手编写 Dogwood 策略](../aws-dogwood-policy-authoring/) · [Strands Box 四层纵深隔离与 Dogwood 策略](../aws-strands-box-isolation/) · [Google DeepMind 有状态神经符号安全监督代理](../../google/google-security-oversight-agent/)
