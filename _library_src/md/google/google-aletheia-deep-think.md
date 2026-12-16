## 1. 背景：从竞赛金牌迈向专业科学研究

2025 年夏天，Google DeepMind 推出的高级版 **Gemini Deep Think** 在国际数学奥林匹克（IMO）上达到金牌标准；随后在 2025 年 9 月，更新版本又在国际大学生程序设计竞赛（ICPC）全球总决赛中取得同等金牌级水准。这些里程碑证明了大模型已经能够攻克为顶尖学生设计的封闭式竞赛难题。

然而，真正的科学前沿远比竞赛残酷。2026 年 2 月 11 日，Google DeepMind 与 Google Research 负责人 **Thang Luong** 与 **Vahab Mirrokni** 联合发文，正式公布了两篇跨学科重磅论文的成果——第一篇聚焦纯粹数学研究（*Towards Autonomous Mathematics Research*，推出数学研究智能体 **Aletheia**），第二篇聚焦理论计算机科学与物理学协作（*Accelerating Scientific Research with Gemini: Case Studies and Common Techniques*）。文章系统展示了在人类数学家、物理学家和计算机科学家的指导下，Gemini Deep Think 如何跨越“奥赛解题”与“前沿原创科研”之间的鸿沟。

---

## 2. 纯粹数学前沿：Aletheia 数学研究智能体

与 IMO 竞赛题不同，研究级纯粹数学没有现成的封闭题面和标准套路，需要从浩如烟海的专业文献中调用前沿工具；而基础模型在高度冷门的前沿领域极易因训练数据稀缺而陷入肤浅理解、编造引文（spurious citations）和逻辑幻觉。

### 2.1 三子智能体闭环与自然语言端到端验证

为此，DeepMind 基于 Gemini Deep Think 构建了内部代号为 **Aletheia** 的数学研究智能体。与此前依赖 Lean 等形式化证明语言的 AlphaGeometry 和 AlphaProof 不同，**Aletheia 全程在自然语言下端到端运作**，由三个协同循环的子智能体构成：

```text
                +-------------------+
                |   研究级数学问题   |
                +---------+---------+
                          |
                          v
                +-------------------+
                |     Generator     | <---+
                |  (生成候选证明)    |     |
                +---------+---------+     |
                          |               | 未通过且未达步数上限
                          v               |
                +-------------------+     |     +-------------------+
                |  Natural Language | ----+---> |      Reviser      |
                |     Verifier      |           | (结合缺陷修订证明) |
                | (检索+审查缺陷)    |           +-------------------+
                +---------+---------+
                          |
           +--------------+--------------+
           | 通过验证                     | 超出预算/无法解决
           v                             v
  +------------------+         +-------------------+
  | 输出高质量候选解  |         | 主动承认失败/弃权  |
  +------------------+         +-------------------+
```

Aletheia 的三项关键工程设计决定了其科研实用性：
1. **自然语言验证器（Natural Language Verifier）**：专门负责挑刺、识别候选证明中的逻辑跳跃与计算瑕疵，驱动 Generator → Verifier → Reviser 持续迭代。
2. **主动承认失败（Admitting Failure）**：当超出预设迭代上限仍无法通过验证器审查时，Aletheia 会坦诚承认“解不出来”，而非硬凑一段似是而非的“假证明”。**由于人类专家的审稿带宽极其宝贵，这种“宁缺毋滥”的弃权机制极大提升了人机协作效率。**
3. **联网工具增强文献导航**：接入 Google Search 与网页浏览工具，在综合已发表文献时交叉核对定理条件与出处，有效遏制伪造引用和细节计算错误。

### 2.2 推理时缩放律跨过奥赛、延伸至博士级数学

博客与配套论文展示了推理时算力缩放（Inference-Time Compute Scaling）在两大由人类专家人工批改的高难基准上的表现：
- **IMO-ProofBench Advanced（奥赛证明级）**：自 2025 年 7 月 IMO 金牌版之后，2026 年 1 月版 Deep Think 随着推理算力增加得分攀升至 **90%**；而叠加了生成-验证-修订循环的 **Aletheia** 在同等甚至**更低的推理算力预算**下，进一步跃升至 **93%**（无工具调用；配套论文后续披露基于 2026 年 2 月 Gemini 3 基座可达 **95%**，在返回解答的 29/30 题上条件准确率高达 **96%**）。
- **FutureMath Basic（博士级专业习题）**：推理时缩放律同样成立，Aletheia 在各算力档位均全面领先同基座的裸 Deep Think。更值得注意的是，Aletheia 主动对超过 40% 的题目选择“承认无法解决”（仅对不到 60% 的题目返回解答），而在其提交的解答子集上，**条件准确率超过 82%**——用覆盖率换取了极高的科研可信度。

