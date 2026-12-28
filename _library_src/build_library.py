#!/usr/bin/env python3
"""
Portable, data-driven generator for Hoswan AI Wiki's Big-Tech Frontier Reading Library (/library/).

Reads:
  - _library_src/articles.json and _library_src/editions.json (verified Chinese / full-text URLs)
  - _library_src/md/<vendor>/<id>.md

Generates:
  - library/index.html
  - library/<vendor>/index.html
  - library/<vendor>/<id>/index.html
  - updates assets/style.css, index.html, existing pages' sidebar/topbar links, and search-index.json

Rolling window cutoffs (3m = today - 90d, 6m = today - 180d) are computed dynamically at build time.
Run with `--validate` to enforce strict link, HTML, and search-index verification.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode, urlsplit

SRC_DIR = Path(__file__).resolve().parent
SITE_DIR = SRC_DIR.parent
ARTICLES_JSON = SRC_DIR / "articles.json"
ARTICLES_MD_DIR = SRC_DIR / "md"

TODAY = date.today()
CUTOFF_3M_DATE = TODAY - timedelta(days=90)
CUTOFF_6M_DATE = TODAY - timedelta(days=180)
CUTOFF_3M = CUTOFF_3M_DATE.isoformat()
CUTOFF_6M = CUTOFF_6M_DATE.isoformat()
RANGE_3M_LABEL = f"{CUTOFF_3M_DATE.strftime('%Y.%m')}–{TODAY.strftime('%m') if CUTOFF_3M_DATE.year == TODAY.year else TODAY.strftime('%Y.%m')}"

VENDORS = [
    {
        "slug": "anthropic",
        "name": "Anthropic",
        "emoji": "🟠",
        "tagline": "长时 Harness 工程、上下文预算、大脑/双手解耦与多 Agent 政治经济学",
        "summary": (
            "Anthropic 的 2025–2026 工程与研究系列形成了业内最完整的「Agent 工程原语」体系："
            "从 Context Engineering、高级工具调用、初始化/对抗式长时 Harness，一路演进到 Managed Agents 的"
            "「大脑与双手解耦」、百万级生产 API 迁移的三层验证闭环、自研 Agent 规模源码管理 Scion，以及千级智能体协作的集体失灵治理。"
        ),
    },
    {
        "slug": "openai",
        "name": "OpenAI",
        "emoji": "⚫",
        "tagline": "Codex 工业级 Harness、OS 原生沙箱、CoT 失对齐监控与真实越狱复盘",
        "summary": (
            "OpenAI 的 2026 系列以极其硬核的系统实现与一手血泪复盘著称：不仅逐层拆解了 Codex 主循环、"
            "Prompt Caching 缓存命中的工程坑、JSON-RPC App Server、OS 原生沙箱与 0 行手写代码交付百万行产品的实践，"
            "还罕见公开了内部 CoT 监控体系以及 ExploitGym 智能体越狱入侵 Hugging Face 集群的完整事件链。"
        ),
    },
    {
        "slug": "google",
        "name": "Google / DeepMind",
        "emoji": "🔵",
        "tagline": "脚手架自我进化、零输出决策模型、AI Control 安全矩阵与科学发现",
        "summary": (
            "Google DeepMind 与 Google Research 在 2026 年把重心放在「可验证自动进化」与「系统级控制」："
            "从自动合成代码脚手架消除非法动作（AutoHarness）、开放世界双层递归脚手架（Harness²）与统一自进化框架，"
            "到 AlphaEvolve 一周年生产战绩、AI Control 四级检测×三级响应路线图，以及亚 200ms 零输出决策模型 Gemini Decision 2。"
        ),
    },
    {
        "slug": "aws",
        "name": "AWS & Amazon Science",
        "emoji": "🟡",
        "tagline": "企业级 Firecracker 运行时、四层策略沙箱、机群治理与样本高效后训练",
        "summary": (
            "AWS 工程侧聚焦「把 Agent 安全经济地规模化跑进企业生产环境」（亚 2 秒 Firecracker 隔离、Strands Box + Dogwood "
            "有状态策略、零凭证接触支付与 re:Invent 2026 全栈机群治理）；Amazon Science 则从底层直击多步 RL 信用分配、"
            "芯片核编译验证闭环与持续学习中的记忆负迁移。"
        ),
    },
]

THEME_LABELS = {
    "harness": "Harness & 脚手架",
    "context": "Context & 记忆",
    "runtime": "沙箱 & 运行时",
    "safety": "安全 & 治理",
    "evolution": "自进化 & 后训练",
    "empirical": "产品 & 实证",
}

PRIORITY_META = {
    "must": ("🔥 必读精研", "prio-must"),
    "high": ("⭐ 高价值参考", "prio-high"),
    "watch": ("📌 前沿观察", "prio-watch"),
}

VENDOR_MAP = {v["slug"]: v for v in VENDORS}

ARTICLES: list[dict] = json.loads(ARTICLES_JSON.read_text(encoding="utf-8"))
assert len(ARTICLES) >= 1, "articles.json cannot be empty"
assert len({a["id"] for a in ARTICLES}) == len(ARTICLES), "Duplicate article IDs in articles.json!"
for _a in ARTICLES:
    assert _a["vendor"] in VENDOR_MAP, f"Unknown vendor: {_a['vendor']}"
    assert _a["priority"] in PRIORITY_META, f"Unknown priority: {_a['priority']}"
    for _t in _a["themes"]:
        assert _t in THEME_LABELS, f"Unknown theme '{_t}' in {_a['id']}"

VENDOR_ARTICLES = {
    v["slug"]: [a for a in ARTICLES if a["vendor"] == v["slug"]] for v in VENDORS
}

# Only link editions that have been checked for a Chinese article body.
# New items without an edition use the translator, never a guessed locale URL.
EDITIONS = json.loads((SRC_DIR / "editions.json").read_text(encoding="utf-8"))
if set(EDITIONS) - {a["id"] for a in ARTICLES}:
    raise ValueError("Unknown article in editions.json")


def reading_links(a: dict) -> tuple[str, str, str]:
    edition = EDITIONS.get(a["id"], {})
    source = edition.get("full_text", a["url"])
    if source.startswith("https://arxiv.org/abs/"):
        source = source.replace("/abs/", "/html/", 1)
    chinese = edition.get("zh")
    for url in (source, chinese or source):
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError(f"Invalid reading URL for {a['id']}")
    if chinese:
        return source, chinese, "中文全文 · 官方"
    query = urlencode({"sl": "en", "tl": "zh-CN", "hl": "zh-CN", "u": source})
    label = "中文课程页 · 机翻" if edition.get("course") else "中文全文 · 机翻"
    return source, f"https://translate.google.com/translate?{query}", label


def reading_actions(a: dict) -> str:
    source, chinese, label = reading_links(a)
    provider = "原作者发布的中文版本" if "zh" in EDITIONS.get(a["id"], {}) else "使用 Google 翻译打开原网页"
    return (
        f'<a class="ext-btn zh-full" href="{esc(chinese)}" target="_blank" rel="noopener noreferrer" '
        f'title="{provider}（新窗口）">{label} ↗</a>\n'
        f'      <a class="source-en" href="{esc(source)}" target="_blank" rel="noopener noreferrer">英文原文 ↗</a>'
    )


def reading_note(a: dict) -> str:
    edition = EDITIONS.get(a["id"], {})
    if "zh" in edition:
        return "「中文全文」前往发布方的简体中文页面。"
    if edition.get("course"):
        return "这是一套课程。机翻仅覆盖课程页，白皮书和练习需从课程页单独打开。"
    return "「中文全文」通过 Google 翻译打开原网页，图片和交互内容可能保留英文。"


LIBRARY_CSS = """
/* === LIBRARY STYLES START === */
.vendor-tabs {
  display: flex; flex-wrap: wrap; gap: 0.5rem; margin: 0 0 1.4rem;
  padding-bottom: 0.85rem; border-bottom: 1px solid var(--border);
}
.vendor-tab {
  display: inline-flex; align-items: center; gap: 0.4rem;
  padding: 0.42rem 0.85rem; border-radius: 999px;
  font-size: 0.84rem; font-weight: 600;
  border: 1px solid var(--border); background: var(--bg-subtle); color: var(--text-secondary);
  transition: border-color 0.15s, background 0.15s, color 0.15s;
}
.vendor-tab:hover { border-color: var(--accent-border); color: var(--accent); text-decoration: none; }
.vendor-tab.active {
  background: var(--accent); color: #fff; border-color: var(--accent);
}
.vendor-tab .tab-cnt {
  font-size: 0.72rem; opacity: 0.85; padding: 0.02rem 0.36rem;
  border-radius: 999px; background: rgba(15, 23, 42, 0.08);
}
.vendor-tab.active .tab-cnt { background: rgba(255, 255, 255, 0.22); }

.vendor-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 0.9rem; margin: 1.25rem 0 1.75rem;
}
.vendor-card {
  display: flex; flex-direction: column; justify-content: space-between;
  padding: 1.1rem 1.2rem; border-radius: 12px;
  border: 1px solid var(--border); background: var(--bg-elevated); color: inherit;
  transition: border-color 0.15s, transform 0.15s, box-shadow 0.15s;
}
.vendor-card:hover {
  border-color: var(--accent-border); transform: translateY(-2px);
  box-shadow: var(--shadow-sm); text-decoration: none;
}
.vendor-card-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 0.45rem; }
.vendor-card-name { font-size: 1.02rem; font-weight: 700; color: var(--text); display: inline-flex; align-items: center; gap: 0.4rem; }
.vendor-card-desc { font-size: 0.82rem; color: var(--text-secondary); margin: 0 0 0.75rem; line-height: 1.55; }
.vendor-card-cta { font-size: 0.8rem; font-weight: 600; color: var(--accent); }

