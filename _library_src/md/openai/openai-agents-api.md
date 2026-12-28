## 阅读导引

> **30 秒大白话速懂**　同样是批量审查，客户可能同时给正确性、完整性和操作耗时打分。读案例时要保留客户自己的指标名称，才知道哪些数字能和自家业务对照。

> 编者导读：2026 年，OpenAI 分两步将自家打磨成熟的 Codex 智能体基础设施全面对外开放——先是在 **4 月 15 日**推出 **Agents SDK 重大升级（`openai-agents>=0.14.0`）**，将模型原生 Harness、统一 `Manifest` 工作区抽象与“Harness 和算力解耦”的原生沙箱执行交到开发者手中；随后在 **9 月 10 日**发布 **Agents API（公测）**，让开发者只需单次 API 调用即可在云端拉起由 OpenAI 全权运维、且随新模型同步演进的开源 Codex Harness，配齐自动上下文压缩、工具按需检索（Tool Search）、编程式工具调用与并行子智能体编排。本文综合深度编译两篇官方发布原文，完整呈现 OpenAI Agent 平台的两阶段架构蓝图。

在将 Codex 与 ChatGPT for Work 推向全球数百万用户的过程中，OpenAI 总结出了一条朴素但极其关键的工程结论：**要让长周期智能体在生产环境中真正好用，单靠最强模型远远不够**。实用级智能体必须同时具备两根支柱：其一是能够精细管理上下文、高效调度海量工具并协调多子智能体的 **Model-Native Harness（模型原生脚手架）**；其二是能让智能体稳定运行数小时乃至数天、安全读写文件、执行代码并持久化中间结果的**受控沙箱基础设施**。

在 Agents SDK 升级之前，开发者在从原型走向生产时往往陷入“不可能三角”：
- **模型无关（Model-Agnostic）框架**：灵活性高，但往往无法充分发挥前沿模型的原生能力；
- **模型厂商传统 SDK**：离模型更近，却通常缺乏对 Harness 内部机制的透明可控性；
- **黑盒托管 Agent API**：上手最简单，但严格限制了智能体的运行位置以及访问企业敏感数据的方式。

2026 年 4 月与 9 月的两次连续发布，正是 OpenAI 针对这一三角困局给出的分层解法：**Agents SDK** 提供高度可定制、自带原生沙箱抽象的开发框架；**Agents API** 则将完整的开源 Codex Harness 直接云端托管化，同时保留“算力沙箱自选”的开放架构。

## 第一阶段（Agents SDK 进化）：模型原生 Harness 与 Manifest 沙箱抽象

2026 年 4 月 15 日，OpenAI 面向所有 API 客户正式发布了升级版 **Agents SDK**（率先在 Python `openai-agents>=0.14.0` 上线，TypeScript 支持列入后续路线图）。开发者只需寥寥数十行代码，就能赋予智能体一个受控工作区、明确边界指令以及文件取证能力：

```python
# pip install "openai-agents>=0.14.0"
import asyncio, tempfile
from pathlib import Path
from agents import Runner
from agents.run import RunConfig
from agents.sandbox import Manifest, SandboxAgent, SandboxRunConfig
from agents.sandbox.entries import LocalDir
from agents.sandbox.sandboxes import UnixLocalSandboxClient

async def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        dataroom = Path(tmp) / "dataroom"
        dataroom.mkdir()
        (dataroom / "metrics.md").write_text(
            "# Annual metrics\n\n"
            "| Year | Revenue | Operating income | Operating cash flow |\n"
            "| --- | ---: | ---: | ---: |\n"
            "| FY2025 | $124.3M | $18.6M | $24.1M |\n"
            "| FY2024 | $98.7M | $12.4M | $17.9M |\n",
            encoding="utf-8",
        )

        agent = SandboxAgent(
            name="Dataroom Analyst",
            model="gpt-5.4",
            instructions="Answer using only files in data/. Cite source filenames.",
            default_manifest=Manifest(entries={"data": LocalDir(src=dataroom)}),
        )

        result = await Runner.run(
            agent,
            "Compare FY2025 revenue, operating income, and operating cash flow with FY2024.",
            run_config=RunConfig(
                sandbox=SandboxRunConfig(client=UnixLocalSandboxClient()),
            ),
        )
        print(result.final_output)

if __name__ == "__main__":
    asyncio.run(main())
```

### 1. 更贴合前沿模型习性的 Harness 原语
新版 Agents SDK 将前沿智能体系统正在收敛的标准原语全部纳入开箱即用的 Harness 层，使执行路径贴合模型在训练中形成的最优操作模式，大幅提升长周期与多工具协作的稳定性：
- **标准化能力原语**：通过 **MCP** 接入外部工具、通过 **Skills** 实现指令渐进式披露、通过 **`AGENTS.md`** 加载仓库/项目级自定义指令；
- **Codex 风格本地计算工具**：内置代码执行工具 **`shell`** 与增量代码编辑工具 **`apply_patch`**，配合可配置记忆（Configurable Memory）与沙箱感知编排（Sandbox-Aware Orchestration）。

