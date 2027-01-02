## 1. 把推理调优搬回真实 HyperPod 集群，但别盲信“默认开启优化”

2026 年 12 月 30 日，AWS 在 Machine Learning Blog 发布 **《Amazon SageMaker Optimized Generative AI inference recommendations are now available on your Amazon SageMaker HyperPod clusters》**（作者：Ayush Kumar、Shashi Kiran、Ram Vittal）。此前 SageMaker 推理配置推荐只能在托管侧临时实例上压测；本次更新通过 `ComputeSpec.ClusterConfig` 在客户 EKS HyperPod 集群内临时扩容一台压测节点、VPC 内直连压测并导出 `deployment.yaml`（安装推理算子时附加 `InferenceEndpointConfig`）。

最值得精读的是作者**完整公开了多组“没跑赢基线”的实测反例**：合成模板训出的 EAGLE 3 草稿模型高并发吞吐跌至基线 51.2%、内核调优器 12 分钟返回 0 个可用配置、16 次任务有 9 次因容量不足 1 分钟内失败，以及替代分词器令吞吐虚高 17%。

> **30 秒大白话速懂**　给模型选部署参数就像给外卖厨房配炉灶和帮厨。过去只能在厂家样板间试菜，搬回门店还要手抄配方；现在系统把临时试菜车开进你家后厨用模拟订单实测，测完开走并留成绩单。这次实测还证明：配一个“猜菜帮厨”（投机解码）如果练的菜谱太假，或订单挤爆柜台，反而比单人炒菜慢将近一半。

> **核心结论速览**　【官方披露】在 `ml.g7.12xlarge`（双卡 RTX PRO 4500 Blackwell，32 GB/卡）上压测 `Llama-3.2-3B-Instruct`（张量并行 `TP=1` 即单卡放完整模型，合成流式对话，平均输出 64 Token）时，200 条模板对话训出的 EAGLE 3 草稿模型仅获 23% 平均接受比例（每步 1.69 Token），256 并发下输出吞吐为 3,309.78 tok/s，仅为无优化 vLLM 0.35.0 基线（6,466.74 tok/s）的 51.2%。换用 3,000 条 Magpie 对话将接受比例提到 44% 后，低并发 4 时反超基线 13.1%，但并发升至 32 和 40 时转为慢 2% 和 4%。上述吞吐受 TinyLlama 分词器影响，较 Llama 3.2 服务端实计偏高 17%（折算须 `÷ 1.17`）。

---

## 2. 六步控制流与集群隔离边界

过去在 SageMaker AI 上做推理参数寻优，只能测托管实例上的 Endpoint 配置，无法复现客户 HyperPod 集群里的 VPC 拓扑、Kubernetes 调度策略和实际镜像版本。新模式在每个集群只需部署一次 CloudFormation 栈（原文实测达 `CREATE_COMPLETE` 用时 1 分 55 秒），创建跨账号/服务假扮的 IAM 执行角色、调用方策略、压测器安全组（同一 VPC 仅建一个，第二集群需复用其 ID）、目标命名空间，以及优先级为 `0` 且 `preemptionPolicy: Never` 的 `PriorityClass`。

```mermaid
flowchart LR
    U["调用 CreateAIRecommendationJob<br/>(传入 ClusterConfig + 目标指标)"] --> S1["1. 集群预检<br/>校验 IAM / 命名空间 / 限额<br/>失败即中止，不扩容节点"]
    S1 --> S2{"2. OptimizeModel=true?"}
    S2 -- "吞吐目标" --> OPT1["SageMaker 训练作业<br/>训 EAGLE 3 草稿模型"]
    S2 -- "TTFT 目标" --> OPT2["SageMaker 训练作业<br/>执行 Kernel Tuning"]
    S2 -- "成本目标 / 跳过" --> S3["3. 临时扩容 1 台压测节点<br/>(PreferNoSchedule 污点)"]
    OPT1 --> S3
    OPT2 --> S3
    S3 --> S4["4. 逐个部署候选 Deployment<br/>VPC 内 ml.m5.4xlarge 运行 AIPerf<br/>(无代理直连压测)"]
    S4 --> V{"干扰与健全性校验<br/>(是否被抢占/环境异常?)"}
    V -- "被干扰" --> DROP["剔出排名并标注状态"]
    V -- "有效 / 降级" --> S5["5. 删除候选服务并移除压测节点<br/>(不驱逐业务节点)"]
    S5 --> S6["6. 写入 S3 与模型注册表<br/>deployment.yaml + ExpectedPerformance"]
```

