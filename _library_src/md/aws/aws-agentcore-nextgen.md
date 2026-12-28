## 背景洞察：当 Agent 进入“小时级自治”，安全隔离不能成为规模化瓶颈

> **30 秒大白话速懂**　启动快、规格大、闲时省内存，分别解决排队、单次任务放不下和空转付费的问题。三项峰值来自不同条件，选型前应分别压测。

AI Agent 早已走出“单次问答”的初级阶段，开始以小时为单位连续执行多步骤复杂任务。文章开篇援引了三组极具冲击力的行业基准数据，勾勒出企业级 Agent 基础设施正面临的结构性拐点：

- **任务时长指数扩张**：前沿 Agent 能够独立完成的任务长度大约**每 4 个月翻一倍**（METR）；
- **企业规模化提速**：**40%** 的大型企业正在规模化部署 AI Agent，较一年前的 27% 显著跃升（McKinsey）；
- **治理与规模化的巨大落差**：尽管意愿强烈，但只有 **15%** 的组织真正规模化落地了多 Agent 编排系统，而高达 **70%** 的组织坦言目前还无法信任并有效治理自己的 Agent（Deloitte）。

造成这一断层的根本原因在于：Agent 与传统软件的行为边界完全不同——它会自主执行代码、操控浏览器、读取敏感数据并代表用户采取真实行动。这意味着**每一个 Agent 会话（session）都必须运行在强隔离的安全环境中**。然而，在大规模并发下交付强隔离，传统方案一直深陷“不可能三角”的权衡：

- **预置资源池（Pre-provisioned / Warm pools）**：即便会话处于空闲等待状态也在持续消耗算力，导致云账单失控；
- **按需冷启动（On-demand）**：虽然削减了闲置浪费，却引入难以忍受的冷启动延迟，拖慢 Agent 交互响应。

当企业从试点几个 Agent 迈向同时运行数千个并发会话时，自建并运维定制沙箱变得既复杂昂贵又难以预测。AWS Bedrock AgentCore 总经理 Madhu Parthasarathy 在文中点明了下一代基础设施的北极星原则：

> “规模化部署 Agent 不应当意味着在安全性、速度与成本之间做妥协。随着 AI Agent 迈向生产环境，安全执行不应成为瓶颈，而应成为支撑规模化的基石——通往生产的最快路径，也必须是最安全的路径。”

## 新一代 AgentCore Runtime 核心升级总览

**Amazon Bedrock AgentCore Runtime** 是 Amazon Bedrock AgentCore 平台的托管计算层，旨在让开发者无需自建或运维底层基础设施即可安全运行生产级 Agent。面对客户日益复杂的长时任务负载，本次发布的新一代 Runtime 坚守了一项不可妥协的底层安全承诺：**每一个会话依然运行在专属的硬件级隔离 Firecracker MicroVM 中，拥有独立的身份（Identity）、访问策略（Policy）与完整审计轨迹（Audit trail）**。

在此隔离边界丝毫不放松的前提下，新一代 Runtime 实现了三项跨越式性能与效率突破：

| 核心维度 | 新一代 AgentCore Runtime 能力指标 | 关键工程意义 |
| :--- | :--- | :--- |
| **启动速度** | 启动速度提升高达 **15×**，会话启动时间 **< 2 秒** | 启动耗时**独立于容器镜像大小与并发规模**，彻底告别预热池与预置集群 |
| **单会话算力规格** | 算力弹性扩展至上一代的 **4×**，最高支持 **8 vCPUs + 32 GB 内存** | 支持高达 **10 GB 的容器镜像**，轻松承接大型代码库编译、浏览器自动化与本地推理 |
| **资源与成本效率** | 运行效率提升高达 **68%**（多轮交互单会话内存消耗最高直降 68%） | 空闲内存数分钟内回收、空闲 Agent 缩容至零，按实际做功计费 |
| **数据隔离边界** | 动态挂载持久化文件系统（支持 **Amazon S3 + FUSE**） | 将安全信任边界从“计算层”完整延伸至“数据层”，由统一策略全程管控 |

## 特性一：承载更重工作负载，同时消除冷启动等待

随着 Agent 能力进阶，开发团队对单会话内算力与内存的弹性提出了更高要求——从编译庞大代码仓库、驱动复杂浏览器工作流，到在沙箱内部执行本地模型推理，轻量级函数容器已捉襟见肘。

AWS 披露新一代 AgentCore Runtime 的单会话规格最高扩至前代的 **4 倍**，可用 **8 vCPU、32 GB 内存**，支持最大 **10 GB 的容器镜像**。官方报告会话启动耗时在 **2 秒以内**，较前代最高提速 **15 倍**。具体系统仍应按自己的镜像、并发和初始化流程测量尾延迟。

文章披露了四家早期标杆客户在真实生产与基准对比中的一手实证：

| 客户 | 应用场景 | 核心实测数据与工程反馈 |
| :--- | :--- | :--- |
| **Coinbase**（Siwei Shen, VP of Engineering） | AI 驱动的规模化软件开发（Coding Agent） | 每个编码会话运行在专属硬件隔离环境，随需求弹性扩容且每次都能快速启动，工程师零运维负担 |
| **Mission Cloud**（Dr. Ryan Ries, Chief AI & Data Scientist） | 房产与销售洞察自然语言查询 Agent | 对比两代 Runtime 同一负载：**推理请求冷启动提速 35%，健康检查启动提速 77%，单次调用实测 Runtime 成本降低 17%** |
| **Zuora**（Brad Ruppert, VP of Cloud and Security） | 云自动化与平台级 AI Agent 运维 | 在稳定延迟下承载更高流量，同时多个用例的**单次调用内存占用削减约 60%**，大幅改善规模化成本结构 |
| **Rescale**（Mark Whitney, VP Engineering） | 研发数字工程 Agent（仿真校验、作业排错、硬件选型） | 无需自建或运维底层 Agent 基础设施即可在生产环境部署和扩展，加快新 Agent 上线交付速度 |

