## 引言：打破传统工具调用的三大规模化瓶颈

> **30 秒大白话速懂**　把所有工具说明一次塞进对话，像出门带着整座图书馆。先提供目录，需要某个工具时再取说明，能让模型留出更多空间处理任务。厂商概述的节省比例为 85%，下表另按示例总量复算。

面向未来的 AI Agent 不再只操作三五个工具，而是要在成百上千个工具间自如协作——比如同时接管 Git、文件系统、包管理器、测试框架与部署流水线的 IDE 助手，或是打通 Slack、GitHub、Google Drive、Jira、内部数据库及数十个 MCP 服务器的企业运维协调器。

然而，传统的函数调用范式在规模化时迅速撞上了三堵墙：

1. **工具定义撑爆上下文**：几十个 MCP 服务器的 Schema 在对话开始前就可能吞掉 `50,000+` Token；
2. **自然语言串行编排效率低、污染重**：每调一次工具就要跑一轮完整推理，庞杂的中间结果全数灌入上下文；
3. **JSON Schema 无法表达真实用法惯例**：Schema 只能约束结构合法性，却说不清可选参数何时填、ID 长什么格式、字段之间如何联动。

2025 年 11 月 24 日，Anthropic 在 Claude Developer Platform 上一次性推出了三项进阶工具调用特性——**Tool Search Tool（工具搜索工具）**、**Programmatic Tool Calling（程序化工具调用，简称 PTC）** 与 **Tool Use Examples（工具使用示例）**。在内部实践中，这些能力已经撑起了传统模式难以实现的产品场景，例如 **Claude for Excel** 借助 PTC 读写和修改数千行电子表格，而不会撑爆模型上下文。

---

## 一、Tool Search Tool：按需发现海量工具

### 核心挑战：开局即损耗十万 Token 与选错工具

随着接入的 MCP 服务器增多，工具定义的 Token 账单呈爆炸式增长。Anthropic 给出了一个典型的五服务器企业配置测算：

| MCP 服务器 | 工具数量 | 预估占用 Token |
| :--- | :--- | :--- |
| GitHub | 35 tools | ~26K tokens |
| Slack | 11 tools | ~21K tokens |
| Sentry | 5 tools | ~3K tokens |
| Grafana | 5 tools | ~3K tokens |
| Splunk | 2 tools | ~2K tokens |
| **合计（基础 5 服）** | **58 tools** | **~55K tokens** |

如果再接入 Jira（单个服务器即消耗约 `17K` tokens）等常见办公系统，对话还没开始就轻松突破 `100K+` Token；Anthropic 内部甚至见过优化前单是工具定义就占满 **`134K` tokens** 的极端案例。更致命的是，海量相似工具（如 `notification-send-user` 与 `notification-send-channel`）混杂在同一窗口中，会直接引发**工具选错**与**参数填错**两大高频故障。

### 解决方案与实测收益

**Tool Search Tool** 将工具加载从“开局全量预载”改造成“运行时按需发现”：开发者依然将完整工具库传给 API，但给非常用工具打上 `defer_loading: true` 标记。初始上下文中只加载 Tool Search Tool 本身（约 `500` tokens）以及标记为 `defer_loading: false` 的极少数高频核心工具；当 Claude 需要特定能力时，先发起搜索，系统再将命中的 3–5 个相关工具（约 `3K` tokens）动态展开为完整定义。

| 对比维度 | 传统全量预载模式 | 启用 Tool Search Tool |
| :--- | :--- | :--- |
| **开局/总上下文占用（50+ MCP 工具）** | ~77K tokens（工具定义约 72K） | ~8.7K tokens（保留 95% 窗口空间） |
| **可用剩余上下文（以 200K 计）** | 122,800 tokens | 191,300 tokens |
| **示例总上下文降幅** | 基准 | **约 88.7%**（1 − 8.7 ÷ 77） |
| **MCP 评测准确率（Opus 4）** | 49% | **74%**（+25 个百分点） |
| **MCP 评测准确率（Opus 4.5）** | 79.5% | **88.1%**（+8.6 个百分点） |

> **关键工程细节（Prompt Caching 兼容性）**：Tool Search Tool **不会破坏 Prompt Caching**。因为被标记为 `defer_loading: true` 的工具从一开始就被完全排除在初始提示词前缀之外，只有在 Claude 发起搜索后才追加到后续上下文中，因此系统提示词与核心工具前缀的缓存命中保持稳定。

### API 实现与适用边界

平台原生提供基于正则（Regex）和 BM25 的搜索工具，也支持开发者基于 Embedding 自建自定义搜索器。配置示例如下：

```json
{
  "tools": [
    {"type": "tool_search_tool_regex_20251119", "name": "tool_search_tool_regex"},
    {
      "name": "github.createPullRequest",
      "description": "Create a pull request",
      "input_schema": {"...": "..."},
      "defer_loading": true
    }
  ]
}
```

针对 MCP 服务器，还支持整服延迟加载并单独豁免最高频的个别工具：

