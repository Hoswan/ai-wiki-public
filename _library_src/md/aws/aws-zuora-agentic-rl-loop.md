## 1. 这篇案例解决什么生产死结：没人工标注，怎么把闭源大模型的活交给 27B 开源模型？

> **30 秒大白话速懂**　假如参考系统把故障定为 P2，新模型只报了 P4，这次仍算发现事件。93.3% 回答的是有没有报警。想知道告警等级是否正确，还得逐级比对。

2026 年 12 月 22 日，AWS 与 Zuora 联合发表了 **《Zuora closes the agent optimization loop: Turning production traces for agentic RL with Amazon Bedrock AgentCore and Amazon SageMaker AI》**。它没有停留在演示级 Demo，而是完整拆解了一个让无数企业头疼的真实迁移问题：**如何把已经跑在生产里的闭源模型 Agent（Claude Sonnet 4.5），在不做任何人工标注的前提下，迁移到可深度定制的开源权重模型（Qwen3.6-27B）上，并且反把参考 P2 事件检出率（含降级告警）提高到 93.3%？**

Zuora 内部多智能体运维平台 **Ananta** 中的核心子智能体 **CRE（Customer Reliability Engineering）Agent** 每天处理 **80–100 条**租户告警，单次会话含 **6–9 轮对话、20–30 次工具调用**，通过只读 SQL 查询实时遥测库输出固定四分类裁决（`P2` / `P3` / `P4` / `no incident`）。由于**直接切到基础版 Qwen3.6-27B 后，线上影子流量里的 参考 P2 事件检出率（含降级告警）只有 45.3%**（意味着超过一半严重故障会被漏报），团队必须跨过三座大山：
1. **没有可回放环境**：遥测数据库每分钟都在变，无法对历史告警做确定性重跑和 RL 训练；
2. **手工调 Prompt 太慢**：长篇排障手册里很难肉眼定位是哪一条指令让模型漏看了 P2；
3. **没有多轮 RL 基建**：缺任务集、奖励函数与分离式推理/更新 GPU 编排。

> **核心结论速览**：全部以生产 Trace 为起点，经过“**冻结 SQL 快照 Mock 环境 → 自动 Prompt 优化 → 多轮 Agentic RL**”三步闭环，Zuora 在**零人工标注、数据不出 AWS 边界**的前提下，将 Qwen3.6-27B 的 参考 P2 事件检出率从 **55.6% → 95.7%（离线回放）**、**45.3% → 93.3%（线上影子流量）**。

---

## 2. 三步闭环架构：从生产日志到权重更新

整套方案最巧妙的工程原则是：**不要单独写一套“训练用假 Agent”，而是直接给生产 Agent 入口套一个装饰器，在完全相同的工具接口与 Harness 上跑评测与 RL Rollout**。

```mermaid
flowchart TD
    A["生产环境 Traces<br/>（AgentCore Observability）<br/>Claude Sonnet 4.5 线上运行"] --> B["Step 1：构建可回放 Mock 环境<br/>查询类工具返回录制结果 + 重建冻结 SQL 快照<br/>（保留 ~85% P2 事故模式）"]
    A --> C["Step 2：自动 Prompt 优化<br/>（AgentCore Optimization）<br/>分析失败 Span，改写 System Prompt"]
    B --> D["Step 3：多轮 Agentic RL<br/>3,098 训练任务 + S3 任务级 DB 快照<br/>1,000 留出集离线回归验证"]
    C --> D
    D --> E["SageMaker AI Managed Trainer<br/>托管 Qwen3.6-27B（OpenAI 兼容端点）<br/>并行发 Rollout → AgentCore 隔离会话执行"]
    E --> F["AWS Lambda 代码奖励函数<br/>对比 Sonnet 4.5 历史裁决打分<br/>回传 Batch 权重更新"]
    F --> G["线上影子流量 A/B 验证<br/>（真实实时遥测库，不触达值班工程师）"]
```

