## 1. 把 21 亿用户的运维交给多智能体，真正难的不是“能答对”

2026 年 12 月 31 日，AWS Machine Learning Blog 与三星电子 Samsung Account SRE 团队联合发布两篇系列长文（Part 1 讲架构与四项运行底座，Part 2 讲日常用例、工作重构与自主等级演进），披露其基于 **Amazon Bedrock AgentCore** 构建并投入全天候生产运行的多智能体 AIOps 系统。Samsung Account 是连接约 **21 亿用户** 与 Samsung Wallet、Bixby、SmartThings、Samsung Health 等服务的统一认证底座，横跨多 AWS Region 与多账号双活部署。本文合并精读两篇首发内容，还原其可复用的工程骨架与诚实披露的证据边界。

> **30 秒大白话速懂**　给一家 24 小时不停机的全球大医院配 AI 值班团队，最怕的不是平时查房不够聪明，而是某次手抖改错配置把全院供电拉闸。三星 SRE 的办法不是放任一个“全能超级医生”乱开处方，而是拆成**总分诊台（Orchestrator）→ 6 个科室主任（Supervisor）→ 19 个专科医生（Sub-agent）**，再加一把硬锁：AI 可以并发查病历、写手术方案、拟好工单，但**真正动刀的操作必须由人在审批后，交给没有自由发挥权的确定性调度器（Scheduler）照单执行**。

> **核心结论速览**
> - 【官方披露】系统采用三层分层架构（1 个 Orchestrator + 6 个领域 Supervisor + 19 个领域子智能体，另有通用助手 SA-Kiro 与 3 个系统元智能体），在生产仪表盘快照中显示 **26 个活跃智能体**（仪表盘未逐一点名，数量与主路径 1+6+19 对应）。
> - 【官方披露】所有入口（Slack 与 Web 控制台）统一汇聚到单个 Orchestrator，并通过 `_common` 共享模块强制统一模型调用、PII 脱敏审计、记忆存取、跨智能体 ARN 寻址与 `trace_id` 链路追踪。
> - 【官方披露】当前系统明确停留在 **L2（人审后执行）**：紧急运维操作通过 GitOps 的 `OpsAction` YAML 记录交由独立调度器执行，`task-executor` 本身**无直接生产执行权限**。
> - 【官方披露】文中未披露部署前后的 MTTD、MTTR、成本或误报率数值下降；Part 1 与 Part 2 的性能统计均为**单日仪表盘快照**，Part 2 的 L3 晋级评分（实例迁移示例 `98% / 52 / 2% / 0.5%`，另一示例“漏洞自动修复”因审批驳回率 **13%** 未达标留守 L2）明确标注为**示例值**而非已上线事实。

---

## 2. 为什么要放弃“单个大而全 Agent”？三层拓扑与共享模块

早期团队曾尝试用一个强大的单体 Agent 统管所有运维工作，但随着工具数量和业务域膨胀，判断准确率下降、路由逻辑日益缠绕。核心约束在于大模型的非确定性：哪怕连续正确响应 10,000 次，一次不可逆的错误写操作仍可能酿成重大生产事故。因此系统确立三条工程原则：先搭自动化底座、让智能体本身可被观测和评测、以及把分析建议与高危写操作硬隔离。

```mermaid
flowchart LR
    S["Slack 告警/指令<br/>(API Gateway + Lambda 异步)"] --> Q["Amazon SQS 队列"]
    W["Web 控制台 (8 个 Tab)<br/>(CloudFront + EKS 同步代理)"] --> Q
    Q --> O["Orchestrator (AgentCore Runtime)<br/>会话/记忆/路由/Bedrock Guardrails PII"]
    O --> D1["Incident Supervisor<br/>(Analyzer / Dependency / DR×2)"]
    O --> D2["DB Supervisor<br/>(Aurora / DynamoDB / Valkey)"]
    O --> D3["SecOps · Infra · FinOps<br/>(Security / EKS / CloudTrail / Terraform / Cost)"]
    O --> D4["Task Supervisor<br/>(Planner / Reviewer / Executor / Calibrator)"]
    D4 -- "无直接执行权，仅写入 Git" --> G["OpsAction YAML (GitOps 审批)"]
    G --> SCH["独立确定性 Scheduler<br/>(照单执行重启/扩缩容)"]
    O -.-> SYS["SA-Kiro 与 System 元智能体<br/>(SystemManager / Evaluator / Builder)"]
```

