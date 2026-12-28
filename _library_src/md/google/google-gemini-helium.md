## 1. 为什么 Gemini Helium 瞄准的是“并行子代理经济学”而非单模型打榜

2026 年 12 月 18 日，Google DeepMind 发布了 **Gemini Helium**（API ID：`gemini-helium`，无 `4` 代后缀，底层基于 `Gemini 4 Hydrogen` 适配演化），并在 **12 月 23 日** 追加重磅更新——向所有获批 `Fairwind Program` 账户开放 **`Gemini Helium for cyber`**。

不同于动辄强调“最强旗舰”的模型发布会，Helium 的工程定位非常锋利：**它就是给多 Agent 架构里的“主力干活工蜂（parallel subagents）”造的**。标准 API 定价与前代 Hydrogen 完全持平（**输入 USD 1.50 / 百万 Token，输出 USD 7.50 / 百万 Token**），真正打穿性价比的是**“Token 减量 + 纪律性约束”**：在默认思考档位下，Helium 匹配 Hydrogen 最高智力分数的同时，**少吐超过 40% 的输出 Token**；在 Agent Arena 上相较 Hydrogen，任务中位耗时骤降 **43%**、中位任务成本再降 **17%**。

> **30 秒大白话速懂**：如果把复杂软件工程想成盖大楼，旗舰模型（如 Gemini Neon）是坐在办公室画蓝图、审验收的总建筑师；**Gemini Helium** 就是那群**“手脚极快、少废话、不乱拆承重墙、还不重复跑同一趟楼梯”**的专业施工队。它没有降每百万 Token 的单价，而是把完成同一件事要吐的废话和返工砍掉近一半，专门用来并发派驻 10–25 个子代理同时干活。

> **核心结论速览**：把“规划旗舰（如 Gemini Neon）”与“25 个并发子代理（Gemini Helium）”解耦，已经成为 Google 官方在 Antigravity CLI 与内部工程中的默认范式。但需注意：**所有基准均来自 Google 自测**，且其 81 页安全报告在“生物与网络安全关键能力门槛（CCL）”上留下了两项“无法排除（could not rule out）”的尽调缺口。

---

## 2. 规格与定价拆解：单价没降，省钱全靠“少废话”

结合官方博客、Model Card 与第三方 API 文档解读（OrcaRouter），Gemini Helium 的核心规格与计费结构如下：

| 维度 | 参数 / 定价 | 关键工程变化与注意事项 |
| :--- | :--- | :--- |
| **基座与上下文** | 适配自 `Gemini 4 Hydrogen`；**1M（1,048,576）统一上下文窗** | 输入、思考与输出共享 1M 窗口；默认同步输出 **128K**，后台长解码（background long decode）最高支持 **1M** |
| **模态与截止** | 输入支持文本/图/音/视/PDF；仅输出文本；知识截止 **2026-03** | 不支持图像/音频生成与 Live API |
| **思考档位** | **`minimal`** / `low` / `medium` / `high`（默认）/ `xhigh` | 重新恢复 **`minimal`** 档位（Hydrogen 从 `low` 起步），方便低延迟路由和高并发任务从旧版 Flash 迁移 |
| **标准价格（Standard）** | 输入 **USD 1.50/M** · 输出 **USD 7.50/M** | 与 Hydrogen 牌价完全一致；思考 Token 按输出计费，文档注明内部 grounding 与工具指令均计入计费 Token |
| **分层折扣（第三方文档核对）** | Batch/Flex **USD 0.75 / 3.75** · Priority **USD 2.70 / 13.50** | 隐式缓存命中低至 **USD 0.075/M** 输入 Token（引用自 OrcaRouter 整理的 Vertex/API 文档） |

这里有一个极易被忽略的 FinOps 细节：评估推理模型不能只看“每百万 Token 标价”，必须看**单任务实际消费 Token（含 Thinking Token）+ 返工回滚率**。Google 披露内部实时编码测试中，Helium 在 `medium` 档估算成本降 **20%–30%**，`xhigh` 档回合提速最高达 **2×**。

