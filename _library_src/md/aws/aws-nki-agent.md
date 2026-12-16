## 1. 引言：从 CUDA 到 AWS Trainium/Inferentia 的内核生成鸿沟

大模型规模的持续膨胀推高了对硬件原生算子内核（Kernel）的极致优化需求。NVIDIA GPU 依托数十年的 CUDA 生态积淀与成熟编译器，已经孕育出 `KernelBench` 和 `CUDA-Agent`（Wu/Dai et al., 2026）等前沿 Agent 化算子生成方案——后者在 6,000 个合成 CUDA 任务上采用 PPO 训练执行反馈 Agent，在 KernelBench 上取得相对 `torch.compile` 高达 92%–100% 的加速胜率。

然而，对于 **AWS Trainium** 和 **Inferentia** 等新兴 AI 专用加速器，自动化内核生成领域几乎处于空白状态。虽然 AWS 提供了基于 Python 的底层编程接口 **Neuron Kernel Interface（NKI）**，但直接编写正确且高效的 NKI 内核面临四重迥异于 CUDA 的硬核门槛：

1. **多引擎异构架构**：芯片内置 Tensor（矩阵运算）、Vector（逐元素与归约）、Scalar（控制流）与 GpSimd（通用计算）四大专用计算引擎；
2. **固定分块（Tile）编程范式**：程序直接操作二维 Tile，且 Partition 维度固定约束为 **128 元素**；
3. **显式多级存储管理**：开发者必须手动编排数据在 **HBM**（高带宽片外显存）、**SBUF**（24 MB 片上暂存区 Scratchpad）与 **PSUM**（部分和累加器）之间的搬运；
4. **快速演进的 SDK 生态**：不同版本间 API 存在变动，且领域内缺乏公开的训练数据集、评测基准与工具增强 Agent。

为此，AWS 研究团队在 ICML 2026（DL4C Workshop）发表了 **NKI-Agent**，首次将**领域专属监督微调（SFT）**与**基于真实 Trn1 硬件的“编译-验证-修复”多轮 Agent 工具闭环**引入 Neuron 算子生成。论文核心贡献涵盖四方面：构建 `NKI-Agent` 框架与 Rank-Aware 系统提示词；发布包含 6,000 个训练任务的 `NKI-Agent-Ops-6K` 与 250 个评测任务的 `NKIGen-Bench`；通过四代数据清洗迭代实证“数据质量远胜超参调优”；以及坦诚报告“二值编译奖励下的 GRPO 强化学习未能超越 SFT”这一关键负结果。

## 2. 相关工作定位：算子生成、代码 RL 与 Neuron 生态

论文从三条研究脉络界定了 `NKI-Agent` 的学术坐标：

- **LLM 驱动的内核生成**：从 `KernelBench`、`CUDA-Agent`、`TritonBench` 到 `AlphaCode` 式搜索与跨语言算子翻译（`TransCoder`、`BabelTower`、`CodeRosetta`），以及启发本研究工具闭环设计的 `SWE-bench` / `SWE-agent` 范式，执行反馈已被证明是代码 Agent 的核心驱动力。
- **代码生成中的强化学习**：`CodeRL`、`PPOCoder` 探索了执行奖励，`DeepSeek-R1` 验证了无 Critic 网络的 `GRPO` 范式。`CUDA-Agent` 证明了**分层连续奖励（graded reward，如真实加速比）**下 RL 可显著超越 SFT，而本文恰恰揭示了反面结论——**仅有二值对错奖励时，RL 反而会损害性能**。
- **Neuron 硬件与 NKI 生态**：此前 NKI 领域仅有少量官方参考算子（`nki-samples`）；同期工作 `AccelOpt`（Zhang et al., 2026）侧重已有 NKI 内核的性能加速优化（`NKIBench`），而本文的 `NKI-Agent` 与 `NKIGen-Bench` 聚焦于更前置的**从零生成与功能正确性保障（correctness-first generation）**，二者形成互补。