这一控制流把**昂贵的模型优化**和**集群压测**做了时间解耦：优化步骤（如 EAGLE 3 训练）跑在客户账户的 SageMaker 训练作业里，只有优化全部完成后才会往 HyperPod 集群添加压测节点，避免昂贵的集群节点空等。压测流量则来自一台挂载进同一 VPC 的 `ml.m5.4xlarge` 训练作业（内置 NVIDIA AIPerf），不经过外部代理，测得的是客户端视角延迟与吞吐。

### 两种模式的核心差异

| 维度 | 托管实例模式（默认） | 集群模式（`ComputeSpec.ClusterConfig`） |
| :--- | :--- | :--- |
| 候选运行位置 | SageMaker 临时拉起的 `ml.*` 实例 | 向客户 HyperPod 集群临时加入的 1 台节点 |
| 单作业对比实例数 | 最多 3 种（`InstanceTypes`） | 仅 1 种（`NodeLimits` 限单条，`MaxNodes: 1`） |
| 模型优化运行位置 | SageMaker 训练作业（计入训练配额） | 同左，不在 HyperPod 集群内运行 |
| 导出产物 | SageMaker Endpoint 配置 | 实测 `deployment.yaml` / `InferenceEndpointConfig` |
| 集群侧前置依赖 | 执行角色 | 每集群 1 套 CloudFormation 栈、EKS `API` 认证模式、`Continuous` 扩容 |
| 计费构成 | 临时实例 + 优化作业 | 集群压测节点 + `ml.m5.4xlarge` 压测机 + 优化作业 |

### 生产集群“零扰动”约束与测量可信度标记

在共享生产集群里，自动化压测最怕抢占在线服务或被邻居噪音污染数据。系统设计了四道隔离：压测节点打上 `PreferNoSchedule` 污点（Kubernetes 软隔离：尽量不调度业务 Pod 到此节点，但非硬性禁止）；候选 Pod 优先级为 `0` 且绝不抢占业务 Pod，但高优先级业务 Pod 可以抢占候选；不 drain/cordon 既有节点；不向线上 serving 命名空间部署。需要注意一个**队列借用陷阱**：如果集群启用了 HyperPod 任务治理（基于 Kueue 调度队列），若本团队把空闲配额借给了其他团队，提交压测候选可能会收回配额并抢占对方正在跑的借用任务。

更务实的是，它在结果里内置了显式可信度标记，而不是一律“标绿推荐”：

- `MeasurementValidity = unvalidated`：无法在节点上跑完所有检查。
- `MeasurementDegraded = true`：检查通过，但某项证据较弱（如本文两次实验均触发了启动检查 `starting_state_sane` 弱化通过，具体子检测项原文片段未展开【待核实】，AWS 明确提示应把结果视为“参考指示”而非“确认承诺”）。
- `MeasurementSweepIncomplete`：并发扫描中仅部分档位产出了可用测量。
- `MeasurementRecoveredFrom`：测量已完成后作业中断，仍保留该测量值并注明终态。

---

## 3. 实验拆解：为什么 EAGLE 3 和内核调优双双“没赢”？

