## 1. 为什么大模型必须像 Kubernetes 一样管生命周期

2026 年 12 月 28 日，AWS Machine Learning Blog 发表 **《Design for fast-changing models: Managing foundation model end-of-life on Amazon Bedrock》**（作者：Vishal Karlupia、Julio Cesar Chaves Fernandez、Justin Marks、Ritika Mittal、Kris Schultz）。文章直指一个在企业生产环境频繁出现、却很少被当成架构问题对待的隐患：**团队把某个基础模型 ID 硬编码进二十多个区域的微服务，运行两年以为它是永久基础设施，直到收到 AWS Health 弃用邮件才发现只剩 45 天迁移窗口**。

> **30 秒大白话速懂**：很多团队把大模型当成自来水管道，接通一次就再也不看型号。但真实世界里的云端大模型更像**有保质期的数据库大版本或 Kubernetes 小版本**：每隔一两年就会宣布停产、限新客、甚至涨价延期。如果你把型号写死在代码里，也没有留一张“随时能切换的备胎清单和自动体检卷子”，等到下线通知寄到邮箱那天，你连“换新模型会不会答错业务题、合规区域里有没有货、老备胎会不会因为 15 天没人调用被提前断电”都不知道。

> **核心结论速览**：【官方披露】Amazon Bedrock 的基础模型按 **Active → Legacy → End-of-Life（EOL）** 三态演进，且**生命周期状态按区域独立**；自 **2026 年 9 月 7 日**起上线的新模型，其 Legacy 通知期只有 **6 个月或 45 天**（此前旧规为上线至少 12 个月、Legacy 至少 6 个月）。交叉核对 AWS 官方用户指南 `model-lifecycle.html` 与 `model-lifecycle-legacy.html` 可见，**`Claude 3 Haiku` 等多个条目在部分区域表列 `Legacy` 至 `EOL` 仅隔 34 天（`ca-central-1` 为 43 天），与文字下限口径存在明显冲突**，工程上不能假设平台永远给足半年缓冲。本文未在真实 AWS 账号执行轮询脚本，无独立第三方复测。

---

## 2. 三态生命周期、五个规则维度与隐藏约束

```mermaid
flowchart LR
    A["Active (活跃期)<br/>设计期完成: 台账 + 配置化<br/>评测基准 + 预验备胎"] -- "发布弃用通知<br/>(模型卡片写明 EOL 下限)" --> L["Legacy (遗留期)<br/>新规: 6 个月或 45 天<br/>旧规: ≥ 6 个月"]
    L -- "旧规进入 Legacy 满 ≥ 3 个月<br/>(2026-02-01 后 EOL)" --> E["Public Extended Access<br/>供应商定价可能上调<br/>一般不再批准提额"]
    L -- "单账号低频备胎<br/>连续 15 天零调用" --> D["提前失权风险<br/>既有客户也可能掉访问"]
    E --> X["End-of-Life (下线)<br/>请求与元数据查询均失败<br/>ResourceNotFoundException"]
    L -- "新规 6 个月期满<br/>(无公开延期路径)" --> X
    L -- "45 天短窗口期满" --> X
```

【官方披露】结合 AWS 博客与两份 Bedrock 官方用户指南，五个核心规则维度在新旧政策下的差异必须分开看：

