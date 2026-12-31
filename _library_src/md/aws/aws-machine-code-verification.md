## 1. 当大模型会写“数学证明”，软件信任边界开始下沉到机器码

2026 年 12 月 16 日，Amazon Automated Reasoning Group 发布 **《Trusting the bytes: Automated formal verification at the machine code level》**（作者：Hanno Becker、John Harrison、Ceren Kocaogullar Sener）。团队借助 **Claude Opus 5.5** 与 **HOL Light / s2n-bignum** 机器码验证设施，对后量子密码库 **`mlkem-native`**（FIPS 203 / ML-KEM）和 **`mldsa-native`**（FIPS 204 / ML-DSA）展开了两项代表性实验：**一是把完整编译后二进制文件的验证周期从“手工一年以上”压缩到“每个不超过 3 天”（共 11 个二进制）；二是让模型直接用汇编语言重写整套 ML-KEM 并附带完整正确性证明，在 Arm、AVX2 与 AVX-512 上比原有 `mlkem-native` 基线快约 1.2～1.6 倍。**

> **30 秒大白话速懂**　给房子做安全检查有两种办法：一种是只看建筑图纸（源代码级验证），赌施工队（编译器）会乖乖按图施工；另一种是房子盖完后直接拿激光扫描仪逐块砖头验货（机器码级验证）。以前之所以几乎没人敢验砖头，是因为手工验一整栋楼要耗掉一年多。现在 AI 把验货成本砍到“两三天一栋”，不仅能抓出施工队偷偷塞进来的暗门（编译器优化破坏恒定时间安全），还能让设计师直接挑战人类看不懂的超高速砌法（跨函数汇编批处理）——前提是你得给“验货员本身”再上三把防作弊锁。

> **核心结论速览**　【官方披露】Claude Opus 5.5 为 GCC/Clang 不同优化级别编译出的 **11 个完整二进制**（覆盖 `mlkem-native` 与 `mldsa-native`）完成了 HOL Light 机器码证明，每份耗时 **≤3 天**（对比 2026 年前手工验证 `mlkem-native` 核心例程耗超 1 年）。模型直接编写并证明的整库汇编 ML-KEM（Arm 3 天，AVX2/AVX-512 合 5 天）通过跨函数 Keccak 置换批处理跑出 **1.2～1.6×** 加速。仓库文档交叉核对（同属第一方维护的 `mlkem-native` 与 `s2n-bignum`）确认了 `v2.1.0` 已上线 HOLTrace 重放、双求解器 CBMC 与 AVX-512 后端，但也明确记录了 CI 尚未沙箱隔离追踪捕获与重放、CBMC 与 HOL Light 间仍靠人工桥接等残余风险。注：本文未重跑 HOL Light / HolLean / CBMC，目前无第三方独立复现。

---

## 2. 为什么源码级证明还不够？必须验“真正跑在 CPU 上的字节”

很多人以为只要把 C 或 Rust 源码证明无误就高枕无忧了，但博客给出了一个经典反例：**早期的 Kyber（ML-KEM 前身）参考实现明明小心翼翼地写成了“绝不对秘密数据做分支”，但某个面向 x86-64 优化代码体积的编译器，却在编译期擅自插进了一条依赖秘密数据的分支指令。** 结果二进制算出来的数完全正确，却留下了能通过执行耗时泄露密钥的侧信道漏洞——**源码级证明对这种编译器引入的缺陷完全失明**。

| 验证层级 | 验证对象 | 对编译器态度 | 优点 | 现实代价与限制 |
| :--- | :--- | :--- | :--- | :--- |
| **源码级**（如 CBMC 验 C） | 编译前源代码 | **信任**编译器保留语义与安全 | 贴近业务逻辑、跨平台通用、便于人类审计 | 抓不住编译器误优化/插分支；当前 `mlkem-native` 的 CBMC 仅证内存与类型安全，**不含** FIPS 203 功能正确性与恒定时间 |
| **机器码级**（HOL Light + `s2n-bignum`） | 编译/汇编后的 **ELF 字节序列** | **无需信任**编译器与汇编器 | 处理器模型某种意义上比完整语言更简单；直接绑定最终执行字节 | 须处理寄存器/内存细节；**绑定架构、编译器版本与优化选项**，每次新构建都须重新证明 |

