## 1. 推理部署最贵的决定，往往不是调批处理参数

2026 年 12 月 23 日，Amazon（联合来自 Together AI 与 NVIDIA 的部分作者）发布论文 **《Surrogate-Guided Measured Search for Cost-Efficient LLM Serving Configurations》**（`arXiv:2612.40066v1`，被 AAAI 2027 Deployable AI Workshop 接收），提出跨栈推理配置搜索系统 **MARS**（Model Acceleration and Recommendation Service）。由于本文属于补录近期（按 2027-01-01 北京时间近 7 个自然日窗口 `2026-12-26 ~ 2027-01-01` 计，**超出窗口 3 天、距今 9 天**）高价值基础设施论文，且与 2026 年 12 月 30 日 AWS SageMaker HyperPod 推理推荐博客形成极佳对照，本轮特别纳入精读。

部署一个开源大模型时，工程师常陷入直觉误区：先拍脑袋选定一台 GPU 实例（比如 H100 `p5`），再花几天调 `vLLM` 的并发与 KV 缓存旋钮。MARS 的核心实证结论直接推翻了这一顺序——**云实例、推理框架、数值精度（BF16/FP8）与张量并行度（TP）这四个“栈级选择”可将单位 Token 成本拉开最高约 4 倍，而固定栈内的引擎旋钮微调通常只变动几个百分点**。

> **30 秒大白话速懂**　租货车队送货想省油钱，老办法是先买死一辆卡车，再天天纠结胎压和换挡时机；或者买个仿真软件纯纸上谈兵，结果新车型上路油耗翻倍。**MARS** 先用卡车出厂说明书（GPU 峰值算力与显存带宽的 Roofline 模型）给几万种“车型+箱体+油耗档位”排粗榜，每轮只挑 8 种最靠谱的方案**真开上路跑 5 分钟**，拿真实油耗修正说明书里的效率系数，跑 2 到 4 轮就收工——**只实测不到千分之三的组合，就逼近参考集中的最优成本**。

> **核心结论速览**
> - 【官方披露】在 5 款开源模型（4B–31B）、4 类 NVIDIA GPU（A10G `g5`、L4 `g6`、RTX PRO 6000 Blackwell `g7e`、H100 `p5`）与 2 套框架（vLLM / TensorRT-LLM）构成的 **12,480–66,200** 个可行候选中，MARS 仅实测 **16–32 个配置（<0.3%）** 即停机，所选结果距**参考集（所有对比方法合计实测）**中最便宜者不超过 **3%**。
> - 【官方披露】对比由 Agent 执行的书面调优规程（Protocol-Tuned），MARS 在 10 组“模型 × 精度”设定中 **5 组打平、5 组便宜 7.6%–55.1%**（论文摘要原文写作 7–55%，按 Table 1 比值 1.08×–2.23× 复算为 7.6%–55.1%），其中 4 组胜出源于选了不同实例或 TP 度。
> - 【官方披露】在固定同一套栈上，已发表黑盒调优器（llm-tuna、SCOOT）与 MARS 打平，说明 MARS 的核心增量来自**联合跨栈搜索**而非单引擎超参优化。
> - 【官方披露】在 Amazon 内部 **8 项生产 LLM 推理负载**（1.7B–24B）中，MARS 推荐使服务成本下降 **18%–65%（中位数 20.5%）**；论文摘要亦简写为 20%。

---

## 2. 问题建模与三段式架构：物理先验 + 实测校准 + 故障折价

MARS 的优化目标是在给定工作负载分布 `W` 与首 Token 延迟约束 `P99 TTFT ≤ 2,000 ms` 下，最小化每百万输出 Token 的按需 GPU 成本：

```text
Cost(c, W) = [ Price(h) · TP(c) / G(h) ] / [ 3,600 · T_agg(c, W) ] × 10^6   (USD / Mtok)

约束：P99 TTFT(c, W) ≤ 2,000 ms，且失败请求率 ≤ 0.1%，且单卡显存可装下权重 + 最大上下文
其中：Price(h) 为实例按需小时价（us-west-2, 2026-10-14）；G(h) 为该实例 GPU 总数
```