## 3. 方法论：NKI 编程模型、数据合成、Agent 闭环与两阶段训练

`NKI-Agent` 由四大组件构成：（1）合成 6,000 任务的训练数据管线；（2）挂载真实 Trn1 编译与验证工具的多轮 Agent；（3）二值奖励函数；（4）`SFT → GRPO` 两阶段训练流水线。

### 3.1 NKI 编程模型

与 CUDA 的线程块（Thread-Block）模型本质不同，Neuron 芯片要求代码围绕四大专用计算引擎，严格遵循 **`load → compute → store`** 的显式数据流：数据需先从 HBM 加载至 24 MB 的片上 SBUF，在保持 128 维固定 Partition 约束的二维 Tile 上调度至对应引擎计算（矩阵乘中间结果写入 PSUM），再显式写回 HBM。这种高度硬件耦合的约束使得通用代码模型几乎无法靠“记忆”一次写对。

### 3.2 `NKI-Agent-Ops-6K` 三阶段数据合成管线

为了打破 NKI 数据荒，团队构建了三阶段合成管线：
1. **种子爬取**：从 PyTorch `torch.nn`（约 180 个算子）、`nki-samples`（约 30 个内核）与 `KernelBench`（约 250 个任务）提取约 400 个原始种子；
2. **组合扩展**：通过张量形状（5×）、数据类型（3×）和算子融合模式（约 200 种融合模板）进行组合扩增，生成约 15,000 个候选任务；
3. **严格过滤与平衡**：依次通过编译检查、执行检查、数值稳定性检查（变异系数 CV < 10%）及基线核验，剔除保留给 `NKIGen-Bench` 的 250 个评测任务后，最终平衡筛出 **6,000 个训练任务**。针对 SFT 阶段，团队进一步历经四轮清洗精选出 **647 条高质量轨迹（episodes）**。

### 3.3 多轮 Agent 架构与 Rank-Aware 系统提示词

`NKI-Agent` 在真实 **Trn1 硬件**上为模型配备了两个核心工具，并运行最多 $T = 10$ 轮的 **`generate → compile → verify → fix`** 循环：

- `compile_kernel`：调用真实 `neuronx-cc` 编译器（120 秒超时），返回编译成功/失败状态及原始报错信息；
- `verify_kernel`：在 Trn1 上以随机输入执行编译后的内核，通过 `torch.allclose`（`atol = rtol = 1e-3`，3 次独立测试）比对 PyTorch 参考实现。

之所以经验性地将轮次上限设为 $T = 10$，是因为评测显示绝大多数最终成功的任务都在前几轮收敛，超过 10 轮后边际收益微乎其微，而每轮 Trn1 编译验证成本呈线性增长。

> **关键工程技巧：Rank-Aware 系统提示词（Rank-Aware System Prompt）**
> 基准输入涵盖 2-D、3-D 和 4-D 张量（如 Batched Attention 与 `N,C,H,W` 卷积），但朴素提示词往往默认 2-D `(M, N)` 布局。团队设计的 Rank-Aware 提示词要求模型显式读取每个任务的 `input-shape` 信息，内置 2-D / 3-D / 4-D 内核编程模板，并明确提醒“所有输出元素必须经由 `nl.store` 显式写回”。这一**纯提示词级改动（零重训、零额外工具调用）**成为了前沿大模型在 Level 2 / Level 3 难题上大幅跃升的主要推手。

### 3.4 模型选型与两阶段训练管线

在评估了从 1.1B 到 30B 的多个开源基座后（TinyLlama 1.1B、Mistral 7B 即便 SFT 后仍无法生成语法合法的 NKI 代码），团队选定 MoE 架构的 **Qwen3-Coder-30B-A3B**（总参 30B、激活参数 3B），兼顾能力与多轮交互推理速度（**7.1 tok/s**），通过 vLLM 张量并行与原生 Function Calling 部署。

