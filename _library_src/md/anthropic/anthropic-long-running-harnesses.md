## 引言：跨多上下文窗口的“倒班工程师”难题

随着 AI Agent 能力持续增强，开发者越来越多地要求它们承担耗时数小时甚至数天的复杂工程任务。然而，让 Agent 在**跨越多个上下文窗口**的过程中稳定推进，依然是一个棘手的开放问题。

核心症结在于：长周期 Agent 必须以离散的会话（sessions）运行，而**每一个新会话启动时，对上一轮干了什么都毫无记忆**。Anthropic 给出了一个极其贴切的工程隐喻——想象一个由工程师轮班倒的项目组，但每一位刚来接班的新工程师都彻底失忆，完全不知道上一班改了什么代码、留下了哪些坑。既然单个上下文窗口装不下整个大型项目，我们就必须在会话之间搭建一座可靠的状态交接桥。

2025 年 11 月 26 日，Anthropic 工程团队发表了这篇实战总结，围绕 Claude Agent SDK 提出了一套行之有效的**两段式长程 Harness 方案**：由 **Initializer Agent（初始化智能体）** 在首次运行时搭好标准化脚手架，再由 **Coding Agent（编码智能体）** 在后续每个会话中增量推进单个功能，并在收尾时留下可供下一班无缝接手的干净产物。

---

## 一、长周期 Agent 到底难在哪里？

Claude Agent SDK 本身已经内置了 **Compaction（上下文压缩）** 等长程管理能力，理论上能让 Agent 不触碰窗口上限、无限循环工作。但 Anthropic 实测发现，**仅靠压缩远远不够**——即便用当时最顶尖的编码模型 **Claude Opus 4.5**，如果只给它一句高层提示词（例如“构建一个 `claude.ai` 克隆版”）并让它在多窗口循环里自由发挥，最终产出的 Web 应用依然远达不到生产级质量。

深入复盘轨迹后，Anthropic 归纳出两种反复出现的致命失败模式：

1. **企图“一把梭哈（one-shot）”导致烂尾**：Agent 往往试图在单个窗口内做太多事，结果实现到一半上下文耗尽，被迫切入下一个会话。新会话面对的是半拉子代码且毫无文档记录，只能靠瞎猜现状，把大量时间浪费在“先把应用修到能跑起来”上。即便开启 Compaction，摘要也常常无法把精准的工程上下文无损传递给下一班。
2. **过早宣布胜利（premature completion）**：到了项目中后期，新启动的 Agent 实例环顾四周，发现已经有不少功能写好了，便误判任务已经完成，草草收工。

由此，问题被清晰拆解为两个工程目标：第一，在开局就铺设覆盖全部目标功能的环境骨架，迫使后续工作按特性逐个推进；第二，要求每个会话只做增量交付，并在结束前让代码库回到**“Clean State（干净状态）”**——即没有重大 Bug、结构整洁、文档齐全，随时可以直接合入主分支，下一位接班者无需先收拾烂摊子就能直接开发新功能。

为此，Anthropic 设计了双角色协同结构（注：二者共享完全相同的系统提示词、工具集与底层 Harness，区别仅在于首轮用户提示词不同）：

- **Initializer Agent（初始化智能体）**：仅在第一次会话运行，负责生成环境启动脚本 `init.sh`、进度日志 `claude-progress.txt`、完整功能清单 `feature_list.json`，并打下初始 `git commit`。
- **Coding Agent（编码智能体）**：负责此后每一次会话，严格按单功能增量开发，验证通过后提交规范的 Git 记录并更新进度日志。

> **核心洞见**：这套实践的灵感并非凭空发明，而是直接提炼自优秀人类软件工程师的日常协作纪律——用结构化任务板、`claude-progress.txt` 与 Git 提交历史，让一个“全新失忆窗口”在几十秒内快速建立项目全局认知。

---

## 二、环境管理：把软件工程纪律编码进脚手架

早在更新版 Claude 4 提示词指南中，Anthropic 就提出多窗口工作流应对“第一个窗口使用专属提示词”。在本文中，作者进一步拆解了决定成败的三大环境支柱：

### 1. Feature List（结构化功能需求清单）

为了同时遏制“一把梭哈”和“半途宣布完工”，初始化智能体必须先把用户的一句话需求展开为一份极其详尽的功能清单。在构建 `claude.ai` 克隆版的实验中，这份清单拆解出了 **超过 200 项具体端到端功能**（如“用户可以新建对话、输入查询、按回车并看到 AI 回复”），并且**初始状态全部标记为失败（`passes: false`）**：

```json
{
  "category": "functional",
  "description": "New chat button creates a fresh conversation",
  "steps": [
    "Navigate to main interface",
    "Click the 'New Chat' button",
    "Verify a new conversation is created",
    "Check that chat area shows welcome state",
    "Verify conversation appears in sidebar"
  ],
  "passes": false
}
```

针对编码智能体，提示词设立了严格的红线：**只允许修改 `passes` 字段的状态**，并附上强硬措辞——“严禁删除或篡改测试用例，因为这会导致功能缺失或遗留缺陷（It is unacceptable to remove or edit tests...）”。

一个非常实用的工程经验是**格式选型**：经过反复实验，Anthropic 最终选择 **JSON** 而非 Markdown 来存储功能清单，因为实测表明，模型对 JSON 文件执行越权改写或误删条目的概率显著低于 Markdown 文件。

### 2. Incremental Progress（单特性增量推进与干净收尾）

