> 编者导读：本文为 OpenAI Codex 工程系列第二篇，由 Technical Staff 成员 Celia Chen 撰写。文章深度复盘了 OpenAI 如何用统一的双向 JSON-RPC 协议——**Codex App Server**，将同一套 Rust 编写的 Codex Harness 无缝驱动到 CLI、VS Code 扩展、macOS 桌面端、Codex Web 容器乃至 Xcode/JetBrains 等外部生态伙伴的 IDE 中，并给出了面向 Agent 交互的三原语（Item / Turn / Thread）建模与协议选型矩阵。

OpenAI 的编程智能体 Codex 如今已覆盖 Web 应用、CLI 终端、IDE 扩展以及全新的 macOS 桌面应用等多种形态。在这些形态迥异的交互界面之下，运转的其实是同一套 **Codex Harness**，而把 Harness 与所有前端界面粘合在一起的关键桥梁，正是 **Codex App Server**——一个面向客户端友好设计、支持双向通信的 JSON-RPC（严格来说是 JSON-RPC lite）API 与常驻进程架构。

## App Server 的起源：从 TUI、MCP 试水到统一协议

Codex CLI 最初只是一个面向终端的 **TUI（Terminal User Interface）**。当团队着手开发 VS Code 扩展时，面临一个典型的架构复用难题：如何在不重写 Agent Loop 的前提下，让 IDE 界面支持比简单“请求/响应”复杂得多的交互形态——包括浏览工作区、流式展示模型推理进度、以及实时下发代码 Diff？

团队最初曾尝试**把 Codex 暴露为一个 MCP Server**，但很快撞上了语义错配的墙：在 MCP 的工具调用模型中强行维持 VS Code 所需的复杂会话状态与流式交互非常别扭。于是，团队转而引入了一套直接映射 TUI 内部循环的 JSON-RPC 协议，这就是非正式的第一代 App Server。当时团队并未打算让外部客户端依赖它，因此没有按稳定公共 API 的标准来设计。

但随着 Codex 在随后几个月迅速普及，内部产品和外部合作伙伴的需求接踵而至：
- **JetBrains 与 Xcode** 等 IDE 伙伴希望在自家编辑器中提供原生级的 Codex 智能体体验；
- **Codex 桌面端应用**需要同时并行编排多个 Codex Agent 实例。

这些需求倒逼团队将 App Server 重塑为一个**易于集成且向后兼容**的平台级接口层，确保协议能够持续演进而不破坏存量客户端。

## 剖析 Codex Harness 与 App Server 进程架构

上一篇博客拆解了位于核心位置的 Agent Loop，但完整的 Codex Harness（在代码库中称为 **Codex core**）远不止循环本身，它还包含三大基础设施能力：

1. **线程生命周期与持久化（Thread lifecycle and persistence）**：支持创建、恢复（resume）、分叉（fork）与归档（archive）对话线程，并持久化事件历史，保证客户端断线重连后仍可渲染出一致的时间线。
2. **配置与身份认证（Config and auth）**：负责加载配置、管理默认值，并驱动诸如“Sign in with ChatGPT”等认证流程与凭证状态管理。
3. **工具执行与扩展治理（Tool execution and extensions）**：在沙箱内执行 Shell 与文件工具，并在统一策略模型下挂载 MCP Server 与 Skills。

在代码实现上，**Codex core** 既是封装所有 Agent 逻辑的库，也是能够为单个 Thread 独立运行的运行时环境。而 **App Server** 则既是客户端与服务端之间的通信协议，也是一个托管多个 Codex core 线程的长生命周期常驻进程，内部由四大核心组件构成：

```text
Client (IDE / Desktop / Web Worker / TUI)
   │  ▲  双向 JSON-RPC over stdio (JSONL)
   ▼  │
┌───────────────────────────────────────────────────────────┐
│                    Codex App Server 进程                  │
│  ┌──────────────┐     ┌───────────────────────┐           │
│  │ stdio reader │ ──► │ Codex message processor│          │
│  └──────────────┘     └──────────┬────────────┘           │
│                                  │ 直接收发指令与事件流     │
│  ┌────────────────┐              ▼                        │
│  │ thread manager │ ──► [ Core Thread #1 ] [ Core Thread #2 ]
│  └────────────────┘       (Codex core runtime instances)  │
└───────────────────────────────────────────────────────────┘
```

- **stdio reader** 与 **Codex message processor** 充当协议翻译层：将客户端发来的 JSON-RPC 请求翻译为 Codex core 操作，同时监听底层细碎的内部事件流，将其收敛、转换为少量稳定且 **UI-ready** 的 JSON-RPC 通知。
- **thread manager** 负责为每个 Thread 拉起独立的 **core session**，随后 message processor 直接与各 core session 双向对接。