实验模型为 `Llama-3.2-3B-Instruct`，运行在单台 `ml.g7.12xlarge`（2 张 32 GB NVIDIA RTX PRO 4500 Blackwell GPU，每个候选 `TP=1` 只占 1 张卡）。所有测量均为合成流式对话请求，平均输出 64 Token（标准差 10），每档预热 30 秒。指标中 **TTFT** 为首字响应时间，**ITL** 为相邻生成 Token 间隔时间。**先说一个关键口径警告**：由于 Llama 3.2 分词器在 Hugging Face 上需要访问审批，AWS 在压测配置里填入了 `TinyLlama/TinyLlama-1.1B-Chat-v1.0` 分词器；该分词器对同一批响应多计了 **17%** 的输出 Token，因此吞吐折算须用 **`÷ 1.17`**（而非 `× 0.83`）——例如基线 `6,466.74 tok/s` 折合约 `5,527 tok/s`，EAGLE 3 `3,309.78 tok/s` 折合约 `2,829 tok/s`。

### 吞吐目标实验（100 输入 Token，每档 3,000 请求）

优化阶段在 `ml.g7.12xlarge` 上基于 200 条短合成模板对话（具体生成模板未公开【待核实】）训练 EAGLE 3 草稿模型（每次提议 3 个 Token），对比三种候选：

| 候选方案（名次） | 并发 | 输出吞吐 (tok/s) | TTFT p50 / p99 (ms) | ITL p50 (ms) | 请求延迟 p50 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| vLLM 0.35.0 无投机解码（第 1） | 64 | 4,799.84 | 46.71 / 181.57 | 12.59 | 987.11 |
| vLLM 0.35.0 无投机解码（第 1） | 128 | 5,993.76 | 76.93 / 410.34 | 20.19 | 1,582.81 |
| vLLM 0.35.0 无投机解码（第 1*） | 256 | **6,466.74** | **146.28 / 849.97** | **37.75** | **2,942.01** |
| vLLM 0.35.0 + EAGLE 3（第 2） | 64 | 2,678.52 | 96.58 / 138.93 | 22.71 | 1,765.57 |
| vLLM 0.35.0 + EAGLE 3（第 2） | 128 | 3,050.55 | 170.51 / 457.70 | 39.82 | 3,096.73 |
| vLLM 0.35.0 + EAGLE 3（第 2*） | 256 | 3,309.78 | 315.85 / 1,019.31 | 72.78 | 5,650.38 |
| vLLM 0.34.0 + EAGLE 3（第 3*） | 256 | 3,300.78 | 316.66 / 1,033.83 | 73.04 | 5,672.86 |

`*` 为系统用于排名的最高吞吐档位（`vLLM 0.34.0 + EAGLE 3` 仅摘录 256 并发代表行，并非缺失 64/128 测量）。256 并发下挂上 EAGLE 3 后吞吐为基线的 `3,309.78 / 6,466.74 ≈ 51.2%`（接近腰斩），中位 TTFT 从 146.28 ms 升至 315.85 ms（增幅约 115.9%）。系统诚实标记了 `NotApplied` 并把无投机解码基线排在第一。**值得留意的反常细节**：并发 64 时开 EAGLE 3 后 TTFT 中位数翻倍（46.71→96.58 ms），但 **p99 反而从 181.57 ms 降至 138.93 ms**，原文未解释原因（可能涉及队列尾延迟波动或弱化启动状态，原因【待核实】）。

**瓶颈机制拆解**：【官方披露】优化作业自评显示，草稿模型提议的 3 个 Token 的平均接受比例为 **23%**（在该均值口径下每步解码平均产出 `1 + 3 × 0.23 = 1.69` 个 Token），且自评仅覆盖 1–16 并发（2/4/8 并发快 2%–16%，1 与 16 并发已变慢）。【编辑推演】一旦进入 64–256 高并发区，GPU 早已从“显存带宽受限”转向“算力受限”。此时多跑草稿模型和验证额外 Token 的矩阵计算开销，彻底吃掉了 1.69× 步长收益；此外，模板化短答案与真实生成分布失配，也直接拉低了接受比例。

### 第二轮对照与 TTFT 目标实验（证明“数据分布”与“并发拐点”的决定作用）