- **阶段 1（SFT）**：在 647 条精选轨迹上使用 LoRA（`rank=32, alpha=64`，可训练参数 26.7M，仅占 0.09%）微调 2 个 Epoch，`lr = 2e-4`，`batch_size = 4`，BF16 精度，硬件为 8×A100 40GB。
- **阶段 2（GRPO）**：从 SFT 检查点出发，每个 Prompt 采样 $G = 4$ 个内核，采用二值奖励（编译且数值验证通过得 `+1.0`，失败得 `-0.5`）计算组内相对优势，训练 200 步（`lr = 5e-7, β = 0.1`，8×A100 40GB 约耗时 18 小时）。

## 4. 实验评估：NKIGen-Bench、工具闭环鸿沟与百倍性价比权衡

### 4.1 `NKIGen-Bench` 与评测设置

`NKIGen-Bench` 共含 **250 个任务**，划分为三个难度层级（其中约 150 题改编自 KernelBench，60 题需要算子拆解，40 题为 NKI 原生任务）：
- **Level 1（100 题）**：单算子（MatMul、激活函数、归约、卷积等）；
- **Level 2（100 题）**：融合算子（Conv+ReLU+Bias、Attention 块、MLP 组件等）；
- **Level 3（50 题）**：完整模型组件（Transformer 层、ResNet Bottleneck、Mamba 块等）。

评测在真实 Trn1 硬件上进行，采用**均衡 150 题子集**（每级 50 题，单次完整 NKIAgent 评测耗时约 20 小时）与**60 题消融子集**，对比 5 个模型（Base Qwen3-30B-A3B、SFT v4、GRPO、Claude Sonnet 4、Claude Opus 4.8）与 3 种模式：**Single-Shot（SS，单次无工具）**、**MT-5（5 轮纯文本错误回传，模型不能主动调工具）**和 **NKIAgent（≤10 轮工具闭环）**。

### 4.2 主实验结果与分难度拆解

| 模型配置 | 150 题 SS（单次） | 150 题 NKIAgent（10 轮） | L1 (SS / Agent) | L2 (SS / Agent) | L3 (SS / Agent) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Base (Qwen3-30B-A3B)** | 14.0% (21/150) | 20.0% (30/150) | 34% / 26% | 8% / 18% | 0% / 16% |
| **SFT v4** | 19.3% (29/150) | 20.7% (31/150) | **50%** / 30% | 8% / 16% | 0% / 16% |
| **GRPO (SFT+200步)** | 15.3% (23/150) | 17.3% (26/150) | 44% / 22% | 2% / 18% | 0% / 12% |
| **Claude Opus 4.8†** | 6.0% (9/150) | **77.3% (116/150)** | 10% / **84%** | 8% / **74%** | 0% / **74%** |

*注：† 表示使用 Rank-Aware 系统提示词；在 150 题规模下 1–2 题（约 0.7pp）差异处于统计噪声内，需结合分难度与 60 题消融结果综合判断。*

### 4.3 60 题消融对比与核心发现

| 配置 | 60 题通过率 | 150 题通过率 | 关键结论 |
| :--- | :---: | :---: | :--- |
| Base SS | 10.0% (6/60) | 14.0% (21/150) | 基座单次基线 |
| SFT v4 SS | 15.0% (9/60) | 19.3% (29/150) | 领域 SFT 独立增益 +5.0pp |
| SFT v4 MT-5（无工具） | 15.0% (9/60) | — | **无工具多轮反馈零增益**（与 SS 持平） |
| Base NKIAgent | 16.7% (10/60) | 20.0% (30/150) | 工具闭环独立增益 +6.7pp |
| **SFT v4 NKIAgent** | **25.0% (15/60)** | **20.7% (31/150)** | **SFT 与工具呈现超加性（+15.0pp），反超 Sonnet 4** |
| GRPO NKIAgent | 16.7% (10/60) | 17.3% (26/150) | 二值奖励 GRPO 全面退化 |
| Claude Sonnet 4 NKIAgent | 15.0% (9/60) | — | 同等工具下落后于 3B 激活参数的领域 SFT 模型 |
| Claude Opus 4.8 SS | 0.0% (0/60) | 6.0% (9/150) | 即使顶配前沿模型在无工具时也几乎归零 |
| **Claude Opus 4.8 NKIAgent** | **63.3% (38/60)** | **77.3% (116/150)** | 确立框架上限，L3 完整组件通过率高达 74% |