| 规则维度 | 旧规（2026-09-07 前上线模型） | 新规（2026-09-07 及以后上线模型） | 特例与核验备注 |
| :--- | :--- | :--- | :--- |
| **最短在架周期** | 至少 **12 个月** | 以模型卡片“EOL no sooner than”为准 | 文档注：`GPT-6.1 Sol` 跟随 OpenAI 一方生命周期，**无独立 Bedrock 最短在架承诺** |
| **Legacy 通知期** | 至少 **6 个月** | **6 个月或 45 天**（多数为 6 个月） | 45 天窗口在大型多区域系统很难完成回归、提额与灰度发布 |
| **Legacy 期间硬限制** | 禁新客接入；禁新建预置吞吐（PT）与微调任务 | 同左；**已建好的自定义模型可继续部署按需推理或沿用原 PT** | 若是平时无流量的容灾备胎，**连续 15 天无活动可能失去访问权限** |
| **公开延期访问期** | 2026-02-01 后 EOL 者，**进入 Legacy 满 ≥3 个月**可进入（高价、通常不批提额） | 博客提及旧规路径；新规文档仅写“到期移除，除非与供应商有私有协议” | 各区域是否有私有延期须按模型卡片与商务合同单独确认 |
| **EOL 后行为** | 请求失败；**连 `GetFoundationModel` 元数据查询也报错** | 同左，**绝不自动迁移** | 博客实证：Claude 3 Haiku 2026-11 EOL 后查询返回 `ResourceNotFoundException` |

### 官方实时排期抽查：真实生产表中的“时间差陷阱”

【官方披露】查阅 2026 年 12 月底在线的 AWS 官方 `model-lifecycle-legacy.html` 排期表（抽样高频模型，非全量清单）：

| 模型 | 模型 ID | 代表区域 | Legacy 日期 | 公开延期起始 | EOL 日期 | 口径观察 |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **Claude Opus 4.1** | `anthropic.claude-opus-4-1-20250805-v1:0` | `us-east-1/2`, `us-west-2` | 2026-07-08 | 2026-10-08 | **2027-01-08** | 标准 6 个月（延期占 3 个月），距博客发布（12-28）仅 **11 天** |
| **Claude Sonnet 4.5** | `anthropic.claude-sonnet-4-5-20250929-v1:0` | 31 个商业区域 / 2 个 GovCloud | 2026-10-08 / 10-27 | 2027-01-08 / 01-27 | 2027-04-08 / 04-27 | 商业区与 GovCloud **错峰 19 天** |
| **Claude Opus 4.5** | `anthropic.claude-opus-4-5-20251101-v1:0` | 33 商业区域 | 2026-11-23 | 2027-02-23 | 2027-05-23 | 标准 6 个月 |
| **DeepSeek-R1 / V3.1** | `deepseek.r1-v1:0` 等 | 多商业区域 | 2026-09-30 | 待定（TBA） | 2027-03-30 | 表内注明存在 `bedrock-runtime` 与 `bedrock-mantle` 双端点差异（具体 ID 以本区域 API 返回为准） |
| **Llama 3 70B/8B** | `meta.llama3-*-instruct-v1:0` | 商业区 / `us-gov-west-1` | 2026-09-30 / 11-09 | 待定（TBA） | 2027-03-30 / 05-09 | 跨区相差 **40 天** |
| **Claude 3 Haiku** | `anthropic.claude-3-haiku-20240307-v1:0` | `ap-northeast-2`, `ap-south-1`, `ap-southeast-1` | 2026-10-10 | **2026-10-10** | **2026-11-13** | **口径冲突**：表列间隔仅 **34 天**且延期日=Legacy 日（同表 `Claude 3 / 3.5 / 3.7 Sonnet` 部分行亦有类似记录），未注此前是否另有通知 |

上面最后一行极具警示意义：官方文档正文写着“至少 6 个月 Legacy / 3 个月后进延期”，但真实历史表里 `Claude 3 Haiku`（以及 `Claude 3 Sonnet`、`3.5 Sonnet`、`3.5 Sonnet v2`、`3.7 Sonnet` 的部分亚太/欧洲/南美区域行）从表列 `Legacy` 到 `EOL` 只隔了 **34 天**（`ca-central-1` 为 `2026-10-15 → 2026-11-27`，即 **43 天**）。无论原因是否在于表格仅记录二次调整日，**工程系统必须以程序化轮询 API 拿到的 `endOfLifeTime` 与区域矩阵为准**，而不能凭经验心算半年。

