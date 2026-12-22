## 1. 从 PoC 到生产的鸿沟：Deep Insight 与三大基础设施决策

2026 年 12 月 15 日，AWS 解决方案架构师团队（Yoonseo Kim、Jesam Kim、Jiyun Park、Kyutae Park Ph.D.、Gonsoo Moon、Chloe Kwak）发布了“Deep Insight”三篇连载的压轴收官篇——**《Harness engineering in practice: moving Deep Insight from development to production》**。Deep Insight 是一个开源的多智能体数据分析系统，能够把用户上传的 CSV 文件与分析问题端到端转化为图文并茂的 DOCX 报告。

在连载脉络中，第 1 篇梳理了多智能体系统的五大生产挑战，第 2 篇聚焦长会话场景下的**四层上下文工程**（结构化记笔记、文件外置化、Skills、Prompt Caching 以及用于校验和追踪进度的 Validator 与 Tracker）；第 3 篇则把视线从“行为控制”转向“**基础设施层面的 Harness Engineering**”，直面企业落地最狼狈的四个工程追问：
1. Agent 现场生成的分析代码该在哪里跑？长耗时工具适合和编排器挤在同一个容器里吗？
2. 如果 Agent 跑偏了 30 分钟，人类如何中途介入纠偏？
3. 面对敏感业务数据，怎么做到 100% 不触碰公网？
4. 一整套“编排 + 隔离执行 + 私有网络”跑下来，账单到底花在了哪？

> **什么是 Harness Engineering？** AWS 在文中的定义极其清晰：Agent Harness 远不止 Prompt 和模型行为，而是涵盖**工具清单与权限边界、喂给模型的上下文范围、API/函数与生成代码的执行环境、以及日志监控层**的完整受控运行框架。在底座选型上，Amazon Bedrock AgentCore Runtime 提供了四个关键能力——**会话级 microVM 隔离**（CPU/内存/文件系统全重置）、最长 **8 小时**超长会话保活、**Active CPU 按需计费**（因 AI Agent **30–70%** 时间耗在 I/O 等待，等待期不收费且空闲自动缩容到零），以及 **VPC 私有接入**。

---

## 2. 决策一：编排与执行彻底解耦（AgentCore vs AWS Fargate）

依据 AWS Well-Architected 框架“松耦合以缩小故障爆炸半径”的原则，判断是否需要拆分执行环境可看三个核心维度：**隔离性**（防止异常生成代码拖垮编排进程）、**资源画像差异**（编排主要等待模型/工具返回，数据分析则重度消耗 CPU 与内存）以及**独立弹性伸缩**（分析高峰无需等比扩充编排容器）。

早期自托管版本跑在单台 EC2 上，Agent 推理与 `subprocess.run()` 执行生成脚本挤在同一环境；**单请求一切正常，一上并发就只有一个能成功，其余全因资源争抢失败**。生产版据此把**轻 I/O 的编排推理留在 AgentCore Runtime**，把**高 CPU/内存的生成代码卸载到独立的 AWS Fargate 自定义代码解释器**，中间通过内部 ALB 粘性路由解耦。

```mermaid
flowchart LR
    U["客户端 / 上传 CSV"] --> R["AgentCore Runtime (microVM)<br/>Coordinator · Planner · Supervisor<br/>Coder · Validator · Reporter"]
    R -->|"HTTPS / Base64 两阶段"| ALB["内部 ALB<br/>(Health Check + Sticky Session)"]
    ALB -->|"仅端口 8080"| F["AWS Fargate Task<br/>预构建 Docker 镜像(字体/pandas/pandoc)"]
    R <-->|"S3 Gateway Endpoint<br/>外部记忆/人工反馈轮询"| S3["Amazon S3 (按 session_id 隔离)"]
    F -->|"产物归档 & 执行日志"| S3
```

### 2.1 构建期环境固化与 ALB 会话连续性
Dockerfile 基于 `python:3.12-slim`，提前固化了 `fonts-nanum`（韩文图表字体）、`fontconfig`、`pandoc`、`texlive-xetex`、`poppler-utils` 与锁定版本的 `requirements.txt`；最讲究的一步是构建期提前执行 `fc-cache -f -v` 和一次 `matplotlib.font_manager.get_font_names()`，彻底**消除了容器冷启动后首张图表渲染时的字体扫描卡顿**。镜像推入 ECR 后，每个 Fargate 任务启动即拥有完全一致的执行环境，免去每会话动态装包。

部署在两者之间的内部 ALB 承担了三项职责：**请求分发**（并发分析请求分摊至不同 Fargate 任务）、**就绪健康检查**（未通过检查的新任务不会进入路由池，降低冷启动报错）、**基于 Sticky Sessions 的会话连续性**（让同一分析会话的多轮代码执行持续命中同一容器，保留中间文件与已加载的 DataFrame）。Fargate 任务全生命周期由自定义模块 `GlobalFargateSessionManager`（仓库 `global_fargate_coordinator.py`）统一托管。

