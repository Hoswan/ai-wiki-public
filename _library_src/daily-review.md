# 每日巡检与审稿规范 V2

## 1. 确认工作区

只操作公开仓库 Hoswan/ai-wiki-public。远程任务使用 `/home/antigravity/Hoswan/ai-wiki-public`。缺失时执行 `gh repo clone Hoswan/ai-wiki-public /home/antigravity/Hoswan/ai-wiki-public`。进入仓库核对 origin，运行 `git fetch origin --prune`。在干净工作区以最新 origin/main 为基线，先读该版本的本规范、articles.json、editions.json 和根目录 search-index.json。前三个文件位于 _library_src 下。

以北京时间命名分支 `chore/daily-library-YYYY-MM-DD`。查找当天已有分支和开放 PR，需要补充时先同步最新主分支，保留他人工作。不要清空脏工作区、强推、直推 main 或自动合并。需要隔离时新建 worktree。

## 2. 扫描范围和去重

按北京时间含今天在内的七个自然日逐一检查以下官方来源，并跟进原论文、附录、技术报告与勘误。

- [Anthropic Research](https://www.anthropic.com/research)、[Engineering](https://www.anthropic.com/engineering)、[Institute](https://www.anthropic.com/institute)
- [OpenAI Index](https://openai.com/index/)
- [Google DeepMind](https://deepmind.google/blog/)、[Google Research](https://research.google/blog/) 及关联 arXiv
- [AWS Machine Learning Blog](https://aws.amazon.com/blogs/machine-learning/)、[Amazon Science](https://www.amazon.science/)

检查运行时、脚手架、模型、评测与基础设施、安全治理五个方向。优先实证、架构、机制、消融与复盘，略过公关或小功能公告。记录首发日和后续修订日。官方新解读引用旧论文时标明两者日期，不能把修订日期当首发日。

先看历史巡检 PR 末尾的候补，再核对已有记录、所有开放 PR 和本次候选。跟随重定向，去除追踪参数、片段和多余尾斜线，保留有业务意义的参数。比较规范化 URL、无版本论文编号、标题和实际成果。同一研究的博客、论文和译版合并为一篇。过窗候补留在清单中，注明需要专题补录。每天最多五篇，可以零篇。抓取失败单列，不能据此断言没有新文章。

## 3. 先建证据表

完整阅读一手正文、图注、表格、脚注、实验条件和附录。HTML 缺表或显示为图片时回查 PDF 对应页面。为标题、卡片和正文里的每个关键数字及关键机制记录下列信息，在 PR 中交付可复查的摘要。

| 断言 | 来源链接与段落、页码或图表 | 模型、版本与工作负载 | 样本、分母与基线 | 原值、单位、复算 | 限制 |
| --- | --- | --- | --- | --- | --- |
| 按实际断言填写 | 直达证据 | 固定比较条件 | 写明时间窗 | 标出取整 | 未披露项明示 |

把百分点、相对变化、耗时、吞吐分开。说明哪些是估计、上限、抽样、客户案例、官方测试或独立实测。比较成本时列出费用包含项和计费单位。同表不等于同配置。缺少显著性检验就描述观察值，缺少受控对照就不推断单一原因。无全文或核心依据缺失时转候补。

## 4. 写作与阅读入口

- 每篇对应 `_library_src/md/<vendor>/<vendor>-<slug>.md`。从二级标题开始，无 YAML 或一级标题。正文 2200 至 4000 个汉字，统计时排除代码、图、URL 与出处段。
- 开篇有「30 秒大白话速懂」与「核心结论速览」。用可理解的例子说明问题，再解释端到端数据流、控制流、关键数据结构、失败条件和代价。提供引用块、机制图、比较表、伪代码或可走通的实例。写清最贴近的基线、瓶颈与可以迁移的经验。
- 用【官方披露】【独立证据】【编辑推演】区分来源和判断。没有独立复现就明确说明。Mermaid 节点和边标签换行用 `<br/>`，禁止字面 `\n`。金额写 `USD 4.09`，保留真正的数学公式。
- 以「## 原文出处与阅读延伸」收尾，给出一手链接和站内延伸。先读完整 search-index.json，从非文库词条中选择一个最相关的 wiki_link，同时在文末链接它。视需要再列一至三项关联阅读。
- 写完正文再按原 schema 追加 articles.json。保留英文原文链接，另查官方中文全文。只在确认语言和正文完整后才在 editions.json 登记 zh。若入口为摘要，用 full_text 指向核实过的完整 HTML。没有官译就使用站点提供的网页机翻和本机翻译，明示动态页、附件和 PDF 限制。保持 AI 详读、中文全文和英文原文各自独立，不能把摘要当成译文。

## 5. 复审与交付

独立进行第二轮复审，能安排独立审阅者时优先交叉核验。只做自审就明确写出。先只读标题、摘要和图，再反查原始材料和正文。重点找出会改变结论的反例、被省略的适用条件及缺少实现细节的段落，修后重新评分。

| 事实 | 机制 | 量化 | 局限 | 可读性 | 迁移 | 元信息与正文一致 | 格式 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 30 | 20 | 15 | 10 | 10 | 5 | 5 | 5 |

每篇至少 90 分，事实和一致性必须满分。未达标不得入库。脚本只检查结构，事实和评分由审阅者负责。

```sh
python3 _library_src/build_library.py --validate
python3 _library_src/check_new_articles.py --base origin/main
git diff --check
git diff --cached --check
```

在巡检分支上，构建器的 `--validate` 会自动相对 origin/main 检查新增文章。在其他分支上，若尚未提交 articles.json 的修改，则相对 HEAD 检查。独立命令可在任意分支指定基线复核。

要求零断链、零告警。核对 README 总数和厂商分项、90 天窗口、搜索结果、桌面与窄屏页面、图表以及三种阅读入口。提交前检查所有待提交文件，暂存后重跑差异检查。仅新增合格文章或窗口篇目实质变化才推送分支。纯构建日期变化不提交。

中文 PR 逐篇列来源定位、分母和复算、八项评分、抽查结果、未验证项与测试命令。末尾保留「候补待采清单」，逐条写标题、日期、URL 和原因。中文报告标明扫描覆盖、风险、PR 链接和新增篇目表含站内直链，或说明零新增。未合并的页面标为待发布。合并后须确认 Pages 完成、目标页返回 HTTP 200 且正文符合新版本，才能报告上线。