### 2. 原生沙箱执行与跨云可移植 `Manifest`
开发者既可自带沙箱，也可直接调用内置集成的 7 家主流沙箱服务商：**Blaxel、Cloudflare、Daytona、E2B、Modal、Runloop、Vercel**。为了消除各家沙箱环境配置碎片化，SDK 引入了 **`Manifest` 工作区抽象**：允许统一声明本地文件挂载、输出目录定义，以及直接从 **AWS S3、Google Cloud Storage、Azure Blob Storage、Cloudflare R2** 拉取数据。这样，同一份工作区定义可以从本地开发原型无缝迁移至生产集群，同时也为模型提供了稳定可预期的数据路径结构。

### 3. Harness 与算力解耦：安全、持久与弹性扩展的三大红利
Agents SDK 强调了一项贯穿整个 2026 年 OpenAI 架构设计的核心原则——**将 Agent Harness（控制面与推理循环）与 Compute Sandbox（代码执行面）彻底解耦**：
- **默认假设被攻击的安全性**：智能体系统必须默认随时面临 Prompt Injection 与数据外泄企图；把 Harness 与执行容器拆开，就能把敏感 API 凭证与核心密钥彻底挡在模型生成代码运行的容器之外；
- **持久化执行（Durable Execution）**：当智能体状态被外置管理，单个沙箱容器意外崩溃或超时过期不再意味着整场任务报废——依托内置的 **Snapshotting（快照）** 与 **Rehydration（状态水合恢复）**，SDK 能在全新容器中直接从上一个检查点无缝续跑；
- **多容器弹性扩展**：单次运行可按需挂载一个或多个沙箱、仅在需要执行代码时才拉起沙箱、把不同子智能体路由到彼此隔离的容器并行冲刺。

## 第二阶段（Agents API 公测）：单次 API 调用拉起全托管 Codex 云端智能体

五个月后的 2026 年 9 月 10 日，OpenAI 进一步推出 **Agents API（Public Beta）**。如果说 Agents SDK 是给团队提供自己托管运行的框架，那么 Agents API 则是**把驱动 Codex 的全套 Harness 与长程运行基础设施直接托管在 OpenAI 云端**，通过一个极简的会话接口对外开放：

```javascript
import OpenAI from "openai";

const client = new OpenAI();

const session = await client.beta.agents.sessions.create({
  agent: {
    model: "gpt-6-astra",
    tools: [
      {
        type: "mcp",
        server_label: "observability",
        transport: {
          type: "http",
          server_url: "https://observability.example.com/mcp",
        },
      },
    ],
    multi_agent: { enabled: true, max_concurrent_subagents: 3 },
  },
  vault_ids: ["vault_YOUR_VAULT_ID"],
  environment: {
    type: "openai_hosted",
    capability_directories: ["/workspace/capabilities/skills"],
  },
  input:
    "Investigate service-api's elevated 5xx rate over the last 30 minutes. " +
    "Delegate deployment, error, and dependency analysis to subagents. " +
    "Save findings, evidence, and recommended mitigation in /workspace/outputs.",
});
```

### 灵活的算力底座：自选生态沙箱或 OpenAI Hosted Sandbox
即便 Harness 交由 OpenAI 全托管，开发者对底层算力环境依然拥有完全自主权：
- **OpenAI Hosted Sandbox（同日推出）**：直接复用支撑 Codex 与 ChatGPT 的同款托管沙箱基础设施，支持灵活注入文件、依赖包、Skills 与插件，零运维快速扩容；
- **自有基础设施 / VPC 部署**：保留数据主权与内网直连；
- **9 家一等生态沙箱伙伴**：在原有 7 家（Blaxel、Cloudflare、Daytona、E2B、Modal、Runloop、Vercel）基础上进一步扩容加入 **DigitalOcean** 与 **Oracle**，全面覆盖不同 CPU/GPU/内存规格、冷启动延迟、密钥存储与成本画像需求。

## 随模型共同进化的托管 Codex Harness 核心能力

在工程实践中，每逢新一代前沿模型发布，团队往往不得不耗费大量精力重写自研 Harness 才能吃透新特性。Agents API 提供**版本化的托管 Harness 演进通道**——OpenAI 在训练新模型的同时同步迭代 Harness，并保留了**开源底座透明性**（底层仍运行在公开可审计的开源 Codex Harness 代码库之上）。公测版自带三大重量级 Harness 优化：

1. **跨窗口自动上下文压缩（Automatic Compaction）**：当会话逼近上下文窗口上限时，Agents API 自动压缩早期历史并保留后续推理所需的关键信息，开发者无需手写复杂的摘要裁剪管线即可让智能体连续工作数小时乃至跨天运行。
2. **海量工具高效调度：Tool Search + Programmatic Tool Calling**：
   - **Tool Search（工具按需检索）**：仅在需要时动态加载相关工具定义，既显著削减 Token 消耗与账单成本，又避免频繁修改头部工具定义破坏模型的 **Prompt Cache**；
   - **Programmatic Tool Calling（编程式工具调用）**：允许智能体在代码中并行发起工具调用、串联关联操作并对海量返回数据做本地过滤与聚合，**只把提炼后的有效结果带回模型上下文**，彻底解决大吞吐工具撑爆窗口的顽疾。协议层面全面支持远程 HTTP MCP、自定义 Function 与内置 Web Search。