### 2.2 Base64 两阶段代码注入（防多层转义灾难）
生成的代码往往夹杂多语言文本、多行字符串与嵌套引号，直接穿透 `HTTP → ALB → bash` 极易触发转义报错。Deep Insight 的 `write_and_execute_tool` 巧妙地把写入与执行拆成两步：

```python
# Stage 1：进程内安全落盘（Base64 ASCII 安全传输，不经过 bash）
content_b64 = base64.b64encode(content.encode("utf-8")).decode("ascii")
write_code = f'''
import base64, os
file_path = "{file_path}"
os.makedirs(os.path.dirname(file_path), exist_ok=True)
content = base64.b64decode("{content_b64}").decode("utf-8")
with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)
'''
session_manager.execute_code(write_code, f"Write: {file_path}")

# Stage 2：子进程限时执行（显式 BASH: 前缀 + timeout 防死循环）
bash_code = f"BASH: timeout {timeout} {execute_cmd}" if timeout and timeout > 30 else f"BASH: {execute_cmd}"
session_manager.execute_code(bash_code, f"Execute: {execute_cmd}")
```

### 2.3 错误与警告原样回传（赋能自修复）
不同于某些“吞掉 stderr 只返回笼统报错”的工具封装，`custom_interpreter_write_and_execute_tool.py` 将失败的 `error` 与 `stderr` 原封不动拼回字符串喂给 LLM（甚至在执行成功时也保留 `stderr` 里的警告信息）。在文章追踪的那次会话里，**正是这套无损反馈让 Agent 自主重写修复了 2 个失败脚本并继续推进**。

---

## 3. 决策二：S3 外置状态与“无额外队列”的人工反馈轮询

由于 AgentCore 与 Fargate 是两个独立生命周期的计算面，Deep Insight 选择了以 **Amazon S3**（经 VPC Gateway Endpoint 访问）作为跨进程共享的持久记忆与审计总线，每个会话独享一个前缀。这种设计借鉴了 Anthropic《Effective context engineering for AI agents》中的**结构化外置笔记（structured note-taking）**思想——当单次分析过程产出大量图表与阶段指标时，主上下文无需背负历史全部输出，下游 `Reporter` 只需按需读取 `artifacts/all_results.txt` 即可汇总成文：

```text
s3://<bucket>/deep-insight/fargate_sessions/{session_id}/
├── input/data.csv               # 用户上传的原始数据
├── artifacts/                   # 跨 Agent 共享外部记忆与产物
│   ├── all_results.txt          # 累积阶段结果（供 Reporter 汇总引用）
│   ├── citations.json           # 图表/表格引文溯源（Validator 生成）
│   └── *.png, *.csv/*.parquet   # 图表与预处理数据
├── debug/                       # session_status.json + execution_{1..N}.json
└── output/                      # token_usage.json + token_usage.txt
```

S3 在系统中身兼三重角色：**产物归档**、**跨智能体外部记忆**以及**人工反馈（HITL）通道**。在计划审批节点 `plan_reviewer_node` 中，代码并没有额外引入重型消息队列或工作流引擎，而是先通过流式事件把 `plan_review_request` 与目标 `feedback_s3_path` 推给客户端，随后进入最长 **5 分钟**、间隔 **3 秒**的轻量 S3 轮询循环；每隔两次轮询还会发出一条 `plan_review_keepalive` 心跳防止长流连接超时断开，一旦检测到客户端写入的反馈文件便立即读取并在处理后**删除文件**防止重复消费。

---

## 4. 决策三：100% 私有 VPC 与四层安全组单向白名单链

为防止敏感企业数据流经公网，整套生产拓扑部署在**没有 Internet Gateway 路由的私有子网**中，通过 6 类 VPC Endpoint 访问 AWS 服务（**Bedrock、AgentCore Runtime/Gateway、ECR API/Docker、CloudWatch Logs** 走 Interface；**S3** 走 Gateway），并叠加上严格收口的单向安全组链：

| 安全组 | 允许入站（Inbound） | 允许出站（Outbound） |
| :--- | :--- | :--- |
| **`SG-AgentCore`** | 运行时托管（不可用户配） | 仅 `SG-ALB`（HTTPS）、`SG-VPCEndpoint`（HTTPS） |
| **`SG-ALB`** | 仅 `SG-AgentCore` | 仅 `SG-Fargate` |
| **`SG-Fargate`** | 仅 `SG-ALB`（**仅端口 8080**） | 仅 `SG-VPCEndpoint`（HTTPS） |
| **`SG-VPCEndpoint`** | 仅 `SG-Fargate` + `SG-AgentCore` | 目标 AWS 托管服务 |