注意一个关键计费假设：公式按 **单卡折算价**（`TP(c)/G(h)`）计费，相当于假设业务量足够大、能用同构副本填满整台 8 卡机器且呈线性扩展。如果只跑单副本（Single-Replica）小流量，结论会显著变化（第 4 节展开）。

```mermaid
flowchart LR
    G["全量跨栈配置网格<br/>(实例×框架×精度×TP×引擎旋钮)"] --> PR["静态剪枝<br/>(头整除/FP8 需计算能力≥8.9<br/>显存下界 → 剩 12,480–66,200 候选)"]
    PR --> RF["阶段感知 Roofline 代理模型<br/>(prefill 计算 / decode 带宽<br/>初始 η_MFU=0.5, η_MBU=0.7)"]
    RF --> SEL["分批选点 (K=8/轮)<br/>分层每组最优 + 利用 + 探索"]
    SEL --> BM["真机压测 (90s 二分探测并发<br/>+ 300s 稳态实测 T_agg 与 TTFT)"]
    BM --> FOF["更新 FOF 故障折价<br/>(按 framework/knob/value 计失败率)"]
    FOF --> REC["按 (实例家族, 框架) 重校准<br/>η_MFU, η_MBU, η_fw"]
    REC -- "未触发早停 (2–4 轮)" --> RF
    REC -- "Δ成本<τ 或 预测>最佳×(1+δ)" --> OUT["输出最便宜可行配置 c*"]
```

### 三个关键机制，用人话拆开看

1. **阶段感知 Roofline 代理（把硬件说明书变成粗排尺）**：纯黑盒贝叶斯优化（BO）冷启动必须盲测一批会 OOM 的废配置，而 MARS 用公开规格把每次推理拆成 `prefill`（吃算力）和 `decode`（吃显存带宽）两阶段：`t_phase = max(FLOPs / (PeakCompute · η_MFU), Bytes / (PeakBW · η_MBU))`，对于 `TP > 1` 再加上每层两次 ring all-reduce 的卡间通信 `t_comm`，预测吞吐 `T_hat = B · s_out / (t_prefill + t_decode + t_comm)`。这一粗公式刻意忽略了连续批处理重叠与 TTFT 排队，只求先把排序拉开，误差交给实测回填。
2. **分组重校准 + `η_fw` 误差吸收项**：每跑完一轮 `K = 8` 个候选，按 `(GPU 家族, 框架)` 独立更新 `η_MFU` 与 `η_MBU`（实测与单位效率理论值之比的中位数，上限封顶 `1.0`），超出 1.0 的系统偏差（如批处理启发式低估或前缀缓存命中）丢给第三个乘子系数 `η_fw` 吸收并作用于下一轮吞吐重算。而且**只用当轮观测更新**，第一轮每个组仅凭 1 条实测即可纠偏——Spearman 秩相关系数中位数从 **0.57（范围 0.14–0.84）升至 0.70（范围 0.33–0.89）**，Mistral Small 24B FP8 更是从 `0.42` 跃升至 `0.76`。
3. **FOF 故障结果因子（给易崩参数“降权但不拉黑”）**：不少配置能过静态剪枝，却在启动时因 OOM 或框架 Bug 崩溃（如 Gemma 4 31B 在 vLLM 上要求 `max_num_batched_tokens ≥ 2,496`）。MARS 按 `(framework, knob, value)` 统计历史失败率 `risk(c)`，把预测吞吐乘以 `max(1 − risk(c), 0.05)`，降低再次踩雷概率而不永久误杀。

以下是依据论文 Algorithm 1 整理的核心搜索循环示意性伪代码：

