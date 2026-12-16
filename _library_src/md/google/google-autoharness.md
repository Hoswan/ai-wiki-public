## 1. 引言：为什么大模型懂规则却频频走“非法棋”？

尽管大语言模型（LLM）在代码合成与奥赛数学推理上屡创纪录，但在作为自主 Agent 与外部环境交互时，其规划与规则执行却表现出惊人的脆弱性。Google DeepMind 在论文开篇抛出了一个极具冲击力的实证数据：在 **Kaggle GameArena** 国际象棋竞赛中，**Gemini-2.5-Flash 有高达 78% 的败局并非源于战略失误，而是因为输出了环境严格禁止的非法走法（illegal moves）**。

这一现象揭示了当前 LLM Agent 的一个根本裂痕——**表面理解规则，但无法在具体状态下可靠判定哪些动作合法**（规划领域称之为“动作适用性问题”，Action Applicability Problem）。传统应对思路只有两条，且各有死穴：
1. **轨迹微调（Fine-tuning）**：对旗舰大模型既昂贵又缓慢，且极易引发灾难性遗忘（如损害通用指令遵循能力）。
2. **人工手写 Harness（脚手架/外骨骼）**：由工程师为每个环境手工编写规则校验器，不仅劳动密集，而且换一个新游戏或新环境就必须重写，完全无法扩展。

为此，Google DeepMind 团队（Xinghua Lou、Miguel Lázaro-Gredilla、Antoine Dedieu、Carter Wendelken、Wolfgang Lehrach、Kevin P. Murphy）提出了 **AutoHarness（Code-as-Harness）**：**不再由人类手写胶水代码，而是利用 LLM 自身强大的代码生成能力，根据环境交互反馈通过少量迭代自动合成专属的 Python 代码 Harness**。

> **核心范式洞察**：一个 Agent 本质上是 `LLM + Harness`。与其强迫语言模型在脆弱的内部隐式世界模型中“心算”状态转移合法性，不如把合法性校验甚至完整策略卸载（offload）到由 LLM 自动合成、可确定性执行的外部 Python 代码中。

---

## 2. 相关工作：从 CoT、世界模型到程序合成搜索

论文在第 2 节将 AutoHarness 置于三条研究脉络的交汇点，并清晰划定了边界：

- **LLM 博弈与推理**：Chain-of-Thought（CoT）与 Tree-of-Thoughts（ToT）依赖 LLM 内部世界模型做前瞻模拟，在严格规则环境中极易产生状态追踪幻觉；另一条路线（如 Lehrach et al., 2025）让 LLM 直接生成完整的代码世界模型（状态转移函数），但对于策略相对简洁的复杂环境，完整建模整个环境转移过于沉重，且未能发挥 LLM 在合法动作间做战略博弈的长处。AutoHarness 选择折中而精准的切入点——只合成轻量、可验证的动作合法性判定或直接策略代码。
- **Code as Policy**：受 Voyager（Minecraft 技能代码库）、Eureka（进化搜索强化学习奖励函数）以及机器人领域的 *Code as Policies*（Liang et al., 2023）启发，AutoHarness 将代码生成推进为**结合树搜索与环境反馈的混合 `Code + LLM` Harness 框架**。
- **迭代精炼与树搜索**：Reflexion 依赖纯文本反思，AlphaCode 依赖大规模采样过滤，AlphaEvolve 对完整代码库做进化变异。AutoHarness 借鉴 Tang et al.（2024）的 **Thompson Sampling 树搜索**，将其引入在线多轮环境交互中，在探索新代码结构与利用已有部分有效代码之间实现最优平衡。

---

## 3. 方法：基于 Thompson Sampling 树搜索的 Code-as-Harness 合成

AutoHarness 将 Harness 合成形式化为一个**程序空间上的梯度无关搜索问题（gradient-free code optimization）**，通过维护一棵代码假设树，以 LLM 作为变异算子（Refiner），结合环境批评反馈（Critic）迭代演化。