在机器码层，`s2n-bignum` 为 Arm 与 x86-64 指令集构建了形式化模型，常规证明三类核心性质：**功能正确性**（结果严格符合数学规格）、**内存安全**（仅读写获准边界内的内存）、以及**无信息泄露 / 恒定时间**（指令序列、内存访问地址与微架构事件轨迹不依赖秘密数据）。需区分两份官方文档对**公开数据拒绝采样**的口径【官方披露】：`s2n-bignum/SOUNDNESS.md` 记载 `_VARIABLE_TIME` 例程仅设**独立内存安全证明**（不与恒定时间捆绑）；`mlkem-native/SOUNDNESS.md` 则称汇编拒绝采样仅需**正确性与内存安全规格**（不要求恒定时间）。

---

## 3. 从“逐函数手写一年”到“整库 11 份二进制各 ≤3 天”

2026 年前，`mlkem-native` 仅对性能关键的手写汇编例程做机器码证明，工作耗时**超过 1 年**；转向 AI 辅助后，`mldsa-native` 大部分证明在**不到一个季度**内完成；如今在 **Claude Opus 5.5** 介入下，整个库的验证经济账显著改写：

1. **编译产物全库验证**：团队用 GCC 与 Clang 在多个优化级别下编译 `mlkem-native` 与 `mldsa-native`，让 Claude Opus 5.5 在**极少人工干预**下，花几小时写完并校验外围函数的形式化规格，再用 1～2 天完成单个二进制的全库证明（最激进的优化构建耗时更久，但均不超过 **3 天**），总计 **11 个完整二进制**。
2. **直接用汇编开发与跨函数优化**：更激进的一步是放弃“C 粘合汇编例程”，直接让 Claude Opus 5.5 把整套 ML-KEM 写成一个**单一汇编程序**并对照同一份 FIPS 203 规格自证正确。Arm 版从第一行代码到全部证完仅花 **3 天**，x86-64 的 AVX2 与 AVX-512 两版合计再花 **5 天**。

**1.2～1.6× 加速从哪来？不能全部归功于 AI 跨函数优化！** 博客非常诚实地拆开了两部分原因：
- **填补历史人力缺口**：过去手工证明太贵，`mlkem-native` 的 Arm 版并未把所有热点例程都手写成汇编，且**根本没有 AVX-512 版**。AI 降本后，团队顺手补齐了 Arm 汇编并把经验证的 AVX-512 模型合入 `s2n-bignum`；
- **真正的跨函数优化——Keccak 置换批处理**：ML-KEM 大部分运行时间花在哈希计算上，向量指令一次可并行算 4 个哈希，但库里许多逻辑独立的哈希（如 H、J）原本是逐个串行调用的。Claude（可能记起了近期论文，也可能独立重发现）把哈希拆解为底层 **Keccak 置换（Permutations）**，跨函数边界打乱重排并凑批并行执行——这种优化在 C 里极难写清楚、维护代价极高，但在机器码层只要有完整证明兜底，就不必苛求人类看得懂。

【官方披露】（仓库文档交叉核对）这里必须做一个**关键口径区分**：博客所述的 `1.2～1.6×` 是面向 **Claude 直接编写的单体全库汇编原型** 对比原有 `mlkem-native` 基线；而在 GitHub 仓库已正式发布的 **`mlkem-native v2.1.0`** (`RELEASE.md`) 中，上线的是模块化后端升级——新增 AVX-512 FIPS 202 后端（`#2018`）在 **ML-KEM-1024** 上使 AMD `c7a` 周期数下降 **11%～16%**（折算加速约 `1.12–1.19×`）、Intel `c7i/c8i` 下降 **16%～23%**（约 `1.19–1.30×`）；补全 AArch64 Neon（`#2000`）同样在 **ML-KEM-1024** 上使 Graviton3/4（`c7g/c8g`）封装周期降约 **4%**（约 `1.04×`）、解封装降约 **6%**（约 `1.06×`；Cortex-A76 约 3%/6%）。两项数字对应的代码形态与比较对象完全不同，严禁混为一谈。

---

## 4. 防 AI 作弊的三道防线：闭合形式化验证的三处健全性缺口

如果 AI 不仅写代码，还负责写规格、写证明甚至修改验证工具，一个核心风险随之而来：**你怎么知道 AI 没有往证明脚本里塞进一条作弊公理，悄悄绕过内核骗取“已证明（proved）”？** Amazon 团队在博客与开源仓库 `SOUNDNESS.md` 中，针对形式化验证固有的三大健全性缺口（Soundness Gaps）搭起了防御网：

