## 1. 先核对工具字段，再翻译业务规则

2026 年 12 月 22 日，AWS 在 Machine Learning Blog 发表 **《Author Dogwood policies in your coding agent for Amazon Bedrock AgentCore》**（作者：Rui Dong、Sandesh Swamy）。此前 AWS 已开源有状态策略语言 **Dogwood**（支持跨时间窗口限流、前置步骤校验与累计额度拦截，区别于无状态的单次权限列表）并提供了托管版 Policy Authoring；本次核心增量是推出符合开放 **`SKILL.md`** 标准的 **`writing-agentcore-policy` Skill**（通过 Agent Toolkit for AWS 安装，文中用 Kiro CLI 演示，也适用于任何兼容 `SKILL.md` 的编码 Agent），让开发者**直接在写工具代码的工作区里，把合规文档翻译成可随 Git 版本化管理的 Dogwood 策略**。

> **30 秒大白话速懂**：风控团队往往交给你一页 Word 规定（比如“1 小时最多提 2 次争议、退款前必须先立案、单笔超 500 美元拦住”）。过去让 AI 帮忙翻译成防火墙代码，最怕出现两种“隐形地雷”：**一种是把 `comment` 瞎猜成 `description` 字段，语法全绿却审错了地方；另一种是把“周末禁止退款”硬糊弄成一段语义跑偏的规则**。AWS 这个 Skill 的设计精髓是**“宁可把不会翻的单独拎出来拒译，也绝不沉默猜字段；所有隐含假设和本地没法查的东西，必须白纸黑字打报告交给人签字”**。

> **核心结论速览**　【官方披露】AWS 演示了一个零售银行场景。六条规则里，四条生成的策略通过本地检查，两条因周期语义无法表达或缺少字段而搁置。演示没有向服务端提交策略。这个结果描述的是一次演示中工具的处理情况，不能用来推算生产准确率。

---

## 2. 端到端翻译与校验工作流：Coding Agent + 批量多阶段校验器

该 Skill 直接读取项目里的 **MCP Tool Schemas / OpenAPI 3 / Smithy JSON AST**（或连线实时 AgentCore Gateway）自动生成 **Action Schema**，确保策略里出现的每一个动作和字段名都严格锚定于真实声明，并产出两份可审查工件：`drafts.json`（校验前初稿）与 **`translation_result.json`**（内含 `dogwood_translatable` 与 `non_translatable` 两个集合）。

```mermaid
flowchart LR
    D["合规文档 bank-policies.md<br/>+ MCP / OpenAPI / Smithy Schema"] --> S["Split & Route<br/>拆解为原子规则并分流"]
    S -- "映射失败 / 越界语义" --> NT["non_translatable 集合<br/>(写明拒译理由，绝不硬凑)"]
    S -- "可锚定真实 Schema" --> T["严格按字面措辞生成 Dogwood<br/>(attempt→::request / only if→unless)"]
    T --> V["单次批量多阶段校验器<br/>1. 语法与 Schema  2. Dogwood CLI 时序/护栏<br/>3. 服务端限额 / 身份声明 / Gateway ARN"]
    V -- "失败 (默认 ≤3 轮修复)<br/>严禁删弱条件或扩大范围" --> T
    V -- "通过 / 标记未查项" --> R["导出 translation_result.json<br/>+ assumptions + not-checked-locally 报告"]
```

值得所有工程团队借鉴的四条硬设计原则：
1. **未运行的检查绝不冒充通过**：如果本机没装可选的 Dogwood CLI 工具链，时序条件与护栏语法会被明文标记为 **`not checked`**，严禁静默标绿；
2. **修复轮次防“放水作弊”**：校验报错后 Agent 默认最多修 **3 轮**（批量读取全部报错统一修），硬约束规定**“修复不得删除/削弱任何限制条件，也不得放宽拦截范围”**——若 3 轮后仍不通过，保留原稿并标为 `invalid`；
3. **单条交互模式强制二次确认**：当用户输入单句规则（如“仅主管可退超 USD 500”）时，Agent 会主动追问 **OAuth `CUSTOM_JWT` 中的确切 claim 名或 IAM 角色 ARN**，绝不拿 `"supervisors"` 这种模糊词汇瞎填；提交至线上前必须展示完整请求并获人工显式批准；
4. **本地与服务端边界透明**：清晰区分“本地已验语法/Schema”和“必须等服务端确认（如 `permit` 是否存在）”。