实验揭示了四个极富反直觉色彩的工程规律：
1. **工具闭环对复杂内核是“从 0 到 1”的决定性因素**：没有任何模型能在单次模式下解出哪怕 1 道 L3 题（0/50）。最震撼的鸿沟出现在 Opus 4.8 身上——60 题子集从单次 **0.0% 飙升至 63.3%**，150 题从 **6.0% 跃升至 77.3%**（L3 达到 74%）。而仅把报错文本塞回对话框、不让模型主动调工具的 `MT-5` 毫无收益（15.0% vs 15.0%），印证了 Reflexion 关于“缺乏接地执行信号的口头反思效果有限”的论断。
2. **SFT 与工具闭环具有超加性（Super-additivity）**：在 60 题子集上，单独 SFT 带来 +5.0pp，单独工具带来 +6.7pp，二者结合却跃升 +15.0pp（至 25.0%）。
3. **简单任务上的“过度调试退化”（L1 NKIAgent < L1 SS）**：在 L1 简单算子上，SFT 单次通过率高达 50%，接入多轮 Agent 后反而跌至 30%。原因在于 Agent 看到无关的编译器警告后，有时会去“画蛇添足地修改”原本已正确的代码，或把轮次耗尽在多余探索上。**工具闭环仅在真正需要迭代排错的 L2/L3 任务上呈现净正收益**。
4. **百倍成本性价比权衡**：仅 3B 激活参数的 `SFT v4`（7.1 tok/s）在约 1/100 的单 Token 成本下，拿到了 Opus 4.8 约 **40%** 的性能（25.0% vs 63.3%），并在 NKI 训练数据比 CUDA 少约 300 倍的前提下，以 25.0% 击败了使用同等工具的 Claude Sonnet 4（15.0%）。

## 5. 深度分析：数据清洗、GRPO 负结果与真实排错轨迹

### 5.1 SFT 数据质量演进：清洗胜过一切调参

| 数据版本 | 修复的系统性缺陷 | 60 题 SS 通过率 | 相对变化 |
| :--- | :--- | :---: | :---: |
| Base（无 SFT） | — | 10.0% | — |
| v1 | 消息格式错误（抽检即淘汰） | — | — |
| v2 | 存在 64% 函数名错误与过拟合 | 8.3% | baseline（**低于基座**） |
| v3 | 存在 48% 误用 3D 张量形状（应为 2D，抽检淘汰） | — | — |
| **v4** | **全部修复：标准 2D 形状 + 准确函数命名** | **15.0%** | **+81% 相对提升** |

v2 的脏数据甚至让微调后的模型比裸基座更差（8.3% vs 10.0%）；而逐一清除格式、命名和张量维度缺陷后，v4 相对 v2 暴涨 81%。这有力证明：**在低资源领域微调中，每一次系统性数据纠偏带来的收益都远大于超参数搜索**。

### 5.2 坦诚的负结果：为什么二值奖励 GRPO 全面翻车？

| 模型 | SS (60) | NKIAgent (60) | SS (150) | NKIAgent (150) |
| :--- | :---: | :---: | :---: | :---: |
| SFT v4 | 15.0% | 25.0% | 19.3% | 20.7% |
| GRPO (200 steps) | 13.3% | 16.7% | 15.3% | 17.3% |
| **变化幅度 (Δ)** | **-11%** | **-33%** | **-21%** | **-16%** |

