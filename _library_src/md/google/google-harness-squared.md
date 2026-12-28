## 1. 引言：开放世界 Harness 递归自改进面临的“两堵高墙”

> **30 秒大白话速懂**　同一套改进方案在三场考试里各自拿到的最好增幅，可能来自不同选手。选模型时应沿着同一行核对基线和步数，避免拼出不存在的最佳配置。

在 `Agent = Model + Harness` 的现代范式下，即便底层大语言模型权重完全冻结，外围执行脚手架（Harness——包括提示词、护栏、记忆、技能、工具指南、确定性脚本、子智能体与中间件）的优劣也足以决定任务成败。当 Agent 从封闭的代码仓库迈向多文件财务对账、复杂办公交付与高风险法律审查等**开放世界（open-world）**任务流时，靠工程师手工针对每个新场景微调 Harness 早已难以为继，由此催生了 **Harness 递归自改进（Recursive Self-Improvement, RSI）** 赛道。

然而，Google Cloud AI Research 与西北大学团队（Ruiyao Xu、Yanfei Chen、Zhongying CuiZhu、Bhavana Dalvi Mishra、Yifei Ming、Han Yu、Rujun Han、Chen-Yu Lee、Tomas Pfister）在论文开篇一针见血地指出，现有 Harness RSI 方法一走出封闭测试集就会撞上两堵紧耦合的高墙：
1. **测试时缺乏真值验证器（No Ground-Truth Verifiers）**：离线搜索法（如 Meta-Harness）依赖固定训练集与单元测试产出单一静态 Harness，一旦遭遇开放世界分布偏移立刻退化；而在线盲目编辑 Harness 则更加危险（实验显示无库直接盲改甚至会把 WorkBuddy-Bench Code 分数从 73.4 拉垮至 63.2）。
2. **任务专属 RSI 无法跨任务泛化（Task-Specific RSI Fails to Generalize）**：无状态测试时缩放法（如 Harness Scaling）每做完一题就把经验丢弃，反复踩同一个坑；而直接把上一题改好的执行 Harness 继承给下一题的做法，又会让针对单题打的补丁沦为干扰后续任务的噪声。

由此，论文提出了核心科学问题：**递归自改进能否同时改进“当前任务的执行 Harness”，以及“改进未来 Harness 的能力本身”？** 答案正是 **Harness²**（论文标题作 Harness²，代码与主页见 `github.com/google-research/harness2`）。

---

## 2. Harness² 架构设计：双层耦合递归（Two-Level Recursion）

### 2.1 递归智能体脚手架化定义与 8 大可编辑文件组件（§2.1）

对于冻结权重的基座模型 $\mathcal{M}$，执行脚手架 $\mathcal{H} = (c^1, \dots, c^K)$ 与其组合形成智能体 $\mathcal{A}(\cdot; \mathcal{M}, \mathcal{H})$。Harness² 在 AHE 的文件级解耦基础上扩展为 **$K = 8$ 个以文件形式挂载的可编辑组件**，天然兼容 OpenCode 与 Codex 等主流运行时：

| 类别与 Token 开销 | 组件名称 | 运行时角色与触发方式 |
| :--- | :--- | :--- |
| **常驻上下文层**（每次调用均注入） | `C1` System Prompt、`C2` Guardrails、`C3` Memory、`C4` Tool Guidance | 定义顶层角色流程、硬性安全/格式约束、领域事实与工具使用手册 |
| **按需加载层**（零闲置 Token 税） | `C5` Subagents、`C6` Skills（`skills/<name>/SKILL.md`）、`C7` Scripts | 独立上下文窗口子智能体、按需调用的领域 SOP 技能包、通过 Bash 执行的确定性脚本 |
| **运行时拦截层**（硬钩子） | `C8` Middleware Plugin | 嵌入工具调用主循环的中间件插件 |

