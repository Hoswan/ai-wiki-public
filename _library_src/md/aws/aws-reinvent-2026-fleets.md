## 全景总览：当 Agent 成为 AWS 的“新一代超级用户”

> **30 秒大白话速懂**　简单请求交给便宜的模型，复杂请求再交给强模型。节省多少取决于原来用了什么模型、请求里有多少简单题。评估服务本身的调价还要另外算。

在 **AWS re:Invent 2026** 上，AI Agent 毫无疑问占据了绝对主场。AWS CEO Matt Garman 在主题演讲中将 Agent 称为 **“AWS 的新一代超级用户（the new super users of AWS）”**，并将大量篇幅聚焦在决定企业能否跨出试点（Pilot）泥潭的三大核心障碍：**成本失控（Cost）、信任赤字（Trust）与安全治理（Security）**。

挑战的源头在于非确定性带来的连锁放大：一方面，推理支出跨团队、跨账号野蛮生长，许多团队因难以手工为每个请求匹配合适模型，索性把所有流量全打给最贵的旗舰模型；另一方面，Agent 会在运行时动态自主决定调用哪些模型、哪些工具以及执行多少步，导致相邻两次会话的开销天差地别。与此同时，各业务部门自发构建的 Agent 正以前所未有的速度蔓延至不同 AWS 账号与服务，而企业现有的运维和安全工具原本只为行为可预测的传统软件设计，面对“自己选路走”的 Agent 全面失灵。

AWS 资深产品营销经理 Phoebe Do 在这篇 re:Invent 2026 核心复盘中，系统梳理了横跨 **Amazon Bedrock、Amazon Bedrock AgentCore 与 Strands Agents** 三大产品线的全套新发布，沿着四条主线拼出企业级 Agent 舰队治理的完整版图：**预算可控的模型推理 → 可观测可降本的 Agent 开销 → 从单兵到全舰队的分层治理 → 敢于闭环行动的工具/支付与多元运行时**。

## 板块一：随预算弹性伸缩的推理层（Bedrock Gateway、Smart Routing 与 Amazon Ergo）

几乎所有 AI 应用都始于模型推理。McKinsey 调研显示，高达 **93%** 的组织坦言超出了 AI 预算；更严峻的是，KPMG 报告指出**每 4 家大型企业里只有 1 家真正清楚自己的 AI 到底花在了哪里**。Amazon Bedrock 平台现已汇聚超过 **100 个模型**，同一业务流往往夹杂着复杂深度推理与简单文本改写。为此，AWS 在推理层推出了三项重磅能力：

| 能力名称 | 发布状态 | 核心机制与实测成效 |
| :--- | :--- | :--- |
| **Amazon Bedrock Gateway** | Gated Preview（受邀预览） | 跨多 AWS 账号的企业级统一 AI 请求治理网关。直接打通 **Okta、Microsoft Entra ID** 或 AWS IAM，将每次请求精准归因到具体用户或应用；管理员按用户/群组配置可用模型清单与**美元硬预算上限**，触达上限立即在到达模型前硬拦截；所有预算调整记入 AWS CloudTrail，全托管免运维 |
| **Amazon Bedrock Smart Routing** | Gated Preview（受邀预览） | 智能动态模型路由：综合评估任务复杂度、各模型专长与企业的成本/质量目标，难题送往旗舰模型、简题分流至高性价比模型。相较始终使用最强模型，早期结果显示在同等质量下**推理成本降低 40%–50%**；**Monday.com** 在内部基准上实现同等旗舰质量且**平均成本直降 57%**。支持线上真实流量的**影子模式（Shadow Mode）**先行评估收益，预览期支持 Anthropic 与 OpenAI 模型家族 |
| **Amazon Ergo** | GA（全面可用） | 全新推出的**开源权重（open-weight）Agent 专属模型**，专为规划步骤、工具调用与自我核验打造，适用于软件特性开发、发票处理与客服工单分流等真实 Agent 工作流 |

## 板块二：让 Agent 账单“所见即所控”（成本可见性、十倍评测降价与 Strands Stash）

