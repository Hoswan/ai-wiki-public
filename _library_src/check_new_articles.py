"""Check daily additions against a Git base, leaving legacy formatting alone."""
import argparse
import json
import re
import subprocess
from datetime import date
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

SRC = Path(__file__).resolve().parent
ROOT = SRC.parent
SOURCES = '## 原文出处与阅读延伸'


def canonical(url):
    parsed = urlsplit(url)
    host = (parsed.hostname or '').lower().removeprefix('www.')
    path = parsed.path.rstrip('/')
    if host == 'arxiv.org':
        paper = re.fullmatch(r'/(?:abs|html|pdf)/(\d{4}\.\d+)(?:v\d+)?(?:\.pdf)?', path)
        if paper:
            return host, paper[1], ()
    query = sorted((k, v) for k, v in parse_qsl(parsed.query)
                   if not k.lower().startswith('utm_') and k.lower() not in {'gclid', 'fbclid'})
    return host, path, tuple(query)


def check_article(article, wiki):
    key = article['id']
    vendor = article['vendor']
    if vendor not in {'anthropic', 'openai', 'google', 'aws'} or not re.fullmatch(
            vendor + r'(?:-[a-z0-9]+)+', key):
        yield 'invalid vendor or article ID'
        return
    try:
        date.fromisoformat(article['date'])
    except ValueError:
        yield 'invalid date'
    path = SRC / 'md' / vendor / (key + '.md')
    if not path.exists():
        yield 'missing Markdown'
        return
    text = path.read_text(encoding='utf-8')
    body, _, sources = text.partition(SOURCES)
    prose = re.sub(r'```.*?```|`[^`\n]*`|https?://[^\s)>]+', '', body, flags=re.S)
    count = len(re.findall(r'[\u4e00-\u9fff]', prose))
    print(f'{key}: {count} Chinese characters')
    if not 2200 <= count <= 4000:
        yield 'expected 2200–4000 Chinese characters'
    if not text.startswith('## ') or re.search(r'^# ', prose, re.M):
        yield 'start at H2 and omit H1'
    for label in ('30 秒大白话速懂', '核心结论速览'):
        if label not in prose[:900]:
            yield 'missing opening section ' + label
    if not re.search(r'^> ', prose, re.M) or not re.search(r'^\|\s*:?-{2,}', prose, re.M):
        yield 'missing quote or table'
    if text.count('```') % 2 or '```mermaid' not in body:
        yield 'expected a Mermaid diagram and closed code blocks'
    for chart in re.findall(r'```mermaid(.*?)```', body, re.S):
        if r'\n' in chart or re.search(r'<br(?!/>)', chart, re.I):
            yield 'use <br/> for Mermaid label breaks'
    if not sources or re.search('^## ', sources, re.M) or article['url'] not in sources:
        yield 'end with the original source and further reading'
    link = article.get('wiki_link') or []
    if len(link) != 2 or link[0] not in wiki or f'](../../../{link[0]})' not in sources:
        yield 'wiki_link must match a Wiki entry and the end of the article'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default='origin/main')
    args = parser.parse_args()
    previous = json.loads(subprocess.check_output(
        ['git', 'show', f'{args.base}:_library_src/articles.json'], cwd=ROOT))
    articles = json.loads((SRC / 'articles.json').read_text(encoding='utf-8'))
    index = json.loads((ROOT / 'search-index.json').read_text(encoding='utf-8'))
    wiki = {item['url'] for item in index if item['category'] != 'library'}
    existing = {item['id'] for item in previous}
    current = {item['id'] for item in articles}
    new = [item for item in articles if item['id'] not in existing]
    errors = []
    if len(articles) != len(current) or existing - current:
        errors.append('duplicate IDs or removed articles')
    if len(new) > 5:
        errors.append('daily limit exceeded')
    seen = {canonical(item['url']) for item in previous}
    for item in new:
        key = canonical(item['url'])
        if key in seen:
            errors.append('duplicate source ' + item['url'])
        seen.add(key)
        errors.extend(f"{item['id']}: {err}" for err in check_article(item, wiki))
    if errors:
        raise SystemExit('\n'.join(errors))
    print(f'Checked {len(new)} new articles against {args.base}. Verify evidence separately.')


if __name__ == '__main__':
    main()