```python
# 示意性伪代码：基于论文 arXiv:2612.40066v1 Algorithm 1 改写，非官方可运行源码
def mars_search(candidates, K=8, R=10, N_max=64, delta=0.05, tau=0.02):
    surrogate = init_roofline(eta_mfu=0.5, eta_mbu=0.7)
    preds = {c: surrogate.estimate_cost(c) for c in candidates}
    benchmarked, fof = {}, FailureCounter()

    for _ in range(R):
        batch = select_batch(candidates - benchmarked.keys(), preds, K)  # 分层+利用+探索
        obs = run_live_benchmarks(batch)  # 90s 探测 + 300s 稳态测量
        for c, res in obs.items():
            fof.update(c, ok=res.config_ok)  # 仅配置错误计入，忽略节点故障
            benchmarked[c] = res
        surrogate.recalibrate(obs, group_by=("gpu_family", "framework"))
        preds = {c: surrogate.estimate_cost(c) / max(1 - fof.risk(c), 0.05)
                 for c in candidates - benchmarked.keys()}
        if should_stop(benchmarked, preds, delta, tau, N_max):
            break

    return min((c for c, r in benchmarked.items() if r.feasible), key=lambda c: r.cost)
```

---

## 3. 实验总览：为什么“先锁卡再调参”输掉了 7.6%–55.1%？

实验采用 ShareGPT 首轮对话（输出上限 2,048 Token，关闭 thinking），对比 `vLLM v0.29.0` 默认值（跑在 MARS 选出的实例上；表 1 所有基线与赢家行均为 vLLM，而候选框架亦含 `TensorRT-LLM 1.2.1`，`Qwen3.5 9B` 因 1.2.1 不支持改用 `1.4.0rc2` RC 版）、Agent 执行的固定调优规程 `Protocol-Tuned`（上限 10 次压测，每步改 1 个参数，收益 ≥1% 保留）与 MARS（预算 64 次，`K=8`，实际全部在 ≤32 次早停）。由于单次 300 秒压测的标准差约 **1.4%**，论文把差异 `<4%`（约 `2√2 σ`）判为打平。

| 模型 | 精度臂 | Protocol-Tuned（实例/TP, USD/Mtok） | MARS（实例/TP, USD/Mtok） | Protocol ÷ MARS | P99 TPOT（ms） |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Qwen3 4B** | BF16-only | `p5`/1, 0.1418 | `p5`/1, 0.1376 | 1.03×（平） | 49.7 |
| **Qwen3 4B** | FP8-allowed | `p5`/1, 0.1177 | **`g7e`/1, 0.0903** | **1.30×（省 23.3%）** | 99.8 |
| **Qwen3.5 9B** | BF16-only | `p5`/1, 0.1829 | `p5`/1, 0.1690 | **1.08×（省 7.6%）** | 74.4 |
| **Qwen3.5 9B** | FP8-allowed | `p5`/1, 0.1806 | **`g7e`/1, 0.1578** | **1.14×（省 12.6%）** | 145.0 |
| **Nemotron Nano 12B v2** | BF16 / FP8 | `p5`/1, 0.3586 / 0.3272 | `p5`/1, 0.3562 / 0.3295 | 1.01× / 0.99×（平） | 50.0 / 104.2 |
| **Mistral Small 24B** | BF16-only | `p5`/1, 0.3730 | `p5`/2, 0.3700 | 1.01×（平） | 117.0 |
| **Mistral Small 24B** | FP8-allowed | `p5`/1, 0.2330 | **`g7e`/1, 0.1873** | **1.24×（省 19.6%）** | 312.0 |
| **Gemma 4 31B** | BF16-only | `g7e`/1, 2.2909 | **`p5`/4, 1.0296** | **2.23×（省 55.1%）** | 103.5 |
| **Gemma 4 31B** | FP8-allowed | `g7e`/1, 0.5351 | `g7e`/1, 0.5339 | 1.00×（平） | 191.1 |