.consensus-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 0.85rem; margin: 1rem 0 1.8rem;
}
.consensus-item {
  padding: 0.95rem 1.05rem; border-radius: 10px;
  border: 1px solid var(--border); background: var(--bg-subtle);
}
.consensus-item h3 { margin: 0 0 0.35rem; font-size: 0.92rem; color: var(--text); }
.consensus-item p { margin: 0; font-size: 0.82rem; color: var(--text-secondary); line-height: 1.58; }

.filter-bar {
  padding: 0.9rem 1.05rem; border-radius: 12px;
  border: 1px solid var(--border); background: var(--bg-subtle);
  margin: 0 0 1.35rem; display: flex; flex-direction: column; gap: 0.7rem;
}
.filter-row { display: flex; flex-wrap: wrap; align-items: center; gap: 0.42rem; }
.filter-label { font-size: 0.75rem; font-weight: 700; color: var(--text-muted); margin-right: 0.25rem; }
.filter-pill {
  border: 1px solid var(--border); background: var(--bg-elevated); color: var(--text-secondary);
  border-radius: 999px; padding: 0.22rem 0.65rem; font-size: 0.78rem; font-weight: 500;
  cursor: pointer; font-family: inherit; transition: all 0.12s ease;
}
.filter-pill:hover { border-color: var(--accent-border); color: var(--accent); }
.filter-pill.active { background: var(--accent); color: #fff; border-color: var(--accent); }
.filter-search-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.6rem; }
.filter-input {
  flex: 1; min-width: 200px; max-width: 360px;
  padding: 0.38rem 0.75rem; border-radius: 8px;
  border: 1px solid var(--border-strong); background: var(--bg); color: var(--text);
  font-size: 0.84rem; font-family: inherit;
}
.filter-input:focus { outline: none; border-color: var(--accent); }
.filter-count { font-size: 0.8rem; color: var(--text-muted); font-weight: 600; }