### Step 1：如何给“每分钟都在变的数据库”拍冻结快照？
如果只是死板地把每次 SQL 请求和返回值做成字典缓存，一旦新模型换了个 `WHERE` 时间窗口或换了个聚合维度，Mock 环境就直接报错崩溃。Zuora 的做法相当务实：
- **静态查找类工具**（租户详情、Dashboard 列表、历史 SQL 模板记忆）：直接回放 Trace 里录制的结果；
- **动态遥测数据库**：根据 Trace 中出现过的 SQL 返回结果，重建一份**冻结的租户数据快照**，并在其上挂一个**真实的 SQL 引擎**——这样 RL 探索时发出新的合法 SQL 也能返回合理结果。

用 Sonnet 4.5 重跑约 **6,000 条**生产会话验证，该 Mock 环境保留了生产环境中约 **85%** 的 P2 事故模式（其余 15% 属于快照还原度或动态上下文误差，这也是为什么最后必须上真实线上影子流量验收）。

### Step 2：非参数快速优化——Trace 驱动的 Prompt 改写
在动权重之前，团队先用 **AgentCore optimization recommendations** 做了低风险输入侧优化：把可观测性 Trace、当前 System Prompt 和一个**代码化评估器**（对比历史 Sonnet 4.5 裁决、重权重惩罚漏报 P2）丢进去，服务会自动归因失败模式并给出**附带逐条修改理由**的新 System Prompt（也支持优化工具描述）。

### Step 3：参数内化——零自建集群的多轮 Agentic RL
当 Prompt 改写触达天花板后，团队从生产 Trace 中沉淀了 **3,098 条训练任务**（每条附带独立遥测 DB 快照存于 S3）与 **1,000 条留出测试会话**：
- **环境侧**：AgentCore runtime 为每个任务拉起隔离会话，加载 S3 快照，按真实工具循环推进 6–9 轮；
- **推理/训练侧**：SageMaker AI Managed Trainer 通过 OpenAI 兼容端点对外暴露正在训练的 Qwen3.6-27B，Agent 代码几乎不用改；
- **奖励侧**：会话结束产出最终分级后，调用 AWS Lambda 奖励函数对比 Sonnet 4.5 历史裁决返回数值奖励，按批次更新策略权重。

---

## 3. 消融实验账本与“令人惊喜”的行为演化

下表完整复现原文的离线（1,000 条留出集）与线上（真实实时遥测库影子流量）双口径对照：

| Qwen3.6-27B 配置阶段 | 离线 参考 P2 事件检出率（1,000 回放） | 线上参考 P2 事件检出率（影子流量） | 相对基础版线上增量 |
| :--- | :---: | :---: | :---: |
| **Base（基础开源模型）** | 55.6% | 45.3% | — |
| **+ 优化后 System Prompt** | 74.2% | 60.0% | **+14.7 pp** |
| **+ 仅多轮 Agentic RL** | 92.5% | 89.7% | **+44.4 pp** |
| **+ Prompt 优化 + 多轮 RL** | **95.7%** | **93.3%** | **+48.0 pp** |

比分数本身更有意思的，是 Trace 分析揭示出 **Prompt 优化与 RL 各自改变了模型的什么底层行为**——两者完全不是同一种改进：

- **Prompt 优化改变了“执行规范与并发效率”**：
  - 主动查询近 30 天历史基线的会话占比从 **30% → 99%**；
  - 模型更积极地并行发射 SQL 查询，平均对话轮次从 **7.6 轮降至 6.8 轮**。
- **多轮 RL 改变了“风险判断与证据密度”**：
  - 基础版其实经常*看到了*反复出现的指标毛刺，但犹豫不决没判成事故；RL 训练后学会了果断升级；
  - 单会话指标查询次数增加约 **44%**，搜索 Dashboard 频率上升；
  - 推理啰嗦废话反而减少约 **36%**，但**引用具体数字的密度提升了约 70%**！

这非常契合 2026 年底业界关于“**快变量 Harness + 慢变量 Weights 内化**”的共识：**先用免训练的 Prompt/Harness 优化白捡 15–20 个百分点的规范性红利，再用多轮 RL 把“查够证据、敢下判断、言简意赅”内化进模型权重里**。下表将这两种互补手段的工程特性做一并对照：