> **架构关键点：真正的双向协议**
> 一条客户端请求通常会触发大量服务端流式通知；更重要的是，**服务端也可以主动向客户端发起 Request**——例如当 Agent 准备执行敏感操作需要人工审批时，服务端发送审批请求并暂停当前 Turn，直到客户端回传 `allow` 或 `deny` 才继续执行。

## 会话原语：Item、Turn 与 Thread 的完整生命周期

为 Agent Loop 设计 API 的最大难点在于：用户的一次提问往往会裂变成一连串包含推理、工具调用、审批暂停和 Diff 产物的结构化事件流。为了在所有 UI 表面保持高弹性与一致性，OpenAI 收敛出了三个边界清晰的核心原语：

| 原语 | 定义与职责 | 关键生命周期事件 |
| :--- | :--- | :--- |
| **Item** | Codex 输入/输出的最小原子单元，具强类型（用户消息、Agent 消息、工具执行、审批请求、代码 Diff 等） | `item/started` → 可选的 `item/*/delta` 流式增量 → `item/completed`（终态载荷） |
| **Turn** | 由一次用户输入触发的单次智能体工作单元，内部包含产生的所有中间步骤与输出 Item | `turn/started` → 多个 Item 序列 → `turn/completed` |
| **Thread** | 用户与智能体之间持续会话的持久化容器，包含多个 Turn，支持创建、恢复、分叉与归档 | `thread/started` 等，事件历史落盘以支撑断线重连与时间线还原 |

客户端与 App Server 的完整交互遵循严格的四阶段握手与流转：

1. **初始化握手（`initialize`）**：任何会话开始前，客户端必须先发送且仅发送一次 `initialize` 请求，双方借此协商协议版本、特性开关（Feature Flags）与服务端能力声明：
```json
// 客户端（VS Code 扩展）发送
{
  "method": "initialize",
  "id": 0,
  "params": {
    "clientInfo": {
      "name": "codex_vscode",
      "title": "Codex VS Code Extension",
      "version": "0.1.0"
    }
  }
}

// 服务端响应
{
  "id": 0,
  "result": {
    "userAgent": "codex_vscode/0.94.0-alpha.7 (Mac OS 26.2.0; arm64) vscode/2.4.22 (codex_vscode; 0.1.0)"
  }
}
```
2. **创建 Thread 与 Turn**：客户端依次发起创建 Thread 与 Turn 的请求，服务端返回 `thread/started`、`turn/started` 进度通知，并将已注册的用户输入作为 Item 回传。
3. **工具执行与可选审批**：工具调用以 Item 形态流式上报；若命中审批策略，服务端主动发出 Request 挂起当前 Turn，待客户端弹窗确认并返回 `allow` / `deny` 后恢复。
4. **流式回复与 Turn 终结**：服务端通过 `delta` 事件流式推送 Agent 最终消息，以 `item/completed` 定格内容，最后发送 `turn/completed` 宣告本轮结束。

开发者可以直接使用仓库自带的调试命令观测一整轮真实的 JSON-RPC 交互报文：
```bash
codex debug app-server send-message-v2 "run tests and summarize failures"
```

## 多端客户端集成模式：本地 IDE、Web 容器与 TUI 重构

无论上层形态如何变化，客户端与 App Server 之间的底层传输统一采用 **JSON-RPC over stdio（JSONL 帧格式）**（注：协议采用 “JSON-RPC lite” 变体，保留请求/响应/通知结构，但省略 `"jsonrpc": "2.0"` 字段）。得益于此，OpenAI 内部与外部伙伴已用 Go、Python、TypeScript、Swift 和 Kotlin 等多种语言实现了客户端绑定。为了进一步降低接入门槛，Codex CLI 内置了代码与 Schema 生成命令：

```bash
# 直接从 Rust 协议定义生成 TypeScript 类型定义
codex app-server generate-ts

# 生成通用 JSON Schema Bundle，供任意语言的 Code Generator 使用
codex app-server generate-json-schema
```

在具体部署上，形成了三大典型集成范式：

### 1. 本地应用与 IDE（VS Code、Desktop App、Xcode）
本地客户端通常内置或拉取对应平台的 App Server 二进制文件，将其作为长驻子进程拉起，并保持双向 stdio 管道通信。
- **锁定版本策略**：OpenAI 自家的 VS Code 扩展与 macOS 桌面端会将经过验证的特定平台二进制直接打包发布，确保运行完全一致的构建产物。
- **发布周期解耦策略**：像 **Xcode** 这样无法高频发版的合作伙伴，则保持客户端稳定，允许用户指向更新版本的 App Server 二进制。依托 App Server 的**向后兼容性**，旧版客户端可以直接无缝享受新版 Codex core 的能力升级（如更优的自动压缩或新配置项）与 Bug 修复，无需等待 IDE 发版。