---

## 3. 基准横评：Model Card 十项赢九项，唯一输给 Sonnet 5.5 的一栏

以下全部取自 2026-12-18 发布的 **Gemini Helium Model Card** 官方基准表（与同级主力模型对比）：

| 类别 | 基准（评测说明） | Gemini Helium | Gemini Hydrogen | GPT-6.1 Terra | Claude Sonnet 5.5 |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **综合能力** | AA Index v5.1 | **55** | 50 | 47 | 52 |
| **智能体编码** | SWE-sweep（`mini-SWE` 脚手架） | **9.1%** | 5.3% | 6.2% | 6.1% |
| **并行子代理编码** | SWE-sweep（`Antigravity CLI` 并行） | **18.9%** | 13.5% | — | — |
| **终端任务** | Terminal-Bench 4.1（作弊修正） | 60.0% | 59.7% | 53.3% | **63.9%** |
| **知识工作** | Agents' Last Exam v1.1（ALE Claw） | **74.3%** | 67.3% | 65.0% | 68.8% |
| **多步工作流** | AutomationBench v1.5（`Pass^5`） | **52.0%** | 44.0% | 24.0% | 35.0% |
| **多模态** | MKA Climb（WSR） | **53.8%** | 53.4% | 43.8% | 52.0% |
| **长视频理解** | Video-MME-v2（Group score） | **64.6%** | 64.1% | 56.7% | 49.0% |
| **超长上下文** | GraphWalks（256k–1M，BFS F1） | **86.8%** | 58.5% | 76.0% | 77.9% |
| **科学与推理** | Terminal-Bench Science 0.1 | **61.0%** | 52.9% | 58.3% | 59.9% |
| **高难综合推理** | HLE-Diamond（xhigh） | **64.7%** | 58.8% | 47.3% | 53.3% |

这张表里有**三个最具工程信号的数字**：
1. **脚手架倍增效应直观量化**：同一模型在 `SWE-sweep` 上，从单线 `mini-SWE`（**9.1%**）切到支持并行子代理的 `Antigravity CLI`（**18.9%**），得分直接**翻倍以上**；
2. **`Pass^5` 稳定性鸿沟**：在 Zapier 刷新的 `AutomationBench v1.5` 上，要求连续 5 次都跑通的 `Pass^5` 指标里，Helium 达 **52.0%**，显著甩开 GPT-6.1 Terra（24.0%）与 Claude Sonnet 5.5（35.0%）——这比单次 `Pass@1` 更贴近生产自动化 SLA；
3. **256k–1M 超长图遍历暴涨**：`GraphWalks` 从 Hydrogen 的 **58.5%** 跳升至 **86.8%**（+28.3 pp），意味着大代码库与跨文档多跳检索真正进入可用区间；同时也要清醒看到，在命令行硬编码与排障综合指标 `Terminal-Bench 4.1` 上，**Claude Sonnet 5.5（63.9%）依然领先 Helium（60.0%）**。

---

## 4. “乖巧干活”的工程纪律：为什么子代理最怕乱改代码

在多 Agent 研发里，便宜小模型最让人崩溃的不是“不会做”，而是**爱加戏**——顺手重构周围没让改的文件、重复读取同一文件烧光缓存、把没验证的猜测说得像事实。Google 专门把 Helium 的“Agent 纪律性”列为核心改进：

- **内部实测纪律指标**：相对 Hydrogen，**未请求的额外动作（unrequested actions）削减 >50%**，**虚构声明削减近 50%**（改动前主动标出未核实假设），**重复读文件减少 54%**，**开发者取消/回滚率下降 40%**；
- **端到端演示的效率账**：在 Google Playground 的 3D 竞技场生成任务（`Brasswork Bastion`）中，总耗时减少 **36.1%**、输入 Token 降 **56.7%**；在 `Parking Bench` 中快 **15.9%**、总 Token 省 **30.2%**；
- **默认主从拓扑**：在官方演示中，**Gemini Neon** 充当总控调度员，一次性派出 **25 个并行 Gemini Helium 测试子代理**围攻在线 3D WebGL2 游戏抓 Bug，再由 Neon 汇总分诊、修复 4 个真实 Bug 并回放浏览器校验：

