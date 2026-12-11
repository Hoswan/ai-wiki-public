import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs';

const rootPrefix = document.body.dataset.root || './';

// 1. Mermaid diagrams
const originalDiagrams = Array.from(document.querySelectorAll('.mermaid')).map(el => ({
  el,
  code: el.textContent.trim(),
}));

async function renderMermaid() {
  if (!originalDiagrams.length) return;
  const dark = document.documentElement.getAttribute('data-theme') === 'dark';
  mermaid.initialize({
    startOnLoad: false,
    theme: dark ? 'dark' : 'neutral',
    securityLevel: 'loose',
    flowchart: { useMaxWidth: true, htmlLabels: true, curve: 'basis' },
  });
  for (let i = 0; i < originalDiagrams.length; i++) {
    const { el, code } = originalDiagrams[i];
    try {
      const { svg } = await mermaid.render(`mmd-${Date.now()}-${i}`, code);
      el.innerHTML = svg;
    } catch (err) {
      console.error('Mermaid error:', err);
    }
  }
}
renderMermaid();

// 2. Theme toggle
const themeBtn = document.getElementById('theme-toggle');
function syncThemeLabel() {
  const dark = document.documentElement.getAttribute('data-theme') === 'dark';
  if (themeBtn) themeBtn.textContent = dark ? '浅色' : '深色';
}
syncThemeLabel();
if (themeBtn) {
  themeBtn.addEventListener('click', () => {
    const dark = document.documentElement.getAttribute('data-theme') === 'dark';
    const next = dark ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    localStorage.setItem('theme', next);
    syncThemeLabel();
    renderMermaid();
  });
}

// 3. Reading progress
const progressEl = document.getElementById('reading-progress');
window.addEventListener('scroll', () => {
  const top = window.scrollY || document.documentElement.scrollTop;
  const h = document.documentElement.scrollHeight - window.innerHeight;
  if (progressEl) progressEl.style.width = (h > 0 ? Math.min(100, Math.max(0, (top / h) * 100)) : 0) + '%';
}, { passive: true });

// 4. Right TOC active highlight
const tocLinks = Array.from(document.querySelectorAll('.toc-list a'));
const sections = tocLinks.map(a => document.querySelector(a.getAttribute('href'))).filter(Boolean);
if (sections.length) {
  const obs = new IntersectionObserver(entries => {
    for (const e of entries) {
      if (e.isIntersecting) {
        const id = '#' + e.target.id;
        tocLinks.forEach(a => a.classList.toggle('active', a.getAttribute('href') === id));
      }
    }
  }, { rootMargin: '-18% 0px -70% 0px' });
  sections.forEach(s => obs.observe(s));
}

// 5. Copy buttons
document.querySelectorAll('.copy-btn').forEach(btn => {
  btn.addEventListener('click', async () => {
    const code = btn.closest('.code-block')?.querySelector('pre code')?.textContent || '';
    try {
      await navigator.clipboard.writeText(code);
      btn.textContent = '已复制';
      setTimeout(() => { btn.textContent = '复制'; }, 1500);
    } catch {
      btn.textContent = '失败';
    }
  });
});

// 6. Mobile sidebar drawer
const menuBtn = document.getElementById('mobile-menu-btn');
const sidebar = document.getElementById('wiki-sidebar');
const backdrop = document.getElementById('sidebar-backdrop');
function closeDrawer() {
  sidebar?.classList.remove('open');
  backdrop?.classList.remove('open');
}
menuBtn?.addEventListener('click', () => {
  sidebar?.classList.toggle('open');
  backdrop?.classList.toggle('open');
});
backdrop?.addEventListener('click', closeDrawer);

// 7. Client-side bilingual search modal
const modal = document.getElementById('search-modal');
const trigger = document.getElementById('search-trigger');
const closeBtn = document.getElementById('search-close');
const input = document.getElementById('search-input');
const resultsEl = document.getElementById('search-results');
let searchIndex = null;

async function ensureIndex() {
  if (searchIndex) return searchIndex;
  const resp = await fetch(`${rootPrefix}search-index.json`);
  searchIndex = await resp.json();
  return searchIndex;
}

function openSearch() {
  if (!modal) return;
  modal.hidden = false;
  input?.focus();
  ensureIndex().then(() => renderHits(input?.value || ''));
}

function closeSearch() {
  if (modal) modal.hidden = true;
}

function renderHits(raw) {
  if (!resultsEl || !searchIndex) return;
  const q = raw.trim().toLowerCase();
  if (!q) {
    resultsEl.innerHTML = '<p class="search-hint">输入关键词即时检索全部词条、别名与摘要（如：RSI、Meta-Harness、MemRL、上下文坍缩、GEPA）。</p>';
    return;
  }
  const terms = q.split(/\s+/).filter(Boolean);
  const scored = [];
  for (const item of searchIndex) {
    const titleL = item.title.toLowerCase();
    const aliasesL = (item.aliases || []).join(' ').toLowerCase();
    const tagsL = (item.tags || []).join(' ').toLowerCase();
    const summaryL = (item.summary || '').toLowerCase();
    const bodyL = (item.excerpt || '').toLowerCase();
    let score = 0;
    for (const t of terms) {
      if (titleL.includes(t)) score += 12;
      if (aliasesL.includes(t)) score += 10;
      if (tagsL.includes(t)) score += 6;
      if (summaryL.includes(t)) score += 4;
      if (bodyL.includes(t)) score += 2;
    }
    if (score > 0) scored.push({ item, score });
  }
  scored.sort((a, b) => b.score - a.score);
  if (!scored.length) {
    resultsEl.innerHTML = `<p class="search-hint">未找到匹配 “${q}” 的词条，试试英文或中文别名。</p>`;
    return;
  }
  resultsEl.innerHTML = scored.slice(0, 12).map(({ item }) => `
    <a class="search-hit" href="${rootPrefix}${item.url}">
      <div class="search-hit-top">
        <span class="badge">${item.category_label}</span>
        <span class="search-hit-title">${item.title}</span>
      </div>
      <p class="search-hit-desc">${item.summary}</p>
    </a>
  `).join('');
}

trigger?.addEventListener('click', openSearch);
closeBtn?.addEventListener('click', closeSearch);
modal?.addEventListener('click', e => { if (e.target === modal) closeSearch(); });
input?.addEventListener('input', e => renderHits(e.target.value));
window.addEventListener('keydown', e => {
  if ((e.key === '/' && document.activeElement?.tagName !== 'INPUT') || ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k')) {
    e.preventDefault();
    openSearch();
  } else if (e.key === 'Escape') {
    closeSearch();
    closeDrawer();
  }
});