### 2.3 不同自主程度下的研究级数学突破

Aletheia 已在真实研究级数学中产出多项成果，并横跨不同自主程度：
- **可靠的全自主研究（Autonomous Research）**：AI 在**无人类干预**的情况下独立产出了一篇研究论文（`Feng26`），计算了算术几何中被称为 **eigenweights** 的特定结构常数。
- **AI 引导的人机协作（AI-Guided Collaboration）**：在 `LeeSeo26` 论文中，人类研究者与 Aletheia 深度协作，证明了相互作用粒子系统中的独立集（independent sets）新界限。
- **大规模半自主 Erdős 猜想评估**：在 `Feng et al., 2026b` 中，对 Thomas Bloom 维护的 **Erdős Conjectures 数据库中 700 道公开未解问题**开展了系统半自主评测，**自主解决了其中 4 道开放问题**。其中在 **Erdős-1051** 上，模型不仅自主给出解答，还启发合作团队将其推广为正式研究论文 `BKKKZ26`。
- **中间命题贡献**：Aletheia 还在另外两篇前沿论文（`FYZ26` 与 `ACGKMP26`）中贡献了关键中间命题（intermediate propositions）。

### 2.4 负责任的科研透明度：AI 辅助数学分级分类法与交互卡

为了避免媒体炒作“AI 解决世纪难题”引发数学界反感，DeepMind 与陶哲轩（Terence Tao）、Thomas Bloom、Ravi Vakil 等数十位数学家深入讨论后，提出了一套**按科学重要性（Significance）与 AI 自主贡献度（Autonomy）双维标注的分类框架**，并配套提出 **“Human-AI Interaction Card（人机交互卡）”** 及全量 Prompt 与模型输出公开机制：

| 重要性级别 | 定义说明 | DeepMind 当前声明状态 |
| :--- | :--- | :--- |
| **Level 0** | 微不足道的新意（Negligible Novelty，如部分技术性清理的 Erdős 题） | 有对应公开透明记录 |
| **Level 1** | 具备一定独立价值的小型进展 | 有对应结果 |
| **Level 2** | **达到可发表质量（Publishable Quality）**（如 `FYZ26`、`LeeSeo26` 等） | **已投稿至权威同行评审期刊** |
| **Level 3** | **重大突破（Major Advance）** | **明确声明目前尚无（0 项）** |
| **Level 4** | **里程碑式颠覆（Landmark Breakthrough）** | **明确声明目前尚无（0 项）** |

> **审慎克制的学术标杆**：DeepMind 明确划定红线——当前成果最高处于 Level 2（可发表级研究），不宣称任何 Level 3 或 Level 4 级颠覆性突破，并将全部 Prompt 与原始对话轨迹开源供学界核验。

---

## 3. 拓展至理论计算机科学与物理学：18 项科研攻坚与协作方法论

由 **David P. Woodruff**、**Vahab Mirrokni** 等人与外部高校专家合作完成的第二篇论文（*Accelerating Scientific Research with Gemini: Case Studies and Common Techniques*），将这套智能体推理范式推广到了算法、机器学习理论、组合优化、信息论、经济学与理论物理，并在 **18 个长期卡壳的专业研究问题**上取得实质突破（此前该团队还已将高级版 Gemini Deep Think 部署用于辅助 **STOC'26** 顶会理论计算机论文审稿）。

### 3.1 人机科研协作的“配方（Recipes）”

论文系统提炼了可复制的高级科研协作工作流：
- **“导师模式（Advisor Model）”与“Vibe-Proving”循环**：人类科学家扮演博士生导师，提供直觉方向、拆解引理并提出批判，引导 AI 在多轮迭代的 **Vibe-Proving** 循环中探索庞大解空间、验证直觉并打磨严谨证明。
- **平衡提示（Balanced Prompting）**：为防止模型迎合人类假设产生确认偏差（confirmation bias），刻意要求模型**同时尝试“证明该命题”与“构造反例推翻该命题”**。
- **代码辅助验证（Code-Assisted Verification）**：在推导组合不等式或复杂解析解时，让模型编写验证脚本进行数值检验或小规模穷举搜索，将网络层广度探索漏斗式收束为经过自动化与人类双重检验的严谨定理。

### 3.2 五大跨学科代表性突破案例