| 层级与角色 | 下辖专科智能体（Part 1 Table 1） | 关键职责与边界 |
| :--- | :--- | :--- |
| **入口编排层** | Orchestrator（1） | 统一承接 Slack 与 Web 请求，集中做会话管理、PII 脱敏/拦截、域路由与长期记忆读写 |
| **Incident Supervisor** | Incident Analyzer、Dependency Mapper、DR Status Checker、DR Failover Executor（4） | 实时告警分析、拓扑影响模拟、跨 Region 容灾就绪检查与基于 ARC 的切换编排 |
| **DB Supervisor** | Aurora Monitor、DynamoDB Monitor、Valkey Monitor（3） | 分库健康诊断与告警初筛，支持并发下钻 |
| **SecOps Supervisor** | Security Inspector（1） | 覆盖超过 130 项安全检查、影响分析与修复建议 |
| **Infra Supervisor** | EKS Operator、CloudTrail Analyzer、Infra Log Analyzer、Code Reviewer（4） | 集群节点巡检、变更审计、VPC 流日志分析与结合线上状态的 Terraform PR 评审 |
| **FinOps Supervisor** | Anomaly Analyzer、Unitcost Manager、RI/SP Manager（3） | 费用异常排查、月度单位成本统计与预留容量承诺管理 |
| **Task Supervisor** | Task Planner、Task Reviewer、Task Executor、Skills Calibrator（4） | 基于已验证 Skill 文档的规划、审阅、受控提交及经验校准 |
| **直连辅助与元系统** | SA-Kiro（1）；System Manager、Agent Evaluator、Agent Builder（3） | 非结构化 SRE 问答、元数据管理、变更后回归评测与按自然语言脚手架生成新智能体 |

【官方披露】Part 1 Table 1 列出 1 + 6 + 19 = 26 个运维主路径角色，外加 4 个直连辅助/元系统角色（共 30 项职责）；而在 Part 1 仪表盘（按平均响应分档：16 个 ≤10s、9 个 ≤30s、1 个 >30s）与 Part 2 MAIN 截图中均显示为 **26 个活跃智能体**。【编辑推演】仪表盘并未逐一点名活跃列表，26 这一数字与主路径 1 + 6 + 19 恰好对应。

为了避免每加一个智能体就复制粘贴一套鉴权和日志胶水代码，团队把模型调用、会话记忆、跨账号访问与互调接口全部沉入 `_common` 共享模块，新智能体只需编写领域逻辑，并通过注册表按名称解析执行 ARN（官方代码简化摘录）：

```python
# 官方博客摘录（_common 共享接口与跨智能体调用模式）
def get_agent_arn(name: str) -> str:
    """按逻辑名解析 AgentCore Runtime ARN，新增智能体仅需注册。"""
    return AGENT_REGISTRY.get(name, "")

invoke_agent(get_agent_arn("db-supervisor"), prompt)
invoke_agent(get_agent_arn("incident-analyzer"), prompt)
```

---

## 3. 四大生产底座：Runtime、链路追踪、动态评测与脱敏审计

要让 26 个智能体“可运维”而非一次性 Demo，系统在 Amazon Bedrock AgentCore 上搭起四根支柱：

