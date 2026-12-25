# Hoswan AI & Agent Frontier Wiki (Public)

由私有知识 Harness 工程的 `harness/scripts/publish_site.py` 自动编译发布的**专题式多跳 Wiki 站点**。

- **专题首页**：https://hoswan.github.io/ai-wiki-public/
- **OpenAI Skydive 深度原理解构（直达主文）**：https://hoswan.github.io/ai-wiki-public/skydive/
- **RSI 递归自我改进（直达主文）**：https://hoswan.github.io/ai-wiki-public/rsi/
- **中英文术语映射表**：https://hoswan.github.io/ai-wiki-public/glossary/

## 新增栏目

- 📚 **大厂前沿论文与工程文库（52 篇中文精读 · 近 3 月 30 篇）**：`https://hoswan.github.io/ai-wiki-public/library/`（Anthropic 13 / OpenAI 14 / Google 12 / AWS 13）

文库将 AI 精读、官方中文或网页机翻、英文原文分开显示。支持本机翻译的浏览器还可粘贴英文逐段对照。

新增文章默认提供 Google 网页翻译。核验官方中文正文后，可在 `_library_src/editions.json` 按文章 ID 登记 `zh`。论文与摘要分别发布时，使用 `full_text` 指向完整 HTML。更新后运行 `python3 _library_src/build_library.py --validate`。
