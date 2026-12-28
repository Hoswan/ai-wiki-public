## 阅读导引

> **30 秒大白话速懂**　每轮请求都把历史对话带上，前面完全相同的部分有机会复用。工具清单哪怕只换了顺序，也可能使后面的内容需要重新处理。

> 编者导读：本文为 OpenAI Codex 核心技术揭秘系列的首篇，由 Technical Staff 成员 Michael Bolin 撰写，首次将 OpenAI 跨平台本地软件智能体 Codex CLI 背后的“Agent Loop（智能体循环）”与上下文构造机制完整展开，深入剖析了 Responses API 交互、无状态 ZDR 设计、Prompt Caching 缓存命中工程以及上下文自动压缩（Compaction）等一线实践细节。

自 2025 年 4 月首次发布 Codex CLI 以来，OpenAI 团队在如何构建可靠、高效且安全的本地软件工程智能体方面积累了大量实战经验。在 OpenAI 的产品体系中，“Codex”涵盖了 Codex CLI、Codex Cloud 与 Codex VS Code 扩展等一系列形态，而支撑所有这些体验的底层核心逻辑被称为 **Codex Harness**（本文与 Codex CLI 交替使用）。作为该系列的首篇文章，作者完整拆解了驱动 Codex 运转的底层引擎——**Agent Loop**，展示了 Harness 如何在用户、大语言模型与本地工具之间进行精密编排。

## 智能体循环（The Agent Loop）的本质

每一个 AI Agent 的心脏都是所谓的 **Agent Loop（智能体循环）**。在 Codex 中，这一循环负责在用户输入、模型推理和本地工具执行之间持续流转：

1. **组装 Prompt**：Agent 接收用户输入，将其与其他指令整合为模型可读的文本提示词（Prompt）。
2. **模型推理（Inference）**：将 Prompt 发送给模型。在底层，文本会被分词器转化为输入 Token 序列（模型词表中的整数索引），模型基于此采样生成新的输出 Token 序列，再实时解码回文本——因为 Token 是增量生成的，应用层才得以实现流式输出（Streaming）。在工程实践中，这一层通常被抽象为面向文本的 API。
3. **分支决策与工具回环**：推理结果只有两种可能：
   - **产出最终回复**：模型输出一条面向用户的 `assistant` 消息（如“我已按要求添加 architecture.md”），标志着本轮循环终止，控制权交还给用户；
   - **请求工具调用（Tool Call）**：例如请求“运行 `ls` 并回报输出”。此时 Agent 在本地执行对应工具，将执行结果追加到原有 Prompt 之后，构成新的输入再次请求模型推理。

值得注意的是，软件智能体的核心产出往往不只是最后那条 `assistant` 消息，而是它在本地机器上修改的代码与文件；但每轮交互依然必须以一条 `assistant` 消息作为循环的终止信号。

从“用户输入”到“产出 `assistant` 消息”的完整过程（中间可能经历数十甚至上百次“推理—工具调用”迭代），在 Codex 中被称为一个 **Turn（轮次）**，而多轮 Turn 组成的完整对话被称为一个 **Thread（线程）**。每当用户发送新消息，历史消息和历史工具调用都会一并带入新 Prompt。随着对话拉长、单轮工具调用暴增，Prompt 很容易触及模型的 **Context Window（上下文窗口，包含输入与输出 Token 总上限）**。因此，**上下文窗口管理**成为了 Harness 最核心的工程职责之一。

## 模型推理与可配置的 Responses API 端点

Codex CLI 通过向 **Responses API** 发送 HTTP 请求来驱动模型推理。由于端点高度可配置，Codex 可以在多种后端与本地运行模式间无缝切换：

| 认证 / 运行模式 | 默认 Responses API 端点 | 适用场景 |
| :--- | :--- | :--- |
| **ChatGPT 登录认证** | `https://chatgpt.com/backend-api/codex/responses` | 个人/企业 ChatGPT 账号直接使用 Codex CLI |
| **API Key 认证** | `https://api.openai.com/v1/responses` | 使用 OpenAI 托管模型进行按量 API 计费调用 |
| **本地开源模式 (`--oss`)** | `http://localhost:11434/v1/responses` | 搭配 `gpt-oss` 与 Ollama 0.13.4+ 或 LM Studio 0.3.39+ 本地推理 |
| **云厂商托管模式** | 自定义配置端点 | 接入 Azure 等云平台托管的兼容 Responses API 服务 |

## 构造初始 Prompt：优先级、工具清单与上下文拼装

调用 Responses API 时，客户端并非直接拼接一整段原始字符串，而是提交结构化的 JSON Payload，由服务端按模型偏好的格式组织成“Item 列表”。列表中的每一项都带有角色（Role），按指令权重从高到低依次为：`system` > `developer` > `user` > `assistant`。

Codex 发送给 Responses API 的核心字段包含三个部分：`instructions`、`tools` 与 `input`。

### 1. `instructions`（基础指令）
若用户在 `~/.codex/config.toml` 中指定了 `model_instructions_file`，则优先读取该文件；否则使用与目标模型绑定的内置 `base_instructions`（例如 Codex 仓库中打包的 `gpt-5.2-codex_prompt.md`）。

