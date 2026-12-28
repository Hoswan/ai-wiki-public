## 1. 范式定位：什么是“决策模型（Decision Model）”？

> **30 秒大白话速懂**　决策模型可以直接给候选项打分，省去生成长段解释再解析的步骤。读调用量时要区分整个服务的累计业务量和某一代模型的表现。

2026 年 12 月 15 日，Google DeepMind 首席科学家 **Felix Yu** 与产品经理 **Sarah McCarthy** 联合发布 **Gemini Decision 2**——Google 最新一代前沿**决策模型（Decision Model）**。它在全球权威第三方评测 **Artificial Analysis Decision Index** 上跃升 **13 分**、以 **79 分**并列榜首，端到端 API 延迟压低至 **120–170 毫秒（ms）**，支持文本、图像、音频、视频与 PDF 全模态及最高 **256K** 超长上下文，同时维持与前代完全一致的极具冲击力的定价：**USD 0.10 / 1M 输入 Token，USD 0 输出 Token 费用**。

Google 报告，**Gemini Decisions API 自推出以来已累计处理超过 300 亿次决策**。这个数字涵盖此前服务期。要理解新一代 Decision 2 的 120–170 毫秒端到端延迟，可以先从它和传统自回归生成模型的输出方式看起。

| 维度 | 传统生成式 LLM（Generative Models） | 决策模型（Gemini Decision 2） |
| :--- | :--- | :--- |
| **核心计算范式** | 逐 Token 自回归解码生成自然语言文本（再由外层解析 JSON 或提取选项） | **单步前向传播（Single Forward Pass）** 直接针对共享输入与一组固定问题输出每个选项的**校准概率分（calibrated probability scores）** |
| **单请求并发判别力** | 多维度打分需冗长输出或拆分多次调用，延迟随问题数线性飙升 | 对同一份共享输入（文/图/音/视/PDF），**单次请求内毫秒级并行评估数百个**是非题、多选题或量表评分题 |
| **计费模型与成本确定性** | 输入 + 昂贵输出 Token + 不可控的隐藏 Thinking Token 账单 | **共享输入仅计费一次（USD 0.10 / 1M input tokens）**，**USD 0 输出 Token、无波动思考 Token 费用**，不管挂多少道判别题都只按共享输入算一次 |
| **典型延迟** | 秒级至数十秒级（含思考与 JSON 生成耗时） | **120–170 ms 端到端 API 延迟**（第三方实测均值约 123 ms） |

> **核心架构价值**：在生产级 Agent 系统中，大量高频环节本质上不是“写文章”，而是**分类、路由、合规审计、质量裁判（LLM-as-a-Judge）、视觉状态核验与 RAG 重排**。过去用生成式 LLM 干判别活，既慢又贵还容易吐出畸形 JSON；决策模型通过“共享前缀编码 + 并行单步概率判别”，从底层彻底重构了判别与控制平面的延迟和经济模型。

---

## 2. 更快更准：基准跃升与五大实战能力飞跃

相比上代 Gemini Decision 1（Artificial Analysis Decision Index 66 分），**Gemini Decision 2 暴涨 13 分至 79 分**，与 GLiDE v1.3 并列全榜第一（显著高于全行业决策模型中位数 68 分），且速度远快于中位数（120–170 ms vs. 行业中位数 ~199 ms）。评测显示，其最大幅度的能力跃升集中在**多步推理、256K 超长上下文评估、量表打分（rubric scoring）、多语言理解与原生多模态判别**。