Harness² 正式定义了 **Recursive Agent Harnessing（递归脚手架化）** 的双层解耦思想——把**“执行脚手架（Execution Harness $\mathcal{H}$）”**与**“持续改进脚手架（Improvement Harness $\mathcal{R}_t$）”**彻底拆开：
- 形象地说，不再试图把所有规则硬塞进一把臃肿冲突的“瑞士军刀”，而是培养一位**“工匠 + 经过验证的工具墙（Improvement Library）”**。
- **每当新任务 $q_t$ 到来，执行脚手架一律重置为干净的公共基线 $\mathcal{H}_0$**，绝不盲目继承上一题的定制补丁；但在改进当前任务时，由持续进化的改进脚手架 $\mathcal{R}_t$ 指导复用与适配。

### 2.2 任务级递归（Task-Level Recursion）：无真值下的对比式 Propose–Probe–Compose（§2.2）

为解决开放世界没有 Ground-Truth 评分器的死局，Harness² 提出单步对比改进算子 $\Phi$：

```text
(H', e', xi) = Phi(q_t, H, E; R_t)
```

其中 $e = (\tau, y)$ 为包含完整执行轨迹 $\tau$ 与最终交付物 $y$ 的执行记录，$\mathcal{E}$ 为当前任务的局部历史，$\xi$ 为本步全部证据与决策记录。单步 $\Phi$ 包含三个严密阶段：
1. **Propose（双视角定向提议）**：先运行当前 Harness 获取基准参考轨迹 $e^0 \sim \mathcal{A}(q_t; \mathcal{M}, \mathcal{H})$（它不告诉你答案对错，但充分暴露了执行瓶颈）。随后结合 $\mathcal{R}_t$ 经验库，分别由两个限定作用域的编辑器提出两个可执行候选 Harness：
   - **Invariant Candidate（跨领域不变候选）**：专攻通用智能体缺陷（如规划失误、工具调用失败、上下文管理混乱、委派不当）；
   - **Domain-Specific Candidate（领域专属候选）**：专攻当前任务特有的领域知识、业务规程与环境约束。
2. **Probe（受控对比探测）**：在完全相同的模型与环境配置下实际运行两个候选 Harness。将它们的轨迹与交付物与参考执行 $e^0$ 进行**行为对比（behavioral contrast）**，获得第一手实证证据：某项改动究竟缓解了目标缺陷、毫无作用，还是引入了新退化？
3. **Compose（证据驱动选择性合成）**：合成器同时审阅参考执行、两个候选 Harness 的文件 diff 及探测轨迹，**强制每一条采纳决定都锚定具体观察证据**——可以融合两者互补改动、修正冲突编辑、只选其一，或保守维持原状，随后执行合成出的继任脚手架 $\mathcal{H}'$ 产出 $e'$。

在此基础上，Harness² 通过预算超参 $k$ 支持两种可扩展的任务级递归拓扑：
- **并行递归（Parallel Recursion）**：收集 $k$ 次参考执行 $\mathcal{B}$，并行提议并探测 $k$ 个不变候选与 $k$ 个领域候选组成证据池 $\mathcal{P}$，再由 $k$ 个独立合成会话基于全池证据并行合成继任脚手架 $\mathcal{H}'_1, \dots, \mathcal{H}'_k$ 并执行（宽探索，易并发）。
- **串行递归（Sequential Recursion）**：从 $\mathcal{H}^{(0)}=\mathcal{H}_0$ 出发，串联 $k$ 步对比改进 $(\mathcal{H}^{(r)}, e^{(r)}, \xi^{(r)}) = \Phi(q_t, \mathcal{H}^{(r-1)}, \mathcal{E}^{(r-1)}; \mathcal{R}_t)$，每步基于前序累积证据迭代修正。
- **盲选终审（Final Selection）**：当 $k > 1$ 时，一个智能体选择器在不看来源 Harness 身份的前提下，将匿名化后的交付物与原始任务需求及源材料比对，择优交付对应结果并记其脚手架为采纳版 $\mathcal{H}_t^\star$。

### 2.3 脚手架化级递归（Harnessing-Level Recursion）：沉淀“改进的技艺”（§2.3）

任务交付后，Harness² 才启动第二层递归，更新持续改进脚手架 $\mathcal{R}_t$：

```text
R_{t+1} = Update(R_t, H_t*, D_t)
```