```mermaid
flowchart TB
    R["真实需求与物理硬件<br/>(FIPS 203/204 + Arm/x86 CPU)"]
    subgraph GAP_C["Gap C: 证明是否可信？"]
      P1["HOL Light (~400 行 OCaml 内核)<br/>AI 驱动脚本记录 HOLTrace 轨迹"]
      P2["独立重放校验器:<br/>HOL Light + HolLean (Lean 实现)"]
      P1 -->|"无新公理 / 无绕过核查"| P2
    end
    subgraph GAP_A["Gap A: 规格是否忠实？"]
      S1["AI 写的抽象数学规格<br/>(故意远离实现防共享错误)"]
      S2["原型编译器: FIPS 伪代码<br/>→ Isabelle/HOL 规格 + Cryptol + KAT"]
      S1 <-->|"等价性证明交叉校验"| S2
    end
    subgraph GAP_B["Gap B: 模型是否贴合硬件？"]
      H1["s2n-bignum ISA 模型<br/>(arm.ml / x86.ml / decode.ml)"]
      H2["Sail 独立架构模型等价证明<br/>+ simulator.ml 真机随机协同仿真"]
      H3["make CHECK_BINARY=1<br/>核对最终字节防重汇编漂移"]
      H1 <-->|"暴露 Arm load / x86 shift 差异"| H2
      H1 --> H3
    end
    R -.-> GAP_A
    R -.-> GAP_B
    GAP_A --> GAP_C
    GAP_B --> GAP_C
```

结合博客与第一方开源仓库 `mlkem-native/SOUNDNESS.md` 及 `s2n-bignum/SOUNDNESS.md`【官方披露】（仓库文档交叉核对，均核验于 2026-12-31 的 `main` 分支），每道防线的真实机制与残余边界如下：

1. **Gap C（证明与 AI 脚本不进 TCB）**：HOL Light 采用极简 LCF 内核（约 **400 行 OCaml**，10 条原始推理规则、3 条公理；1996 年以来仅发现 3 处健全性问题，**2003 年以来为 0，2026 年亦为 0**）。但驱动内核的证明脚本仍是普通代码，可能利用 OCaml 运行时漏洞作弊。团队基于 `HOLTrace` 录制底层推理轨迹，在**完全不加载 `s2n-bignum` 和证明脚本**的干净进程里，用 **HOL Light** 与 Lean 重写的独立内核 **`HolLean`** 重放核验——从此无需信任证明脚本和写脚本的 AI。**残余缺口**：`mlkem-native/SOUNDNESS.md` 明确记录当前 CI 把“轨迹捕获”与“轨迹分析”放在同一工作流，尚未将捕获阶段放进独立沙箱隔离。
2. **Gap A（防“错题证明全对”）**：团队故意让 AI 写**高度抽象、远离实现细节**的规格，再另用原型编译器把 FIPS 203/204 标准伪代码经 **`Isabelle/HOL`** 转成形式规格，并证明二者等价；同时叠加标准已知答案测试（KAT）与 **`Cryptol`** 规格等价性校验。**残余缺口**：`mlkem-native` 中 C 层 `CBMC` 契约与汇编层 `HOL Light` 规格仍靠**人工注释同步**（Issue `#1601` 尚未实现机器检查桥接），且 CBMC 不校验传给汇编的指针相对对齐约束（Issue `#1932`）。
3. **Gap B（防“纸面 CPU 与真芯片对不上”）**：`s2n-bignum` 除运行 `simulator.ml + simulator.c` 真机随机指令协同仿真外，还对独立开发的 **`Sail`** Arm/x86 架构模型做形式等价证明——该交叉校验已经揪出了 **Arm 加载指令** 与 **x86 移位指令** 的模型差异（现有代码未依赖相关边缘情况）。同时，下游集成者需跑 `make CHECK_BINARY=1`（`scripts/check-binary`）防止重汇编器（如某些 x86 汇编器为缩短编码交换 `VPADD` 操作数）导致上线字节与已证字节不一致。**模型天然盲区**：单核顺序用户态模型**不建模**推测执行（Spectre 类）、缓存/TLB、内存序、并发、Hertzbleed 功耗/频率侧信道、未公开 CPU 勘误、物理比特翻转及栈指针负偏移越界（`s2n-bignum/SOUNDNESS.md` 明确列为未检查项）。

下面是一个编辑者编写的**示意性 CI 验证闸门清单**（基于 `mlkem-native` 公开机制整理，非可直接执行的完整脚本）：