| 领域 | 论文对应章节 | 长期瓶颈 | Gemini Deep Think 的破局机制 |
| :--- | :--- | :--- | :--- |
| **图论与组合算法** | §4.1, §4.2 | **Max-Cut（最大割）** 与高维 **Steiner Tree（斯坦纳树）** 等经典离散网络难题进展缓慢 | **跨领域借用连续数学重器**：跳出离散思维定式，引入毫不相干的连续数学定理——包括 **Kirszbraun 定理**、**测度论（Measure Theory）** 与 **Stone-Weierstrass 定理**——成功打破僵局 |
| **在线子模优化** | §3.1 | 2015 年一篇理论论文提出看似显然的数据流猜想：“复制一个到达元素总比直接移动原元素价值更低”，学界苦证十年无果 | **反直觉反例证伪**：构造出一个极其精巧的**三元素组合反例（three-item combinatorial counterexample）**，严谨证明了延续十年的学界直觉实际上是错的 |
| **机器学习优化** | §8.3 | 去噪训练通常需手工调参设置数学惩罚项；研究者发明了自动去噪新技术，却无法从数学上解释其为何有效 | **发现隐式自适应机制**：解析方程组并证明，该方法在运行中实质上**暗中动态生成了一种“自适应惩罚项（adaptive penalty）”** |
| **AI 经济机制设计** | §8.4 | 近期针对 AI 生成 Token 拍卖的“显示原理（Revelation Principle）”仅在出价限于有理数时成立，推广到连续实数域即导致原证明崩塌 | **引入高级拓扑与序理论**：运用拓扑学与序理论（order theory）将定理严谨推广至连续实数空间，适配真实世界的连续拍卖动态 |
| **理论物理（宇宙弦）** | §6.1 | 计算宇宙弦（cosmic strings）引力辐射时，涉及含“奇点（singularities）”的棘手积分，难以求得解析解 | **特殊函数闭式化简**：发现利用 **Gegenbauer 多项式** 可以自然吸收积分奇点，将原本的无穷级数坍缩为一个**闭式有限和（closed-form, finite sum）** |

在学术发表路径上，鉴于计算机科学以顶会为主的快节奏生态，论文按学术去向而非死板等级归类：这 18 项成果中**约一半瞄准顶级会议（含 1 篇已被 ICLR '26 录用）**，其余大部分将整理为期刊投稿；此外即便只是帮学界纠偏（如 §3.2 发现已有文献错误、§3.1 证伪十年旧猜想），也凸显了 AI 作为高水平科研协作者的独特价值。

---

## 4. 人机科研协作的范式演进与边界反思

从整篇文章与两篇配套论文的机制拆解中，可以提炼出三个对 AI 科研与工程界极具启发性的判断：

1. **跨学科联想成为大模型最具差异化的“超能力”**：人类专家往往深耕单一子领域，难以瞬间联想到 Kirszbraun 定理或 Gegenbauer 多项式在陌生赛道中的结构同构性；而基础模型凭借全学科预训练知识面加上 Deep Think 的长程检索推理，恰恰最擅长扮演“跨界桥梁”。
2. **自然语言验证器 + 主动弃权是科研 Agent 落地的分水岭**：过去形式化语言（如 Lean）转化成本极高，覆盖不了绝大多数前沿科研；而纯自然语言模型又饱受幻觉之苦。Aletheia 证明“独立自然语言验证子智能体 + 联网文献核查 + 超过预算主动承认失败”能够以更低推理成本大幅抬升条件准确率。
3. **当前边界依然清晰**：无论 Aletheia 还是 CS/物理协作案例，核心定位仍是人类智力的**“力量倍增器（force multiplier）”**——人类把握问题品味、研究议程与终审把关，AI 承接广度试错、反例搜寻、跨界工具检索与初稿严谨化。离真正独立提出范式级新理论（Level 3–4），仍有漫长距离。

---

## 原文出处与阅读延伸

- **原文标题**：*Accelerating Mathematical and Scientific Discovery with Gemini Deep Think*
- **发布时间**：2026 年 2 月 11 日
- **作者与团队**：Thang Luong, Vahab Mirrokni（Google DeepMind & Google Research；配套论文一《*Towards Autonomous Mathematics Research*》领衔作者 Tony Feng 等；配套论文二《*Accelerating Scientific Research with Gemini: Case Studies and Common Techniques*》领衔作者 David P. Woodruff 等）
- **原文直链**：<https://deepmind.google/blog/accelerating-mathematical-and-scientific-discovery-with-gemini-deep-think/>（Aletheia 论文与全部 Prompt/输出存档：<https://arxiv.org/abs/2602.10177>）