【官方披露】表 1 揭示了极有价值的**跨层交互现象**（另有同实例 `vLLM 默认值` 臂未逐行展开：在 `Qwen3.5 9B BF16` 上比 MARS 贵 17%，其余三组同实例设定相差 ≤2.2%）：
- **为何 Protocol-Tuned 在 FP8 下连输三场、且 BF16 Gemma 4 31B 选了 `g7e/1`？** 在小/中型模型上它先按 BF16 挑实例（此时 `g7e` 成本约为 `p5` 两倍），选中 `p5` 后再开 FP8，**但没有回头重选实例**；而在 `Gemma 4 31B BF16` 上，单张 `p5` 显存余量不足（表注 c 称默认设置 KV 缓存不足），其“权重能装进单卡就设 TP1”的规则停留在 `g7e/1` 且未触发 TP 加倍，错失了 MARS 的 `p5/4`（按单卡折算价便宜 2.23×）。
- **框架与硬件强耦合**：在 BF16 下，TensorRT-LLM 在 `g7e` 上的单卡吞吐达 vLLM 的 **1.62 倍**，但在 `p5` 上反而是 vLLM 更便宜。
- **纯仿真器失灵反例**：作者移植纯仿真规划器 Vidur-Search 在新硬件上跑选型，最终选中的栈比真机实测最优配置**贵了 2.19 倍**。
- **搜索成本透明账**：Qwen3 4B 分别测 24 / 32 次（耗 **12.9 / 9.5 GPU 小时**），Gemma 4 31B 各测 16 次（耗 **18.2 / 10.1 GPU 小时**）。第一轮 8 次压测开销约等于跑完整个 Protocol-Tuned，且在可比算力下即追平或反超。

### 8 项 Amazon 生产负载收益拆解（Section 5.3）

【官方披露】在商品属性抽取、文本生成、LLM-as-Judge、物品分组与蒸馏打标等 8 项线上与离线负载（1.7B–24B）中，成本下降 **18%–65%（中位数 20.5%）**：离线批处理把静态批处理换为连续批处理直接省下 **65%**；调优调度与内存参数使吞吐约翻倍（原文括号注 `46%–51%`——【编辑推演】按 2× 吞吐折算约对应降本 50%，疑似原文将降本幅度标入吞吐括号，读者宜按此核对）；FP8 在 9B 生成模型省 20%（部署业务质量波动在 `±0.6 pp` 内）、长输入短输出评委省 21%、24B H100 省 30%；每季度随推理引擎升级重跑一次 MARS 还能再挤出约 **20%** 降本。

---

## 4. 真实踩坑与四条硬局限：别把 TTFT 达标误当成体验流畅

【官方披露】MARS 作者非常坦诚地记录了生产部署的四个教训与局限，这些正是工程选型最易踩雷处：

1. **TTFT-only 约束会放行“极慢吐字”**：Table 1 中 Mistral Small 24B FP8 与 Gemma 4 31B FP8 虽满足 `P99 TTFT ≤ 2,000 ms`，但 **P99 TPOT（每输出 Token 耗时）高达 312.0 ms 与 191.1 ms**（折算约 3.2 与 5.2 tok/s）！对交互式对话用户来说明显卡顿。
2. **FOF 未按硬件家族分桶引发连锁启动失败**：在一次搜索中，32 次压测竟有 **14 次**栽在 `TensorRT-LLM 1.2.1 + FP8 KV cache` 上——它在 `g7e` 与 `g6` 上根本起不来。作者反思，如果把 FOF 键值从 `(framework, knob, value)` 改为包含 `instance_family`，可避免绝大多数无效浪费。
3. **无输出质量下界保护**：主实验假定 FP8 质量仅由精度元组决定，未给不同量化核测精度衰减；论文提醒生产上线 FP8 必须搭配业务质量评测门（如 OptiKIT 的思路）。
4. **单次噪声与“整机计费”假设**：一次抖动的 90 秒探测可能让二分并发提前截断、吞吐腰斩；且若只部署单副本而非填满整机，`Gemma 4 31B BF16` 上 MARS 相对 Protocol-Tuned 的 **2.23× 优势会缩水为打平**。

