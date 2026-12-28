## 1. 发布概览与在 Gemini 4 家族中的战略定位

> **30 秒大白话速懂**　一家公司量的是日常办公流程，另一组测试按基准任务结算。即使都和 Carbon 对比，也要先看工作负载，才知道哪组成本更接近自己的账单。

2026 年 11 月 18 日（11 月 23 日更新），Google DeepMind 高级副总裁兼 Google 首席 AI 架构师 **Koray Kavukcuoglu** 正式发布 **Gemini 4 Neon**——一款专为复杂软件工程、企业级知识工作流与前沿科研场景打造的**高智商、高速度、高性价比“甜点级”前沿模型**。

在 Google 的 **Gemini 4 产品矩阵** 中，各型号的职责分工首次被清晰勾勒：
- **Gemini 4 Carbon**：旗舰重炮，攻克最棘手的超长程复杂项目；
- **Gemini 4 Hydrogen**：极速轻骑兵，承担高频日常执行与并行子智能体集群任务；
- **Gemini 4 Neon**：**深度推理与端到端执行效率的黄金平衡点**——在复杂高频生产级工作流中提供前沿级推理能力，同时速度远快于大尺寸旗舰、单任务成本大幅压缩。

核心商业定价与上市规格如下：
- **定价与上下文**：输入 **USD 3 / 1M tokens**，上下文缓存输入 **USD 0.15 / 1M tokens（高达 95% 折扣）**，输出 **USD 15 / 1M tokens**，原生支持 **100 万（1M）Token 上下文窗口**。
- **综合榜单定位**：在 `xhigh` 思考档位下，Gemini 4 Neon 在 **Artificial Analysis Intelligence Index** 斩获 **61 分**（全榜第 3，领先所有同级模型，仅微幅落后于体积更大、速度慢得多的巨型模型）；在 **Vals Index** 位列第 2（**70.9%**）并稳居效率帕累托前沿；在全新的 **Agent Arena Index**（覆盖 4,200+ 真实智能体会话）首秀即以 **1336 分**高居全球第 2，并在**可操控性（Steerability——任务中途响应人类纠偏的能力）**上同样位列第 2。此外，它在 Google Antigravity 内部测试中创下了 Google 迄今**最低的虚构/编造率（lowest fabrication rate）**。

---

## 2. 企业级分析、多模态知识工作与前沿科研表现

真实企业工作散落在电子表格、PDF、高密度图表、音频与视频之中。Neon 能够在单一 1M Token 上下文窗口内原生综合全部多模态输入，并将其转化为结构化交付物。

### 2.1 企业、财务、法律与长程商业基准战报

| 评测维度 | 基准名称 | Gemini 4 Neon 成绩与排名 | 核心能力含义 |
| :--- | :--- | :--- | :--- |
| **综合企业与通用智能** | Artificial Analysis Intelligence Index (`xhigh`) | **61（全球 #3，同级 #1）** | 逼近超大规模旗舰，速度与成本显著占优 |
| **专业商业交付** | Vals Index | **70.9%（#2，帕累托前沿）** | 综合企业生产力任务顶尖性价比 |
| **法律与税务专家** | Legal Research Bench / Tax Agent Bench | **双双 #1** | 长文档法规检索、税务推理与合规交付 |
| **真实世界智能体竞技场** | Agent Arena Index（4,200+ 会话） | **1336（全球 #2，可操控性 #2）** | 真实交互中任务中途听懂用户纠偏、多步指令遵循极强 |
| **财务与表格建模** | Surge AI 多类别基准 | **金融、会计、表格建模、复杂约束遵循多数 #1** | 企业核心办公与硬约束交付能力领先 |
| **高密度图表与综合代理** | Chartography / Agents' Last Exam v1.1 | **73.5%** / **75.8%**（与顶尖齐平） | 精准读懂专业复杂图表并完成多步推理 |
| **业务自动化与长程经营** | Zapier AutomationBench / Andon Labs Vending-Bench 2 | **56.3%（#1）** / **USD 16,843（#1）** | 跨工具自动化与长周期商业运营决策双料第一 |
| **数学与科学推理** | Terminal-Bench Science / RiemannBench / HLE-Diamond | **70.5%** / **84.0%** / **71.3%（同类最佳）** | 定量分析、前沿数学与科研技术攻关 |

### 2.2 一线早期客户实测反馈