对 Agent 而言，大模型推理只是账单的一部分，计算、内存、工具调用与质量评测同样构成动态变量。AWS 从“看得清”与“降得下”两个方向同步破局：

1. **双视角成本全景可视化（Preview）**：
   - *开发者视角（AgentCore Observability 成本可见性）*：直接展示每个 Agent 与单次会话的预估美元开销，帮助开发者快速揪出最烧钱的 Agent 与异常高耗会话（outlier sessions），下钻至引发成本飙升的具体模型或工具调用；同时支持将成本发布为 **Amazon CloudWatch 指标并配置美元阈值告警**，在失控 Agent 仍在运行时即刻止损。
   - *平台管理员视角（AWS Agent Registry 舰队成本 Fleet Cost）*：跨全组织所有账号汇总整个 Agent 舰队、单个 Agent 及底层资源（Runtime、Gateway、模型）的成本与用量，并将成本直接并排呈现在每个 Agent 的**负责人（Owner）与生产审批状态**旁；发现异常可一键跳转 AgentCore Observability 深度溯源。
2. **评测成本断崖式下调**：过去企业不得不在“全量评测太贵”与“抽样评测漏检”之间做痛苦妥协。**AgentCore Evaluations** 本次将**内置评估器价格降至原来的 1/10，自定义评估器降至约 1/3**，让团队真正有底气对**每一个生产会话**做全量打分。
3. **开源工作区 `Strands Stash` 削减上下文冗余开销**：大量 Agent 习惯把完整工作状态塞进每一步请求，导致反复为相同的历史 Token 买单。新开源的 **Strands Stash** 为 Agent 提供持久化外部工作区——大体积工具输出自动落盘至工作区，模型每次仅接收精简摘要与指向完整内容的路径，只按需读取当前步骤所需上下文；同时还能沉淀 Agent 学到的经验，让下一次会话无缝接续进度。

## 板块三：从单个 Agent 到全舰队的纵深治理体系

当公司里越来越多甚至从未发布过传统软件的业务团队开始批量制造 Agent，平台管理员面临灵魂三问：*究竟跑着哪些 Agent？哪些配得上进生产？出事了怎么一键关停？* AWS 将治理能力整体下沉至平台层，搭建起由外向内的**四道纵深治理防线**：

| 治理层 | 核心能力与发布状态 | 关键机制 |
| :--- | :--- | :--- |
| **1. 资产盘点与一键隔离（Know）** | **AWS Agent Registry 舰队视图（Fleet View）** + **AWS IAM for Agents**（Preview） | 自动汇总维护全组织 Agent 清单，覆盖 AgentCore Runtime、Amazon Quick、Amazon EKS 与 AWS DevOps Agent，并能**自动揪出运行在 EKS 上从未登记的“影子 Agent（Shadow Agents）”**；管理员可录入风险标签、审批生产准入、查看每个 Agent 绑定的 IAM 身份，并对异常 Agent 实施**一键隔离（one-click quarantine）** |
| **2. 既有安全体系无缝纳管（Policy）** | **AgentCore Policy 第三方 Guardrails 集成** | 允许安全团队直接复用现有安全供应商检测能力，首批支持 **Check Point、Netskope、Rubrik、SentinelOne、Zscaler**（**CrowdStrike 即将支持**），实时审查提示词、回复与工具交互，最终由 AgentCore Policy 在 Agent 代码外部强制裁决放行或拒绝 |
| **3. 沙箱级动作与密钥围栏（Isolate）** | **Strands Box on AgentCore Runtime** | 每会话独立 MicroVM 内再套一层 Strands Box，逐条核验文件路径、命令、HTTP 请求与 MCP 工具调用；工具真实凭证由外部 AgentCore Gateway 注入，Agent 全程不碰密钥，本地与生产共享同一策略 |
| **4. 跨轮次有状态内容安检（Inspect）** | **Amazon Bedrock Guardrails 有状态护栏（Stateful Guardrails，Gated Preview）** | 跳出单条消息局限，结合 System Prompt 与相关会话历史上下文综合评估每次请求与高危工具调用——既大幅压低正常业务指令的误报率，又能精准识破跨多轮潜伏或藏匿在工具返回结果中的间接攻击（与 AgentCore Policy 的确定性动作规则形成互补） |