3. **原生多智能体并行编排（Subagents）**：只需在配置中开启 `multi_agent: { enabled: true, max_concurrent_subagents: 3 }`，主智能体即可将复杂任务拆解为独立子任务分派给多个并行子智能体——每个子智能体拥有独立上下文窗口以保持专注，主智能体负责统筹协调与最终汇总，省去团队自建编排层的沉重负担。

## 真实企业生产基准数据与客户反馈全景

两篇官方文章共披露了来自医疗、法律、金融、物流与企业软件等行业的多家早期标杆客户实测结果，充分印证了“标准化 Harness + 解耦沙箱”在生产环境中的量化收益：

| 客户名称 | 所属领域 / 接入形态 | 核心量化收益与工程反馈 |
| :--- | :--- | :--- |
| **Ciridae** | Agents API | 评测得分从 **0.71 跃升至 0.85**；内置子智能体流开箱即用，实现 **4x 延迟降低** |
| **SafetyKit** | 案件审查流（Agents API） | 在保持原有准确率的前提下，**单案成本下降 60%**，延迟更低且 Token 效率大幅提升 |
| **Hypha** | 金融服务（Agents API） | 通过**将 Agent Harness 与沙箱分离**，智能体**失败响应率骤降 86%** |
| **Dwelly** | 突发峰值负载（Agents API） | 轻松向**数百个异步智能体**扇出任务并延后收集结果，波谷期无需养着闲置基础设施 |
| **Nash.ai** | 全球物流调度（Agents API） | 部署**数千个长周期生产智能体**管理数亿笔配送；Agents API 提供跨小时/跨天的持久会话与故障恢复，Nash 提供对接物理世界的工具环境 |
| **Long Lake** | 多行业 AI 平台 Nexus（Agents API） | OpenAI 提供 Harness，客户保留环境、上下文与 UX，数小时内即可跨住宅服务、建筑等行业拉起新 Agent |
| **WithCoverage / deepsense.ai** | 工程与工作流自动化（Agents API） | 告别手写 Prompt Chain 与自定义基础设施；在真实活跃仓库中端到端完成实现、独立审查、修复与真实浏览器验证 |
| **Oscar Health** | 医疗临床病历（Agents SDK） | 攻克复杂长病历中“精准识别每次就诊边界”的难题，使关键临床记录工作流首次达到生产可用标准（同期还有 Actively、LexisNexis、FurtherAI、Thomson Reuters、Zoom、Tomoro AI 参与内测） |

## 定价、可用性与演进路线对比

无论是全面可用的 **Agents SDK**，还是公测中的 **Agents API**，OpenAI 均采取了极具吸引力的透明定价策略：**不收取任何额外的 Harness 或平台附加费，开发者仅需按标准 API 价格为实际消耗的 Token 与工具（及对应托管沙箱资源）付费。**

| 维度 | Agents SDK（2026.04 升级） | Agents API（2026.09 公测） |
| :--- | :--- | :--- |
| **定位与控制权** | 开发者自行运行并高度定制的开源模型原生框架 | OpenAI 全托管运维的云端持久化 Agent 会话服务 |
| **底层共性** | 共享 Codex 风格工具、MCP/Skills/`AGENTS.md`、沙箱解耦思想 | 直接基于开源 Codex Harness，随 GPT-6 Astra 等新模型版本化同步演进 |
| **沙箱部署模式** | 本地 Unix 沙箱、自建容器或 7 家内置云沙箱（统一 `Manifest`） | OpenAI Hosted Sandbox、自有 VPC 或 9 家一等生态沙箱伙伴 |
| **进阶特性** | 可配置记忆、快照/水合断点续跑；后续推进 TS、Code Mode 与 Subagents | 开箱内置自动压缩、Tool Search、编程式工具调用与并发 Subagents |

通过这两步棋，OpenAI 将“如何把一个强模型真正跑成长周期生产力工具”的工程护城河标准化为全行业可复用的基础设施，让应用开发者得以从重复造循环、修压缩、拼沙箱的泥潭中抽身，把精力重新聚焦于各自独有的领域工具、业务数据与交互体验。

## 原文出处与阅读延伸

- **原文一**：*The next evolution of the Agents SDK*（2026 年 4 月 15 日，OpenAI API Platform）
  - 直链：https://openai.com/index/the-next-evolution-of-the-agents-sdk/
- **原文二**：*Introducing the Agents API*（2026 年 9 月 10 日，OpenAI API / Codex）
  - 直链：https://openai.com/index/introducing-the-agents-api/