1. **反思改进全过程（Reflect）**：审查包含参考执行、候选探测、合成决策与最终选定结果的完整记录 $\mathcal{D}_t$，提炼“什么改动在什么条件下解决了哪类缺陷、产生了什么副作用”。**硬性准入门槛：只有得到探测行为对比实证支持的教训才允许保留**，仅凭交付物被选中不足以证明可迁移性。
2. **更新改进库（Harness Improvement Library）**：每条入库资产由**可执行 Harness 文件** + **`EXPERIENCE.md`（适用场景、教训与支撑证据）** 构成，并维护轻量索引供后续任务按需检索；证据不足时宁可不入库。
3. **安全复用**：下一题从干净的 $\mathcal{H}_0$ 起步，但 Propose、Probe 与 Compose 均可查阅演化后的 $\mathcal{R}_{t+1}$，选择性复用或改编库中久经考验的组件，实现越用越精明且绝不互相污染。

---

## 3. 实验设置与主结果：弱模型配 Harness² 反超强模型基线

### 3.1 评测基准、基线与配置（§3.1）

团队在三大高难度真实专业基准上全面评测（每个配置打乱任务顺序跑 3 轮取均值与标准差，并同步汇报执行步数 `#Steps`）：
- **WorkBuddy-Bench**：覆盖 Code、Web、Office 三大办公交付领域；
- **JobBench**：长程端到端真实职业工作流任务；
- **LAB（Harvey's Legal Agent Benchmark）**：高风险法律实务基准，采用按标准逐条通过率 `Partial`。

冻结执行器选用 **Gemini 3.5 Flash** 与 **GLM-5**，分别运行在开源基线脚手架 **OpenCode** 与 **Codex** 上（共 4 种“模型 × 初始脚手架”组合）；默认编辑器为运行在 OpenCode 上的 **Claude Opus 4.8**；对比基线包括原版 Base Harness、检索策略记忆库 **ReasoningBank**、离线在训练集优化代码后冻结部署的 **Meta-Harness**，以及无跨任务状态的单题在线修改法 **Harness Scaling**。

### 3.2 主实验结果详表（§3.2，Table 1 & Table 2）

**表 1：WorkBuddy-Bench 三领域与宏平均得分（Harness² 为单步 $k=1$；`+ Rec.` 为 $k=5$ 并行递归增量）**

| 执行模型 | 初始脚手架 / 方法 | Code | Web | Office | **Avg. 均值** | Avg. `#Steps` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Gemini 3.5 Flash** | OpenCode (Base) | 73.4 | 69.9 | 74.0 | 72.4 | 25.4 |
| | ReasoningBank | 72.6 | 70.7 | 76.8 | 73.4 | 24.9 |
| | Meta-Harness†（离线训练） | 75.5 | 75.1 | 78.6 | 76.4 | 28.8 |
| | Harness Scaling | 74.0 | 74.0 | 77.9 | 75.3 | 22.3 |
| | **Harness² ($k=1$)** | **76.5** | **76.4** | **79.5** | **77.5** | **21.9** |
| | **+ Parallel Rec. ($k=5$)** | **+4.3 (80.8)** | **+1.9 (78.3)** | **+3.9 (83.4)** | **+3.3 (80.8)** | -0.8 |
| **Gemini 3.5 Flash** | Codex (Base) | 74.0 | 72.5 | 77.0 | 74.5 | 28.3 |
| | Meta-Harness† | 74.6 | 67.8 | 77.6 | 73.3 | 28.6 |
| | **Harness² ($k=1$)** | **79.4** | **74.7** | **78.5** | **77.5** | **23.9** |
| | **+ Parallel Rec. ($k=5$)** | +1.6 | +2.6 | +4.3 | **+2.9 (80.4)** | -0.2 |
| **GLM-5** | OpenCode (Base) | 58.4 | 59.2 | 75.1 | 64.2 | 13.5 |
| | Meta-Harness† | 69.0 | 61.9 | 78.1 | 69.7 | 15.3 |
| | **Harness² ($k=1$)** | **77.1** | **69.1** | **80.8** | **75.7 (+11.5)** | 13.7 |
| | **+ Parallel Rec. ($k=5$)** | +4.8 | +5.3 | +1.7 | **+3.9 (79.6)** | -2.7 |
| **GLM-5** | Codex (Base) | 56.8 | 59.6 | 76.9 | 64.4 | 23.3 |
| | Meta-Harness† | 76.8 | 67.8 | 77.9 | 74.2 | 29.7 |
| | **Harness² ($k=1$)** | 74.9 | **70.0** | **81.1** | **75.3 (+10.9)** | **21.3** |
| | **+ Parallel Rec. ($k=5$)** | +2.3 | +3.3 | +3.2 | **+3.0 (78.3)** | -1.3 |