### 用 Bedrock 前沿安全模型武装软件自身防线

除了保护 Agent，AWS 还在 12 月 1 日面向符合资质的安全团队在 Amazon Bedrock 上线了三款 OpenAI 安全专用模型，并公布了后续路线：
- **Daybreak Blue: GPT-6 Sol & GPT-6 Luna**：用于自动化代码审查与补丁验证；
- **Daybreak Red: GPT-6 Cyber**（以及后续规划引入的 **GPT-6.2 Cyber**）：面向深度安全调查，协助团队将漏洞一路溯源至根本原因；
- **AWS Continuum（集成于 Codex）**：结合 AWS 真实网络路径与 IAM 权限拓扑验证扫描发现，帮开发者精准排定修复优先级；
- **Private Safety Processing（Preview）**：允许注册团队将 `Daybreak Red: GPT-6 Cyber` 标记的风险提示词与响应留存在**自有 Amazon S3 存储桶**中进行自动化安全复核。

## 板块四：敢于“闭环干活”的行动能力与多元运行时选择

成本透明且防线牢固之后，Agent 终于可以从“只提建议”升级为“跨系统真正办成事”：

1. **Agentic Commerce 交易闭环**：**AgentCore Payments** 正式支持零售、票务、航空等电商场景，商家购物 Agent 可接入 **Stripe、PayPal 与 Amazon Pay** 在对话内直接完成收款；买家审批并锁定订单总额、Agent 无法篡改、卡号全程隔离且商家保留原收单关系。
2. **极简外部工具接入（AgentCore Harness，Preview）**：开发者再也不必手动搭建和维护复杂的 Gateway 资源。管理员只需在控制台一次性配置工具并审批允许执行的动作——可直接从 AWS 维护的官方连接器目录（含 **GitHub、Atlassian、Stripe、PagerDuty、Linear、Zapier**）选用，或接入兼容的公开 MCP 端点——开发者随后即可一键挂载给 AgentCore Harness Agent，路由、鉴权、执行与白名单校验全由平台托管。
3. **多元托管 Harness、本地部署与 Runtime 硬件演进**：
   - **Claude Managed Agents for Amazon Bedrock（Preview）**：将 Anthropic 专为 Claude 打造的官方 Agent Harness 作为全托管服务引入 Bedrock，模型交互与会话数据全程不出 AWS、沿用现有 IAM 权限，并配备持久化 Memory Store 跨会话传承发现（OpenAI 生态则继续通过 **Amazon Bedrock Managed Agents for OpenAI** 预览版提供 Codex Harness 续作能力）；
   - **AWS AI Factories 支持 Claude 与 OpenAI 模型**：针对有极端安全、合规或数据主权要求的企业，AWS 可直接在客户自有数据中心内部署并全托管专属 AI 基础设施，实现推理全程本地不出机房；
   - **新一代 AgentCore Runtime 架构增强**：通过已初始化环境快照秒级恢复会话、计算与内存按需伸缩且闲置缩容至零；新增 **x86 架构支持**，让依赖 x86 原生库或商业闭源二进制文件的 Agent 零改动直接运行；同时支持在 VPC 之外运行的 Agent 直接将 **Amazon S3 Files** 挂载为标准文件系统操作数据。

## 原文出处与阅读延伸

- **原文标题**：re:Invent 2026 recap: control AI costs and govern agent fleets with Amazon Bedrock, AgentCore and Strands
- **发布日期**：2026 年 12 月 14 日
- **作者与团队**：Phoebe Do（Sr. Technical Product Marketing Manager, AWS）
- **原文直链**：https://aws.amazon.com/blogs/machine-learning/reinvent-2026-recap-control-ai-costs-and-govern-agent-fleets-with-amazon-bedrock-agentcore-and-strands/