AWS 随后补做了一组高质量草稿训练：使用 `Magpie-Llama-3.1-Pro-MT-300K-Filtered` 中的 3,000 条 Llama 3.1 70B Instruct 生成对话，并在 4–40 并发区间压测。**接受比例从 23% 接近翻倍至 44%（1.91×）**，结果出现清晰的正负交叉：

- 并发 4：开投机解码 `507.93` vs 基线 `449.03` tok/s（约 **+13.1%**）；
- 并发 16：开投机解码仍快 **+5%**；
- 并发 32 / 40：反转为慢 **-2%** 和 **-4%**。

由于推荐器默认只按**最大吞吐所在档位（此处为 40）**做胜负裁决，它依然把无投机解码排在了第一。这意味着：**如果你的线上服务实际跑在 4–16 低并发，盲目只看 Rank 1 会错过最优解，必须翻阅 manifest（压测结果清单）文件头里的分档实测。**

而在 TTFT 优化任务（512 输入 Token，每档 100 请求）中，内核调优作业跑了 12 分钟后返回“无可用调优配置”（该模型在 RTX PRO 4500 上暂无可调内核），最终仍退回默认 vLLM 内核：推荐档位为并发 8，vLLM 0.35.0 中位 TTFT `30.06 ms` / p99 `39.10 ms` / 吞吐 `853.83 tok/s`（vLLM 0.34.0 同档中位 `30.42 ms` / p99 `34.03 ms` / `846.45 tok/s`；若该任务同样沿用 TinyLlama 分词器，吞吐亦须按 `÷ 1.17` 折算，原段落未单独重申【待核实】）。

---

## 4. 成本账本、时间开销与真实踩坑清单

以下是原文披露的调用配置简化骨架（按官方 SDK 示范整理，省略占位 ARN）：

```python
# 官方博客示范 API 调用简化版（未在无外网沙箱执行）
client.create_ai_recommendation_job(
    AIRecommendationJobName="llama32-3b-throughput-g7",
    ModelSource={"S3": {"S3Uri": "s3://.../models/Llama-3.2-3B-Instruct/"}},
    OutputConfig={"S3OutputLocation": "s3://.../recommendations/"},
    PerformanceTarget={"Constraints": [{"Metric": "throughput"}]},  # 集群模式暂不支持数值目标阈值
    AIWorkloadConfigIdentifier="llama32-3b-throughput",
    RoleArn=execution_role_arn,
    OptimizeModel=True,
    ComputeSpec={
        "ClusterConfig": {
            "ClusterArn": cluster_arn,
            "Namespace": "my-namespace",
            "ComputeAllowance": {
                "NodeLimits": [{"Selector": {"InstanceType": "ml.g7.12xlarge"}, "MaxNodes": 1}]
            },
        }
    },
)
```

在时间和隐性成本方面，【官方披露】给出了非常实在的账单提示：

- **吞吐任务总耗时 2 小时 32 分钟（152 分钟）**：EAGLE 3 优化占 81 分钟（4 个 `ml.g7.12xlarge` 训练作业：10 分钟草稿训练 + 33 分钟对比评测 + 隐含约 38 分钟的 2 步数据准备）；集群节点申请到首请求 12 分钟；3 候选 × 3 并发压测 58 分钟（分项相加约 151 分钟，差 1 分钟属取整）。
- **TTFT 任务总耗时 64 分钟**：其中内核调优空跑 12 分钟。
- **容易被忽视的账单黑洞**：部分优化训练作业结束后会把实例留在 **Warm Pool（保活热池）长达 30 分钟**，而热池时间照常计费——最坏情况下若 4 个训练作业全部滞留热池，额外计费时长可达 `+120 分钟`。原文未披露各实例单价，精确费用公式为：`总成本 = C_node × T_bench + C_loadgen(m5.4xl) × T_load + Σ(C_train × (T_train + T_warmpool))`，其中单价变量随区域和折扣而异【待核实】。
- **高失败率与前置硬门槛**：原文跑的 16 次推荐作业里有 **9 次（56.25%）** 在约 1 分钟内因 `INSUFFICIENT_CAPACITY_ERROR` 失败（集中在 `ml.g5.xlarge~8xlarge` 及 `ml.g6.12xlarge`），原因是压测节点只会落在 VPC 子网 ID 字典序最小（lowest-ID）的那个可用区；老集群若未先执行 `UpdateClusterSoftware` 补丁，作业结束后**无法自动删除压测节点**，会导致节点持续计费！
- **其他已知边界**：目前仅开放 7 个 AWS 区域（含新加坡、东京、美东/美西、法兰克福、爱尔兰），集群模式 `PerformanceTarget` 暂不支持数值上限（填了会被忽略或拒收），单账户每集群每实例仅允许 1 个未完成作业（全账户上限 4 个），且要求 `boto3/botocore >= 1.45.4` 或 AWS CLI `>= 2.44.4`。本轮抓取截断，未能直接读取博客 `Step 6` 与文档 `Considerations` 尾段全部限额条目【待核实】。