### 3.1 核心函数接口与三种 Harness 形态

论文在附录 C 中给出了统一的极简 Python 函数签名接口：

```python
def propose_action(board: str) -> str:
    """给定文本棋盘，返回一个合法的随机动作（Harness-as-Policy 下改为最大化终局奖励的最佳合法动作）"""
    raise NotImplementedError()

def is_legal_action(board: str, action: str) -> bool:
    """给定文本棋盘与候选动作字符串，判断该动作是否合法"""
    raise NotImplementedError()
```

基于这两个函数，AutoHarness 支持三种不同约束程度的代码外骨骼形态：

| Harness 形态 | 推理期执行机制 | 推理期是否调用 LLM | 论文研究重点 |
| :--- | :--- | :--- | :--- |
| **Harness-as-Action-Filter** | 调用 `propose_action()` 生成候选合法动作集，交由 LLM（可结合 CoT）对合法动作排序择优 | 是 | 概念提出 |
| **Harness-as-Action-Verifier** | 先由 LLM 提出动作，用 `is_legal_action()` 校验；若非法则附带“非法动作警告”重新提示 LLM，相当于一个**从任务中自动学得的拒绝采样器（learned rejection sampler）** | 是 | **核心主方法（§4.1–4.2）** |
| **Harness-as-Policy** | 完全由合成的 Python 代码（仅调用标准库与 `numpy` 等基础库）直接通过 `propose_action()` 输出最佳动作 | **否（推理零 LLM 成本）** | **极限探索（§4.3）** |

### 3.2 树搜索与双分支精炼机制

在每一轮搜索迭代中，AutoHarness 执行以下闭环：
1. **Thompson Sampling 节点选择**：代码假设树的每个节点对应一版候选 Python 代码，其启发式价值（heuristic value）定义为该代码在环境中的**平均合法动作准确率**（启发式权重设为 `1.0`）。Thompson Sampling 据此平衡探索与利用，挑选待精炼的父节点。
2. **并行环境滚动（Rollout）与失败采样**：在 **10 个并行环境**中滚动执行至多 **1,000 步**（自动重置）；一旦代码输出非法动作或抛运行时异常即终止滚动。系统从中采样至多 **5 个失败步骤**送入 **Critic** 模块，汇总归类错误模式。
3. **非对称定向精炼（Refiner）**：将失败棋盘状态、环境报错信息与原代码喂给基础 LLM（Refiner），生成新版代码。这里有一个极为精巧的诊断路由规则：
   - 若 `is_legal_action()` 返回 `True` 但环境判定该动作非法（说明校验器漏检），则**同时精炼 `propose_action()` 和 `is_legal_action()` 两个函数**；
   - 若 `is_legal_action()` 正确返回 `False` 而动作非法（说明只是提议器出错），则**仅精炼 `propose_action()`**。
4. **Prompt 约束与安全边界**：附录 B.2 揭示了 Refiner 的硬约束——明确要求模型先逐步分析失败步骤、量化进度、思考如何避免死循环，且**禁止使用 `try-except` 吞掉异常**，确保代码简洁、精确且可暴露真实解析缺陷。

以附录 D.1 展示的 `Minesweeper-v0`（扫雷）自动合成代码为例，Gemini-2.5-Flash 竟在无人工编码的情况下，自主写出了包含**三层策略**的完整程序：开局选中心点 → 基于已知雷数与未知邻格的确定性逻辑推演（Rule A 标雷、Rule B 标安全格） → **高级子集相减规则（Subset Rule）**（对任意两个数字线索的未知邻格集合做真子集差集推理） → 概率启发式兜底。

---

## 4. 实验结果：145 款游戏零非法走法，小模型反杀旗舰大模型