同时要注意两份官方材料的一处措辞差异：博客强调状态机是 **per-Region 矩阵**（`us-east-1` 迁完、`eu-west-2` 或 `ap-southeast-1` 仍可能触发火情）；而新版用户指南 `model-lifecycle.html` 正文简写为“到期后从所有 AWS 区域移除”，直到旧版指南表格脚注才重新澄清“不同区域状态可能不同”。

---

## 3. 设计期就绪的五件套（含轮询脚本）

AWS 把反模式总结为一句话：**把 Legacy 通知邮件当成“启动迁移的发令枪”**。正确做法是将工作左移到 `Active` 期，建立五项常态纪律：

1. **实时“模型 × 区域”依赖台账**：定时调用 `GetFoundationModel` / `ListFoundationModels` 读取 `modelLifecycle` 字段，并关联 CloudTrail 的 `InvokeModel`、`Converse`、`ConverseStream` 日志与代码仓/IaC（防公告发到无人值守的根账号邮箱）。
2. **模型 ID 全量配置化**：禁止在业务代码中硬编码模型 ID 或推理配置文件（Inference Profile），让切流成为配置变更加 CI 回归。
3. **常驻“黄金集”评测脚手架（Standing Evaluation Harness）**：保留覆盖关键业务路径的代表性输入、评分细则与业务指标（完成率、转人工率、延迟、单请求成本）。
4. **设计期预认证备胎（Pre-qualified Fallback）**：核查三道硬约束：**区域可用性**、**数据驻留/主权边界**（合规要求本区推理时禁走跨区）、**生命周期独立性**（选更晚上线且“EOL 不早于”日期更靠后的模型）；若主权区域无替代托管模型，须提前评估**自托管开源权重**（Llama / Mistral / Qwen / Gemma）。备胎**每 6 个月**复测一次。
5. **写入月度运维日历 + 备胎保活**：每月复盘台账；Legacy 第 1 天即开迁移工单；对低频容灾备胎**用合成流量定期保活**，防 15 天闲置断权。

以下为基于官方博客命令修正末尾大小写笔误（原文 `Done` 改为 Bash 合法小写 `done`）后的区域轮询片段（**本文未在真实 AWS 账号执行**；注意新一代 `anthropic.claude-sonnet-5-5` 与老代系带日期后缀 ID 如 `...-20250929-v1:0` 属不同命名约定）：

```bash
MODEL="anthropic.claude-sonnet-5-5"
QUERY='modelDetails.modelLifecycle.{status:status,legacy:legacyTime,eol:endOfLifeTime}'
for region in us-east-1 eu-central-1 ap-southeast-2; do
  echo "== $region =="
  aws bedrock get-foundation-model --region "$region" --model-identifier "$MODEL" \
    --query "$QUERY" --output json
done
```

【官方披露】活跃模型返回 `{"status": "ACTIVE", "legacy": null, "eol": null}`；一旦转入 Legacy，状态翻转为 `LEGACY` 且 `legacyTime`、`endOfLifeTime` 自动填充。

---

## 4. 成本、迁移风险与定量估算框架

本篇博客未提供具体迁移耗时、延期涨价幅度或自托管 GPU 报价。【编辑推演】立项时可套用以下三项账本公式做量化决策（涉及具体单价须以自身账单和报价为准）：

- **延期滞留溢价（拆分计费项）**：`延期额外支出 = [(ΔP_in × Input + ΔP_out × Output + ΔP_cache × CacheRead) / 1M] × 滞留天数`（一旦进入 Public Extended Access，供应方定价可能高于标准价，且提额通常不批，高峰期会同时撞上单价上涨与容量封顶）。
- **“托管备胎 vs 开源自托管兜底”盈亏平衡**：`月均托管按量费 = 月请求数 × 单请求均价` vs `自托管固定成本 = 单 AZ GPU 节点时租 × 730h × 高可用副本数 + 运维与安全审计摊销`。换模型往往会**改变输出长度、Token 消耗与延迟分布**，须拿自有流量实测单请求成本。
- **45 天短窗口串行关键路径检验**：纯串行估计至少含“重跑黄金集评测（3–7 天）+ 提示词与解析器适配（7–10 天）+ 新模型区域配额申请与合规审查（7–14 天）+ 分区灰度回滚观察（7–14 天）”，总计 **24–45 天**（若评测与合规能并行可略微压缩，但**只要跨区无货或审批卡壳，45 天窗口仍易穿底**）。