---

## 5. 五层视角与工程迁移建议

从系统栈来看，本文核心落在 **Runtime（集群临时节点、VPC 直连无代理压测）** 与 **Eval & Infra（并发扫描、分词器口径、测量降级标签）** 两层，并直接与 **Model 层（草稿模型训练分布、硬件内核适配）** 耦合。相比侧重低采样代理建模寻优的研究路线，AWS 工程线提供的是“少启发式、重真机实测与 Kubernetes 交付闭环”的托管基础设施。

**工程迁移五问**：
1. **值得直接借鉴的机制**：将“被干扰/弱校验”的基准明确标出（`MeasurementDegraded` / `NotApplied`），禁止静默标绿；把优化训练与压测节点生命周期解耦，避免 GPU 节点空等；压测前校验分词器一致性与可用区库存。
2. **适合采用的场景**：已在 EKS HyperPod 托管开源权重、需要定期对新版本 vLLM/SGLang 与真实业务流量分布做回归压测，且团队有现成配额与 S3 模型的平台组。
3. **不适合采用的场景**：仅想快速横向对比多种 GPU 实例型号（托管模式支持单次 3 种）、跑在非 EKS Slurm 集群，或对短时间突发低并发场景只想省钱且无精力看分档报告的小团队。
4. **最容易踩的坑**：用错替代分词器导致吞吐虚高；忽视训练作业 30 分钟 Warm Pool 计费；VPC 字典序最小子网恰好缺 GPU 卡；Kueue 开启配额出借导致压测反抢邻居任务；老集群未打补丁导致临时节点删不掉。
5. **仍未解决的问题**：缺乏跨多种实例规格的联合自动寻优、缺少数值型 SLO 约束（如强制 `p99 TTFT <= 200ms`）在集群模式下的原生支持，以及自动化报告默认按最高并发档排序可能误导低并发业务。

【独立证据】无（本文所有表内数字、失败计数与约束均核自 AWS 官方博客与官方文档，仅完成算术复算；未在真实 AWS HyperPod 集群中复现部署或计费验证）。

---

## 原文出处与阅读延伸

- **AWS 官方技术博客**：[Amazon SageMaker Optimized Generative AI inference recommendations are now available on your Amazon SageMaker HyperPod clusters](https://aws.amazon.com/blogs/machine-learning/amazon-sagemaker-optimized-generative-ai-inference-recommendations-are-now-available-on-your-amazon-sagemaker-hyperpod-clusters/)（2026-12-30，Ayush Kumar、Shashi Kiran、Ram Vittal）
- **AWS 官方开发者文档**：[Get inference recommendations on a SageMaker HyperPod cluster](https://docs.aws.amazon.com/sagemaker/latest/dg/generative-ai-inference-recommendations-hyperpod.html)（2026-12-17）
- **站内延伸**：[Harness Engineering 词条](../../../concepts/harness-engineering/) · [下一代 AgentCore 运行时：亚 2 秒 Firecracker 隔离与缩容至零](../aws-agentcore-nextgen/) · [CommunityKV 图社区检索加速长上下文推理](../aws-communitykv/)