### 2. `tools`（工具定义清单）
`tools` 数组汇聚了三类来源的工具 Schema：Codex CLI 内置工具（如本地 `shell` 执行、任务规划 `update_plan`）、Responses API 服务端工具（如 `web_search`），以及用户通过 `~/.codex/config.toml` 接入的第三方 **MCP Server** 工具：

```json
[
  {
    "type": "function",
    "name": "shell",
    "description": "Runs a shell command and returns its output...",
    "strict": false,
    "parameters": {
      "type": "object",
      "properties": {
        "command": { "type": "array", "description": "The command to execute" },
        "workdir": { "description": "The working directory..." },
        "timeout_ms": { "description": "The timeout for the command..." }
      },
      "required": ["command"]
    }
  },
  {
    "type": "function",
    "name": "update_plan",
    "description": "Updates the task plan...",
    "strict": false,
    "parameters": {
      "type": "object",
      "properties": { "plan": {}, "explanation": {} },
      "required": ["plan"]
    }
  },
  {
    "type": "web_search",
    "external_web_access": false
  },
  {
    "type": "function",
    "name": "mcp__weather__get-forecast",
    "description": "Get weather alerts for a US state",
    "strict": false,
    "parameters": {
      "type": "object",
      "properties": { "latitude": {}, "longitude": {} },
      "required": ["latitude", "longitude"]
    }
  }
]
```

### 3. `input`（按严格顺序装配的输入项）
在追加用户的真实问题之前，Codex 会按固定顺序向 `input` 数组预插入最多 4 项上下文消息：

1. **沙箱权限指令（`role=developer`）**：由内置 Markdown 模板（如 `workspace_write.md`、`on_request.md`）拼接成 `<permissions instructions>` 块，向模型说明文件读写边界、网络权限、何时需要请求用户审批以及可写目录列表。**原文特别强调**：该沙箱约束仅适用于 Codex 自带的 `shell` 工具；由 MCP Server 提供的外部工具不受 Codex 沙箱管辖，需自行负责安全护栏。
2. **自定义开发者指令（可选，`role=developer`）**：读取自用户 `config.toml` 中的 `developer_instructions`。
3. **聚合用户指令（可选，`role=user`）**：按“越具体越靠后”的原则聚合多处来源：
   - `$CODEX_HOME` 下的 `AGENTS.override.md` 与 `AGENTS.md`；
   - 在默认 **32 KiB** 大小上限内，从 Git/项目根目录逐层向下遍历至当前工作目录（`cwd`），收集沿途的 `AGENTS.override.md`、`AGENTS.md` 或 `project_doc_fallback_filenames` 指定文件；
   - 若配置了 **Skills**，追加 Skills 简短说明、各 Skill 元数据及使用指南。
4. **本地环境上下文（`role=user`）**：通过 `<environment_context>` 声明当前工作目录与用户的 Shell（如 `<cwd>/Users/mbolin/code/codex5</cwd>` 和 `<shell>zsh</shell>`）。

完成上述 4 项装配后，Codex 才会将用户输入封装为标准的 `{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "..."}]}` 追加至末尾，发起 HTTP POST 请求。服务端收到后，会按固定顺序构建最终送入模型的 Prompt：`system` 消息（仅此项由服务端控制内容） → `tools` → `instructions` → 客户端 `input` 列表。

## 第一轮对话（The First Turn）：SSE 事件流与多轮迭代

发起 HTTP POST 后，Responses API 通过 **Server-Sent Events (SSE)** 持续推送事件流，每条事件的 `type` 均以 `response.` 开头：

```text
data: {"type":"response.reasoning_summary_text.delta","delta":"ah ", ...}
data: {"type":"response.reasoning_summary_text.delta","delta":"ha!", ...}
data: {"type":"response.reasoning_summary_text.done", "item_id":...}
data: {"type":"response.output_item.added", "item":{...}}
data: {"type":"response.output_text.delta", "delta":"forty-", ...}
data: {"type":"response.output_text.delta", "delta":"two!", ...}
data: {"type":"response.completed","response":{...}}
```

Codex 消费这些 SSE 事件并转译为内部事件对象：`response.output_text.delta` 用于驱动 UI 流式渲染；而 `response.output_item.done`（例如一个 `type=reasoning` 项加一个 `type=function_call` 项）则会被保留并参与下一轮请求。

当模型请求调用 `shell` 工具执行 `cat README.md` 时，Codex 在本地跑完命令，然后将三个新对象**原封不动地追加**到原有的 `input` 数组末尾，发起本轮的第二次推理请求：

```json
[
  /* ... 初始 input 数组中的全部 5 个条目保持完全不变 ... */
  {
    "type": "reasoning",
    "summary": [{ "type": "summary_text", "text": "**Adding an architecture diagram for README.md**\n\nI need to..." }],
    "encrypted_content": "gAAAAABpaDWNMxMeLw..."
  },
  {
    "type": "function_call",
    "name": "shell",
    "arguments": "{\"command\":\"cat README.md\",\"workdir\":\"/Users/mbolin/code/codex5\"}",
    "call_id": "call_8675309..."
  },
  {
    "type": "function_call_output",
    "call_id": "call_8675309...",
    "output": "<p align=\"center\"><code>npm i -g @openai/codex</code>..."
  }
]
```