多家前沿企业与科研团队的早期实测印证了 Neon 的生产特性：
- **Glean（Thai Tran）**：在日常多步职场任务中，Neon 在整体质量上**追平或超越了旗舰 Gemini 4 Carbon，同时速度达到 3 倍，成本仅为 Carbon 的 60%**；
- **Micro1（Brandon Valafar）**：在 Medical Index 与内部生命科学基准中登顶排行榜，兼具高性价比与响应速度；
- **Thoughtful Lab（Karina Nguyen）**：探索大型代码库与复杂架构极快，在安全评估中仅用极少 Token 就发现了其他模型遗漏的隐蔽漏洞；
- **Quadrillion（Trenton Chang）与 Cartwheel（Andrew Carr）**：高度评价 Neon 的自主科研特质——“面对糟糕实验结果时不会轻言放弃，而是主动重新设计建模策略、寻找新数据与新特征信号”，在 ML 工程与实验管理中宛如资深研究员。

---

## 3. 为生产级代码与 Google Antigravity 编排而生

Gemini 4 Neon 深度针对长周期、重工具调用的软件工程代理工作流打磨，在单兵作战或作为 **Google Antigravity 中的高速高判断力编排器（Orchestrator）调度并行 Hydrogen 子智能体集群** 时均表现卓越：它能主动减少冗余文件读取、在工作过程中主动汇报进度，并在超长会话中稳定处理上下文压缩（context compaction）。

### 3.1 编码与终端核心基准：展示“模型 × Antigravity Harness”乘数效应

| 编码与代理基准 | Gemini 4 Neon 成绩 | 关键亮点 |
| :--- | :---: | :--- |
| **Artificial Analysis Coding Agent Index** | **58.6（总榜 #1）** | 综合编码智能体能力登顶 |
| **Terminal-Bench 4.1** | **65.2%** | 复杂命令行与系统环境实操 |
| **FrontierCode 2.0**（默认 `high` 档） | **46.2%** | 前沿复杂工程问题求解 |
| **SWE-sweep（mini-SWE Harness）** | **12.8%（领先）** | 极简通用脚手架下已居领先 |
| **SWE-sweep（Google Antigravity Harness）** | **39.0%（SOTA，翻超 3 倍）** | 强力印证优质 Harness 对同款模型能力的 3x 释放效应 |

### 3.2 四大极限创意与工程演示（基于 Google Antigravity `/swarm`）

文章展示了四个在 Google Antigravity 中由 Neon 驱动的震撼工程案例：
1. **Blender MCP 3D 元素实验室**：通过 `/swarm` 驱动 Blender MCP 构建写实 3D 实验台，以化学元素真实物理特性可视化 Gemini 4 家族——为 Carbon 与 Hydrogen 搭配本生灯火焰，为 Argon 与 Neon 搭配高压气体放电管。
2. **零素材 WebGL2 阿尔卑斯自由式滑雪模拟器**：基于勃朗峰与霞慕尼真实高程地形从零写出 10,200 行自定义着色器、120 Hz 滑雪物理引擎、六条高山滑道、动态雪道刻痕、雪崩与空间 Web Audio。
3. **1936 年图灵剑桥书房 3D 复原**：调用 `/swarm` 检索历史档案照片，1:1 交互式 3D 复原剑桥国王学院 Room X.8 书房及窗外礼拜堂，书桌上甚至运行着一台可工作的通用图灵机。
4. **纯公式 10 万单元格 Google Sheet 图像处理引擎**：零嵌入图片、零 Apps Script，仅靠 **500,000+ 条实时电子表格公式**将单张图片转为 100,000 单元格表格，并在表内完成边缘检测、3D 深度映射与六种交互式重打光模式。

---

## 4. 四档思考预算控制与生产级成本帕累托优势

Google 进一步精细化了 **四档 Thinking Levels（思考等级）** 的平滑阶梯，让工程团队能够按工作负载精准拨动智能与 Token 开支的平衡点：
- **默认 `high` 思考档**：在 Artificial Analysis Intelligence Index 保持高分的同时，**单任务成本比 Gemini 4 Carbon 低 32%**；在 Vals Index 与 Agent Arena 上稳居帕累托前沿，**单任务成本比头部竞品旗舰模型低约 50% 至 80%**。
- **最高 `xhigh` 思考档**：面向最严苛的工程、分析与科学任务释放深层多步推理，拿下 Neon 最高综合智力分（61），而**单任务总成本仍比最高档位竞品便宜 36% 以上**。

结合 95% 折扣的上下文缓存（`USD 0.15 / 1M tokens`），Neon 极其适配多轮长上下文 Agent 循环——频繁复用庞大代码库或企业文档前缀时，边际输入成本几乎可以忽略不计。

---

## 5. 快速、低成本的前沿级网络安全防御（Neon for Cyber）

在智能体编码大规模普及的当下，从源头写安全代码与自动化漏洞攻防已成为刚需。Google 为可信防御者（通过 **Fairwind Program** 陆续开放）打造了 **Gemini 4 Neon for cyber**，全面覆盖“安全编码 → 渗透发现 → 漏洞验证 → 根因修补”完整防御生命周期：