更具体地说，单次批量校验调用内部按三个递增阶段依次把关：**第一阶段（语法与 Schema）**检查表达式是否合法且全部动作/字段名真实存在于 MCP/OpenAPI/Smithy 生成的 Action Schema 中；**第二阶段（Dogwood 命令行工具）**在本机安装了开源 Dogwood CLI 时进一步验证时序表达式与护栏调用签名（未安装则如实报 `not checked`，绝不放行标绿）；**第三阶段（AgentCore 专项限制）**核查服务限额、身份声明访问权限与 Gateway 资源绑定。任何阶段若发现问题，Agent 不会只修单个错误，而是**一次性读完所有报错后统一修补**，确保不同策略之间不会互相冲突；且每逢涉及 `::response` 的前提校验，报告还会特别提醒“必须在 `ENFORCE` 强制模式下才会记录响应事件，仅靠 `LOG_ONLY` 测试日志并不会触发历史命中”。

---

## 3. 零售银行示例中四条策略的逐项检查

示例场景为一个通过 `CUSTOM_JWT`（OAuth）鉴权的零售银行客服 Agent，共暴露 4 个核心工具（所有自由文本描述、备注与回执均为字符串，`verified` / `refunded` 为布尔值，**`amount` 为以美分为单位的整数**）：

| 工具名 | 业务用途 | 输入参数 | 输出字段 |
| :--- | :--- | :--- | :--- |
| `verify_identity` | 执行来电用户升级核验 | `account` | `verified` |
| `file_dispute` | 对一笔扣费发起争议立案 | `account`、`charge_id`、`description` | `case_id`、`acknowledgment` |
| `get_dispute` | 拉取争议记录与分析师备注 | `case_id` | `case_id`、`description`、`analyst_notes`、`status` |
| `issue_refund` | 针对已争议扣费发放退款 | `account`、`charge_id`、`amount`（美分） | `refunded`、`receipt_text` |

下面看 **“自然语言措辞微差如何精确决定策略语义”**：

### 规则 1：频次限流（`"attempt"` → 必须统计 `::request`）
> “Agent 在 1 小时内针对同一账户最多**尝试（attempt）**发起 2 次争议。”

```text
forbid (
  principal,
  action == AgentCore::Action::"BankingTools___file_dispute",
  resource == AgentCore::Gateway::"<gateway-arn>"
) when temporal {
  exists (n: Long). (
    (count for (t: Timepoint). where (
      formerly within 1h (
        AgentCore::Action::"BankingTools___file_dispute"::request{
          eventResource: resource,
          input.account: context.input.account
        } && tp(t)
      )
    )) == n && n > 2
  )
};
```
- **关键工程点**：因为原文写的是 **“attempt”**，所以匹配 `::request` 事件（连被策略拒掉或失败的调用都算数），且计数包含当前正在裁决的这次调用（`n > 2` 即第 3 次触发阻断）；`eventResource: resource` 把历史锚定在当前 Gateway，**默认作用域是当前会话（per-session）**。

### 规则 2：前置依赖（`"only if" + "successfully filed"` → `forbid ... unless` + `::response`）
> “**仅当（only if）**过去 24 小时内同一笔收费已**成功立案（successfully filed）**，才允许退款。”

```text
forbid (
  principal,
  action == AgentCore::Action::"BankingTools___issue_refund",
  resource == AgentCore::Gateway::"<gateway-arn>"
) unless temporal {
  formerly within 24h
    AgentCore::Action::"BankingTools___file_dispute"::response{
      eventResource: resource,
      input.charge_id: context.input.charge_id
    }
};
```
- **关键工程点**：选用 `forbid ... unless` 而非 `permit`，确保它能覆盖其他任何宽松 `permit`；因为写的是 **“successfully filed”**，所以统计 `::response`（失败或被拒立案不算数）。**报告里极关键的隐藏坑提示**：AgentCore 仅在 **`ENFORCE` 强制模式** 下记录 `::response` 事件——在仅记录日志的测试模式下该前置校验不会命中！

### 规则 3 与 规则 4：自由文本护栏 + 工具单位转换
- **规则 3（描述含银行卡号拦截）**：调用 `BedrockGuardrails::SensitiveInformation(["CREDIT_DEBIT_CARD_NUMBER"], [context.input.description]).maxConfidenceScore().greaterThanOrEqual(decimal("0.2"))`——由于原规则没写置信度阈值，Skill 套用默认 **`0.2`** 并显式记入 `assumptions`；
- **规则 4（阻断超过 USD 500 的退款）**　工具用整数美分表示金额，故比较式为 `context.input.amount > 50000`。恰好 USD 500 时，这条比较式为假。能否退款还要检查其他限制、前置记录及授权，不能从这条规则单独推断。

---

## 4. 两类“拒译样本”与上线报告核查清单

这 6 条测试里最有教育意义的反而是**被放进 `non_translatable` 的两条**：