**表 2：JobBench 与 Harvey LAB（Partial 通过率）主结果**

| 执行模型 | 方法 | OpenCode JobBench | OpenCode LAB | Codex JobBench | Codex LAB |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Gemini 3.5 Flash** | Base Harness | 31.5 | 79.9 | 33.9 | 71.6 |
| | Meta-Harness† | 35.8 | 81.6 | 34.8 | **76.5** |
| | Harness Scaling | 32.9 | 78.9 | 33.6 | 67.9 |
| | **Harness² ($k=1$)** | **36.0 (+4.5)** | **81.9** | **35.3** | 75.6 |
| | **+ Parallel Rec. ($k=5$)** | **+3.0 (39.0)** | **+2.6 (84.5)** | **+4.2 (39.5)** | **+2.9 (78.5)** |
| **GLM-5** | Base Harness | 20.6 | 59.6 | 23.6 | 58.1 |
| | Meta-Harness† | 20.9 | 60.0 | 23.9 | 59.0 |
| | Harness Scaling | 19.3 | 67.8 | 17.5 | 63.7 |
| | **Harness² ($k=1$)** | **24.2 (+3.6)** | **71.4 (+11.8pp)** | **24.8** | **65.9 (+7.8pp)** |
| | **+ Parallel Rec. ($k=5$)** | **+4.2 (28.4)** | **+6.7 (78.1)** | **+3.1 (27.9)** | **+4.8 (70.7)** |

三大关键实验发现尤为震撼：
1. **分别比较各组配置与对应基线**：单步 Harness²（$k=1$）在全部 4 组配置、3 大基准上全线正收益（最高 WorkBuddy **+11.5**、JobBench **+4.5**、LAB **+11.8pp**），且多数情况下反而减少了最终执行步数 `#Steps`；反观 Harness Scaling 在 12 个组合中竟有 7 个倒退，ReasoningBank 在代码任务上最高暴跌 6.6 分。
2. **“好脚手架胜过强模型”实证**：在 WorkBuddy-Bench 上，仅一步 Harness² 就把较弱的 **GLM-5 推升至 75.7（OpenCode）和 75.3（Codex）**，直接反超了原版更强的 **Gemini 3.5 Flash 基线（72.4 与 74.5）**。
3. **并行递归进一步放大收益**：$k=5$ 并行递归在 $k=1$ 之上再度追加 WorkBuddy `+2.9~3.9`、JobBench `+3.0~4.2`、LAB `+2.6~6.7pp`。

---

## 4. 深度消融与机制剖析（§4 & Appendix E）

### 4.1 并行 vs. 串行缩放曲线与算力帕累托前沿

在 WB-code 与 WB-office 上从 $k=1$ 扩展至 $k=5$，Harness² 的并行与串行递归均呈**单调稳步上升**（并行递归在 Code 上从 76.5 升至 80.8，在 Office 上从 79.5 升至 83.4），且 **`k=2` 时的两种递归均已超越所有基线在 `k=5` 时的表现**；而 Harness Scaling 在 $k=2 \to 3$ 出现倒退。更重要的是，即便把提议、探测、合成与执行的**全部 Token 算力计入总账**，Harness² 在 $k=1$ 和 $k=5$ 均稳居 **Compute–Performance 经验帕累托前沿**——离线搜索的 Meta-Harness 甚至花费了比 Harness²（$k=5$）更多的总算力，得分却更低。

### 4.2 机制消融与组件消融：Skills 与 Scripts 远胜堆砌 Prompt

**表 3：三大核心机制消融（Gemini 3.5 Flash + OpenCode，$k=1$）**