有了完整清单打底，编码智能体被严格限定**每次会话只攻克一个功能**。这一约束立竿见影地治好了模型贪多嚼不烂的毛病。

同时，在每次代码改动完成后，Harness 强制要求模型执行两项收尾动作：用描述清晰的 commit message 提交 Git，并在 `claude-progress.txt` 中写下本轮进展摘要。这带来了双重收益：一旦后续改坏代码，Agent 可以直接借助 `git` 回滚到已知可用状态；下一轮新会话也不必再费力猜测代码库发生了什么。

### 3. End-to-End Testing（像真实用户一样端到端验收）

Anthropic 观察到的第三大高频故障是**“未经充分验证就勾选完成”**。如果没有明确要求，Claude 往往改完代码、顺手跑个单元测试或用 `curl` 探一下本地接口，就自信地把功能标为通过——却完全没意识到前端页面根本点不通。

在 Web 应用场景中，当团队明确要求模型调用浏览器自动化工具（通过 **Puppeteer MCP Server**），像真实人类用户一样打开页面、点击交互、截图观察 DOM 与视觉效果后，表现出现了质的飞跃：Agent 能够自主揪出仅靠静态读代码根本看不出来的运行时 Bug。

当然，自动化验收仍有边界：受限于模型视觉能力及浏览器工具本身，某些问题仍难以捕获。例如，**通过 Puppeteer MCP 无法“看见”浏览器原生的 `alert` 弹窗**，导致依赖原生弹窗的交互特性在实际测试中 Bug 率明显偏高。

---

## 三、快速进入状态：标准化的会话启动仪式

把上述机制串联起来后，每一班新启动的 Coding Agent 都会按固定 SOP“摸清家底”再动工，避免盲目开干把已有问题滚雪球：

1. 运行 `pwd` 确认当前工作目录边界；
2. 读取 `claude-progress.txt` 与 `git log` 掌握最近几班干了什么；
3. 读取 `feature_list.json`，挑选尚未完成的最高优先级特性；
4. 直接运行初始化阶段写好的 `init.sh` 启动本地开发服务（省去每轮重新摸索启动命令的 Token 浪费）；
5. **先跑一遍基础端到端冒烟测试**（如用 Puppeteer MCP 打开页面新建对话、发消息、验证回复），确认上一班没有留下隐性破坏——若有现存 Bug 立刻先修，确认健康后再开始新功能开发。

一次典型且健康的会话开场轨迹如下：

```text
[Assistant] I'll start by getting my bearings and understanding the current state of the project.
[Tool Use] <bash - pwd>
[Tool Use] <read - claude-progress.txt>
[Tool Use] <read - feature_list.json>
[Assistant] Let me check the git log to see recent work.
[Tool Use] <bash - git log --oneline -20>
[Assistant] Now let me check if there's an init.sh script to restart the servers.
<Starts the development server>
[Assistant] Excellent! Now let me navigate to the application and verify that some fundamental features are still working.
<Tests basic functionality>
[Assistant] Based on my verification testing, I can see that the fundamental functionality is working well. The core chat features, theme switching, conversation loading, and error handling are all functioning correctly. Now let me review the tests.json file more comprehensively to understand what needs to be implemented next.
<Starts work on a new feature>
```

### 四大失败模式与双智能体对策总览

| 常见失败模式 | Initializer Agent（首轮初始化职责） | Coding Agent（后续每轮编码职责） |
| :--- | :--- | :--- |
| **过早宣布整个项目完工** | 基于需求规格生成包含完整端到端描述的结构化 JSON 功能清单 | 开场先读清单，每次严格只挑 1 个未完成特性推进 |
| **留下带 Bug 或无文档的半成品环境** | 初始化 Git 仓库并建立进度日志文件 `claude-progress.txt` | 开场读进度日志与 Git 记录并跑冒烟测试；收尾提交 Git 并更新进度日志 |
| **未经充分验证便草率标为“已完成”** | 预先立好细粒度的功能验收清单与步骤 | 必须端到端自测（如浏览器实测），严格验证通过后才能将 `passes` 改 true |
| **每轮重复浪费时间摸索如何启动应用** | 提前编写可直接拉起开发服务的 `init.sh` 脚本 | 会话开场直接读取并执行 `init.sh` |

---

## 四、未来探索方向

作者坦承，这套双段式脚手架只是攻克长周期自主 Agent 的一种有效解法，前方仍有两大关键问题悬而未决：

1. **通用单编码 Agent vs. 专业化多 Agent 分工**：跨多个上下文窗口时，究竟是一个全能编码智能体表现更好，还是拆分成**专属测试 Agent、QA Agent、代码清理 Agent** 等多智能体协同更胜一筹？（注：这一开放问题也直接催生了 Anthropic 2026 年 3 月关于三智能体全栈 Harness 的后续重磅研究。）
2. **跨领域泛化**：本次实验深度针对全栈 Web 应用开发做了优化，下一步需要检验这些“外部进度日志 + 严格验收清单 + 增量干净态”的工程原则，能否顺利迁移到**科学研究、金融建模**等同样需要超长周期连贯工作的非编程领域。

---

## 原文出处与阅读延伸

- **原文标题**：Effective harnesses for long-running agents
- **发布日期**：2025 年 11 月 26 日
- **作者 / 团队**：Justin Young（Anthropic Engineering，鸣谢 David Hershey、Prithvi Rajasekaran、Jeremy Hadfield 及 Code RL / Claude Code 团队贡献）
- **原文直链**：<https://www.anthropic.com/research/effective-harnesses-for-long-running-agents>