## 特性二：停止为“发呆等待”的 Agent 付费

当试点项目准备全面推向生产时，财务评审往往成为最后的拦路虎。传统计算计费模式与 Agent 的真实运行特征严重错配——**Agent 生命周期中绝大部分时间其实都在“等待”**：等待大语言模型返回响应、等待外部工具 API 调用结束，或等待人类审批决策。

> “Agent 应当为它真正完成的工作付费，而不是为它原地等待的时间付费。”

新一代 AgentCore Runtime 从底层重构了内存回收与弹性计费机制，精准匹配不同类型 Agent 的工作节律：

1. **交互式多轮 Agent（动态内存回收 + 缩容至零）**：一旦 Agent 释放内存，Runtime 会在**数分钟内**将其回收；当会话进入空闲态，Agent 自动**缩容至零（scale to zero）**。对于在对话轮次间存在自然停顿的多轮 Agent，这一机制可使**单会话内存消耗最高减少 68%**。
2. **常驻型 Agent（Committed Baseline Pricing）**：针对始终在线（always-on）的稳态负载，平台推出了**承诺基线定价（committed baseline pricing）**——为每个会话设定按最低保底计费的内存基线，同时允许按需瞬间突发扩容至基线的 **4 倍**，使稳态负载得以享受与 **AWS Lambda MicroVM** 相当的可预测费率。

Deloitte Consulting LLP（Principal Ashwin Patil）与 Caylent（CTO Randall Hunt）均指出，新一代 Runtime 通过**恢复已初始化环境快照**与**自动回收闲置内存**，让资源消耗与真实业务需求严丝合缝，极大消除了企业客户在财务审批与生产扩张中的顾虑。

## 特性三：将安全隔离边界从计算延伸至数据

文中深刻指出了一项困扰无数企业安全团队的长期盲区：**“只做到计算层隔离，其实只构建了半道防线。”**

在现实场景中，Agent 虽然身处强隔离的沙箱会话内，但它处理的数据却往往散落在隔离边界之外。随着长时运行的 Agent 不断累积文件、凭证、工具输出与中间上下文，各个团队被迫为“数据如何进出沙箱”手写五花八门的临时规则，每多上线一个 Agent 就叠加一层架构复杂度与泄漏风险。

新一代 AgentCore Runtime 通过原生存储集成彻底补齐了这半块拼图：在保留单会话专属 Firecracker MicroVM、独立身份、访问策略与审计日志的基础上，**Agent 现在可以直接动态挂载持久化文件系统——例如启用 FUSE 支持的 Amazon S3 存储桶**——将工作状态与中间产物全程留存在受控信任边界之内，由企业预先定义的一套统一策略一以贯之。

三家高度受监管或大规模工程导向的头部客户分享了生产实践：
- **Okta**（Monica Bajaj, SVP Engineering）：将 AgentCore Runtime、Lambda MicroVM 与 Okta 自身的身份治理策略结合，使自主工程 Agent 能够在临时沙箱中安全检查代码、运行测试套件并提交 Pull Request，杜绝工作区泄漏与权限提升风险。
- **Cox Automotive**（Chris Dillon, VP, Product and Engineering）：依托单一受治理的 AgentCore 平台，跨旗下多个汽车品牌支撑数十个 Agentic 解决方案（涵盖二手车置换估值、经销商维保预约与交易方案设计），平稳跨越从试点到生产的鸿沟。
- **Thomson Reuters**（Danilo Tommasina, Distinguished Engineer）：在构建新一代法律智能体 `CoCounsel Legal` 时，将托管与弹性扩展完全交由 AgentCore Runtime 负责，研发团队得以保留自己偏好的 Agent 框架，并将精力全部投入法律推理质量与端到端可信成果交付。

## 演进承诺与可用性

文章在结尾强调：**信任不是事后打补丁加上去的功能，而是你从第一天就赖以构建的运行时底座。**本次发布只是演进路线的关键一步——在不削弱硬件级隔离的前提下，同时交付更大规格的会话算力、更极致的闲置资源回收以及边界内的数据持久化。作者同时预告，到 **AWS re:Invent** 期间，平台还将上线**按会话粒度的存储作用域隔离（per-session scoping）**，通过带会话标签的凭证（session-labeled credentials）将每个会话严格绑定到专属存储目录。

新一代 Amazon Bedrock AgentCore Runtime 现已在北美、南美、欧洲和亚太多个 AWS 区域正式全面可用，开发者可通过 Amazon Bedrock 控制台直接启程构建。

## 原文出处与阅读延伸

- **原文标题**：Run agents securely and efficiently with the next generation AgentCore runtime
- **发布日期**：2026 年 11 月 12 日
- **作者与团队**：Madhu Parthasarathy（GM of Amazon Bedrock AgentCore, AWS）
- **原文直链**：https://aws.amazon.com/blogs/machine-learning/run-agents-securely-and-efficiently-with-the-next-generation-agentcore-runtime/