```text
# 示意性验证流水线：让 LLM 证明/优化产物按“零信任”原则入库
1. [Untrusted Sandbox] LLM 生成汇编优化补丁 + HOL Light 证明脚本
2. [Trace Capture]     运行脚本并导出底层 HOLTrace 推理步骤日志（理想态须独立沙箱隔离）
3. [Clean Replay]      在无脚本进程中分别用 HOL Light 与 HolLean 重放并校验无新公理
4. [Spec Cross-Check]  核对目标定理声明 == 经 Isabelle/HOL & Cryptol 交叉验证的 FIPS 规格
5. [Binary Match]      编译产物的 .text（及适用的 .rodata）字节序列 == 证明锁定的字节常量 (CHECK_BINARY=1)
6. [CBMC Dual-Solver]  对 C 层胶水代码使用 ≥2 个独立 SMT/SAT 求解器检查内存/类型安全
   [Manual Bridge]     注：第 6 步 C 契约与第 4 步汇编规格之间目前仍靠人工同步 (#1601)，尚未端到端连通
```

---

## 5. 核心层级对照、未公开项与工程迁移建议

这项工作动摇了软件工程里两条沿用多年的经验假设：“汇编难以维护所以少写”和“形式化验证太贵只能留给航空航天”。在 Agent 核心层级视角下：

- **Harness / Eval 层**：这是“强确定性验证器”的典型形态——当验证闭环从单元测试升级到“独立小内核重放的机器码证明”，Agent 就可以在人类难以直读的极低层空间里、在**形式模型与规格边界内**执行激进的跨函数搜索与优化（与 Google `AlphaEvolve` 同构，只是验证器从指标打分变成了数学定理核查）；
- **Safety & Limits 层**：正如 `SOUNDNESS.md` 示范的透明态度——**永远把“证明了什么”与“没证明什么”分开写**。C 层 CBMC 的可信计算基（TCB）比 HOL Light 大几个数量级，哪怕用了双求解器，其保证强度仍弱于 LCF 小内核重放。

**哪些情况适合借鉴，哪些不适合？**【编辑推演】
- **适合直接迁移**：密码学原语、压缩/编解码内核、解析器、内存分配器热点、区块链/金融结算等**输入输出清晰、无复杂文件系统/网络副作用、对性能与安全性高度敏感**的纯函数库；
- **暂不适合强推**：涉及大量动态内存分配、操作系统 I/O、系统调用、并发竞态、复杂 C++ 对象或频繁变动业务需求的普通应用——博客明确坦言当前机器码验证尚不能作为常规软件工程日常手段，泛化边界仍在探索中；
- **最大盲区与成本缺失**：原文未披露 Claude Opus 5.5 完成 11 份二进制与 3 版汇编所消耗的 **Token 量、API 账单、重试失败率与人工修提示工时**（未公开），也尚无第三方独立复现。普通工程团队若想先试水，最务实的切入点不是立刻上 `HOL Light`，而是借鉴它的 **“规格独立 + 重放分离 + 字节级锁死”** 三原则——哪怕在常规单测与 Fuzzing 流水线里，也先把“写代码的 Agent”、“写规格的 Agent”和“在干净沙箱里重跑验收的校验器”严格拆开。

---

## 原文出处与阅读延伸

- **Amazon Science 官方博客**：[Trusting the bytes: Automated formal verification at the machine code level](https://www.amazon.science/blog/trusting-the-bytes-automated-formal-verification-at-the-machine-code-level)（2026-12-16，Hanno Becker、John Harrison、Ceren Kocaogullar Sener；注：超出近 7 天常规窗口，作为编码智能体与形式化验证专题补录）
- **第一方开源仓库与健全性文档（交叉核对，非第三方独立复现；核验于 2026-12-31 `main` 分支）**：[mlkem-native RELEASE.md (v2.1.0)](https://github.com/pq-code-package/mlkem-native/blob/main/RELEASE.md) · [mlkem-native SOUNDNESS.md](https://github.com/pq-code-package/mlkem-native/blob/main/SOUNDNESS.md) · [s2n-bignum SOUNDNESS.md](https://github.com/awslabs/s2n-bignum/blob/main/SOUNDNESS.md) · [mldsa-native](https://github.com/pq-code-package/mldsa-native)
- **前置背景博客**：[Verifying and optimizing post-quantum cryptography at Amazon](https://www.amazon.science/blog/verifying-and-optimizing-post-quantum-cryptography-at-amazon)
- **站内延伸**：[Harness Engineering 词条](../../../concepts/harness-engineering/) · [Anthropic 用 Claude 设计暗物质探测器：对抗验证 Harness 复盘](../../anthropic/anthropic-dark-matter-axion-physics/) · [Anthropic Messages API 从 Python 迁往 Rust 的三层验证闭环](../../anthropic/anthropic-rust-migration/) · [AWS NKI-Agent 芯片核编译验证闭环](../aws-nki-agent/)