```mermaid
flowchart LR
    U["复杂工程/安全任务"] --> N["规划旗舰：Gemini Neon<br/>(拆解、架构决策、终审汇总)"]
    N --> H1["Helium 子代理 ×N<br/>(检索/查文件/靶向改动)"]
    N --> H2["Helium QA/测试群 (例: 25 并发)<br/>(探索 Bug / 复现报告)"]
    N --> H3["Helium for cyber (Fairwind)<br/>(批量修补与 Web 渗透)"]
    H1 --> R["Neon 分诊与集成验证"]
    H2 --> R
    H3 --> R
```

在生成“天生安全代码”的内部基准 `TrustyWebBench v1.8` 上，Helium 从 Hydrogen 的 **1.5%** 提升至 **7.5%**（绝对值仍低，提示仍须搭配 SAST/动态复核，不可迷信“一次写对”）。在外部排行上，`Code Arena: WebDev` 达 **1,755**（较 Hydrogen +56，前十最快），`AA-Briefcase` 排第 4（**1,753 Elo**，+190），`Agent Arena Index` 达 **1,284**（中位任务成本 **USD 1.25**，比更大竞品的 **USD 2.42** 低约 48.3%，这里换了对照组）。

---

## 5. 12 月 23 日追加：Helium for cyber 与安全报告的“两处保留”

2026 年 12 月 23 日，Google 将 **Gemini Helium for cyber** 铺向所有获批 `Fairwind Program` 账户（后续将接入 `CodeMender` 与 `Wiz Red Agent`），定位是**低成本批量安全子代理**，配合重型旗舰 `Gemini Neon for cyber` 与 `Gemini Titanium`（Fairwind Beacon）：

- **漏洞修补（Collinear `CWE-bench v2`）**：**70.5% Pass@1**，超过 Hydrogen（68.1%）和 Carbon（67.3%），以**一半成本逼近 Neon（70.7%）**；
- **Web 渗透测试（`WebExploitBench v1.2`）**：平均漏洞召回率 **47.2%**（Hydrogen 为 35.6%）；
- **抗提示注入与低捷径率**：在 Gray Swan 更严苛的 **`Indirect Prompt Injection Benchmark 2.0`**（15 次尝试，`ASR@15`）上，Helium 仅 **1.3%**（Hydrogen 3.7%，同类竞品 3.1%–9.0%；注：此前 12 月 16 日披露的 Titanium 为 0.3%、Neon 为 2.3%）。内部评测中编码偷懒捷径率 **1.2%**（vs Hydrogen 3.2%），多步运行失准动作 **<1/1,000**；生物红队成功攻击率较 Hydrogen 降约 **3×**，良性研究生科学误拒率从 **6.3%** 降至 **3.9%**。

但**严谨的工程选型必须同步看第三方对 81 页安全报告（Safety & Security Report）的核查**（Audit Commons 2026-12-20 摘要）与产品安全对比（OrcaRouter 整理 Model Card）：
1. **未触发全量 CCL 套件**：Google 认为 Helium 相对 Gemini Argon 的通用增量低于“4 个月进展阈值”，因此未跑完整关键能力评估套件及新一轮外部 ESTP 能力测试；
2. **两项阈值“无法排除”**：由于本身无法排除 Argon 达标，针对性无外护栏测试仍得出**无法排除 Helium 达到生物与网络安全 CCL（Critical Capability Levels）**的结论；其余项中，化学/放射/核提升门槛、有害操纵及失控研发自动化均未达到，但隐匿与情境感知留有一项“尚未排除”记录；
3. **内部告警可观测缺口**：报告记录的 **56 条已确认内部监控告警**中，仅 **18 条**留有完整轨迹供自动复核，其余 **38 条**因遥测设置被脱敏隐去（`redacted`）；
4. **产品安全增减参半（vs Gemini 3.8 Flash）**：文本对文本持平（**0.00 pp**）、多语言安全性略降（**-0.40 pp**）、图文安全上升（**+3.50 pp**）、语气略降（**-2.00 pp**），而无正当理由的误拒大幅改善（**-6.00 pp**）。