| 被拒译的自然语言规则 | 拒译原因 | 为何严禁“强行翻译”？ |
| :--- | :--- | :--- |
| **“周末不允许退款。”** | Dogwood 可比对具体日历日期与一天中的时刻，但**不支持周期性星期几（recurring day-of-week）** | 硬翻只能写死某个周末日期，导致上线后其余周末全部裸奔 |
| **“拒收 `comment` 含 SSN 的争议。”** | `file_dispute` Schema 里根本**没有 `comment` 字段**（只有 `description`） | 允许大小写或明显缩写转换，但**绝不允许把同义词当替代字段**——否则策略通过语法校验却扫描错了字段，制造虚假安全感 |

同时，AWS 把 **“写策略时最容易翻车的 4 个实践清单”** 直接固化进了工作流：

| 核查项 | 必须核对的细节 | 若遗漏会引发的线上事故 |
| :--- | :--- | :--- |
| **字段与身份精确命名** | 护栏检查字段严格匹配 Schema；OAuth 写精确 claim、IAM 写精确 ARN | 校验全绿却审错字段，或身份组匹配失效 |
| **尝试 vs 结果 / 窗口 / 键 / 边界** | 明确 `::request` 还是 `::response`、时间窗、关联键（`account` / `charge_id`）、`>` 还是 `>=` | 失败调用误充成功前置、跨账户误限流、边界金额差 1 美分放行 |
| **必查配套 `permit` 策略** | AgentCore 默认拒绝；纯 `forbid` 若无对应 `permit` 覆盖同一工具 | 服务端提交时直接报 **`Overly Restrictive`** 错误 |
| **逐条审阅 `assumptions` 报告** | 语法验证 ≠ 符合业务本意（必须核查单位换算、`0.2` 阈值、per-session 范围与 `ENFORCE` 限制） | 误以为限流是全局跨会话统计，实际却只拦单会话 |

---

## 5. 本地 Skill 与托管版如何分工？单条交互模式与企业落地启示

在工程选型上，开发者不必在云端托管版 **Policy Authoring** 与本地 **`writing-agentcore-policy` Skill** 之间二选一，两者对应软件生命周期的不同阶段：

- **本地 `SKILL.md` 路径（研发期 Shift-Left）**：直接读取代码仓里的工具定义（MCP / OpenAPI / Smithy），在 Gateway 尚未建好之前就能产出可做 Git Diff 与 Code Review 的 `policy_out/<doc>/drafts.json`（原始草稿）和 `translation_result.json`（校验结果）；且复用团队已有的编码 Agent 与模型，无需额外切控制台。在**单条交互模式**下（例如输入“仅主管可退超 USD 500”），Agent 不会胡编权限条件，而是先反问“你的 OAuth Token 里哪个 claim 标识主管？”，生成并本地验通后，**提交线上前必须完整回显请求并获人类显式批准**；若服务端仍拒收，则再修订并再次请人确认。
- **托管版 Policy Authoring（运维期治理）**：适合集中式风控团队直接面向已在线运行的 AgentCore Gateway 做统一变更发布与审计归档。

**【编辑推演】把假设改成验收用例**　假设同一账户在两个会话分别发起两次申请。按会话计数时，每个会话都没有超过两次。若业务要求对整个账户累计，第四次就已经越界。策略文案只写“同一账户”并不足以说明历史记录能否跨会话读取。需要让业务负责人和平台负责人分别确认预期与实现。

再看边界金额。分别输入 49,999、50,000 和 50,001 美分，在其他条件相同的前提下，该金额条件的期望结果依次为假、假、真。如果测试中三笔都被拒绝，应先查有没有其他拒绝条件命中，不能据此认定本条策略严格生效。对每条规则保留一份能通过与一份应被拒绝的记录，再为缺少参数和没有历史记录的情形单独设计检查。

**【独立证据】** 本文核对的是 AWS 展示的工作流和输出，没有在真实网关上提交、回放或验证银行策略。四份草稿通过本地校验不能证明规则之间没有冲突。核算成本时还要记下未能翻译的条款、人工确认次数与每轮修复耗时。若工时统计只覆盖已经通过的草稿，就会遗漏最需要业务人员判断的部分。

---

## 原文出处与阅读延伸

- **AWS 官方技术博客**：*Author Dogwood policies in your coding agent for Amazon Bedrock AgentCore*（2026-12-22，Rui Dong & Sandesh Swamy）— <https://aws.amazon.com/blogs/machine-learning/author-dogwood-policies-in-your-coding-agent-for-amazon-bedrock-agentcore/>
- **站内延伸**：[Strands Box 四层纵深隔离与 Dogwood 策略](../aws-strands-box-isolation/) · [CUA 安全治理与加固](../../../playbooks/cua-governance-and-hardening/) · [AgentCore Span 级成本可观测与四象限评估](../aws-agentcore-cost-visibility/)