1. **托管微虚机运行时（AgentCore Runtime）**：每条用户会话运行在独立的 microVM 中，互不共享状态与凭证，支持最长 **8 小时** 的长程排查；通过稳定 ARN 指向容器版本，实现不中断服务的版本切换。
2. **共享 `trace_id` 的三类 Span 追踪**：`_common/tools.py` 通过 `HookProvider` 钩子自动记录 `tool_span`（工具调用）和 `llm_span`（模型调用），`_common/agent_invoke.py` 记录智能体间互调 `span`。在官方给出的示例链路 `tr-8f2a1c`（总时长 15.0 秒）中，`orchestrator` 并发拉起 `db-supervisor`（8.5 秒）与 `incident-supervisor`（12.0 秒），其中 `incident-analyzer` 的 `analyze_alarm` 占了 8.0 秒——团队由此识别慢路径、削减多余工具调用。
3. **角色定制化评测闭环（agent-evaluator）**：每当 Prompt 或工具发生变更，系统触发“变更检测 → 用例修订/增补 → 按角色选指标并由 LLM 裁判打分 → 回传 Slack 与 Web 控制台”四阶段流程。以 `incident-analyzer` 的 10 条示例用例为例，平均 Goal Success Rate **0.86**、Helpfulness **0.83**、Tool Accuracy **0.88**；但细看单条用例，**TC-05（Valkey 内存阈值越界）仅得 0.62 / 0.58 / 0.71，TC-10（误报告警过滤）Goal 仅 0.68**，均值掩盖了局部短板。
4. **中心化 PII 脱敏与无明文审计（Bedrock Guardrails）**：认证系统最忌日志泄露用户标识。`_common/model.py` 在统一模型工厂中启用 `guardrail_redact_input=True`（改写进入模型的输入）和 `guardrail_redact_output=False`（保留历史中的原始输出占位控制）；`_common/guardrail.py` 在后台守护线程里把命中的 PII 异步写入 S3，**仅保存前 3 位与后 3 位掩码，以及 SHA-256 摘要前 16 位十六进制字符**，兼顾安全关联与最小留存。

> **一个值得细看的工程细节**：`_common/guardrail.py` 摘录使用 `threading.Thread(..., daemon=True).start()` 在请求路径异步写审计日志。这种写法降低了主链路延迟，但【编辑推演】若 microVM 会话在守护线程落盘前回收或遇进程崩溃，存在极低概率丢失审计记录的风险；高合规场景通常应改为持久化本地队列或同步发往可靠流管道。

### 生产仪表盘快照拆解（Part 1 Figure 7，日期 2026-06-20）

【官方披露】作者明确提醒以下为**单次快照**，不是优化前后对照：

| 业务域 | 调用次数 | 平均耗时 | Token 消耗 | 占总 Token 比例（复算） | 平均每次调用 Token（复算） |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Orchestrator** | 428 | 3.2 s | 1.2M | 15.0% | ~2,804 |
| **Incident** | 161 | 14.8 s | 1.8M | 22.5% | ~11,180 |
| **Infra** | 91 | 12.1 s | 1.6M | 20.0% | ~17,582 |
| **DB** | 105 | 8.5 s | 1.1M | 13.8% | ~10,476 |
| **SecOps** | 46 | 11.7 s | 820K | 10.3% | ~17,826 |
| **FinOps** | 31 | 7.2 s | 680K | 8.5% | ~21,935 |
| **Task** | 19 | 22.4 s | 800K | 10.0% | ~42,105 |
| **合计 / 全局** | **881** | **均值 9.9 s** | **8.0M** | **100%** | **~9,081** |

【编辑推演】按分项复算可见三处值得留意的统计细节：第一，各域占比若按四舍五入保留 1 位小数（`13.75%→13.8%`、`10.25%→10.3%`）合计为 `100.1%`，属舍入尾差；第二，按调用次数加权平均耗时约为 **7.9 秒**，低于仪表盘标题展示的 **9.9 秒**，推测后者可能按智能体维度或端到端用户请求口径汇总（原文未注明全局均值公式）；第三，须区分**总消耗**与**单次均耗**：总 Token 最大头其实是 **Incident（22.5%，1.8M）+ Infra（20.0%，1.6M）= 42.5%**，而 **Task** 域仅占 **2.2%**（19/881）调用、单次均耗约 **42.1K Token**（是 Orchestrator 2.8K 的 **15 倍**）。因此压降单次上下文看 Task/FinOps/SecOps，压降整体账单仍需优先优化高频的 Incident 与 Infra。Part 2 的 MAIN 截图给出了另一张无日期快照：26 个活跃智能体、当日 694 次调用、10.2M Token、100% 平均成功率与 20.5 秒平均响应（同样不作前后对比，且原文未说明 100% 成功率的分母、完成定义及是否剔除超时与重试）。