---

## 5. 五层视角、横比与工程落地建议

【编辑推演】跨五层工程栈看，模型 EOL 治理并非单纯的运维发版；若与其他云厂商或自建网关实践相比，**在 LLM 网关层抽象模型别名（如 `prod-default` / `fallback-eu`）并同步维护区域策略**，是跨多云统一控制弃用半径的通用手段：

- **Runtime / Infra 层**：按 `模型 × 区域 × 端点类型（bedrock-runtime vs bedrock-mantle）` 建三维资产清单，严防跨区 failover 悄悄击穿数据驻留边界。
- **Harness 层**：业务 Prompt、结构化输出解析器、Guardrails 与路由配置必须和模型 ID 解耦；最常见的静默故障不是 HTTP 5xx，而是**新模型调整了 JSON 格式或拒答语气**，导致下游解析滑坡。
- **Eval 层**：黄金集评测应做成组织级共享服务，并与 [AgentCore Span 级成本观测](../aws-agentcore-cost-visibility/) 及 [Dogwood 策略工作流](../aws-dogwood-policy-authoring/) 配合——观测发现谁还在跑旧高价模型，评测证明能否安全切流。
- **Safety & Limits 层**：紧急迁移最易跳过安全评审；提前预认证备胎可确保护栏、个人身份信息（PII）脱敏与审计日志在切流前已过关。

### 落地决策速查

1. **最值得直接借鉴**：① 程序化轮询 API 取代读邮件；② 设计期绑死“主模型 + 独立生命周期备胎 + 15 天保活”；③ 代码容错涵盖 `ResourceNotFoundException`。
2. **适合采用**：跨多区域部署、有严格数据主权要求、或核心链路强依赖闭源模型版本的企业平台团队。
3. **不适合过度投入**：短期验证性原型（PoC）或可容忍停机改代码的低频脚本。
4. **自建最容易踩的坑**：① 漏扫通过 `Inference Profile` 或第三方 SDK 默认值间接调用的隐藏依赖；② 忘记对低频备胎跑合成保活流量；③ 拿主模型的同代系小号当备胎（可能同步停用）；④ 照抄官方脚本忘改 `Done → done` 笔误。
5. **仍未解决的问题**：① 官方表列日期与文字下限出现偏差时，缺乏机器可读的“最早停服保障 SLA”；② 博客未讨论 **微调权重迁移与 RAG 向量嵌入（Embedding）模型 EOL 引发的全库重嵌入成本**，后者在企业中往往比对话模型切换更昂贵。

---

## 原文出处与阅读延伸

- **AWS 官方技术博客**：[Design for fast-changing models: Managing foundation model end-of-life on Amazon Bedrock](https://aws.amazon.com/blogs/machine-learning/design-for-fast-changing-models-managing-foundation-model-end-of-life-on-amazon-bedrock/)（2026-12-28，Vishal Karlupia 等 5 人）
- **AWS Bedrock 官方文档**：[Model lifecycle（2026-09-07 新规）](https://docs.aws.amazon.com/bedrock/latest/userguide/model-lifecycle.html) · [Model lifecycle (Legacy)（实时排期表）](https://docs.aws.amazon.com/bedrock/latest/userguide/model-lifecycle-legacy.html)
- **站内延伸**：[Harness Engineering 词条](../../../concepts/harness-engineering/) · [AgentCore Span 级成本可观测与四象限评估](../aws-agentcore-cost-visibility/) · [Dogwood 策略编写与确认工作流](../aws-dogwood-policy-authoring/) · [re:Invent 2026 Agent 机群与成本治理](../aws-reinvent-2026-fleets/)