在通过 `bedrock_agentcore_starter_toolkit` 的 `Runtime` 拉起服务时，代码以 `vpc_enabled=True` 绑定私有子网与安全组，并通过环境变量注入典型的**多模型分层调度**配置：`COORDINATOR_MODEL_ID` 使用轻快的 `global.anthropic.claude-haiku-4-5`，`PLANNER_MODEL_ID` 使用高推理能力的 `global.anthropic.claude-opus-4-7`，`SUPERVISOR_MODEL_ID` 使用均衡的 `global.anthropic.claude-sonnet-4-6`。

---

## 5. 最硬核的账本：22.5 分钟追踪会话的耗时与成本拆解

很多团队一听到“又要 microVM、又要 Fargate、又要 ALB 和 6 个 VPC Endpoint”，第一反应就是“基础设施岂不是贵上天？”。AWS 给出了基于 2026 年 4 月 `us-west-2` 公开定价的一次**完整 22.5 分钟分析会话**（14 天销售数据 / 830 笔交易；前 8 分钟 Coder 跑 14 个脚本出 9 张图，Validator 2 分钟跑 7 步验证，Reporter 11 步编译 DOCX）的精细账单：

| 成本 / 耗时构成项 | 实测资源消耗 | 预估成本（USD） | 占总成本比例 |
| :--- | :--- | :---: | :---: |
| **Amazon Bedrock Token** | Sonnet 4.6 为主 + Haiku 4.5 部分调用 | **~USD 4.09** | **~98%** |
| **AWS Fargate 容器** | 22.5 分钟 Sticky 保活（含 **79 次执行，总计 19.8 秒**） | **~USD 0.02** | **<1%** |
| **AgentCore Runtime** | 仅 Active CPU **~20 秒**（I/O 等待免计费） | **<USD 0.01** | **<0.1%** |
| **ALB / S3 / 数据传输** | 私有 VPC 内流转与归档 | **<USD 0.02** | **<1%** |
| **单次会话总计** | 完整端到端分析 + DOCX 报告 | **~USD 4.13** | **100%** |

> **震撼的比例关系与作者克制声明**：在这 79 次代码执行里，**代码真正跑的时间合计只有 19.8 秒，LLM 推理时间是代码执行时间的 61 倍，且 Token 吃掉了 ~98% 的总账单！** 换言之，为安全隔离和稳定性付出不到 **2%（约 USD 0.04–0.05）** 的计算/存储溢价，几乎是白捡的工程保险。但作者非常严谨地强调：**这仅是单次会话的观测分布，并非架构前后的加速基准，也不能代表所有高吞吐计算负载**。

---

## 6. 开发态 vs 生产态对照与五条落地清单

| 维度 | Self-Hosted（开发/调试） | Managed AgentCore（生产） |
| :--- | :--- | :--- |
| **Agent 执行环境** | 本地环境 | AgentCore Runtime（microVM） |
| **代码执行环境** | 本地 Python `subprocess` | AWS Fargate（自定义代码解释器） |
| **网络与数据隔离** | 公网 / 无隔离 | 100% 私有 VPC + 4 层安全组链 |
| **弹性伸缩与归档** | 手动 / 本地文件易覆盖 | 自动扩缩容 / S3 按时间戳历史留档 |

文章收官提炼的五条普适原则非常值得其他多智能体团队对照自查：**当隔离或资源需求不同时果断拆分计算面**、**提前规划组件间的状态流转与粘性路由**、**把报错和 `stderr` 原样回传以支撑自修复**、**分离记录模型与工具延迟及成本并如实声明证据边界**、以及**在托管服务之外补齐安全组、IAM 与应用层会话协调的分层防线**。

需要注意的现实权衡：虽然单次会话的 VPC/ALB 边际分摊极低，但 **Interface VPC Endpoint 存在按小时与可用区计费的固定基线成本**，低频测试环境仍应精简端点；此外若 Fargate 容器中途重启，内存里的 DataFrame 仍需借助 S3 `artifacts/` 恢复或重跑。即便如此，这份开源且带真实源码片段、四层安全组矩阵与完整账单的指南，依然是 2026 年企业级 Harness Engineering 的教科书级范本。

---

## 原文出处与阅读延伸

- **原文标题**：*Harness engineering in practice: moving Deep Insight from development to production*
- **发布时间**：2026 年 12 月 15 日
- **作者与团队**：Yoonseo Kim, Jesam Kim, Jiyun Park, Kyutae Park Ph.D., Gonsoo Moon, Chloe Kwak（AWS Solutions Architects）
- **原文直链**：<https://aws.amazon.com/blogs/machine-learning/harness-engineering-in-practice-moving-deep-insight-from-development-to-production/>
- **站内延伸**：[Harness Engineering 词条](../../../concepts/harness-engineering/) · [Context Engineering 词条](../../../concepts/context-engineering/)
