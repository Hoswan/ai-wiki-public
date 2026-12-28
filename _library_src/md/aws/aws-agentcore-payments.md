## 背景痛点：为什么大多数导购 Agent 只能“种草”，不敢“结账”

> **30 秒大白话速懂**　让助手代买东西，付款方需要知道谁批准了什么、授权在何时失效。评估接入收益时，还要把支付方公布的案例与自己的结账流程分别测算。

线上购物正在加速演变为一场自然对话。消费者不再耐着性子在层层筛选条件里翻找网页，而是直接向 AI 说出需求——例如“一盏 $80 以下的落地灯”或“两张周五晚上的电影票”——由购物 Agent 精准匹配商品或座位。零售商正在自家网站与 App 内上线导购助手，票务平台开始支持语音或聊天选座，Forrester 更是预测 **2027 年将有三分之一的电商服务提供商推出 Agentic Commerce（智能体商务）平台**。

然而，今天绝大多数购物 Agent 在推荐完商品后都卡在了临门一脚：一旦买家决定下单，Agent 只能丢出一个外部支付链接，把用户赶回传统的结账表单页面，要求重新填写各类信息。这恰恰发生在电商转化最脆弱的瞬间——Baymard Institute 的统计显示，**约 70% 的在线购物车在支付前被弃单**，结账链路每多一道跳转，都会让刚刚建立的顺畅对话体验瞬间崩塌。

但商家迟迟不敢放手让 Agent 直接收款，背后有四个极其硬核的金融与工程难题：
1. **授权归属**：如何证明是真实买家——而非产生幻觉的 Agent——同意了这笔扣款？
2. **凭证隔离**：如何确保银行卡号等支付敏感凭证全程不进入 Agent 的上下文与触及范围？
3. **消费越权**：如何从底层硬性阻止 Agent 花超预算或篡改订单？
4. **多通道集成成本**：如何跨越商家已接入的多家支付服务商（每对接一家动辄数月）统一兑现上述安全保证？

早在 2026 年 8 月，**Amazon Bedrock AgentCore Payments** 已正式面向“Agent 自主采购 API、MCP 服务器与内容”的 B2A/工具支付场景全面可用。在 **AWS re:Invent 2026** 上，AWS 进一步将其能力扩展至面向消费者的 **Agentic Commerce**：商家与软件开发商现在可以依托 **Stripe、PayPal 与 Amazon Pay**，让购物 Agent 在同一个对话窗口内闭环完成真实交易，且保证**每一笔扣款都经过买家显式审批、Agent 无法事后篡改一分钱**。

## 从“找好货的 Agent”到“完成闭环成交的 Agent”

借助 AgentCore Payments 的新能力，对话流不再在结账处断裂：商家的 Agent 负责导购选品并组装购物车；买家直接在对话内审阅精确的购物车明细、点击批准，并通过 **Stripe、PayPal 或 Amazon Pay** 完成支付（全面支持银行卡、数字钱包以及 **PayPal Pay Later** 等消费者熟悉的先买后付方式）；最后由 Agent 在同一会话线程中确认订单。

### 三种灵活扣款（Capture）策略

商业交易并非总是“一手交钱一手交货”。AgentCore Payments 允许商家灵活选择扣款时机，并由平台硬性担保**总扣款额绝不会超出买家批准的上限**：

| 扣款策略 | 工作机制 | 典型适用场景与首发支持 |
| :--- | :--- | :--- |
| **即时扣款（At checkout）** | 买家审批通过后，商家立即发起扣款 | 常规实物电商、即时数字商品交付 |
| **发货时扣款（As items ship）** | 买家一次性批准完整订单总额，商家在履约发货节点按实际履约分批或整单扣款 | 拆单发货（split shipments）、预售（pre-orders）、缺货补发（back-ordered）与演出票务 |
| **预授权后续扣款（Later, within a pre-approved amount）** | 买家预先批准一个最高金额上限并保存支付方式，满足条件时商家可自动完成扣款而无需再次打扰买家 | 商品降价自动抢购、周期性自动补货等（**首发支持 Stripe**） |

### 开发者集成机制：统一 API、托管审批与 Payment Intent

无论购物 Agent 部署在 AWS 还是商家自有基础设施上，开发者均可通过 **AgentCore Python SDK、CLI 或控制台**绑定自有支付商账号凭证。核心交易流转高度标准化：

```text
1. 对话选品与加购：Agent 组装购物车，调用 Checkout Tool
        │
        ▼
2. 创建支付意图：底层生成统一的 Payment Intent，全链路跟踪从购物车到扣款
        │
        ▼
3. 托管审批 + 支付商原生安全表单：
   - 买家在托管审批步骤核对并批准精确购物车（生成密码学签名存证）
   - 买家在 Stripe / PayPal / Amazon Pay 各自原生安全表单输入卡号
   → 卡片敏感信息全程不接触 Agent，也不触碰商家系统
        │
        ▼
4. 策略校验与扣款：按预设策略即时/履约/后续扣款，AgentCore Gateway + Policy
   对工具调用强制执行商家自定义限额规则，最后在同一聊天窗口返回订单确认
```

最显著的工程收益在于**跨支付商 API 统一化**：开发者调用同一套 AgentCore Payments API 即可同时编排 Stripe、PayPal 与 Amazon Pay，新增一家支付商只需在既有集成上增量配置，无需重造轮子。

## 平台级纵深信任：Agent 无法绕过的基础设施防线