```json
{
  "type": "mcp_toolset",
  "mcp_server_name": "google-drive",
  "default_config": {"defer_loading": true},
  "configs": {
    "search_files": {"defer_loading": false}
  }
}
```

**选型建议**：因为引入了一步搜索延迟，最适合工具定义超过 `10K` tokens、工具数超过 10 个、多 MCP 接入或已出现选错工具问题的场景；若工具库极小（<10 个）且每次会话几乎全用到，则收益有限。

---

## 二、Programmatic Tool Calling（PTC）：用代码编排工具调用

### 核心挑战：中间结果污染与串行推理延迟

当业务工作流涉及循环、过滤和聚合时，传统自然语言工具调用存在两大致命短板：

1. **中间数据淹没上下文**：分析 10MB 日志找错误频率，或跨多表拉取客户记录，所有原始数据都会涌入上下文，把真正重要的历史挤出窗口；
2. **高昂的推理往返与“肉眼汇总”出错**：每次工具调用都需要一轮完整 LLM 推理。5 步流程意味着 5 次往返，且模型只能靠自然语言去“肉眼核对”数字与条件，既慢又容易算错。

### 解决方案：在沙箱代码中异步编排并只回传终态

**Programmatic Tool Calling** 允许 Claude 直接编写 Python 脚本在沙箱化的 `code_execution` 环境中编排多个工具。脚本调用外部工具时会暂停等待 API 返回结果，但返回的数据直接进入代码运行环境由脚本处理，**完全不进入 Claude 的上下文窗口**；最终只有脚本 `stdout` 打印出的精炼结果返回给模型。

以企业高频场景**“排查 Q3 差旅费超标员工”**为例（涉及 `get_team_members`、`get_expenses`、`get_budget_by_level` 三个工具）：

- **传统模式**：拉取 20 名员工，串行/逐个调用 20 次费用接口，带回 `2,000+` 条差旅明细（超过 `50 KB` 乃至 `200 KB` 原始 JSON）全部灌入窗口，Claude 手动求和比对，耗费大量 Token 和推理往返。
- **PTC 模式**：Claude 一次性生成如下异步 Python 编排代码：

```python
team = await get_team_members("engineering")

# 并行拉取各职级预算上限
levels = list(set(m["level"] for m in team))
budget_results = await asyncio.gather(*[
    get_budget_by_level(level) for level in levels
])
budgets = {level: budget for level, budget in zip(levels, budget_results)}

# 并行拉取全员 Q3 报销明细
expenses = await asyncio.gather(*[
    get_expenses(m["id"], "Q3") for m in team
])

# 代码内精准求和与过滤，仅输出超标名单
exceeded = []
for member, exp in zip(team, expenses):
    budget = budgets[member["level"]]
    total = sum(e["amount"] for e in exp)
    if total > budget["travel_limit"]:
        exceeded.append({
            "name": member["name"],
            "spent": total,
            "limit": budget["travel_limit"]
        })

print(json.dumps(exceeded))
```

最终送入 Claude 上下文的不再是 `200 KB` 的原始报销流水，而是 **`1 KB` 的 2–3 名超标者 JSON 列表**。

### 量化实测数据与四步运行协议

Anthropic 披露的内部评测显示，PTC 在成本、延迟与精度上全面提升：

- **Token 节省**：复杂研究任务的平均消耗从 `43,588` tokens 降至 `27,297` tokens，**下降 37%**；
- **延迟大幅缩短**：用一段代码编排 20+ 次工具调用，直接省去 `19+` 次耗时数百毫秒至数秒的模型推理往返；
- **任务准确率提升**：内部知识检索评测从 `25.6%` 升至 **`28.5%`**；GIA 基准从 `46.5%` 升至 **`51.2%`**。

在 API 协议层面，PTC 严格遵循四步闭环：

1. **声明授权调用方**：在 `tools` 中加入 `code_execution_20250825`，并在允许被代码调用的工具定义上配置 `"allowed_callers": ["code_execution_20250825"]`；API 会自动将其映射为 Python 可调用函数。
2. **模型生成编排代码**：Claude 返回 `type: "server_tool_use"`、`name: "code_execution"` 的代码块。
3. **带 `caller` 标识的工具回调**：代码触发工具调用时，开发者收到的 `tool_use` 事件会携带 `"caller": {"type": "code_execution_20250825", "tool_id": "srvtoolu_abc"}`，返回的结果会被路由回沙箱而非模型窗口。
4. **仅返回最终输出**：脚本执行完毕后，只有 `code_execution_tool_result` 中的 `stdout` 进入 Claude 上下文。

**适用边界**：最适合大数据集聚合、3 步及以上依赖链、结果预过滤/排序/转换以及大规模并行巡检（如同时检查 50 个端点）；对于简单的单次短查询，或需要模型亲自审阅每一条中间结果进行开放式推理的任务，则无需开启。

---

## 三、Tool Use Examples：用典范样本补齐 Schema 盲区

### 核心挑战：结构合法 ≠ 业务正确