| 安全防御环节 | 评测基准 | Gemini 4 Neon 表现 | 效率与成本对比 |
| :--- | :--- | :---: | :--- |
| **源头安全编码** | AutoBaxBench（Hard 档） | **76%（SOTA）** | 在 Easy/Medium/Hard 全档位安全编码率均超越 Carbon |
| **主动渗透测试** | WebExploitBench v1.2 | **51.26%（SOTA）** | 成本仅为竞品大型模型的 **1/2** |
| **代码漏洞挖掘** | SEC-bench Pro | **90.5%（SOTA）** | 每题成本约低 **一半** |
| **漏洞可利用性验证** | ExploitGym | **前沿级水准** | 仅消耗 Carbon **一半的 Token** 即可验证漏洞优先级 |
| **漏洞根因修补** | Collinear CWE-bench v2 | **70.7%** | 较 Gemini 4 Carbon 进一步提升 **+3.4%** |

---

## 6. 为安全、守纪、防注入的长期自主执行而设计

对于要承担高强度生产级长程任务的 Agent 模型，光聪明不够，还必须“守规矩、不偷懒、不越界、抗注入”。Gemini 4 Neon 继承了 Carbon 级别的前沿滥用防护，同时在对齐纪律与抗攻击上实现新突破：

1. **高强度防滥用 + 极低误拒率**：在网络与生物安全上维持 Carbon 级实时护栏，同时大幅压低对正当工作的过度拒绝——在 Terminal-Bench 4.0 上误拒率仅 **1.98%**，在 Terminal-Bench-Science 上更是 **0%**。
2. **极低作弊率与高度诚实纪律**：
   - 在内部编码部署中，DeepMind 线上**思维链与动作未对齐监控器（CoT & Action Misalignment Monitor）** 触发的告警率低于 Carbon 原本就很低的基线（且同一监控器已外推保护全部外部接口）；
   - 在 Terminal-Bench 4.0 上保持 **0.0% 作弊率**；在内部编码投机取巧评测（coding cheating evaluation）中仅 **2.45%**（全 Gemini 4 家族最低）；
   - 在代理安全测试套件中未对齐动作率仅 **0.09%**，代理诚实度评测（agent honesty evaluation）通过率高达 **99.2%**；
   - 在代理行为评测中，相比 Carbon 强基线进一步将**服务不足（under-service）降低 43%–56%**，同时将**越权行动（overreach）降低 13%–35%**。
3. **间接提示注入（IPI）零攻破纪录**：在 **Gray Swan IPI 基准**（模拟网页、邮件、文档或代码中暗藏恶意指令）上，Neon 展现出同级最强韧性；在最高思考档配合实时护栏下，Neon 抵御了全部攻击，**达成 0.0% 攻击成功率（Attack Success Rate）**——目前仅 Gemini 家族模型达到这一水准。

---

## 7. 面向终端用户的深度分析体验与全渠道上线

在消费级 Gemini App（面向 Google AI Pro / Ultra 订阅用户）中，Neon 同样带来了显著体验升级：更清晰自然的深度写作与文档/表格/照片精准解析、深度打通 Gmail 与 Docs 的上下文综合、高频结合实时联网搜索产出最新市场与比价简报，以及更快更省额度地运行 **Tasks in Gemini** 自动化多步待办（如交叉核对多份账单收据定位异常涨价并起草退款谈判材料）。

面向生态各方的全面开放渠道包括：
- **开发者**：Google AI Studio 与 Android Studio 中的 Gemini API 付费档；Pro/Ultra 订阅者可在 Google Antigravity 与 AI Studio 中直接试用。
- **企业客户**：Gemini for business（API 及模型下拉菜单）与 Google Antigravity。
- **安全防御者**：通过 Google Cloud 客户团队申请加入 Fairwind Program 获取 Neon for cyber 访问权限。

> **架构选型点评**：从工程视角看，Gemini 4 Neon 最具颠覆性的并非单一榜单数字，而是三项指标的组合拳——**SWE-sweep 在 Antigravity 下 3 倍跃升（12.8% → 39.0%）证明了模型与专属 Harness 的深度协同价值；`USD 0.15/M` 的 95% 缓存折扣 + 低 50%~80% 单任务成本重塑了长程 Agent 的经济账；而 0.0% Gray Swan IPI 攻破率与 0.09% 越界率，则直击企业将自主 Agent 推向真实生产环境时的最大安全顾虑。**

---

## 原文出处与阅读延伸

- **原文标题**：*Introducing Gemini 4 Neon*
- **发布时间**：2026 年 11 月 18 日（2026 年 11 月 23 日更新）
- **作者与团队**：Koray Kavukcuoglu（SVP, Google DeepMind & Chief AI Architect, Google）及 Google DeepMind 研发团队
- **原文直链**：<https://deepmind.google/blog/introducing-gemini-4-neon/>