AgentCore Payments 并非外挂插件，而是原生内置于 Amazon Bedrock AgentCore 平台之中。这意味着**每一笔交易与 Agent 执行的其他所有操作一样，都在基础设施层受到统一的身份、策略与可观测性强制治理——Agent 无论如何推理或被提示词注入，都无法绕过**：

| 信任层级 | 核心原则 | 基础设施层落地机制 |
| :--- | :--- | :--- |
| **1. 身份与密钥零接触（Know & Isolate Secrets）** | 明确谁在行动，彻底隔离商户与买家密钥 | 每个 Agent 拥有独立身份且仅持有购买引用 ID；商家支付凭证加密托管在由 **AWS Secrets Manager** 支撑的 **AgentCore Identity** 中，由平台代调支付商接口（密钥永不流经 Agent 或买家浏览器）；买家卡片信息直入支付商托管表单 |
| **2. 权限与金额硬围栏（Bound）** | 严格框定 Agent 动作与花销边界 | Agent 只能提议购物车，只有买家能批准；**购物车只要有任何改动，必须重新触发买家审批**；商家可设单笔上限，并借助 **AgentCore Policy** 在每次支付动作前通过 Gateway 强制拦截超额结账 |
| **3. 零插桩全链路观测（Observe）** | 交易漏斗与异常全程可视 | 指标、日志与追踪无需额外埋点即自动流入 **AgentCore Observability**，团队可端到端回溯从加购到成单的完整链路，精准定位买家在哪一步批准、拒绝或流失 |
| **4. 密码学签名不可抵赖存证（Prove）** | 让每一笔成交都有据可查 | 买家确认后，AgentCore Payments 自动签发一份**数字签名记录**，精确锁定**商户身份、商品件数与总金额**；没有匹配的签名存证，任何支付都无法启动，全程日志形成从审批到扣款的完整审计链 |

## 携手头部支付生态：保留商家既有账务与风控关系

AWS 与消费者最信赖的三大支付巨头深度共创了这一能力：
- **Stripe**（Head of Payments and Risk, Kevin Miller）：此前推出面向 Agent 的 **Link Wallet for Agents**，覆盖 Link 生态逾 **3 亿用户**与超过 **100 万商家**，且其针对 Agentic Checkout 的专项优化带来了高达 **42% 的 Token 消耗削减**；
- **PayPal**（VP of Agentic Commerce, Mike Edmonds）：将 **PayPal Agentic Commerce Services** 深度接入 AgentCore Payments，以清晰的授权控制助力将 AI 对话转化为可信成交；
- **Amazon Pay**（VP, Sandeep Gupta）：为构建购物 Agent 的商家带来数百万消费者习以为常的安心结账体验。

对商家而言，这一架构最大的商业友好度在于**“零颠覆接入”**：商家完全保留原有的支付商合作关系与**登记商户（Merchant of Record）**身份，继续沿用既有的反欺诈、退款与拒付争议处理流程——唯一的变化是，现在手里多了一份来自 AgentCore Payments 的**买家签名批准存证**作为强有力凭证。

## 真实企业落地案例：为所有规模的商家普惠 Agentic Checkout

完整自研一套支持多渠道接入、安全托管凭证、签名存证、限额风控与审计的 Agent 支付底座，绝大多数零售品牌并不具备相应工程团队。AgentCore Payments 将这套重型基础设施产品化，使电商软件商、建站平台与咨询伙伴能够迅速赋能从全球零售巨头到中小品牌的各类客户。文章披露了两家先锋企业的真实成效：

- **Elevate × Quantiphi**（Jim Caruso, CIO, Elevate）：联合实施伙伴 Quantiphi，基于 AgentCore Payments 实现了 **“1 套统一 API、3 种支付策略、6 个标准化生命周期阶段”**的支付编排，融合安全凭证委托、自动交易管理与内置幂等性（built-in idempotency），**预计将支付集成与日常运维工作量削减 30%–40%**，为自主商务奠定可扩展底座。
- **LoanPro**（Colin Terry, Chief Product Officer）：LoanPro 原本就面向放贷机构提供规则清晰、全程留痕的贷款管理系统，与 AgentCore Payments 的安全支付层天然契合。接入后，其金融 Agent 能够在同一对话中从“解释还款方案”直接推进到“由借款人审批并完成安全支付”，卡片信息全程不触及 Agent，且**开发团队在不到一天（less than a day）内就完成了上线跑通**。

## 演进路线与区域可用性

2026 年早些时候，AgentCore Payments 先赋予了 Agent“为自己所用的工具、数据和内容付费”的能力；如今，Agent 正式具备了“代表品牌向真实消费者完成收款成交”的闭环能力。下一步，AWS 将继续拓展更多支付服务商与地理区域，并持续加码 AgentCore Identity、Policy 与 Payments 的协同能力。

AgentCore Payments 面向 Agentic Commerce 的新能力现已在 **5 个 AWS 区域**正式上线：**美国东部（弗吉尼亚北部）、美国东部（俄亥俄）、美国西部（俄勒冈）、欧洲（爱尔兰）与欧洲（巴黎）**，开发者可通过 AgentCore 控制台及 Stripe / PayPal / Amazon Pay 快速上手指南立即集成。

## 原文出处与阅读延伸

- **原文标题**：AgentCore payments now supports agentic commerce, with Stripe, PayPal and Amazon Pay
- **发布日期**：2026 年 12 月 9 日
- **作者与团队**：Preethi C N（Director of AgentCore, AWS）、Phoebe Do（Sr. Technical Product Marketing Manager, AWS）
- **原文直链**：https://aws.amazon.com/blogs/machine-learning/agentcore-payments-now-supports-agentic-commerce-with-stripe-paypal-and-amazon-pay/