博客总结了工程落地中获益最大的**五大实战场景**：
1. **超长文档与多轮轨迹评估（Long-Context Evaluation）**：在单次请求中吞吐最高 **256K Token** 的合同、PDF 卷宗或多轮 Agent 完整交互轨迹，一次性并行跑完数十条合规检查与 Rubric 质量打分。
2. **原生图像与视频判别（Image & Video Judgment）**：凭借更强的视觉锚定与视频理解，Agent 可以在点击 UI 前毫秒级核验屏幕状态（screen state verification），或直接对视频帧做并行事件检测与打分。
3. **复杂知识密集型判别**：在 **AA-Omniscience-Decision** 与 **MMLU-Pro** 等硬核知识基准上大幅提分，胜任高门槛专业技术内容快速分级与复杂查询路由。
4. **智能体路由与工具选择（Agentic Routing & Tool Selection）**：更精准的工具使用判断力，让编排器在毫秒内决定“是否需要调工具”、“路由给极速轻模型还是升级至深思大模型”。
5. **上下文内排序与检索重排（In-Context Ranking & Retrieval）**：更强的排序准确率使搜索与 RAG 流水线能在单次 API 调用内对候选文档或商品列表完成高质量 Rerank。

---

## 3. API 形态深解：三种原生判别原语（`noul` / `choice` / `score`）

Gemini Decisions API 通过 `google-genai` SDK（`v1beta`）提供了极为简洁优雅的声明式接口。以下为官方披露的完整 Python 调用范例——**单次调用同时对一段原生视频并行执行三种不同类型的决策问题**：

```python
from google import genai

client = genai.Client(http_options={"api_version": "v1beta"})

result = client.decisions.create(
    model="gemini-decision-2",
    input=[
        {
            "type": "video",
            "uri": "https://storage.googleapis.com/generativeai-downloads/videos/ForBiggerBlazes.mp4",
            "mime_type": "video/mp4",
            "resolution": "low",
        },
    ],
    questions={
        # 1. noul：是非二元概率判别，返回 0~1 之间的校准概率
        "has_fire": {
            "type": "noul",
            "instructions": "Does the video show fire or flames?",
        },
        # 2. choice：带详细判别标准的多选分类
        "format": {
            "type": "choice",
            "instructions": "Classify the video format.",
            "criteria": {
                "advertisement": "Product ad or commercial.",
                "tutorial": "How-to guide or walkthrough.",
                "news": "News report or interview.",
            },
        },
        # 3. score：多档位量表（Rubric）打分，同时输出分值与置信度
        "action_intensity": {
            "type": "score",
            "instructions": "Rate the visual action intensity of the clip.",
            "criteria": [
                "Calm scene with minimal motion.",
                "Moderate movement or cuts.",
                "Fast-paced action with dramatic effects.",
            ],
        },
    },
)

print("has_fire:", round(result.answers["has_fire"].noul, 2))
print("format:", result.answers["format"].choice)
intensity = result.answers["action_intensity"]
print(f"intensity={intensity.score:.2f} confidence={intensity.confidence:.2f}")
```

这套 API 设计的精妙之处在于：
- **内置置信度（`confidence`）与校准概率**：天然支持“高置信度自动放行、低置信度兜底转人工/强模型”的分流策略；
- **零 Prompt 工程解析负担**：彻底告别正则提取选项、JSON Schema 报错重试与思维链输出拖慢延迟的顽疾；
- **原生视频分辨率可控（`resolution: "low"`）**：兼顾视觉判别精度与输入 Token 成本。

---

## 4. 四大实测演示与 Google 内部超大规模生产落地

### 4.1 四大官方实测场景演示（含精确吞吐耗时）

| 演示场景 | 输入模态与任务 | Gemini Decision 2 实测表现 |
| :--- | :--- | :--- |
| **100 PDF 合同审计** | 100 份 PDF 商业协议并行签章核查 | **不到 1 秒**扫完全部 100 份 PDF，精准标出 97 份已签与 3 份未签，并直接钻取高亮缺失的供应商签名处 |
| **原生音频客服路由器（Call Router）** | 呼入客服语音流直接分流至 Billing / IT / Shipping / Sales | **无需独立语音转文字（STT）前置步骤**，单步前向传播直接从原生音频完成路由交接 |
| **高速公路红车计数器** | 视频流上并行运行 10 路是非检测 | **9.7 秒内完成 2,330 次决策打分**，实现 10/10 精准计数驶过的红色车辆 |
| **多模态决策分诊（Triage）** | 4 类多模态场景并行运行 `noul` + 4 选 1 `choice` + `score` 量表 | 并行输出结构化判别信号，直接触发下游确定性工具调用 |