> **横向对照：与 AWS 2026 年 12 月 30 日 HyperPod 推理推荐博客的互补视角**
> 2026 年 12 月 30 日 AWS 刚发布 SageMaker HyperPod 集群原生的推理推荐功能（`CreateAIRecommendationJob` + `ClusterConfig`），它支持在用户自有 EKS 集群临时拉起压测节点并自动输出 K8s `deployment.yaml`。有趣的是，该博客同样展示了极其克制的实测边界：在 `Llama-3.2-3B-Instruct`（`ml.g7.12xlarge`）上，用 200 条合成短对话训练的 EAGLE 3 草稿模型接收率仅 **23%**，在 256 并发下吞吐掉至基线的 **51%**；换成 3,000 条 Magpie 对话把接收率拉到 **44%** 后，在 4 并发快 13%、40 并发反而慢 4%；而内核调优跑了 12 分钟未找到适用核。**这印证了 MARS 的核心判断：没有结合真实流量与目标硬件的闭环实测，任何“理论优化”都可能反向拖慢系统。**（另注：MARS 原文引用了开源仓库地址，但标注代码将于 **2027 年 2 月 20 日后**开放，目前尚不可独立复现。）

---

## 5. 五层视角与工程迁移清单

从五层看，MARS 是典型的 **Eval & Infra** 层标杆工作，并横跨 **Runtime**（vLLM / TRT-LLM 引擎行为）与 **Model**（精度与 TP 切分交互）。对比本库已收的 `CommunityKV`（免训练 KV 图稀疏，主打单并发长输出显存带宽墙），MARS 解决的是高并发集群上线前的**“买什么卡、用哪套引擎、开不开 FP8”**经济学总账。

- **哪些机制值得直接借鉴**：① 把“实例 + 框架 + 精度 + TP”放进同一张候选网格联合搜索，坚决杜绝先锁卡再调参；② 建一份轻量级 Roofline 粗排器 + 少量真机压测重校准，比纯仿真可靠得多；③ 失败统计键必须带上硬件代际（避免 Blackwell/L4 兼容雷区）；④ 赢家配置上线前至少复跑 2–3 次稳态压测，剔除 90 秒抖动偏差。
- **什么时候适合 / 不适合**：适合多款开源模型日均消耗数千美元以上 GPU 账单、或每季度升级 vLLM/TRT-LLM 的团队；不适合单张卡低频实验（搜索本身要花 10–18 GPU 小时）或强制依赖闭源 API 托管服务的场景。
- **仍未解决的问题**：缺少 **P99 TPOT / ITL** 联合硬约束、缺少长文档（如 64k–128k Agent 上下文）与多模态输入验证、缺少非 NVIDIA 芯片（如 Trainium）校准数据，且当前论文代码尚未公开。

---

## 原文出处与阅读延伸

- **arXiv 论文**：*Surrogate-Guided Measured Search for Cost-Efficient LLM Serving Configurations*（`arXiv:2612.40066v1`，2026-12-23，AAAI 2027 DAI Workshop 接收，Vishwanath Kumaraswamy 等 31 位作者，Amazon / Together AI / NVIDIA）— <https://arxiv.org/abs/2612.40066>（完整 HTML：<https://arxiv.org/html/2612.40066v1>）
- **相关官方工程对照**：*Amazon SageMaker Optimized Generative AI inference recommendations are now available on your Amazon SageMaker HyperPod clusters*（2026-12-30）— <https://aws.amazon.com/blogs/machine-learning/amazon-sagemaker-optimized-generative-ai-inference-recommendations-are-now-available-on-your-amazon-sagemaker-hyperpod-clusters/>
- **注**：论文声明代码将于 2027 年 2 月 20 日后在 `https://github.com/amzn/MARS` 释放，本次核验尚未公开访问。
- **站内延伸**：[演化搜索与自动验证闭环](../../../patterns/evolutionary-agent-optimization/) · [CommunityKV 长上下文稀疏解码](../aws-communitykv/) · [AgentCore 成本可视化分析](../aws-agentcore-cost-visibility/)