| 消融配置 | WorkBuddy-Bench | 降幅 | JobBench | 降幅 |
| :--- | :---: | :---: | :---: | :---: |
| **完整 Harness²** | **77.5** | — | **36.0** | — |
| `w/o library`（不读写改进库） | 74.4 | **-3.1** | 34.2 | -1.8 |
| `w/o scoping`（移除不变/领域双视角，改用两个通用编辑器） | 74.6 | -2.9 | 32.3 | **-3.7** |
| `w/o composition`（跳过合成，仅二选一） | 75.9 | -1.6 | 34.1 | -1.9 |

三项设计缺一不可：去掉经验库在 WorkBuddy 上掉分最多（-3.1），去掉双视角编辑器在复杂长程 JobBench 上伤筋动骨（-3.7）。而在附录 E.1（Table 6，$k=5$）的**8 组件价值消融**中更浮现出一条极具工程指导意义的反直觉铁律：**移除按需调用的 `Skills (C6)` 造成全场最大暴跌（-5.3 分），而一次性移除全部常驻 Prompt 类组件（C1–C4）仅下降 -1.5 分**——这证明高杠杆的 Harness 演化应当优先沉淀结构化的按需技能（Skills）与确定性脚本（Scripts），而非无休止地往常驻 System Prompt 里塞文字。

### 4.3 打破“强模型蒸馏”质疑：同模型自编辑与跨任务/跨模型迁移

为排除“只是因为编辑器 Claude Opus 4.8 比执行器强”的质疑，团队专门测试了**同模型同时担任执行器与编辑器（Same-Model Self-Editing，$k=2$）**：包括 GLM-5 乃至最顶尖的 **Claude Opus 5** 在内的五款模型均在全部三大基准上取得正收益（如 GLM-5 在 LAB 提升 **+13.7**，Claude Opus 5 在 JobBench 上自我编辑从 62.4 提升至 67.9，净增 **+5.5**）。

此外，脚手架化级递归展现出真正的跨分布与跨模型迁移价值：
- 在 JobBench 上积累的改进经验库直接零迁移至 WorkBuddy-Bench，即可显著提升单步表现；
- 更高递归预算积累的库，甚至在后续任务**不做额外探测（zero probing）**时也能产出更优改进；
- 为 Gemini 3.5 Flash 精炼的脚手架可直接迁移给 GLM-5，在 WB-code 上带来高达 **+17.3 分**的跃升。

---

## 5. 局限性与工程落地警示（Appendix F）

尽管 Harness² 为开放世界递归自改进树立了新标杆，论文与工程剖析也明确点出了其现实约束：
1. **在线全量递归的超高 Token 与延迟成本**：虽然在帕累托前沿优于 Meta-Harness，但全在线 $k=5$ 递归需要多次完整执行与探测（如 $k=3$ 时并行与串行均消耗 12 次完整 rollout；$k=5$ 在 WorkBuddy 上单题超千万 Token、长程 JobBench 上甚至破亿 Token），完全不适用于低延迟实时对话，更适合高价值异步任务或作为“离线/准离线技能墙孵化器”。
2. **共享模型偏差与盲选盲区**：当任务彻底缺乏外部确定性验证器时，探测对比与最终盲选仍受限于编辑/评审模型自身的视觉渲染盲区或领域认知盲区；若所有候选犯了同样的隐蔽错误，对比机制将无法察觉。
3. **非均匀缩小初始脚手架差距**：实验表明递归能大幅缩窄 OpenCode 与 Codex 在多数场景的基线差距（如 JobBench 上从 2.4/3.0 缩至 0.5），但并非处处一致（GLM-5 在 WorkBuddy 上差距反而从 0.2 略增至 1.3）。

---

## 原文出处与阅读延伸

- **原文标题**：*Harness²: Recursive Agent Harnessing for an Open World*
- **发布时间**：2026 年 10 月 9 日（arXiv:2610.14224v1）
- **作者与团队**：Ruiyao Xu（Northwestern University）, Yanfei Chen, Zhongying CuiZhu, Bhavana Dalvi Mishra, Yifei Ming, Han Yu, Rujun Han, Chen-Yu Lee, Tomas Pfister（Google Cloud AI Research）
- **原文直链**：<https://arxiv.org/abs/2610.14224>（HTML 全文：<https://arxiv.org/html/2610.14224v1>；开源仓库：<https://github.com/google-research/harness2>）