### 4.2 Google 内部核心业务与早期企业客户生产实践

Gemini Decision 2 并非边缘实验品，而是已在 Google 流量最大的两条核心商业产品线上替代传统定制分类器与慢速生成式判别：
- **YouTube 推荐系统内容质量评估**：YouTube 使用 Decisions API 在超大规模下评估内容质量信号。相比生成式 LLM 调用，校准后的概率输出为推荐排序提供了**更快、更准确的质量特征**。
- **Google Shopping 商品报价优选**：Google Shopping 检索团队用 Decisions API 替代复杂规则堆砌，把包含**超过 10 项质量偏好条件的长指令**（如排除高额隐形运费、高总价劣质报价，偏好可靠高性价比卖家）直接压缩为一次高精决策：“这份报价对买家来说是否优质？”

在 Google AI Studio 与 Gemini for business 早期体验计划（EAP）中，外部企业团队同样已跑通三类典型生产流：
1. **异构长文档并行分诊**：跨聊天记录、邮件、手机实拍照片与多页 PDF 一次并行跑完多条策略与分诊规则，借更可靠的置信度自动清除明显不匹配项，大幅削减人工复核工作量；
2. **免 STT 端到端语音质检**：运营团队直接对客服录音做一步到位的质检打分、合规告警与工单路由，省去独立 ASR/STT 管线的延迟与转写误差级联；
3. **视觉巡检与故障严重度定级**：工程团队直接审视图像与视频给告警定级，显著压低传统 CV 告警误报率。

---

## 5. 生态集成、成本细算与客观局限审视

### 5.1 开箱即用的主流框架与云端部署

Gemini Decision 2 已于发布当日全量上线：
- **开发者快速原型**：Google AI Studio 提供免费原型层（no-cost tier）与 Decisions API Playground，配套 Python、JavaScript 与 REST 文档；老用户只需将模型名切换为 `gemini-decision-2` 即可无缝迁移。
- **企业与第三方生态**：在 Google Cloud 的 **Gemini for business** 开启公测；除官方 `google-genai` SDK 外，首日即原生打通 **OpenRouter、LangChain、Vercel、LiteLLM、Pydantic AI、Pipecat、LiveKit 与 OpenCode**（注意 Pipecat 与 LiveKit 的接入，直接服务于超低延迟实时语音/视频 Agent 的打断检测与路由控制）。

### 5.2 单位成本与选型权衡（客观局限提示）

> **理性成本审视**：虽然 `USD 0.10 / 1M 输入 Token + USD 0 输出 Token` 的单价看起来极具杀伤力，但独立评测机构 Artificial Analysis 的数据也揭示了一个重要工程细节——在 Decision Index 评测集上，按每百万次决策任务换算，Gemini Decision 2 的平均任务成本约 **USD 341 / 1M tasks**（高于行业决策模型中位数 USD 137 / 1M tasks）。这意味着：**当你的场景是“单份长输入（长合同/长视频/长历史轨迹）挂载数十至数百道并发问题”时，共享输入只计费一次的摊薄效应惊人，Gemini Decision 2 性价比无敌；但若是极短文本、单一简单二分类的高频调用，仍需对比轻量专用分类器或更便宜的决策模型来核算总成本。**

此外，决策模型天生专注于“给定封闭选项/量表的精准概率判别”，它不能替代生成式模型撰写开放式长文本或编写代码——**最佳实践是将 Gemini Decision 2 作为多智能体系统的“超高速神经控制平面（路由、门控、视觉前置核验、并发护栏与 Rubric 裁判）”，与 Gemini 4 Neon / Carbon 等生成与推理模型强强组合**。

---

## 原文出处与阅读延伸

- **原文标题**：*Gemini Decision 2: A frontier decision model*
- **发布时间**：2026 年 12 月 15 日
- **作者与团队**：Felix Yu（Principal Scientist, Google DeepMind）, Sarah McCarthy（Product Manager, Google DeepMind）
- **原文直链**：<https://deepmind.google/blog/gemini-decision-2-a-frontier-decision-model>