JSON Schema 擅长定义类型、必填项与枚举值，却无法表达 API 背后的隐性约定。以工单创建接口 `create_ticket` 为例，即便 Schema 完整定义了 `due_date`、`reporter.id`、`reporter.contact` 和 `escalation` 对象，模型仍面临四大歧义：

- **格式歧义**：`due_date` 该写 `"2024-11-06"`、`"Nov 6, 2024"` 还是 ISO 时间戳 `"2024-11-06T00:00:00Z"`？
- **ID 命名惯例**：`reporter.id` 是 UUID、`"USR-12345"` 还是纯数字 `"12345"`？
- **嵌套对象触发条件**：什么时候需要填充 `reporter.contact`？
- **跨参数联动规律**：`escalation.level`、`sla_hours` 与 `priority` 之间是什么业务对应关系？

### 解决方案：`input_examples` 字段与精度跃升

**Tool Use Examples** 在工具定义中引入标准的 `input_examples` 数组，直接展示 1–5 组不同完整度的真实调用样本：

```json
{
  "name": "create_ticket",
  "input_schema": { "...": "..." },
  "input_examples": [
    {
      "title": "Login page returns 500 error",
      "priority": "critical",
      "labels": ["bug", "authentication", "production"],
      "reporter": {
        "id": "USR-12345",
        "name": "Jane Smith",
        "contact": {"email": "jane@acme.com", "phone": "+1-555-0123"}
      },
      "due_date": "2024-11-06",
      "escalation": {"level": 2, "notify_manager": true, "sla_hours": 4}
    },
    {
      "title": "Add dark mode support",
      "labels": ["feature-request", "ui"],
      "reporter": {"id": "USR-67890", "name": "Alex Chen"}
    },
    {
      "title": "Update API documentation"
    }
  ]
}
```

仅凭这三条覆盖“全量紧急故障 / 半量需求单 / 极简内部任务”的样本，模型就能准确领会日期格式（`YYYY-MM-DD`）、ID 前缀（`USR-XXXXX`）、标签风格（kebab-case）以及紧急度与升级策略的关联。Anthropic 内部评测显示，在复杂参数处理场景下，引入 Tool Use Examples 将调用准确率从 **`72%` 跃升至 `90%`**。

---

## 四、组合落地最佳实践

Anthropic 建议采用**瓶颈驱动的分层启用策略**，而非盲目全开：

- **工具定义撑爆窗口** → 先上 `Tool Search Tool`（保证找对工具）；
- **中间结果污染或串行太慢** → 再加 `Programmatic Tool Calling`（保证高效执行）；
- **复杂参数频繁填错** → 补齐 `Tool Use Examples`（保证精准调用）。

针对每一项特性，文中也给出了具体的工程调优要点：

1. **优化 Tool Search 发现率**：搜索匹配依赖工具名与描述，必须告别 `query_db_orders` 这类含糊命名，改为 `search_customer_orders` 并详述入参与返回字段；同时在 System Prompt 中用一句话告知模型有哪些高层域（Slack、Drive、Jira、GitHub 等）可供搜索，并常驻 3–5 个最高频工具。
2. **保障 PTC 解析零报错**：因为 Claude 要写代码解析工具返回值，工具描述中**必须清晰文档化返回结构与每个字段类型**（如 `id (str)`、`total (float)`、`status` 枚举值与 ISO 8601 时间格式）；优先将可并行（独立操作）且幂等（安全重试）的工具纳入 `allowed_callers`。
3. **打磨高信噪比示例**：使用真实业务数据而非 `"string"` 占位符；展示极简、部分与全量三种规格；每工具控制在 **1–5 个示例**，只针对 Schema 说不清的歧义点发力。

---

## 五、快速接入方式

三项能力已通过 Beta Header `advanced-tool-use-2025-11-20` 统一开放，可按需组合传入 `tools` 列表：

```python
client.beta.messages.create(
    betas=["advanced-tool-use-2025-11-20"],
    model="claude-sonnet-4-5-20250929",
    max_tokens=4096,
    tools=[
        {"type": "tool_search_tool_regex_20251119", "name": "tool_search_tool_regex"},
        {"type": "code_execution_20250825", "name": "code_execution"},
        # 挂载配置了 defer_loading、allowed_callers 与 input_examples 的业务工具
    ]
)
```

从单纯的 Function Calling 走向按需发现、代码编排与示例校准，Anthropic 这套进阶工具体系为大规模企业级智能体补齐了关键的基础设施拼图。

---

## 原文出处与阅读延伸

- **原文标题**：Introducing advanced tool use on the Claude Developer Platform
- **发布日期**：2025 年 11 月 24 日
- **作者 / 团队**：Bin Wu 执笔，Adam Jones、Artur Renault、Henry Tay、Jake Noble、Noah Picard、Sam Jiang 及 Claude Developer Platform 团队参与贡献（致谢 Chris Gorgolewski 等人的基础研究及 LLMVM、Cloudflare Code Mode 等生态启发）
- **原文直链**：<https://www.anthropic.com/research/advanced-tool-use>