这里暗藏一个极其关键的设计意图：**新 Prompt 必须把旧 Prompt 作为精确前缀（Exact Prefix）完整保留**。迭代不断重复，直到模型不再产出工具调用，而是发送 `response.output_text.done` 和 `response.completed`，CLI 将回复展示给用户并将焦点交回输入框。当用户继续追问时，上一轮的 `assistant` 消息与用户的新 `user` 消息同样会被追加到 `input` 尾部，开启下一个 Turn。

## 性能考量：ZDR 无状态架构、Prompt Caching 与上下文压缩

随着对话推进，每次 HTTP 请求携带的 JSON 体积呈现平方级（Quadratic）增长，这引出了 Codex Harness 在性能与成本上的三大核心工程权衡。

### 1. 为什么放弃 `previous_response_id`：无状态与 Zero Data Retention（ZDR）
Responses API 本身提供可选的 `previous_response_id` 参数来避免重复发送历史上下文，但 Codex **刻意不使用它**。核心原因有两点：
- **彻底无状态（Stateless）**：大幅简化 Responses API 服务端架构；
- **原生兼容零数据留存（ZDR）**：若服务端需落盘保存历史会话以支持 `previous_response_id`，将与 ZDR 承诺直接冲突。而对于推理模型的私有思维链，Codex 通过客户端回传 `encrypted_content` 来解决——OpenAI 仅持久化 ZDR 客户的解密密钥而非对话数据本身，从而在不留存数据的前提下，依然让 ZDR 客户享受跨轮次推理状态延续（详见 Codex 仓库 PR `#642` 与 `#1641`）。

### 2. 把推理成本从平方级压回线性级：Prompt Caching 的严苛纪律
在 Agent 运行中，模型采样计算成本远高于网络传输 JSON 的带宽开销，因此 **Prompt Caching** 是将推理开销从 `O(N²)` 降至 `O(N)` 的生命线。由于缓存仅在 **精确前缀匹配（Exact Prefix Match）** 时命中，工具定义与静态指令必须固定在 Prompt 最前端且保持逐字节一致。

> **工程警示（Codex 真实踩坑）**：以下中途变动都可能导致昂贵的 Cache Miss（缓存失效）：
> 1. 会话中途增删或重排可用工具列表——Codex 早期接入 MCP 工具时，就曾因**未按固定顺序枚举工具**引发严重缓存未命中；更棘手的是 MCP Server 支持通过 `notifications/tools/list_changed` 动态变更工具表，如果在长对话中途直接响应它，可能让变动位置之后的前缀无法复用；
> 2. 会话中途切换目标模型（会连带改变第 3 项的模型专属指令）；
> 3. 直接修改早期消息中的沙箱配置、审批模式或当前工作目录。

为此，Codex 采用了**“追加而非覆写（Append-Only）”**的工程解法：当用户在会话中途更改沙箱配置、审批模式或切换 `cwd` 时，Codex 绝不去改写开头那条旧消息，而是在 `input` 末尾追加一条同格式的新 `<permissions instructions>`（`role=developer`）或 `<environment_context>`（`role=user`）消息，从而完美保住前半段超长前缀的 KV 缓存命中。

### 3. 上下文窗口治理：从 `/compact` 到 `/responses/compact` 隐状态压缩
即便缓存全中，长任务依然会撞上上下文窗口上限。Codex 的应对机制经历了两代演进：
- **早期手动模式**：用户需手动输入 `/compact`，Codex 将当前对话附带摘要指令发给 Responses API，再用返回的 `assistant` 文本摘要替换旧的 `input` 列表。
- **现代自动压缩模式**：Responses API 新增了专用的 `/responses/compact` 端点。当 Token 消耗超过 `auto_compact_limit` 阈值时，Codex 自动调用该端点，返回一个精简后的新 Item 列表来替换原有 `input`。其中包含一个特殊的 `type=compaction` 条目，内嵌不透明的 `encrypted_content`，能够以极低 Token 占用保留模型对原始对话的**潜空间理解（Latent Understanding）**，比纯文本摘要信息损毁更小。

## 结语与系列预告

通过对 Agent Loop、Responses API 协议组装、精确前缀缓存纪律以及 `/responses/compact` 压缩机制的系统拆解，这篇文章为所有基于 Responses API 构建长程 Agent 的工程团队提供了一份教科书级的参考实现。作者也在文末预告，Agent Loop 只是 Codex 架构的起点，后续文章将继续深入剖析 CLI 整体架构、工具执行机制以及跨平台沙箱模型。

## 原文出处与阅读延伸

- **原文标题**：*Unrolling the Codex agent loop*
- **发布日期**：2026 年 1 月 23 日
- **作者 / 团队**：Michael Bolin（Member of Technical Staff, OpenAI）
- **原文直链**：https://openai.com/index/unrolling-the-codex-agent-loop/
- **相关开源仓库**：https://github.com/openai/codex