### 2. Codex Web 云端运行时
在 Web 形态下，后端 Worker 会为任务拉起一个检出好工作区的容器，并在容器内启动 App Server 二进制，通过持久化网络通道（如类 WebSocket 隧道）桥接容器内的 stdio 流。用户浏览器中的前端页面则仅通过常规 HTTP + SSE 与 Codex 后端通信。
- 这种设计让浏览器端保持极轻，同时解决了 Web 会话**易失性（Ephemeral）**的根本痛点：哪怕用户关掉标签页或断网，状态与执行进度都安全托管在服务端，任务照常推进；用户重新打开页面即可基于持久化 Thread 事件流无损续传。

### 3. TUI / Codex CLI 的自我重构
历史上，Codex TUI 是一个“特例原生客户端”，直接与 Rust 编写的 Agent Loop 运行在同一进程内并访问内部数据结构。随着 App Server 成熟，团队规划**将 TUI 本身也重构为标准的 App Server 客户端**。这一重构不仅消除了架构特例，更解锁了**远程算力工作流**：本地终端可以直接连接运行在远端服务器上的 Codex Server，即便笔记本合盖休眠或断网，远端 Agent 也能紧贴算力持续工作，本地随时重连查看实时流并介入审批。

## 协议与嵌入方式选型：JSON-RPC 生态与轻量化替代方案

尽管 OpenAI 明确将 **Codex App Server** 定位为长期维护的一等集成方案，但针对不同研发场景，文章客观对比了五种接入方式的技术取舍：

| 集成方式 | 协议 / 形态 | 最佳适用场景 | 核心优势 | 主要局限与成本 |
| :--- | :--- | :--- | :--- | :--- |
| **Codex App Server**（首选） | 双向 JSON-RPC lite (JSONL over stdio) | IDE 插件、桌面应用、多 Agent 编排平台、富交互产品 | 完整暴露 Codex Harness、UI 友好事件流、内置 ChatGPT 登录/模型发现/配置管理、向后兼容 | 需在目标语言中实现 JSON-RPC 客户端绑定（但实践中把 JSON Schema 与文档喂给 Codex 自身即可大幅代劳） |
| **Codex as MCP Server** | `codex mcp-server` (MCP over stdio) | 已有 MCP 编排流（如 OpenAI Agents SDK），仅需把 Codex 当作可调用工具 | 零额外协议成本，即插即用接入任何标准 MCP 客户端 | 受限于 MCP 语义上限，难以优雅表达 Diff 流式更新、富会话状态等 Codex 专属交互 |
| **跨厂商 Agent Harness 协议** | 第三方可移植统一协议 | 需要用单一抽象层同时调度多家模型厂商与运行时 | 多厂商可移植性高，一套代码对接多套 Agent | 容易退化为各家能力的“最大公约数”，丢失厂商特有的工具与会话原语（如 `skills` 等仍在演进的标准） |
| **Codex Exec** | 轻量化可脚本化 CLI 模式 | CI/CD 流水线、一次性非交互式自动化脚本 | 单条命令跑到结束、输出结构化日志、返回明确退出码 | 不适合需要人工实时介入审批的长程富交互场景 |
| **Codex SDK** | TypeScript 原生编程库 | 服务端 Node/TS 应用中直接以库函数形式控制本地 Codex | 无需手写 JSON-RPC 客户端，开箱即用 | 发布早于 App Server，目前支持语言较少、暴露的 Harness 能力面较窄（未来可能基于 App Server 封装更多语言 SDK） |

## 总结与生态展望

Codex App Server 的演进史，本质上是 AI Agent 从“终端里的单机工具”迈向“可嵌入一切软件表面的操作系统级底座”的缩影。通过把 Agent Loop、持久化 Thread、沙箱执行与鉴权能力收敛在 `Codex core` 内部，并以 `Item / Turn / Thread` 三个稳定原语加上双向 JSON-RPC 协议对外输出，OpenAI 成功避免了在 CLI、IDE、桌面端和 Web 端重复造轮子。目前 App Server 的全部源码均已开放于 Codex CLI 开源仓库中，开发者可以将其直接改造为代码审查机器人、SRE 运维智能体或定制化的垂直领域编程助手。

## 原文出处与阅读延伸

- **原文标题**：*Unlocking the Codex harness: how we built the App Server*
- **发布日期**：2026 年 2 月 4 日
- **作者 / 团队**：Celia Chen（Member of Technical Staff, OpenAI；致谢 Michael Bolin、Owen Lin、Eric Traut、Rasmus Rygaard 及 Codex 团队）
- **原文直链**：https://openai.com/index/unlocking-the-codex-harness/
- **相关开源仓库**：https://github.com/openai/codex