论文选用大规模多样化文本游戏基准 **TextArena**（Guertler et al., 2025），剔除了 9 款自由对话类游戏（如 Mafia、Codenames），在剩余全部 **145 款单人（1P）与双人（2P）游戏**（涵盖国际象棋、西洋跳棋、21 点、数独、扫雷、推箱子、黑白棋、德国惠斯特牌及大量变体）上开展全面评测。

为了贴近真实世界，作者专门增加了难度：**手动删去了游戏观测文本中原有的 `Valid moves: [...]`（合法动作提示清单）**（见附录 A.4–A.5 的 `Chess-v0` 对比）。如果不删除，Harness 只需正则复制提示中的列表即可作弊；删除后，Agent 必须纯粹从文本棋盘和环境报错中反向推导出全部合法规则。

### 4.1 训练效率与合法率（§4.1）

训练全程仅使用轻量的 **Gemini-2.5-Flash**，当合法动作成功率达到 `1.0` 或超时时结束：
- **收敛极快**：平均仅需 **14.5 轮**树搜索迭代即完成训练；在用于端到端对局评测的 32 款代表性游戏中，有 **19/32 款在不到 10 轮迭代内即收敛**。
- **高难度规则游戏分布**：需要最多 LLM 调用次数的游戏包括 `Chess-v0`（64 步）、`Othello-v0`（62 步）、`Cryptarithm-v0`（45 步）与 `GermanWhist-v0`（43 步）；在全 145 款游戏中，单款最耗迭代的是 `Breakthrough-v0-small`（136 步）。
- **测试集 100% 合法率**：将学得的 Action Verifier 部署到全新随机种子（每款游戏 10 个随机种子、长度 1,000 步）的测试滚动中，**全部 145 款 TextArena 游戏均达到 100% 合法动作成功率（Legal Action Rate = 1.0）**，彻底根除了非法走法。

### 4.2 端到端对局评测：Flash + AutoHarness 击败 Pro（§4.2）

受评测算力限制，作者选取 **16 款 1P 游戏**（每款 20 局，评平均奖励）与 **16 款 2P 游戏**（每款 40 局，先后手各半，评胜/平/负率），统一使用优化后的标准策略 Prompt（附录 B.1），对比原版 `Gemini-2.5-Flash`、`Gemini-2.5-Pro` 与 `Gemini-2.5-Flash + Harness`：

| 评测赛道 | 对比设定 | 核心结果 |
| :--- | :--- | :--- |
| **16 款 2P 对弈** | `Gemini-2.5-Flash + Harness` vs. `Gemini-2.5-Pro` | 赢下 **9/16 款游戏**，总体胜率 **56.3%** vs. Gemini-2.5-Pro 的 **38.2%** |
| **16 款 2P 对弈** | `Gemini-2.5-Flash + Harness` vs. 原版 `Gemini-2.5-Flash` | 赢下 **12/16 款游戏**，总体胜率跃升至 **64.8%** |
| **16 款 1P 求解** | `Gemini-2.5-Flash + Harness` vs. 两个基线模型 | 在 **8/16 款**得分高于 Pro、**5/16 款**打平；平均奖励 **0.745**，高于 `Gemini-2.5-Pro`（**0.707**）和原版 `Gemini-2.5-Flash`（**0.673**） |

这组数据验证了一个极具工程价值的结论：**通过小模型自己合成并挂载代码校验 Harness，不仅能弥补基础模型规模差距，还能以更低的推理成本稳定战胜参数量大得多的旗舰模型。**

### 4.3 推向极限：Harness-as-Policy 以近乎零推理成本超越 GPT-5.2-High（§4.3）

既然代码可以验证动作，能否让 Gemini-2.5-Flash 直接把**整个决策策略**合成成纯 Python 代码，从而在测试时彻底抛弃 LLM？作者在 16 款 1P 游戏上进行了验证（论文脚注坦承，2P 游戏涉及对对手策略的博弈推理，通常需要类似 MCTS 的在线搜索及代码世界模型，目前直接合成纯代码策略难度极大）。