---

## 4. 真实生产切片与反直觉发现：黑板审批、GitOps 隔离与“工作并没有变少”

Part 2 通过 8 个 Web 控制台标签页（`MAIN`、`AGENTS`、`BLACKBOARD`、`DEPENDENCY MAP`、`TRACE TRAIL`、`DAILY REPORT`、`KPI`、`SETTINGS`）与四个真实场景展示日常运转方式：

- **5 月 26 日 DynamoDB 紧急告警实战**：`PutItem` / `DeleteItem` 系统错误突增且无对应限流（throttling），消耗写入容量骤降、延迟飙升。Slack 告警直接触发 Orchestrator **并发**调度 `incident-supervisor` 与 `db-supervisor`，两路结论一致指向三 Region 全局表的服务侧/复制侧瞬时异常而非某个应用服务故障，使值班人员更快带着证据联系 AWS 支持并检查指数退避重试策略。
- **活环境感知的 Terraform PR 评审**：`code-reviewer` 不只读代码 diff，还会查询线上真实状态——改安全组规则时查 VPC Flow Logs 判断现网流量是否依赖该规则；改 RDS 参数组时汇报当前连接数与重启影响；在示例 PR（取消节点模板实例家族限制）中区分自动扩缩候选与 IAM/SCP 授权边界，给出“有条件批准”。
- **紧急远程操作的权限硬解耦**：当值班人不在电脑前、在 Slack 里请求删除/重启 Pod 或扩缩容时，`task-executor` **没有执行权限**，只能在 Git 仓库提交 `kind: OpsAction` 的 17 行待执行 YAML 记录（初始状态 `executed: "false"`）；必须经远程 GitOps 审批通过后，才由独立调度器照单执行并回传 Slack 线程通知。
- **反直觉的组织变化——“Agentic Engineering”抵消了初期减负**：作者坦承，上线后并非单纯省人力，而是工作从“重复排查、手工凑月报、远程登机急救”转移到了**“分析错误决策、把 SOP 沉淀为 Skill 文档、维护评测集与审批护栏”**。过渡初期团队甚至感觉负担更重，直到 Skill 与评测框架成熟后，一次改进才能持续替代多轮手工劳动。

### 局限、未披露项与 L2→L3 晋级门槛

Part 2 给出了把某类标准化写操作（如旧实例机型替换、标准漏洞打补丁）从 L2（人审后执行）放宽到 L3（条件自主执行）的四项信任指标，并展示了一份 **6 周回顾的示例判定**（原文强调并非已完成的 L3 生产上线）：

| 信任指标 | 示例晋级阈值 | 实例机型迁移（示例） | 漏洞自动修复（示例） |
| :--- | :---: | :---: | :---: |
| 目标达成率（Goal achievement） | `≥ 95%` | 98%（达标） | 96%（达标） |
| 连续成功次数（Consecutive successes） | `≥ 40` | 52（达标） | 41（达标） |
| 审批驳回率（Approval rejection rate） | `≤ 5%` | 2%（达标） | **13%（未达标）** |
| 变更失败回滚率（Change failure rate） | `≤ 2%` | 0.5%（达标） | 1.1%（达标） |
| **策略判定（任一项不达标即留守 L2）** | 四项全过 | 可移除审批门 | **保持 L2，重审影响面** |