| 对比维度 | Prompt 优化（AgentCore Optimization） | 多轮 Agentic RL（SageMaker AI） |
| :--- | :--- | :--- |
| **修改对象** | 系统提示词与工具描述（快变量、免训练） | 模型权重参数（慢变量、需 GPU Rollout） |
| **线上增量贡献（本案）** | **+14.7 pp**（45.3% → 60.0%） | 单独 **+44.4 pp**，叠加后总计 **+48.0 pp** |
| **主要改变的行为** | 查历史基线合规率（30%→99%）、并行工具调用（7.6→6.8 轮） | 遇到重复毛刺果断升级、查询更充分（+44%）、推理更精炼（-36%）、证据数字密度（+70%） |
| **风险与回滚成本** | 极低，人工审阅 Diff 即可灰度回滚 | 较高，需严格离线留出集回归 + 线上影子流量验收 |
| **最适合解决的问题** | 指令遗漏、流程顺序不规范、低效串行调用 | “看得出异常却不敢判”的策略校准、精简推理与多步信用分配 |

---

## 4. 毒舌架构师复盘：三个隐性权衡与企业落地检查单

在照搬这套“零人工标注 Agentic RL 闭环”之前，工程团队必须清醒看到三个边界：
1. **检出率还需搭配误报率和分级准确性**：全文只报告了 **P2 Recall**（把 Sonnet 4.5 的 P2 标为 P2/P3/P4 都算命中！），却**未披露 Precision / 误报率（False Positive Rate）或 P4 降级误判率**。在真实 SRE 场景里，如果模型为了讨好“重罚漏报 P2”的 Lambda 奖励函数而把所有正常波动都喊成 P4，召回率也能飙到 95%+，但值班工程师很快会被告警疲劳拖垮。落地时必须引入 Precision 约束或分级混淆矩阵惩罚。
2. **天花板被“教师模型”锁死**：该方案本质上是用 Sonnet 4.5 的历史裁决做**策略蒸馏式参考标签（oracle）**，因此能省掉人工标注，但也继承了 Sonnet 4.5 自身的误判与盲区；若想超越教师模型，仍需引入真实事后故障工单（post-mortem ground truth）。
3. **回放与影子流量有差距**。联合优化后，两者的检出率相差 2.4 个百分点，基础版相差 10.3 个百分点。回放保留约 85% 的 P2 模式属于另一项环境检查，不能将检出率差距直接归因于其余 15%。

对于想在自家企业内复制同类“生产 Trace → 小模型闭环替代”的团队，建议严格按四步走：
1. **先建可回放沙箱再谈 RL**：对只读 SQL/指标类工具重建冻结快照并保留真实查询引擎，先用原生产大模型回放检验模式保留率（如本案 ~85%），保真度不过关绝不开训；
2. **保持“同一套 Harness”接口契约**：通过装饰器或 OpenAI 兼容端点替换模型，不要维护两套分叉的工具代码，否则离线分数与线上表现必然脱节；
3. **奖励函数先上代码化多目标指标**：优先使用确定性代码评估器（同时惩罚漏报与误报），只有在无客观标量时才退回校准过的 LLM 判官；
4. **切流前强制挂接影子模式（Shadow Agent）**：确保真实生产库、实时权限和突发脏数据全部过一遍，对比新旧裁决差异并由值班团队抽检后再逐步放量。

---

## 原文出处与阅读延伸

- **原文标题**：*Zuora closes the agent optimization loop: Turning production traces for agentic RL with Amazon Bedrock AgentCore and Amazon SageMaker AI*
- **发布时间**：2026 年 12 月 22 日
- **发布团队**：AWS AgentCore 应用科学团队（Youzhi Luo, Danylo Vashchilenko, Panpan Xu）、AWS 与 Zuora（Sean Lu）
- **原文直链**：<https://aws.amazon.com/blogs/machine-learning/zuora-closes-the-agent-optimization-loop-turning-production-traces-for-agentic-rl-with-amazon-bedrock-agentcore-and-amazon-sagemaker-ai/>
- **站内延伸**：[InScribe 脚手架内化](../../../papers/inscribe-scaffold-internalization/) · [Harness Engineering 词条](../../../concepts/harness-engineering/) · [运行时非参数自进化](../../../patterns/runtime-nonparametric-self-evolution/)
