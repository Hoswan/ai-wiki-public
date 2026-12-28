// Optional on-device reader. The external reading links work without JavaScript.
(async () => {
  const reader = document.querySelector('.local-reader');
  if (!reader || !('Translator' in window)) return;
  const options = { sourceLanguage: 'en', targetLanguage: 'zh' };
  try {
    if (await Translator.availability(options) === 'unavailable') return;
  } catch {
    return;
  }
  const input = reader.querySelector('textarea');
  const start = reader.querySelector('[data-translate]');
  const clear = reader.querySelector('[data-clear]');
  const status = reader.querySelector('[role=status]');
  const toggle = reader.querySelector('[data-zh-only]');
  const output = reader.querySelector('[data-output]');
  reader.hidden = false;
  let active;
  function reset() {
    active?.abort();
    active = null;
    start.disabled = input.readOnly = false;
    clear.textContent = '清空';
    toggle.checked = false;
    toggle.parentElement.hidden = true;
    output.classList.remove('zh-only');
    output.replaceChildren();
    status.textContent = '';
  }
  clear.addEventListener('click', () => {
    const stopping = !!active;
    reset();
    if (!stopping) input.value = '';
    input.focus();
  });
  // Keep slashes in pasted or typed code out of the global search shortcut.
  input.addEventListener('keydown', event => {
    if (event.key === '/') event.stopPropagation();
  });
  input.addEventListener('input', () => {
    if (output.childElementCount) reset();
  });
  toggle.addEventListener('change', () => output.classList.toggle('zh-only', toggle.checked));

  // Break long lines at sentence boundaries to stay within on-device input limits.
  function chunks(paragraph) {
    const parts = [];
    let current = '';
    for (const {segment} of new Intl.Segmenter('en', {granularity: 'sentence'}).segment(paragraph)) {
      if (current.length + segment.length > 1800 && current) {
        parts.push(current);
        current = '';
      }
      current += segment;
      while (current.length > 1800) {
        const space = current.lastIndexOf(' ', 1800);
        const end = space > 900 ? space + 1 : 1800;
        parts.push(current.slice(0, end));
        current = current.slice(end);
      }
    }
    if (current) parts.push(current);
    return parts;
  }
  start.addEventListener('click', async () => {
    reset();
    const paragraphs = input.value.split(/\r?\n/).map(p => p.trim()).filter(Boolean);
    if (!paragraphs.length) {
      status.textContent = '请先粘贴要翻译的英文原文。';
      input.focus();
      return;
    }
    active = new AbortController();
    const request = active;
    const { signal } = request;
    start.disabled = input.readOnly = true;
    clear.textContent = '停止翻译';
    status.textContent = '正在准备英中语言包…';
    const downloadTimer = setTimeout(() => {
      if (signal.aborted) return;
      request.abort();
      reset();
      status.textContent = '语言包下载超时，请重试或使用浏览器菜单翻译英文原文。';
    }, 150000);
    let translator;
    try {
      translator = await Translator.create({
        ...options, signal,
        monitor(monitor) {
          monitor.addEventListener('downloadprogress', event => {
            if (!signal.aborted) status.textContent = '语言包下载进度 ' + Math.round(event.loaded * 100) + '%';
          });
        }
      });
      clearTimeout(downloadTimer);
      for (const [i, paragraph] of paragraphs.entries()) {
        if (signal.aborted) return;
        status.textContent = '正在翻译第 ' + (i + 1) + ' / ' + paragraphs.length + ' 段…';
        const translated = [];
        for (const chunk of chunks(paragraph)) {
          translated.push(await translator.translate(chunk, { signal }));
          if (signal.aborted) return;
        }
        const pair = document.createElement('div');
        pair.className = 'translation-pair';
        for (const [lang, text] of [['en', paragraph], ['zh-CN', translated.join('')]]) {
          const p = document.createElement('p');
          p.lang = lang;
          p.textContent = text;
          pair.append(p);
        }
        output.append(pair);
        toggle.parentElement.hidden = false;
      }
      status.textContent = '已完成 ' + paragraphs.length + ' 段本机翻译。';
    } catch {
      if (!signal.aborted) status.textContent = '翻译未完成。请重试，或打开英文原文使用浏览器的网页翻译。';
    } finally {
      clearTimeout(downloadTimer);
      translator?.destroy();
      if (!signal.aborted) {
        active = null;
        start.disabled = input.readOnly = false;
        clear.textContent = '清空';
      }
    }
  });
})();