【官方披露】最大的信息缺口在于量化业务收益：Part 2 Table 3 对 8 类 SRE 任务只给出“MTTD/MTTR 降低”“FTE 投入减少”等**定性方向，未公布任何数值降幅、基线时段或对照组**；同时未公开所用具体 Claude 模型版本、月度账单金额、误报率、跨 26 个智能体的失败回滚统计，以及 `DR Failover Executor` 是否与 `task-executor` 一样强制经过 GitOps 审批隔离。

---

## 5. 五层视角与工程迁移：哪些值得直接抄，哪些先踩刹车

从五层框架看，这套实践的重心落在 **Harness**（三层分工、`_common` 模块、Skill 注入与黑板状态机）、**Runtime**（AgentCore microVM 隔离 + 独立 GitOps 调度器）与 **Safety & Limits**（集中 Guardrails、无执行权 Executor、L2→L3 四指标配置化闸门）。在 **Eval & Infra** 层给出了角色定制指标，但缺少线上真实回归与业务 KPI 账本；在 **Model** 层则完全保持模型无关封装。

- **最值得直接借鉴的三招**：① 用“无执行权的 Agent + Git `OpsAction` YAML + 确定性 Scheduler”切断自然语言直接改生产集群的风险；② 把公共鉴权、PII 脱敏、跨体调用和 `trace_id` 钩子收进 `_common` 单一模块，避免多 Agent 腐化成 N 套配置；③ 用四项信任指标（尤其是**审批驳回率**这一常被忽略的人机摩擦信号）替代“感觉挺准”来配置化控制放权阈值。
- **适用与不适用场景**：适合跨多云账号/多数据库、工具超数十个、已有清晰 GitOps 与 SRE 值班制度的中大型团队；不适合只有几个只读监控 API 的小团队——此时分层编排的延迟（Task 均 22.4 秒）、单次上下文放大（Task 均 42.1K Token）与高频域总量开销（Incident/Infra 占 42.5%）以及维护 `agent-evaluator` 的人力成本，很可能高于收益。
- **自建最容易踩的坑**：① 给 `task-executor` 图省事绑上 IAM 写权限，一旦 Prompt Injection 生效即直击生产；② 守护线程异步写 PII 审计导致容器退出时丢日志；③ 只看 `incident-analyzer` 平均分 0.86 而忽略 Valkey 这类 0.62 的尾部长尾故障场景；④ 把“示例阈值”或单日快照误当作上线 SLA。
- **仍未解决的问题**：缺少 L3 真实上线后的故障恢复数据；未验证跨智能体误判级联（如 `db-supervisor` 错诊误导 `incident-supervisor`）的防放大机制；也未披露 Skills Calibrator 自动改写 SOP 后的版本回归与污染治理细节。

---

## 原文出处与阅读延伸

- **AWS ML Blog（Part 1）**：*Samsung Account AIOps: Multiagent operations automation journey with Amazon Bedrock AgentCore*（2026-12-31，Kyutae Park、Muhyun Kim、Youngmin Joung 及 Samsung Account SRE 团队）— <https://aws.amazon.com/blogs/machine-learning/samsung-account-aiops-multiagent-operations-automation-journey-with-amazon-bedrock-agentcore/>
- **AWS ML Blog（Part 2）**：*Samsung Account AIOps: Practical use cases and expanding autonomy with Amazon Bedrock AgentCore*（2026-12-31，Saerom So、Junghyun Kim、Jaeyoung Kim、Dongjun Lee、Songhee Choi、Subeen Pyeon 及 Samsung Account SRE 团队）— <https://aws.amazon.com/blogs/machine-learning/samsung-account-aiops-practical-use-cases-and-expanding-autonomy-with-amazon-bedrock-agentcore/>
- **站内延伸**：[Harness Engineering 词条](../../../concepts/harness-engineering/) · [AWS Deep Insight 生产多智能体 Harness](../aws-deep-insight-harness/) · [Strands Box 四层隔离与 Dogwood 有状态策略](../aws-strands-box-isolation/) · [Anthropic 内部 8 个月多智能体实证](../../anthropic/anthropic-scaling-agents/)