经过 200 步二值奖励 GRPO 训练，平均编译率始终停滞在 10%–15% 徘徊，所有评测维度全面下滑 11%–33%。作者剖析了三大根因：（1）**奖励过于稀疏**，二值信号完全无法区分“差一行就编译通过”与“满篇胡言乱语”；（2）**代码对微小改动极度敏感**，导致奖励剧烈跳变；（3）当约 **75%** 的采样轨迹都失败时，组内相对排序实际上是在“矮子里面拔将军”，迫使模型在错误输出间做无效拟合。对比 `CUDA-Agent` 采用的连续加速比分级奖励，结论非常明确：**二值奖励不足以支撑内核生成任务的 RL 后训练**。

### 5.3 错误分类分析与真实多轮调试轨迹

分品类统计显示，SFT 模型在逐元素算子（87.5%）与激活函数（90.0%）上表现极佳，能够稳定输出符合 128 维 Partition 约束的 `load → compute → store` 模板；但在卷积、Attention 及全部 L3 组件上单次通过率为 0%。高频错误高度系统化——集中在 **Partition 维度 ≠ 128**、不支持的操作组合、**SBUF/PSUM 显存越界**以及 Tensor Engine 矩阵乘与多引擎流水线编排上。由于失败呈整类齐刷刷报错的形态，**扩充高质量训练数据覆盖面比盲目上 RL 更有希望**。

下面这段浓缩自真实评测日志的矩阵乘排错轨迹（Paper Figure 4），直观展示了为什么没有真实编译器反馈就不可能写对 NKI 内核：

```text
Turn 1: Agent 生成初版内核，调用 nl.matmul(a_tile, b_tile)
   ↪ compile_kernel: FAIL — nl.matmul 不存在；请使用 nisa.nc_matmul

Turn 2: Agent 改用 nisa.nc_matmul，但传入错误的 tile 形状 (128, 512)
   ↪ compile_kernel: FAIL — lhs 的 free 维度必须等于 rhs 的 partition 维度

Turn 3: Agent 转置 RHS，并沿 K 维度添加分块循环（tiling loop）
   ↪ compile_kernel: OK
   ↪ verify_kernel:  FAIL — allclose (atol=1e-3) 数值校验失败

Turn 4: Agent 补充基于 PSUM 的累加逻辑 nisa.nc_matmul(..., mask=...)
   ↪ compile_kernel: OK
   ↪ verify_kernel:  PASS
```

## 6. 局限性与未来方向

作者客观指出了当前研究的五项边界：（1）目前仅评测**功能正确性**，尚未衡量运行时吞吐与延迟（与 `AccelOpt` 互补）；（2）二值奖励已证实不适配 GRPO，基于编译阶段得分与性能加速比的**分级奖励（graded rewards）**留待后续探索；（3）受 Trn1 算力耗时制约，实验均为单次运行（无置信区间）；（4）自研 SFT 模型激活参数仅 3B，而 Opus 4.8 的 77.3% 已证明放大基座能力可在同一框架内带来巨幅收益；（5）全部结果绑定于 **Neuron SDK 2.24**。

## 原文出处与阅读延伸

- **原文标题**：NKI-Agent: Domain-Specific Fine-Tuning and Agentic Tool Use for Neuron Kernel Generation
- **发表信息**：ICML 2026（DL4C @ ICML 2026 Workshop / PMLR 306），arXiv:2607.04395（2026 年 7 月 5 日）
- **作者与团队**：Junjie Tang、Jun Huan、Hao Zhou、Yuhao Zhang、Lin Wang（Amazon Web Services）
- **原文直链**：
  - Amazon Science：https://www.amazon.science/publications/nki-agent-domain-specific-fine-tuning-and-agentic-tool-use-for-neuron-kernel-generation
  - arXiv 原文：https://arxiv.org/abs/2607.04395