为此，作者将树搜索的启发式函数升级为融合稀疏终局奖励 $r \in [0.0, 1.0]$ 的分段函数：

```text
若轨迹出现非法动作：H = 0
若全程动作合法：    H = 0.5 + 0.5 * r
```

使用 Gemini-2.5-Flash 设定最大 256 轮迭代预算，实际平均仅需 **89.4 轮迭代**即达到 `0.939` 的平均启发式分值。随后在 16 款 1P 游戏上与顶尖大模型正面交锋（GPT-5.2 与 GPT-5.2-High 因费用高昂分别重复评测 10 次与 5 次，其余 20 次）：

| Agent 方法 | 16 款 1P 游戏平均奖励 | 测试期推理成本 | 关键对比说明 |
| :--- | :---: | :---: | :--- |
| **GPT-5.2（无思考）** | 0.635 | 与 High 合计约 $640 | 无深度思考时规划稳定性受限 |
| **Gemini-2.5-Flash（原版）** | 0.673 | 中低（每步调 LLM） | 易因非法动作与状态追踪失误丢分 |
| **Gemini-2.5-Pro** | 0.707 | 高（每步调大模型） | 推理更强，但仍低于代码外骨骼方案 |
| **Gemini-2.5-Flash + Harness (Verifier)** | 0.745 | 中低（每步调 Flash + 本地代码） | 消除非法动作后即超越 Pro |
| **GPT-5.2-High（高强度思考）** | 0.844 | 与 GPT-5.2 合计约 $640 | 5/16 款游戏胜出，8/16 打平 |
| **Harness-as-Policy（纯 Python 代码）** | **0.870** | **接近 $0（纯本地 Python 执行）** | **平均奖励全场第一**（3/16 胜出、8/16 打平，但在胜出局优势显著且零失误） |

> **成本与能力启示**：在规则清晰、状态可编码的单人环境中，**花费一次性离线代码搜索成本（由 Flash 跑约 89 轮）编译出确定性 Python 策略，可以在测试期以近乎零成本击败花费约 $640 推理预算的顶级思考模型 GPT-5.2-High**。

---

## 5. 结论、局限与未来方向

AutoHarness 为“AI 自主构建外骨骼”开辟了一条极其简洁而强力的技术路线，但论文第 5 节与脚注也坦诚揭示了当前的边界：

1. **一环境一 Harness，尚缺跨任务复用**：目前系统仍为每个游戏独立从零合成专属 Harness，尚未沉淀出可跨环境检索组合的**可复用 Harness 代码库（reusable harness library）**。
2. **尚未覆盖自由文本与多模态开放环境**：实验主动排除了 9 款自由对话类游戏（如狼人杀、代号），因为其动作空间缺乏明确形式化合法性边界；同时当前仅限纯文本棋盘，向 Craftax、Terra Nova 等复杂多模态视觉环境迁移仍是下一步核心课题。
3. **双人博弈纯代码策略的瓶颈**：`Harness-as-Policy` 在 2P 博弈中受限于对手策略建模与前瞻搜索，未来需与代码世界模型（Code World Models）及混合 LLM 战略调用结合。
4. **迈向递归自改进（Recursive Self-Improvement）**：作者展望将各个领域自动合成出的“专家代码 Agent”所产生的高质量轨迹**反向蒸馏回基础 LLM 权重**，从而让基础模型与代码外骨骼形成正反馈飞轮。

---

## 原文出处与阅读延伸

- **原文标题**：*AutoHarness: improving LLM agents by automatically synthesizing a code harness*
- **发布时间**：2026 年 2 月 10 日（arXiv:2603.03329v1）
- **作者与团队**：Xinghua Lou, Miguel Lázaro-Gredilla, Antoine Dedieu, Carter Wendelken, Wolfgang Lehrach, Kevin P. Murphy（Google DeepMind）
- **原文直链**：<https://arxiv.org/abs/2603.03329>（HTML 全文：<https://arxiv.org/html/2603.03329v1>）