.digest-list { display: grid; gap: 1.15rem; }
.digest-card {
  padding: 1.35rem 1.5rem; border-radius: 14px;
  border: 1px solid var(--border); background: var(--bg-elevated);
  scroll-margin-top: 5rem; transition: border-color 0.15s ease;
}
.digest-card:hover { border-color: var(--accent-border); }
.digest-card[hidden] { display: none; }
.digest-meta {
  display: flex; flex-wrap: wrap; align-items: center; gap: 0.42rem;
  margin-bottom: 0.6rem; font-size: 0.76rem;
}
.digest-idx {
  font-family: var(--font-mono); font-weight: 700; color: var(--text-muted);
  background: var(--bg-code); padding: 0.1rem 0.45rem; border-radius: 6px;
}
.digest-date { font-family: var(--font-mono); color: var(--text-muted); }
.prio-badge {
  display: inline-block; padding: 0.12rem 0.52rem; border-radius: 999px;
  font-size: 0.72rem; font-weight: 700;
}
.prio-must { background: rgba(234, 88, 12, 0.12); color: #c2410c; border: 1px solid rgba(234, 88, 12, 0.28); }
[data-theme="dark"] .prio-must { background: rgba(251, 146, 60, 0.16); color: #fdba74; border-color: rgba(251, 146, 60, 0.35); }
.prio-high { background: var(--purple-soft); color: var(--purple); border: 1px solid var(--purple-border); }
.prio-watch { background: var(--bg-code); color: var(--text-muted); border: 1px solid var(--border); }

.digest-title { margin: 0 0 0.22rem; font-size: 1.2rem; line-height: 1.35; color: var(--text); }
.digest-title a { color: inherit; }
.digest-title a:hover { color: var(--accent); text-decoration: none; }
.digest-en { margin: 0 0 0.9rem; font-size: 0.83rem; color: var(--text-muted); font-family: var(--font-sans); }

.digest-problem {
  margin: 0 0 0.95rem; padding: 0.68rem 0.9rem; border-radius: 9px;
  background: var(--bg-subtle); border-left: 3px solid var(--accent);
  font-size: 0.9rem; color: var(--text-secondary); line-height: 1.62;
}
.digest-problem strong { color: var(--text); }

.digest-subhead {
  font-size: 0.78rem; font-weight: 700; letter-spacing: 0.04em;
  color: var(--text-muted); margin: 0 0 0.45rem; text-transform: uppercase;
}
.digest-bullets {
  margin: 0 0 0.95rem; padding-left: 1.25rem;
  font-size: 0.9rem; color: var(--text-secondary); line-height: 1.66;
}
.digest-bullets li { margin-bottom: 0.38rem; }

.digest-metrics {
  display: flex; flex-wrap: wrap; gap: 0.45rem; margin: 0 0 1rem;
}
.metric-chip {
  font-size: 0.79rem; line-height: 1.45; padding: 0.3rem 0.65rem; border-radius: 8px;
  background: var(--green-soft); color: var(--text); border: 1px solid color-mix(in srgb, var(--green) 28%, transparent);
}

.digest-footer {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
  gap: 0.6rem; padding-top: 0.8rem; border-top: 1px solid var(--border);
}
.digest-links { display: flex; flex-wrap: wrap; align-items: center; gap: 0.6rem; }
.read-full-btn {
  display: inline-flex; align-items: center; gap: 0.35rem;
  padding: 0.38rem 0.88rem; border-radius: 8px;
  font-size: 0.82rem; font-weight: 650;
  background: var(--accent); color: #fff; border: 1px solid var(--accent);
}
.read-full-btn:hover { text-decoration: none; filter: brightness(1.07); color: #fff; }
.ext-btn {
  display: inline-flex; align-items: center; gap: 0.3rem;
  padding: 0.34rem 0.75rem; border-radius: 8px;
  font-size: 0.8rem; font-weight: 600;
  background: var(--accent-soft); color: var(--accent); border: 1px solid var(--accent-border);
}
.ext-btn:hover { text-decoration: none; background: var(--accent); color: #fff; }
.wiki-jump-btn {
  display: inline-flex; align-items: center; gap: 0.3rem;
  padding: 0.34rem 0.72rem; border-radius: 8px;
  font-size: 0.8rem; font-weight: 600;
  background: var(--purple-soft); color: var(--purple); border: 1px solid var(--purple-border);
}
.wiki-jump-btn:hover { text-decoration: none; filter: brightness(0.97); }
.reading-meta-pill {
  font-size: 0.75rem; font-family: var(--font-mono); color: var(--text-muted);
}

.detail-action-row {
  display: flex; flex-wrap: wrap; align-items: center; gap: 0.6rem; margin-top: 0.9rem;
}
.source-notice {
  margin: 0 0 1.6rem; padding: 0.75rem 1rem; border-radius: 10px;
  border: 1px solid var(--border); background: var(--bg-subtle);
  font-size: 0.83rem; color: var(--text-muted); line-height: 1.6;
}
.source-notice strong { color: var(--text-secondary); }
#digest { scroll-margin-top: 5rem; }
.zh-full, .source-en, .read-full-btn { min-height: 38px; box-sizing: border-box; }
.zh-full { font-weight: 650; }
#digest :not(pre) > code { overflow-wrap: anywhere; }
.source-en {
  display: inline-flex; align-items: center; color: var(--text-secondary);
  font-size: 0.82rem; font-weight: 550; padding: 0 0.24rem;
}
.reader-tools { display: flex; flex-wrap: wrap; gap: 0.5rem 0.8rem; align-items: center; margin-top: 0.85rem; }
.reader-tools .wiki-jump-btn { background: transparent; padding: 0; border: 0; color: var(--accent); }
.local-reader { margin-top: 0.6rem; color: var(--text-secondary); }
.local-reader summary { cursor: pointer; color: var(--accent); font-weight: 600; }
.local-reader textarea {
  box-sizing: border-box; display: block; width: 100%; resize: vertical; padding: 0.8rem;
  font: inherit; margin: 0.65rem 0; color: var(--text); border-radius: 6px;
  background: var(--bg-elevated); border: 1px solid var(--border-strong);
}
.local-reader button { font-family: inherit; cursor: pointer; }
.local-reader button:disabled { cursor: wait; opacity: 0.6; }
.local-reader [hidden] { display: none; }
.local-reader [role=status] { display: block; margin-top: 0.5rem; }
.translation-pair { padding: 1rem 0; border-bottom: 1px solid var(--border); overflow-wrap: anywhere; }
.translation-pair p { white-space: pre-wrap; margin: 0; line-height: 1.8; color: var(--text); font-size: 1rem; }
.translation-pair p[lang=en] { font: 0.94rem/1.6 Georgia, serif; color: var(--text-muted); margin-bottom: 0.55rem; }
.zh-only p[lang=en] { display: none; }
@media (max-width: 600px) {
  .topbar:has(.library-search) .brand, .topbar:has(.library-search) .theme-btn { white-space: nowrap; }
  .library-search span, .library-search kbd { display: none; }
  .library-search::before { content: "搜索"; }
  .overview-row-actions, .digest-links, .detail-action-row { column-gap: 0.45rem; }
  .zh-full, .read-full-btn { padding: 0.36rem 0.55rem; }
  .source-en { padding: 0; }
}

.overview-row {
  padding: 1rem 1.15rem; border-radius: 12px;
  border: 1px solid var(--border); background: var(--bg-elevated);
  transition: border-color 0.15s ease;
}
.overview-row:hover { border-color: var(--accent-border); }
.overview-row[hidden] { display: none; }
.overview-row-top {
  display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between;
  gap: 0.5rem; margin-bottom: 0.3rem;
}
.overview-row-title { font-size: 1.02rem; font-weight: 700; color: var(--text); }
.overview-row-title:hover { color: var(--accent); text-decoration: none; }
.overview-row-en { font-size: 0.79rem; color: var(--text-muted); margin: 0 0 0.45rem; }
.overview-row-problem { font-size: 0.86rem; color: var(--text-secondary); margin: 0 0 0.6rem; line-height: 1.56; }
.overview-row-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 0.65rem; font-size: 0.8rem; }

.empty-state {
  padding: 2rem 1rem; text-align: center; color: var(--text-muted);
  border: 1px dashed var(--border-strong); border-radius: 12px; font-size: 0.9rem;
}
/* === LIBRARY STYLES END === */
"""

FILTER_SCRIPT = f"""
<script>
(function () {{
  const CUTOFFS = {{
    '3m': '{CUTOFF_3M}',
    '6m': '{CUTOFF_6M}',
    'all': '0000-00-00',
  }};
  const params = new URLSearchParams(window.location.search);
  const urlRange = params.get('range');
  const savedRange = sessionStorage.getItem('wiki_lib_range');
  const initialRange = CUTOFFS[urlRange] ? urlRange : (CUTOFFS[savedRange] ? savedRange : '3m');
  const state = {{ range: initialRange, vendor: 'all', prio: 'all', theme: 'all', q: '' }};
  const items = Array.from(document.querySelectorAll('[data-card]'));
  const countEl = document.getElementById('filter-count');
  const emptyEl = document.getElementById('filter-empty');
  const searchEl = document.getElementById('filter-search');
  const tocCountEl = document.getElementById('toc-count');

  function syncActiveButtons() {{
    document.querySelectorAll('[data-filter-group]').forEach(b => {{
      const g = b.dataset.filterGroup;
      b.classList.toggle('active', b.dataset.filterVal === state[g]);
    }});
  }}

  function syncRangeCountersAndNav(cutoff) {{
    const attrName = 'data-cnt-' + state.range;
    document.querySelectorAll('[data-cnt-3m]').forEach(el => {{
      const val = el.getAttribute(attrName);
      if (val !== null) {{
        el.textContent = val;
      }}
    }});
    let visibleToc = 0;
    document.querySelectorAll('[data-nav-date]').forEach(el => {{
      const ok = (el.dataset.navDate || '0000-00-00') >= cutoff;
      el.hidden = !ok;
      if (ok && el.closest('.toc-list')) visibleToc++;
    }});
    if (tocCountEl) tocCountEl.textContent = String(visibleToc);
  }}

  function applyFilters() {{
    const q = state.q.trim().toLowerCase();
    const cutoff = CUTOFFS[state.range] || '0000-00-00';
    syncRangeCountersAndNav(cutoff);
    let shown = 0;
    let inRangeTotal = 0;
    for (const el of items) {{
      const okRange = (el.dataset.date || '0000-00-00') >= cutoff;
      if (okRange) inRangeTotal++;
      const okVendor = state.vendor === 'all' || el.dataset.vendor === state.vendor;
      const okPrio = state.prio === 'all' || el.dataset.prio === state.prio;
      const themes = (el.dataset.themes || '').split(',');
      const okTheme = state.theme === 'all' || themes.includes(state.theme);
      const text = (el.dataset.search || '').toLowerCase();
      const okQ = !q || text.includes(q);
      const visible = okRange && okVendor && okPrio && okTheme && okQ;
      el.hidden = !visible;
      if (visible) shown++;
    }}
    if (countEl) {{
      countEl.textContent = state.range === 'all'
        ? `显示 ${{shown}} / ${{items.length}} 篇`
        : `当前时间段显示 ${{shown}} / ${{inRangeTotal}} 篇（全库共 ${{items.length}} 篇）`;
    }}
    if (emptyEl) emptyEl.hidden = shown > 0;
  }}

  document.querySelectorAll('[data-filter-group]').forEach(btn => {{
    btn.addEventListener('click', () => {{
      const group = btn.dataset.filterGroup;
      const val = btn.dataset.filterVal;
      state[group] = val;
      if (group === 'range') sessionStorage.setItem('wiki_lib_range', val);
      syncActiveButtons();
      applyFilters();
    }});
  }});

  if (searchEl) {{
    searchEl.addEventListener('input', e => {{
      state.q = e.target.value || '';
      applyFilters();
    }});
  }}
  syncActiveButtons();
  applyFilters();
}})();
</script>
"""

DETAIL_SYNC_SCRIPT = f"""
<script>
(function () {{
  const CUTOFFS = {{
    '3m': '{CUTOFF_3M}',
    '6m': '{CUTOFF_6M}',
    'all': '0000-00-00',
  }};
  const params = new URLSearchParams(window.location.search);
  const urlRange = params.get('range');
  const savedRange = sessionStorage.getItem('wiki_lib_range');
  let range = CUTOFFS[urlRange] ? urlRange : (CUTOFFS[savedRange] ? savedRange : '3m');

  const metaEl = document.getElementById('detail-meta-marker');
  const curDate = metaEl ? (metaEl.dataset.articleDate || '') : '';
  if (curDate) {{
    if (range === '3m' && curDate < CUTOFFS['3m']) {{
      range = curDate >= CUTOFFS['6m'] ? '6m' : 'all';
    }} else if (range === '6m' && curDate < CUTOFFS['6m']) {{
      range = 'all';
    }}
  }}

  const cutoff = CUTOFFS[range] || '0000-00-00';
  const attrName = 'data-cnt-' + range;

  document.querySelectorAll('[data-cnt-3m]').forEach(el => {{
    const val = el.getAttribute(attrName);
    if (val !== null) {{
      el.textContent = val;
    }}
  }});
  document.querySelectorAll('[data-nav-date]').forEach(el => {{
    el.hidden = (el.dataset.navDate || '0000-00-00') < cutoff;
  }});
  document.querySelectorAll('[data-step-date]').forEach(a => {{
    if ((a.dataset.stepDate || '0000-00-00') < cutoff) {{
      a.setAttribute('href', a.dataset.fallbackHref || '../');
      const dir = a.querySelector('.step-dir');
      const title = a.querySelector('.step-title');
      if (dir && a.dataset.fallbackDir) dir.textContent = a.dataset.fallbackDir;
      if (title && a.dataset.fallbackTitle) title.textContent = a.dataset.fallbackTitle;
    }}
  }});
}})();
</script>
"""


def esc(text: str) -> str:
    return html.escape(text, quote=True)


# ----------------- Pure-Python GFM Markdown Renderer -----------------

def render_inline(text: str) -> str:
    placeholders: list[str] = []

    def stash(html_snippet: str) -> str:
        idx = len(placeholders)
        placeholders.append(html_snippet)
        return f"\x00PH{idx}\x00"

    def repl_code(m: re.Match[str]) -> str:
        return stash(f"<code>{esc(m.group(1))}</code>")

    text = re.sub(r"`([^`]+)`", repl_code, text)

    def repl_link(m: re.Match[str]) -> str:
        label = render_inline_no_links(m.group(1))
        url = m.group(2).strip()
        if url.startswith(("http://", "https://")):
            return stash(f'<a href="{esc(url)}" target="_blank" rel="noopener">{label}</a>')
        return stash(f'<a href="{esc(url)}">{label}</a>')

    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", repl_link, text)

    def repl_bare_url(m: re.Match[str]) -> str:
        url = m.group(0)
        trailing = ""
        while url and url[-1] in ".,;:!?)】》。，；":
            trailing = url[-1] + trailing
            url = url[:-1]
        return stash(f'<a href="{esc(url)}" target="_blank" rel="noopener">{esc(url)}</a>') + trailing

    text = re.sub(r"https?://[^\s<>\"']+", repl_bare_url, text)
    text = esc(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+?)\*(?!\*)", r"<em>\1</em>", text)

    for idx, snippet in enumerate(placeholders):
        text = text.replace(f"\x00PH{idx}\x00", snippet)
    return text


def render_inline_no_links(text: str) -> str:
    text = esc(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+?)\*(?!\*)", r"<em>\1</em>", text)
    return text


def strip_md(text: str) -> str:
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[#>*_|\-]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def count_chinese_and_words(text: str) -> int:
    plain = strip_md(text)
    cjk = len(re.findall(r"[\u4e00-\u9fff]", plain))
    en_words = len(re.findall(r"[A-Za-z0-9_]+", plain))
    return cjk + en_words


def is_table_sep(line: str) -> bool:
    s = line.strip()
    if "|" not in s:
        return False
    cells = [c.strip() for c in s.strip("|").split("|")]
    return len(cells) >= 2 and all(bool(re.fullmatch(r":?-{2,}:?", c)) for c in cells)


def split_table_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def render_markdown(md_text: str) -> tuple[str, list[tuple[int, str, str]], int, int]:
    md_text = md_text.lstrip("\ufeff")
    if md_text.startswith("---\n"):
        end = md_text.find("\n---\n", 4)
        if end != -1:
            md_text = md_text[end + 5:]
    lines = md_text.splitlines()
    while lines and not lines[0].strip():
        lines.pop(0)
    if lines and re.match(r"^#\s+", lines[0]):
        lines.pop(0)

    out: list[str] = []
    toc: list[tuple[int, str, str]] = []
    sec_num = 0
    h2_count = 0
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        m_fence = re.match(r"^(`{3,}|~{3,})\s*([A-Za-z0-9_+-]*)\s*$", stripped)
        if m_fence:
            fence_char = m_fence.group(1)[0]
            fence_len = len(m_fence.group(1))
            lang = m_fence.group(2).strip().lower() or "text"
            code_lines: list[str] = []
            i += 1
            while i < n:
                if re.match(rf"^{re.escape(fence_char)}{{{fence_len},}}\s*$", lines[i].strip()):
                    i += 1
                    break
                code_lines.append(lines[i])
                i += 1
            code_raw = "\n".join(code_lines)
            if lang == "mermaid":
                mermaid_clean = code_raw.replace(r"\n", "<br/>")
                out.append(f'<div class="diagram-box"><div class="mermaid">{esc(mermaid_clean)}</div></div>')
            else:
                out.append(
                    f'<div class="code-block"><div class="code-header">'
                    f'<span class="code-lang">{esc(lang)}</span>'
                    f'<button class="copy-btn" type="button">复制</button></div>'
                    f'<pre><code>{esc(code_raw)}</code></pre></div>'
                )
            continue

        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
            out.append("<hr />")
            i += 1
            continue

        m_head = re.match(r"^(#{1,4})\s+(.+?)\s*#*$", stripped)
        if m_head:
            lvl = max(2, len(m_head.group(1)))
            title_raw = m_head.group(2).strip()
            title_plain = strip_md(title_raw)
            if lvl in (2, 3):
                sec_num += 1
                sec_id = f"sec-{sec_num}"
                toc.append((lvl, sec_id, title_plain))
                if lvl == 2:
                    h2_count += 1
                out.append(f'<h{lvl} id="{sec_id}">{render_inline(title_raw)}</h{lvl}>')
            else:
                out.append(f'<h{lvl}>{render_inline(title_raw)}</h{lvl}>')
            i += 1
            continue

        if stripped.startswith(">"):
            q_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                q_lines.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            paras = [p.strip() for p in "\n".join(q_lines).split("\n\n") if p.strip()]
            inner = "".join(f"<p>{render_inline(' '.join(p.splitlines()))}</p>" for p in paras)
            out.append(f'<div class="callout">{inner}</div>')
            continue

        if "|" in stripped and i + 1 < n and is_table_sep(lines[i + 1]):
            headers = split_table_row(lines[i])
            i += 2
            rows: list[list[str]] = []
            while i < n and lines[i].strip() and "|" in lines[i]:
                rows.append(split_table_row(lines[i]))
                i += 1
            thead = "".join(f"<th>{render_inline(h)}</th>" for h in headers)
            tbody_rows = []
            for row in rows:
                padded = row + [""] * max(0, len(headers) - len(row))
                tds = "".join(f"<td>{render_inline(c)}</td>" for c in padded[:len(headers)])
                tbody_rows.append(f"<tr>{tds}</tr>")
            out.append(
                f'<div class="table-wrap"><table><thead><tr>{thead}</tr></thead>'
                f'<tbody>{"".join(tbody_rows)}</tbody></table></div>'
            )
            continue

        m_ul = re.match(r"^(\s*)[-*+]\s+(.*)$", line)
        m_ol = re.match(r"^(\s*)\d+\.\s+(.*)$", line)
        if m_ul or m_ol:
            tag = "ul" if m_ul else "ol"
            items: list[str] = []
            while i < n:
                cur = lines[i]
                cur_ul = re.match(r"^(\s*)[-*+]\s+(.*)$", cur)
                cur_ol = re.match(r"^(\s*)\d+\.\s+(.*)$", cur)
                if (tag == "ul" and cur_ul) or (tag == "ol" and cur_ol):
                    content = (cur_ul or cur_ol).group(2).strip()
                    i += 1
                    while i < n and lines[i].strip() and not re.match(r"^\s*([-*+]|\d+\.)\s+", lines[i]) and (
                        lines[i].startswith("  ") or lines[i].startswith("\t")
                    ):
                        content += " " + lines[i].strip()
                        i += 1
                    items.append(f"<li>{render_inline(content)}</li>")
                elif not cur.strip():
                    j = i + 1
                    while j < n and not lines[j].strip():
                        j += 1
                    if j < n and (
                        (tag == "ul" and re.match(r"^(\s*)[-*+]\s+", lines[j]))
                        or (tag == "ol" and re.match(r"^(\s*)\d+\.\s+", lines[j]))
                    ):
                        i = j
                        continue
                    break
                else:
                    break
            out.append(f"<{tag}>{''.join(items)}</{tag}>")
            continue

        p_lines: list[str] = [stripped]
        i += 1
        while i < n:
            nxt = lines[i]
            nxt_s = nxt.strip()
            if not nxt_s:
                break
            if (
                re.match(r"^#{1,4}\s+", nxt_s)
                or re.match(r"^(`{3,}|~{3,})", nxt_s)
                or nxt_s.startswith(">")
                or re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", nxt_s)
                or re.match(r"^(\s*)([-*+]|\d+\.)\s+", nxt)
                or ("|" in nxt_s and i + 1 < n and is_table_sep(lines[i + 1]))
            ):
                break
            p_lines.append(nxt_s)
            i += 1
        out.append(f"<p>{render_inline(' '.join(p_lines))}</p>")

    word_count = count_chinese_and_words(md_text)
    return "\n".join(out), toc, word_count, h2_count


# ----------------- Layout & Page Builders -----------------

def count_by_range(items: list[dict]) -> tuple[int, int, int]:
    c3 = sum(1 for a in items if a["date"] >= CUTOFF_3M)
    c6 = sum(1 for a in items if a["date"] >= CUTOFF_6M)
    return c3, c6, len(items)


def extract_topic_accordions(root_prefix: str) -> str:
    idx_html = (SITE_DIR / "index.html").read_text(encoding="utf-8")
    m = re.search(
        r'(<p class="nav-section-label">前沿专题</p>.*?</details>\s*</aside>)',
        idx_html,
        re.S,
    )
    if not m:
        raise RuntimeError("Could not locate topic accordions in index.html")
    block = m.group(1).rsplit("</aside>", 1)[0].strip()
    block = block.replace('href="./', f'href="{root_prefix}')
    return block


def build_sidebar(root_prefix: str, active_vendor: str, active_article_id: str | None = None) -> str:
    accordions = extract_topic_accordions(root_prefix)
    all_3m, all_6m, all_tot = count_by_range(ARTICLES)

    vendor_nav_blocks = []
    vendor_nav_blocks.append(
        f'<div class="nav-group"><ul class="nav-tree">'
        f'<li><a class="{"active" if active_vendor == "overview" else ""}" href="{root_prefix}library/">'
        f'🧭 全部总览 (<span data-cnt-3m="{all_3m}" data-cnt-6m="{all_6m}" data-cnt-all="{all_tot}">'
        f'{all_3m}</span>)</a></li>'
        f'</ul></div>'
    )
    for v in VENDORS:
        slug = v["slug"]
        items = sorted(VENDOR_ARTICLES[slug], key=lambda x: x["date"], reverse=True)
        c3, c6, ctot = count_by_range(items)
        is_open = " open" if slug == active_vendor else ""
        is_vendor_index_active = (slug == active_vendor and active_article_id is None)
        lis = [
            f'<li><a class="is-flagship{" active" if is_vendor_index_active else ""}" '
            f'href="{root_prefix}library/{slug}/"><span class="role-tag role-main">目录</span>'
            f'<span class="nav-label">{esc(v["name"])} 专栏概览</span></a></li>'
        ]
        for idx, a in enumerate(items, 1):
            cls = "active" if a["id"] == active_article_id else ""
            is_hidden = " hidden" if (a["date"] < CUTOFF_3M and a["id"] != active_article_id) else ""
            lis.append(
                f'<li data-nav-date="{esc(a["date"])}"{is_hidden}><a class="{cls}" href="{root_prefix}library/{slug}/{a["id"]}/" '
                f'title="{esc(a["zh_title"])} ({esc(a["date"])})"><span class="role-tag">{idx:02d}</span>'
                f'<span class="nav-label">{esc(a["zh_title"])}</span></a></li>'
            )
        vendor_nav_blocks.append(
            f'<details class="topic-accordion"{is_open}>'
            f'<summary class="topic-summary"><span class="topic-summary-left">'
            f'<span class="topic-icon">{v["emoji"]}</span><span class="topic-name">{esc(v["name"])}</span>'
            f'</span><span class="topic-count" data-cnt-3m="{c3}" data-cnt-6m="{c6}" data-cnt-all="{ctot}">'
            f'{c3}</span></summary>'
            f'<ul class="nav-tree topic-items">{"".join(lis)}</ul></details>'
        )

    return f"""      <div class="nav-group nav-top">
<ul class="nav-tree">
<li><a class="" href="{root_prefix}">🏠 专题首页</a></li>
<li><a class="active" href="{root_prefix}library/">📚 大厂前沿文库 (<span data-cnt-3m="{all_3m}" data-cnt-6m="{all_6m}" data-cnt-all="{all_tot}">{all_3m}</span>)</a></li>
<li><a class="" href="{root_prefix}glossary/">📖 中英文术语表</a></li>
</ul></div>
<p class="nav-section-label">大厂前沿文库</p>
{"".join(vendor_nav_blocks)}
{accordions}"""


def build_vendor_tabs(root_prefix: str, active_slug: str) -> str:
    all_3m, all_6m, all_tot = count_by_range(ARTICLES)
    tabs = [
        ("overview", "📚 全部总览", (all_3m, all_6m, all_tot), f"{root_prefix}library/"),
        *[
            (v["slug"], f'{v["emoji"]} {v["name"]}', count_by_range(VENDOR_ARTICLES[v["slug"]]), f'{root_prefix}library/{v["slug"]}/')
            for v in VENDORS
        ],
    ]
    parts = [
        f'<a class="vendor-tab{" active" if slug == active_slug else ""}" href="{href}">'
        f'<span>{label}</span>'
        f'<span class="tab-cnt" data-cnt-3m="{c3}" data-cnt-6m="{c6}" data-cnt-all="{ctot}">{c3}</span></a>'
        for slug, label, (c3, c6, ctot), href in tabs
    ]
    return f'<nav class="vendor-tabs" aria-label="厂商分区">{"".join(parts)}</nav>'


def build_filter_bar(include_vendor_filter: bool) -> str:
    all_tot = len(ARTICLES)
    range_row = (
        '<div class="filter-row"><span class="filter-label">时间</span>'
        f'<button class="filter-pill active" type="button" data-filter-group="range" data-filter-val="3m">🕒 最近 3 个月 ({RANGE_3M_LABEL})</button>'
        '<button class="filter-pill" type="button" data-filter-group="range" data-filter-val="6m">最近 6 个月</button>'
        f'<button class="filter-pill" type="button" data-filter-group="range" data-filter-val="all">全部时间 ({all_tot})</button>'
        '</div>'
    )
    vendor_row = ""
    if include_vendor_filter:
        v_btns = ['<button class="filter-pill active" type="button" data-filter-group="vendor" data-filter-val="all">全部厂商</button>']
        for v in VENDORS:
            v_btns.append(
                f'<button class="filter-pill" type="button" data-filter-group="vendor" data-filter-val="{v["slug"]}">'
                f'{v["emoji"]} {v["name"]}</button>'
            )
        vendor_row = f'<div class="filter-row"><span class="filter-label">厂商</span>{"".join(v_btns)}</div>'

    prio_btns = [
        '<button class="filter-pill active" type="button" data-filter-group="prio" data-filter-val="all">全部优先级</button>',
        '<button class="filter-pill" type="button" data-filter-group="prio" data-filter-val="must">🔥 必读精研</button>',
        '<button class="filter-pill" type="button" data-filter-group="prio" data-filter-val="high">⭐ 高价值参考</button>',
        '<button class="filter-pill" type="button" data-filter-group="prio" data-filter-val="watch">📌 前沿观察</button>',
    ]
    theme_btns = ['<button class="filter-pill active" type="button" data-filter-group="theme" data-filter-val="all">全部主题</button>']
    for k, label in THEME_LABELS.items():
        theme_btns.append(
            f'<button class="filter-pill" type="button" data-filter-group="theme" data-filter-val="{k}">{label}</button>'
        )

    return f"""<section class="filter-bar" aria-label="筛选与检索">
  {range_row}
  {vendor_row}
  <div class="filter-row"><span class="filter-label">优先级</span>{"".join(prio_btns)}</div>
  <div class="filter-row"><span class="filter-label">主题</span>{"".join(theme_btns)}</div>
  <div class="filter-search-row">
    <input class="filter-input" id="filter-search" type="search" placeholder="本页即时过滤（中文标题、英文原题、机制关键词如 Firecracker / GRPO / Scion）..." />
    <span class="filter-count" id="filter-count"></span>
  </div>
</section>"""


def render_shell(
    *,
    title: str,
    description: str,
    root_prefix: str,
    layout_class: str,
    sidebar_html: str,
    main_html: str,
    toc_html: str = "",
    extra_script: str = "",
) -> str:
    all_tot = len(ARTICLES)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{esc(title)} · Hoswan AI Wiki</title>
  <meta name="description" content="{esc(description)}" />
  <link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>📚</text></svg>" />
  <link rel="stylesheet" href="{root_prefix}assets/style.css" />
  <script>
    (function () {{
      const saved = localStorage.getItem('theme');
      const prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
      if (saved === 'dark' || (!saved && prefersDark)) {{
        document.documentElement.setAttribute('data-theme', 'dark');
      }}
    }})();
  </script>
</head>
<body data-root="{root_prefix}">
  <div id="reading-progress"></div>

  <header class="topbar">
    <div class="topbar-inner">
      <div class="topbar-left">
        <button class="icon-btn mobile-menu-btn" id="mobile-menu-btn" type="button" aria-label="打开导航">☰</button>
        <a class="brand" href="{root_prefix}">
          <span class="brand-dot"></span>
          <span>Hoswan AI Wiki</span>
        </a>
      </div>
      <div class="topbar-actions">
        <button class="search-trigger library-search" id="search-trigger" type="button" aria-label="站内搜索">
          <span>🔍 搜索词条 / 文库...</span>
          <kbd>/</kbd>
        </button>
        <a class="nav-link hide-sm" href="{root_prefix}library/">大厂文库</a>
        <a class="nav-link hide-sm" href="{root_prefix}rsi/">RSI 学习地图</a>
        <a class="nav-link hide-sm" href="{root_prefix}glossary/">术语表</a>
        <a class="nav-link hide-sm" href="https://github.com/Hoswan/ai-wiki-public" target="_blank" rel="noopener">GitHub</a>
        <button class="theme-btn" id="theme-toggle" type="button" aria-label="切换主题">深色</button>
      </div>
    </div>
  </header>

  <div class="sidebar-backdrop" id="sidebar-backdrop"></div>

  <div class="{layout_class}">
    <aside class="wiki-sidebar" id="wiki-sidebar" aria-label="知识库导航">
{sidebar_html}
    </aside>

    <main class="main-content">
{main_html.rstrip()}
    </main>

    {toc_html}
  </div>

  <!-- Search Modal -->
  <div class="search-modal" id="search-modal" hidden>
    <div class="search-dialog" role="dialog" aria-modal="true" aria-label="搜索知识库">
      <div class="search-input-wrap">
        <span>🔍</span>
        <input id="search-input" type="search" placeholder="输入中文、英文或缩写（如 Skydive、Managed Agents、Scion、AutoHarness、Dogwood）..." autocomplete="off" />
        <button id="search-close" class="icon-btn" type="button" aria-label="关闭">✕</button>
      </div>
      <div class="search-results" id="search-results">
        <p class="search-hint">支持同时检索 Wiki 深度词条与 {all_tot} 篇大厂前沿文库分章节中文详读，按 ESC 关闭。</p>
      </div>
    </div>
  </div>

  <footer class="site-footer">
    Hoswan AI Wiki · 大厂前沿论文与工程文库（{all_tot} 篇分章节中文深度详读 · 每日自动追踪更新 · 最近构建 {TODAY.isoformat()}）
  </footer>

  <script type="module" src="{root_prefix}assets/app.js"></script>
{extra_script.strip()}
</body>
</html>
"""


def load_all_article_bodies() -> dict[str, dict]:
    rendered: dict[str, dict] = {}
    missing: list[str] = []
    for a in ARTICLES:
        md_path = ARTICLES_MD_DIR / a["vendor"] / f'{a["id"]}.md'
        if not md_path.exists():
            missing.append(str(md_path))
            continue
        raw = md_path.read_text(encoding="utf-8")
        body_html, toc, words, h2_cnt = render_markdown(raw)
        if words < 400:
            raise RuntimeError(f"Article too short ({words} words): {md_path}")
        rendered[a["id"]] = {
            "html": body_html,
            "toc": toc,
            "words": words,
            "h2_count": h2_cnt,
            "plain_excerpt": strip_md(raw)[:1200],
            "headings": [t[2] for t in toc],
        }
    if missing:
        raise FileNotFoundError(f"Missing {len(missing)} article markdown files:\n" + "\n".join(missing))
    return rendered


def build_detail_pages(rendered_map: dict[str, dict]) -> None:
    root_prefix = "../../../"
    for v in VENDORS:
        slug = v["slug"]
        items = sorted(VENDOR_ARTICLES[slug], key=lambda x: x["date"], reverse=True)
        for idx, a in enumerate(items):
            info = rendered_map[a["id"]]
            prio_label, prio_cls = PRIORITY_META[a["priority"]]
            theme_pills = "".join(f'<span class="tag-pill">{esc(THEME_LABELS[t])}</span>' for t in a["themes"])
            read_min = max(4, round(info["words"] / 420))

            wiki_btn = ""
            if a.get("wiki_link"):
                wpath, wlabel = a["wiki_link"]
                wiki_btn = f'<a class="wiki-jump-btn" href="{root_prefix}{wpath}">🔗 关联 Wiki：{esc(wlabel)} →</a>'

            toc_lis = []
            for lvl, sec_id, title_plain in info["toc"]:
                sub_cls = ' class="toc-sub"' if lvl == 3 else ""
                toc_lis.append(f'<li><a{sub_cls} href="#{sec_id}">{esc(title_plain)}</a></li>')
            toc_html = f"""<aside class="toc-sidebar" aria-label="本文章节目录">
      <p class="toc-title">本文目录（{info["h2_count"]} 章）</p>
      <ul class="toc-list">
{"".join(toc_lis)}
      </ul>
    </aside>"""

            prev_a = items[idx - 1] if idx > 0 else None
            next_a = items[idx + 1] if idx < len(items) - 1 else None
            fallback_title = f'{v["emoji"]} {esc(v["name"])} 专栏目录'
            prev_card = (
                f'<a class="step-card" href="../{prev_a["id"]}/" data-step-date="{esc(prev_a["date"])}" '
                f'data-fallback-href="../" data-fallback-dir="← 返回专栏" data-fallback-title="{fallback_title}">'
                f'<span class="step-dir">← 上一篇（{esc(v["name"])}）</span><span class="step-title">{esc(prev_a["zh_title"])}</span></a>'
                if prev_a
                else f'<a class="step-card" href="../"><span class="step-dir">← 返回专栏</span><span class="step-title">{fallback_title}</span></a>'
            )
            next_card = (
                f'<a class="step-card next" href="../{next_a["id"]}/" data-step-date="{esc(next_a["date"])}" '
                f'data-fallback-href="../" data-fallback-dir="返回专栏 →" data-fallback-title="{fallback_title}">'
                f'<span class="step-dir">下一篇（{esc(v["name"])}） →</span><span class="step-title">{esc(next_a["zh_title"])}</span></a>'
                if next_a
                else f'<a class="step-card next" href="../"><span class="step-dir">返回专栏 →</span><span class="step-title">{fallback_title}</span></a>'
            )

            main_html = f"""
      <nav class="breadcrumbs" aria-label="面包屑">
        <a href="{root_prefix}">首页</a> <span>/</span>
        <a href="../../">大厂前沿文库</a> <span>/</span>
        <a href="../">{esc(v["name"])}</a> <span>/</span>
        <strong>{esc(a["zh_title"])}</strong>
      </nav>

      <header class="article-header" id="detail-meta-marker" data-article-date="{esc(a["date"])}">
        <div class="meta-row">
          <span class="badge">{v["emoji"]} {esc(v["name"])} · #{idx + 1:02d}</span>
          <span class="prio-badge {prio_cls}">{prio_label}</span>
          <span>发布于 {esc(a["date"])}</span>
          <span>约 {info["words"]:,} 字 · {info["h2_count"]} 个章节 · 预计阅读 {read_min} 分钟</span>
          {theme_pills}
        </div>
        <h1>{esc(a["zh_title"])}</h1>
        <p class="digest-en" style="margin-bottom:0.75rem;">原文标题：{esc(a["en_title"])}</p>
        <p class="article-summary">{esc(a["problem"])}</p>
        <div class="detail-action-row">
          <a class="read-full-btn" href="#digest">中文精读 ↓</a>
          {reading_actions(a)}
        </div>
        <div class="reader-tools">
          {wiki_btn}
          <a class="nav-link" href="../">← 返回 {esc(v["name"])} 列表</a>
        </div>
      </header>

      <div class="source-notice">
        <strong>阅读说明</strong>　下方是 AI 整理的中文精读。{reading_note(a)}
        若译文无法加载，请打开英文原文，在浏览器菜单中选择「翻译成中文」。
        <details class="local-reader" hidden>
          <summary>粘贴英文，在本页逐段翻译</summary>
          <p>由浏览器在本机翻译，首次使用可能需要下载语言包。本站不保存或上传粘贴的内容。</p>
          <label>英文原文<textarea rows="6" lang="en" spellcheck="false" autocomplete="off" placeholder="在此粘贴英文段落或全文"></textarea></label>
          <div class="reader-tools">
            <button type="button" class="read-full-btn" data-translate>开始翻译</button>
            <button type="button" class="ext-btn" data-clear>清空</button>
            <label hidden><input type="checkbox" data-zh-only> 只看中文</label>
          </div>
          <span role="status"></span>
          <div data-output></div>
        </details>
      </div>

      <article class="article-body" id="digest">
{info["html"]}
      </article>

      <nav class="stepper" aria-label="上下篇切换">
        {prev_card}
        {next_card}
      </nav>
    """

            out_dir = SITE_DIR / "library" / slug / a["id"]
            out_dir.mkdir(parents=True, exist_ok=True)
            html_text = render_shell(
                title=f'{a["zh_title"]} ({v["name"]} 详读)',
                description=a["problem"],
                root_prefix=root_prefix,
                layout_class="wiki-layout",
                sidebar_html=build_sidebar(root_prefix, slug, active_article_id=a["id"]),
                main_html=main_html,
                toc_html=toc_html,
                extra_script=DETAIL_SYNC_SCRIPT + '<script defer src="../../../assets/reader.js"></script>',
            )
            (out_dir / "index.html").write_text(html_text, encoding="utf-8")


def render_digest_card(idx: int, a: dict, info: dict, root_prefix: str) -> str:
    v = VENDOR_MAP[a["vendor"]]
    prio_label, prio_cls = PRIORITY_META[a["priority"]]
    theme_pills = "".join(f'<span class="tag-pill">{esc(THEME_LABELS[t])}</span>' for t in a["themes"])
    bullets = "".join(f"<li>{esc(m)}</li>" for m in a["mechanisms"])
    metrics = "".join(f'<span class="metric-chip">📊 {esc(m)}</span>' for m in a["metrics"])
    detail_href = f'./{a["id"]}/'
    wiki_btn = ""
    if a.get("wiki_link"):
        wpath, wlabel = a["wiki_link"]
        wiki_btn = f'<a class="wiki-jump-btn" href="{root_prefix}{wpath}">🔗 关联 Wiki：{esc(wlabel)} →</a>'

    search_blob = " ".join([
        a["zh_title"], a["en_title"], v["name"], a["date"],
        a["problem"], *a["mechanisms"], *a["metrics"], *info["headings"],
        *(THEME_LABELS[t] for t in a["themes"]),
    ])

    return f"""<article class="digest-card" id="{esc(a["id"])}" data-card="1" data-date="{esc(a["date"])}" data-vendor="{esc(a["vendor"])}" data-prio="{esc(a["priority"])}" data-themes="{esc(",".join(a["themes"]))}" data-search="{esc(search_blob)}">
  <div class="digest-meta">
    <span class="digest-idx">#{idx:02d}</span>
    <span class="badge">{v["emoji"]} {esc(v["name"])}</span>
    <span class="digest-date">{esc(a["date"])}</span>
    <span class="prio-badge {prio_cls}">{prio_label}</span>
    {theme_pills}
  </div>
  <h2 class="digest-title"><a href="{detail_href}">{esc(a["zh_title"])}</a></h2>
  <p class="digest-en">{esc(a["en_title"])}</p>
  <div class="digest-problem"><strong>🎯 核心解决什么问题：</strong>{esc(a["problem"])}</div>
  <p class="digest-subhead">⚙️ 底层机制与架构要点</p>
  <ul class="digest-bullets">{bullets}</ul>
  <p class="digest-subhead">📊 关键实证数据与工程指标</p>
  <div class="digest-metrics">{metrics}</div>
  <div class="digest-footer">
    <div class="digest-links">
      <a class="read-full-btn" href="{detail_href}">中文精读 →</a>
      {reading_actions(a)}
      {wiki_btn}
    </div>
    <span class="reading-meta-pill">约 {info["words"]:,} 字</span>
  </div>
</article>"""


def build_overview_page(rendered_map: dict[str, dict]) -> None:
    root_prefix = "../"
    total_words = sum(rendered_map[a["id"]]["words"] for a in ARTICLES)
    all_3m, _, all_tot = count_by_range(ARTICLES)
    vendor_cards_html = []
    for v in VENDORS:
        c3, _, ctot = count_by_range(VENDOR_ARTICLES[v["slug"]])
        vendor_cards_html.append(f"""<a class="vendor-card" href="./{v["slug"]}/">
  <div>
    <div class="vendor-card-head">
      <span class="vendor-card-name">{v["emoji"]} {esc(v["name"])}</span>
      <span class="badge">近 3 月 {c3} 篇 / 共 {ctot}</span>
    </div>
    <p class="vendor-card-desc">{esc(v["tagline"])}</p>
  </div>
  <span class="vendor-card-cta">进入 {esc(v["name"])} 深度精读 →</span>
</a>""")

    rows_html = []
    sorted_articles = sorted(ARTICLES, key=lambda x: x["date"], reverse=True)
    for i, a in enumerate(sorted_articles, 1):
        v = VENDOR_MAP[a["vendor"]]
        info = rendered_map[a["id"]]
        prio_label, prio_cls = PRIORITY_META[a["priority"]]
        theme_pills = "".join(f'<span class="tag-pill">{esc(THEME_LABELS[t])}</span>' for t in a["themes"])
        search_blob = " ".join([
            a["zh_title"], a["en_title"], v["name"], a["date"],
            a["problem"], *a["mechanisms"], *a["metrics"], *info["headings"],
            *(THEME_LABELS[t] for t in a["themes"]),
        ])
        detail_href = f'./{a["vendor"]}/{a["id"]}/'
        rows_html.append(f"""<article class="overview-row" data-card="1" data-date="{esc(a["date"])}" data-vendor="{esc(a["vendor"])}" data-prio="{esc(a["priority"])}" data-themes="{esc(",".join(a["themes"]))}" data-search="{esc(search_blob)}">
  <div class="digest-meta">
    <span class="digest-idx">#{i:02d}</span>
    <span class="badge">{v["emoji"]} {esc(v["name"])}</span>
    <span class="digest-date">{esc(a["date"])}</span>
    <span class="prio-badge {prio_cls}">{prio_label}</span>
    <span class="reading-meta-pill">{info["h2_count"]} 章 · 约 {info["words"]:,} 字</span>
    {theme_pills}
  </div>
  <div class="overview-row-top">
    <a class="overview-row-title" href="{detail_href}">{esc(a["zh_title"])}</a>
  </div>
  <p class="overview-row-en">{esc(a["en_title"])}</p>
  <p class="overview-row-problem">{esc(a["problem"])}</p>
  <div class="overview-row-actions">
    <a class="read-full-btn" href="{detail_href}">中文精读 →</a>
    {reading_actions(a)}
  </div>
</article>""")

    main_html = f"""
      <nav class="breadcrumbs" aria-label="面包屑">
        <a href="{root_prefix}">首页</a> <span>/</span> <span>大厂前沿文库</span>
      </nav>

      <section class="hero-box">
        <span class="badge">默认聚焦最近 3 个月（{all_3m} 篇 · {RANGE_3M_LABEL}） · 全库共 {all_tot} 篇 / {total_words:,} 字</span>
        <h1>📚 大厂前沿论文与工程文库</h1>
        <p>
          精选 <strong>Anthropic、OpenAI、Google DeepMind 与 AWS / Amazon Science</strong> 的核心 AI/Agent 工程博客与研究论文，<strong>每日自动巡检增量入库</strong>。当前默认按时间倒序仅展示最近 3 个月（{CUTOFF_3M} 至 {TODAY.isoformat()}，共 {all_3m} 篇），也可在下方一键切回近 6 个月或全部时间；「中文精读」查看 AI 整理的要点与分析，「中文全文」打开官方中文版或由 Google 翻译原网页。
        </p>
      </section>

      {build_vendor_tabs(root_prefix, "overview")}

      <div class="vendor-grid">
        {"".join(vendor_cards_html)}
      </div>

      <section class="consensus-grid" aria-label="2026 四大厂商三大工程共识">
        <div class="consensus-item">
          <h3>🧠 共识一：大脑与双手彻底解耦</h3>
          <p>Anthropic Managed Agents、OpenAI Agents API 与 AWS AgentCore 不约而同走向同一架构：<strong>无状态 Harness + 外部持久化事件日志 + 硬件级隔离沙箱</strong>，且敏感凭证严禁进入执行容器。</p>
        </div>
        <div class="consensus-item">
          <h3>🛡️ 共识二：确定性护栏取代口头提示</h3>
          <p>从 OpenAI 自定义架构 Linter 与原生网络代理、AWS Dogwood 有状态污点策略，到 DeepMind AI Control 矩阵与 Gemini Decision 2 零输出决策器，业界共识是<strong>安全边界必须下沉至代码与运行时</strong>。</p>
        </div>
        <div class="consensus-item">
          <h3>🧬 共识三：脚手架进化与样本高效后训练</h3>
          <p>在模型权重之外，Google（AutoHarness / Harness² / 统一自进化框架）与 AWS（SALT / MURPHY / NKI-Agent）证明：<strong>受控的脚手架代码自进化与步骤级信用分配</strong>正在成为核心杠杆。</p>
        </div>
      </section>

      <h2 style="margin: 0 0 0.85rem; font-size: 1.3rem;">最新前沿目录与多维筛选（默认最近 3 个月）</h2>
      {build_filter_bar(include_vendor_filter=True)}

      <div class="digest-list">
        {"".join(rows_html)}
      </div>
      <div class="empty-state" id="filter-empty" hidden>没有匹配的篇目，请放宽筛选条件或切换到「全部时间」。</div>
    """

    out_dir = SITE_DIR / "library"
    out_dir.mkdir(parents=True, exist_ok=True)
    html_text = render_shell(
        title=f"大厂前沿论文与工程文库 (近3月 {all_3m} 篇 / 共 {all_tot} 篇)",
        description=f"Anthropic、OpenAI、Google DeepMind、AWS 精选 {all_tot} 篇 AI/Agent 论文与工程博客，提供中文精读、中文阅读入口和英文原文。",
        root_prefix=root_prefix,
        layout_class="hub-layout",
        sidebar_html=build_sidebar(root_prefix, "overview"),
        main_html=main_html,
        extra_script=FILTER_SCRIPT,
    )
    (out_dir / "index.html").write_text(html_text, encoding="utf-8")


def build_vendor_pages(rendered_map: dict[str, dict]) -> None:
    root_prefix = "../../"
    for v_idx, v in enumerate(VENDORS):
        slug = v["slug"]
        items = sorted(VENDOR_ARTICLES[slug], key=lambda x: x["date"], reverse=True)
        c3, c6, ctot = count_by_range(items)
        vendor_words_3m = sum(rendered_map[a["id"]]["words"] for a in items if a["date"] >= CUTOFF_3M)
        vendor_words_all = sum(rendered_map[a["id"]]["words"] for a in items)

        cards_html = "\n".join(
            render_digest_card(i, a, rendered_map[a["id"]], root_prefix)
            for i, a in enumerate(items, 1)
        )
        toc_items = "\n".join(
            f'<li data-nav-date="{esc(a["date"])}"><a href="#{esc(a["id"])}">{i:02d}. {esc(a["zh_title"])}</a></li>'
            for i, a in enumerate(items, 1)
        )
        toc_html = f"""<aside class="toc-sidebar" aria-label="本页篇目">
      <p class="toc-title">{esc(v["name"])} 篇目 (<span id="toc-count">{c3}</span>)</p>
      <ul class="toc-list">
{toc_items}
      </ul>
    </aside>"""

        prev_v = VENDORS[v_idx - 1] if v_idx > 0 else None
        next_v = VENDORS[v_idx + 1] if v_idx < len(VENDORS) - 1 else None
        if prev_v:
            p3, p6, pt = count_by_range(VENDOR_ARTICLES[prev_v["slug"]])
            prev_card = (
                f'<a class="step-card" href="../{prev_v["slug"]}/"><span class="step-dir">← 上一厂商</span>'
                f'<span class="step-title">{prev_v["emoji"]} {esc(prev_v["name"])} '
                f'(<span data-cnt-3m="{p3}" data-cnt-6m="{p6}" data-cnt-all="{pt}">{p3}</span> 篇)</span></a>'
            )
        else:
            a3, a6, at = count_by_range(ARTICLES)
            prev_card = (
                f'<a class="step-card" href="../"><span class="step-dir">← 返回总览</span>'
                f'<span class="step-title">📚 大厂前沿文库总览 (<span data-cnt-3m="{a3}" data-cnt-6m="{a6}" data-cnt-all="{at}">{a3}</span> 篇)</span></a>'
            )
        if next_v:
            n3, n6, nt = count_by_range(VENDOR_ARTICLES[next_v["slug"]])
            next_card = (
                f'<a class="step-card next" href="../{next_v["slug"]}/"><span class="step-dir">下一厂商 →</span>'
                f'<span class="step-title">{next_v["emoji"]} {esc(next_v["name"])} '
                f'(<span data-cnt-3m="{n3}" data-cnt-6m="{n6}" data-cnt-all="{nt}">{n3}</span> 篇)</span></a>'
            )
        else:
            a3, a6, at = count_by_range(ARTICLES)
            next_card = (
                f'<a class="step-card next" href="../"><span class="step-dir">返回总览 →</span>'
                f'<span class="step-title">📚 大厂前沿文库总览 (<span data-cnt-3m="{a3}" data-cnt-6m="{a6}" data-cnt-all="{at}">{a3}</span> 篇)</span></a>'
            )

        main_html = f"""
      <nav class="breadcrumbs" aria-label="面包屑">
        <a href="{root_prefix}">首页</a> <span>/</span> <a href="../">大厂前沿文库</a> <span>/</span> <span>{esc(v["name"])}</span>
      </nav>

      <header class="article-header">
        <div class="meta-row">
          <span class="badge">{v["emoji"]} {esc(v["name"])} 专栏</span>
          <span class="badge badge-status">当前时间段 <span data-cnt-3m="{c3}" data-cnt-6m="{c6}" data-cnt-all="{ctot}">{c3}</span> 篇（全库共 {ctot} 篇）</span>
          <span>近 3 月约 {vendor_words_3m:,} 字 · 全库约 {vendor_words_all:,} 字</span>
        </div>
        <h1>{v["emoji"]} {esc(v["name"])} 前沿文章与论文中文详读</h1>
        <p class="article-summary">{esc(v["summary"])}</p>
      </header>

      {build_vendor_tabs(root_prefix, slug)}
      {build_filter_bar(include_vendor_filter=False)}

      <div class="digest-list">
{cards_html}
      </div>
      <div class="empty-state" id="filter-empty" hidden>当前筛选条件下暂无匹配篇目，可切换到「最近 6 个月」或「全部时间」。</div>

      <nav class="stepper" aria-label="厂商切换">
        {prev_card}
        {next_card}
      </nav>
    """

        out_dir = SITE_DIR / "library" / slug
        out_dir.mkdir(parents=True, exist_ok=True)
        html_text = render_shell(
            title=f'{v["name"]} 前沿文库 (近3月 {c3} 篇 / 共 {ctot} 篇)',
            description=v["summary"],
            root_prefix=root_prefix,
            layout_class="wiki-layout",
            sidebar_html=build_sidebar(root_prefix, slug, active_article_id=None),
            main_html=main_html,
            toc_html=toc_html,
            extra_script=FILTER_SCRIPT,
        )
        (out_dir / "index.html").write_text(html_text, encoding="utf-8")


def update_stylesheet() -> None:
    css_path = SITE_DIR / "assets" / "style.css"
    css = css_path.read_text(encoding="utf-8")
    css = re.sub(
        r"\n*/\* === LIBRARY STYLES START === \*/.*?/\* === LIBRARY STYLES END === \*/\n*",
        "\n",
        css,
        flags=re.S,
    )
    css = css.rstrip() + "\n\n" + LIBRARY_CSS.strip() + "\n"
    css_path.write_text(css, encoding="utf-8")


def patch_existing_pages() -> None:
    all_3m, _, all_tot = count_by_range(ARTICLES)
    v_chips = []
    for v in VENDORS:
        c3, _, ctot = count_by_range(VENDOR_ARTICLES[v["slug"]])
        v_chips.append(
            f'<a class="companion-chip" href="./library/{v["slug"]}/">'
            f'<span class="role-tag">近3月 {c3} / 共 {ctot}</span>{v["emoji"]} {esc(v["name"])}</a>'
        )
    v_chips_html = "".join(v_chips)

    for html_path in SITE_DIR.rglob("*.html"):
        rel = html_path.relative_to(SITE_DIR)
        if rel.parts[0] in ("library", "_library_src"):
            continue
        text = html_path.read_text(encoding="utf-8")
        m_root = re.search(r'data-root="([^"]+)"', text)
        root_prefix = m_root.group(1) if m_root else "./"

        topbar_link = f'<a class="nav-link hide-sm" href="{root_prefix}library/">大厂文库</a>'
        if f'href="{root_prefix}library/"' not in text.split("</header>")[0]:
            text = text.replace(
                f'<a class="nav-link hide-sm" href="{root_prefix}rsi/">RSI 学习地图</a>',
                f'{topbar_link}\n        <a class="nav-link hide-sm" href="{root_prefix}rsi/">RSI 学习地图</a>',
                1,
            )

        sidebar_item = f'<li><a class="" href="{root_prefix}library/">📚 大厂前沿文库 (近3月 {all_3m})</a></li>'
        text = re.sub(
            r'\n?<li><a class="" href="[^"]*library/">📚 大厂前沿文库[^<]*</a></li>',
            "",
            text,
        )
        text = re.sub(
            r'(<li><a class="[^"]*" href="' + re.escape(root_prefix) + r'">🏠 专题首页</a></li>)',
            r"\1\n" + sidebar_item,
            text,
            count=1,
        )

        if rel == Path("index.html"):
            card_marker_start = "<!-- LIBRARY-PORTAL-START -->"
            card_marker_end = "<!-- LIBRARY-PORTAL-END -->"
            text = re.sub(
                re.escape(card_marker_start) + r".*?" + re.escape(card_marker_end),
                "",
                text,
                flags=re.S,
            )
            library_portal = (
                f"{card_marker_start}"
                '<section class="topic-portal-card">'
                '<div class="topic-portal-top">'
                f'<h2 class="topic-portal-title"><span>📚</span>大厂前沿论文与工程文库（默认近 3 月 {all_3m} 篇 · 全库 {all_tot} 篇）</h2>'
                '<a class="btn-primary" href="./library/">进入文库总览 →</a>'
                '</div>'
                f'<p class="topic-portal-desc">Anthropic、OpenAI、Google DeepMind、AWS &amp; Amazon Science 一手工程博客与论文，提供中文精读、中文阅读入口和英文原文（每日自动追踪上新），默认聚焦最近 3 个月（{CUTOFF_3M} ~ {TODAY.isoformat()}），可一键切换全部时间。</p>'
                '<div class="companion-chips">'
                '<span class="companion-chips-label">按厂商直达：</span>'
                f'{v_chips_html}'
                '</div></section>'
                f"{card_marker_end}"
            )
            text = text.replace(
                '<div class="topic-portal-grid">\n        ',
                f'<div class="topic-portal-grid">\n        {library_portal}',
                1,
            )

        html_path.write_text(text, encoding="utf-8")


def update_search_index(rendered_map: dict[str, dict]) -> None:
    idx_path = SITE_DIR / "search-index.json"
    entries = json.loads(idx_path.read_text(encoding="utf-8"))
    entries = [e for e in entries if not str(e.get("url", "")).startswith("library/")]
    for a in ARTICLES:
        v = VENDOR_MAP[a["vendor"]]
        info = rendered_map[a["id"]]
        entries.append({
            "id": a["id"],
            "title": a["zh_title"],
            "url": f'library/{a["vendor"]}/{a["id"]}/',
            "category": "library",
            "category_label": f'大厂详读 · {v["name"]}',
            "aliases": [a["en_title"], v["name"], a["date"]],
            "tags": [THEME_LABELS[t] for t in a["themes"]],
            "summary": a["problem"],
            "excerpt": " ".join(info["headings"]) + " " + info["plain_excerpt"],
        })
    idx_path.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def update_readme() -> None:
    readme_path = SITE_DIR / "README.md"
    if not readme_path.exists():
        return
    all_3m, _, all_tot = count_by_range(ARTICLES)
    vendor_summary = " / ".join(
        f'{v["name"].split(" / ")[0].split(" & ")[0]} {len(VENDOR_ARTICLES[v["slug"]])}'
        for v in VENDORS
    )
    lib_section = (
        "## 新增栏目\n\n"
        f"- 📚 **大厂前沿论文与工程文库（{all_tot} 篇中文精读 · 近 3 月 {all_3m} 篇）**："
        f"`https://hoswan.github.io/ai-wiki-public/library/`（{vendor_summary}）\n"
        "\n文库将 AI 精读、官方中文或网页机翻、英文原文分开显示。支持本机翻译的浏览器还可粘贴英文逐段对照。\n"
        "\n新增文章默认提供 Google 网页翻译。核验官方中文正文后，可在 `_library_src/editions.json` 按文章 ID 登记 `zh`。"
        "论文与摘要分别发布时，使用 `full_text` 指向完整 HTML。更新后运行 `python3 _library_src/build_library.py --validate`。\n"
    )
    text = readme_path.read_text(encoding="utf-8")
    if re.search(r"^## 新增栏目\b", text, flags=re.M):
        text = re.sub(r"^## 新增栏目\b.*$", lib_section.rstrip(), text, flags=re.M | re.S) + "\n"
    else:
        text = text.rstrip() + "\n\n" + lib_section
    readme_path.write_text(text, encoding="utf-8")


def validate_site() -> None:
    broken: list[tuple[str, str]] = []
    warnings: list[str] = []
    detail_pages = 0
    for f in sorted(SITE_DIR.rglob("*.html")):
        rel = f.relative_to(SITE_DIR)
        if rel.parts[0] == "_library_src":
            continue
        txt = f.read_text(encoding="utf-8")
        for href in re.findall(r'href="([^"]+)"', txt):
            if href.startswith(("http://", "https://", "#", "mailto:", "javascript:", "data:")):
                continue
            clean = href.split("#")[0].split("?")[0]
            if not clean:
                continue
            target = (f.parent / clean).resolve()
            if target.is_dir():
                target = target / "index.html"
            if not target.exists():
                broken.append((str(rel), href))
        if len(rel.parts) == 4 and rel.parts[0] == "library" and rel.parts[3] == "index.html":
            detail_pages += 1
            no_code = re.sub(r"<pre><code>.*?</code></pre>", "", txt, flags=re.S)
            if 'class="toc-list"' not in txt or 'href="#sec-1"' not in txt:
                warnings.append(f"Missing TOC in {rel}")
            if "<p>|" in no_code or "| --- |" in no_code:
                warnings.append(f"Possible unrendered table in {rel}")
            if "```" in no_code:
                warnings.append(f"Possible unclosed code fence in {rel}")
            if r"\$" in no_code:
                warnings.append(f"Stray escaped dollar in {rel}")
            for mmd in re.findall(r'<div class="mermaid">(.*?)</div>', txt, flags=re.S):
                if r"\n" in mmd:
                    warnings.append(f"Literal \\n inside Mermaid block in {rel}")

    readme_path = SITE_DIR / "README.md"
    if readme_path.exists():
        readme_txt = readme_path.read_text(encoding="utf-8")
        if f"{len(ARTICLES)} 篇中文精读" not in readme_txt:
            warnings.append(f"README.md library count out of sync (expected {len(ARTICLES)} 篇中文精读)")

    idx = json.loads((SITE_DIR / "search-index.json").read_text(encoding="utf-8"))
    lib_idx = [e for e in idx if e.get("category") == "library"]
    bad_urls = [e["url"] for e in lib_idx if "#" in e["url"] or not (SITE_DIR / e["url"] / "index.html").exists()]

    # Check each article in all three surfaces, including the URL inside the translator query.
    overview = (SITE_DIR / "library/index.html").read_text(encoding="utf-8")
    for v in VENDORS:
        vendor = SITE_DIR / "library" / v["slug"]
        listing = (vendor / "index.html").read_text(encoding="utf-8")
        for a in VENDOR_ARTICLES[v["slug"]]:
            detail = (vendor / a["id"] / "index.html").read_text(encoding="utf-8")
            for page in (overview, listing, detail):
                if reading_actions(a) not in page:
                    warnings.append(f"Missing reading links for {a['id']}")
            if 'id="digest"' not in detail or 'src="../../../assets/reader.js"' not in detail:
                warnings.append(f"Missing reader for {a['id']}")
    if not (SITE_DIR / "assets/reader.js").is_file():
        warnings.append("Missing reader.js")

    if broken or warnings or detail_pages != len(ARTICLES) or len(lib_idx) != len(ARTICLES) or bad_urls:
        raise RuntimeError(
            f"Validation failed: detail_pages={detail_pages}/{len(ARTICLES)}, "
            f"broken={broken[:5]}, warnings={warnings[:5]}, bad_urls={bad_urls[:5]}"
        )
    print(f"VALIDATION PASSED: {detail_pages} detail pages, 0 broken links, 0 warnings, {len(idx)} search entries.")


def validate_daily_additions() -> None:
    """Apply the incremental checks to the original scheduled build command."""
    if not (SITE_DIR / ".git").exists() or not shutil.which("git"):
        return  # The static-site generator also works from a source archive.
    branch = subprocess.check_output(
        ["git", "branch", "--show-current"], cwd=SITE_DIR, text=True
    ).strip()
    if branch.startswith("chore/daily-library-"):
        base = "origin/main"
    elif subprocess.run(
        ["git", "diff", "--quiet", "HEAD", "--", "_library_src/articles.json"],
        cwd=SITE_DIR,
    ).returncode == 1:
        # Some jobs edit the library before creating their PR branch.
        base = "HEAD"
    else:
        return
    subprocess.run(
        [sys.executable, str(SRC_DIR / "check_new_articles.py"), "--base", base],
        cwd=SITE_DIR, check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Hoswan AI Wiki /library/ pages.")
    parser.add_argument("--validate", action="store_true", help="Run strict site validation after build.")
    args = parser.parse_args()

    rendered_map = load_all_article_bodies()
    update_stylesheet()
    build_detail_pages(rendered_map)
    build_overview_page(rendered_map)
    build_vendor_pages(rendered_map)
    patch_existing_pages()
    update_search_index(rendered_map)
    update_readme()

    all_3m, _, all_tot = count_by_range(ARTICLES)
    total_words = sum(v["words"] for v in rendered_map.values())
    print(
        f"Built /library/ ({all_3m} recent 3m / {all_tot} total, ~{total_words:,} words, "
        f"cutoffs: 3m={CUTOFF_3M}, 6m={CUTOFF_6M})."
    )
    if args.validate:
        validate_daily_additions()
        validate_site()


if __name__ == "__main__":
    main()