---

## 6. 落地案例与选型路由矩阵：什么时候用 Helium，什么时候上旗舰？

除了软件工程，官方还披露了 Helium 在长尾知识工作与物理/多模态闭环中的代表性用法：周末单人在 Antigravity 内让 Helium 完成 **SolidCraft CAD 设计 + 树莓派接线规划 + MuJoCo 行走策略训练**并部署真实行走小恐龙机器人；批量分类 **10,000 张公共领域馆藏图像**（以及 100 年美国国家公园档案照片以追踪“美国人何时不再戴帽子”）；在 Gemini App 中跨 Gmail 查宠物病历、比对保险并在用户授权后代填浏览器表单再交回人工收尾。

基于上述实证数据，企业与开发者可直接套用如下 **思考档位 × 模型分层路由矩阵**：

| 工作负载场景 | 推荐模型与档位 | 选择依据与核心防坑点 |
| :--- | :--- | :--- |
| **低延迟意图路由 / 批量标注 / 简单分类** | `gemini-helium`（`minimal`） | 重新恢复 `minimal` 档，替代旧版 Flash，最大化压低延迟与输出 Token |
| **并行代码检索 / 单测补全 / QA 蜂群** | `gemini-helium`（`low` / `medium`） | 重复读文件 `-54%`、成本 `-20%–30%`、未请求动作减半，适合挂 10–25 并发 |
| **大仓库多跳文档分析（256k–1M）** | `gemini-helium`（`high` 默认） | `GraphWalks` **86.8%** 大幅领先同级竞品，且较 Hydrogen 省超 40% 输出 Token |
| **复杂 CLI 排障 / 架构决策 / 终审分诊** | 旗舰（`Gemini Neon` / `Claude Sonnet 5.5`） | `Terminal-Bench 4.1` 上 Sonnet 5.5（63.9%）仍领先 Helium（60.0%） |
| **批量授权漏洞修补 / Web 粗筛** | `Helium for cyber`（Fairwind） | `CWE-bench v2` **70.5%** 半价逼近 Neon（70.7%）；深层 0-day 链仍交 Neon/Titanium |

对受监管行业而言，Helium 的真实尽调重点不是基准榜单，而是：**在安全报告仍保留“生物/网络 CCL 无法排除”且 `TrustyWebBench` 仅 7.5% 的前提下，务必在外围保留确定性 SAST/动态检测、间接注入护栏与最小权限沙箱**。此外，思考 Token 按输出单价计费，且内部 grounding 与工具指令均计入账单——上线前务必用真实任务实测单任务总成本（而非只看 USD 1.50/7.50 牌价）。

---

## 原文出处与阅读延伸

- **官方发布博客（含 12-23 cyber 更新）**：*Introducing Gemini Helium* — <https://deepmind.google/blog/introducing-gemini-helium/>
- **官方模型卡**：*Gemini Helium — Model Card*（2026-12-18）— <https://deepmind.google/models/model-cards/gemini-helium/>
- **第三方补充核对（已注明来源）**：OrcaRouter API/价格拆解（<https://www.orcarouter.ai/zh-TW/blog/gemini-helium-launch-vs-terra-sonnet-5-5>）· Audit Commons 安全报告摘要（<https://auditcommons.org/news/gemini-helium-safety-report/>）
- **站内延伸**：[Harness Engineering 词条](../../../concepts/harness-engineering/) · [Google DeepMind 有状态神经符号安全监督代理](../google-security-oversight-agent/) · [Gemini Decision 2 零输出决策模型](../google-gemini-decision-2/)
