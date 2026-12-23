#!/usr/bin/env python3
"""Checks the built website.

    python3 tools/check.py           links, pictures, titles, words, sizes
    python3 tools/check.py --store   also asks every App Store link if it answers
"""
import json
import os
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = 'https://dohalo.com'
problems = []


def bad(page, what):
    problems.append('%s: %s' % (page, what))


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.links, self.files, self.ids, self.title, self.desc, self.h1 = [], [], set(), '', '', 0
        self.noalt, self.nosize, self.text, self.ld, self.canonical, self._in = 0, 0, [], [], '', None
        self.levels = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if 'id' in a:
            if a['id'] in self.ids:
                self.dup = a['id']
            self.ids.add(a['id'])
        if tag == 'a' and 'href' in a:
            self.links.append(a['href'])
        if tag == 'link' and a.get('href'):
            if a.get('rel') == 'canonical':
                self.canonical = a['href']
            else:
                self.files.append(a['href'])
        if tag in ('img', 'script', 'source'):
            for k in ('src', 'srcset'):
                if a.get(k):
                    self.files += [x.strip().split(' ')[0] for x in a[k].split(',')]
        if tag == 'img':
            self.noalt += 'alt' not in a
            self.nosize += not ('width' in a and 'height' in a)
        if tag == 'meta' and a.get('name') == 'description':
            self.desc = a.get('content', '')
        if tag == 'meta' and a.get('property') == 'og:image':
            self.files.append(a['content'])
        if re.fullmatch(r'h[1-6]', tag):
            self.levels.append(int(tag[1]))
            self.h1 += tag == 'h1'
        self._in = tag if tag in ('title', 'script', 'style') else None
        self._ld = tag == 'script' and a.get('type') == 'application/ld+json'

    def handle_endtag(self, tag):
        self._in = None

    def handle_data(self, data):
        if self._in == 'title':
            self.title += data
        elif self._in == 'script':
            if self._ld:
                self.ld.append(data)
        elif self._in != 'style':
            self.text.append(data)


def local(url):
    """The file behind a link of this website, or None for other places."""
    if url.startswith(SITE):
        url = url[len(SITE):] or '/'
    if not url.startswith('/'):
        return None
    path, _, frag = url.partition('#')
    path = path.partition('?')[0]
    if path.endswith('/'):
        path += 'index.html'
    return path.lstrip('/'), frag


def main():
    names = [f for f in sorted(os.listdir(ROOT)) if f.endswith('.html')] + ['games/' + f for f in sorted(os.listdir(os.path.join(ROOT, 'games'))) if f.endswith('.html')]
    pages = {n: Page(open(os.path.join(ROOT, n), encoding='utf-8').read()) for n in names}
    titles, descs, store, outside, used = {}, {}, set(), set(), set()
    mine = os.path.join(HERE, 'local.json')  # "_words" in there: words that must never be on the website
    never = json.load(open(mine, encoding='utf-8')).get('_words', []) if os.path.exists(mine) else []
    for n, p in pages.items():
        if not p.title or len(p.title) > 70:
            bad(n, 'title has %d letters' % len(p.title))
        if not 40 <= len(p.desc) <= 175:
            bad(n, 'description has %d letters' % len(p.desc))
        want = SITE + ('/' if n == 'index.html' else '/' + n)
        if p.canonical == want:
            titles.setdefault(p.title, []).append(n)
            descs.setdefault(p.desc, []).append(n)
        elif n != '404.html' and not (p.canonical and os.path.isfile(os.path.join(ROOT, local(p.canonical)[0]))):
            bad(n, 'canonical is ' + p.canonical)
        if p.h1 != 1:
            bad(n, '%d h1 headings' % p.h1)
        for a, b in zip(p.levels, p.levels[1:]):
            if b > a + 1:
                bad(n, 'heading jumps from h%d to h%d' % (a, b))
        if p.noalt or p.nosize:
            bad(n, '%d pictures without alt, %d without size' % (p.noalt, p.nosize))
        if getattr(p, 'dup', None):
            bad(n, 'id used twice: ' + p.dup)
        for x in p.ld:
            json.loads(x)
        raw = open(os.path.join(ROOT, n), encoding='utf-8').read()
        for w in ['\u2014', 'google-analytics', 'googletagmanager', 'fonts.googleapis', '/Users/'] + never:
            if w.lower() in raw.lower():
                bad(n, 'contains "%s"' % w)
        for u in p.links + p.files:
            t = local(u)
            if t is None:
                if u.startswith('https://apps.apple.com/app/'):
                    store.add(u)
                elif u.startswith('http'):
                    outside.add(u)
                elif u.startswith('#'):
                    if u[1:] and u[1:] not in p.ids:
                        bad(n, 'no place on this page for ' + u)
                elif not u.startswith('mailto:support@dohalo.com'):
                    bad(n, 'strange link ' + u)
                continue
            f, frag = t
            used.add(f)
            if not os.path.isfile(os.path.join(ROOT, f)):
                bad(n, 'missing ' + u)
            elif frag and f in pages and frag not in pages[f].ids:
                bad(n, 'no place for ' + u)
    for kind, table in (('title', titles), ('description', descs)):
        for t, where in table.items():
            if len(where) > 1:
                bad(' '.join(where[:4]), 'same %s: %s' % (kind, t))
    for loc in re.findall(r'<loc>(.*?)</loc>', open(os.path.join(ROOT, 'sitemap.xml'), encoding='utf-8').read()):
        if not os.path.isfile(os.path.join(ROOT, local(loc)[0])):
            bad('sitemap.xml', 'missing ' + loc)
    css = open(os.path.join(ROOT, 'style.css'), encoding='utf-8').read()
    for u in re.findall(r'url\("?(/[^")]+)', css):
        used.add(u.lstrip('/'))
        if not os.path.isfile(os.path.join(ROOT, u.lstrip('/'))):
            bad('style.css', 'missing ' + u)
    for j in re.findall(r'"src": "(/[^"]+)"', open(os.path.join(ROOT, 'site.webmanifest'), encoding='utf-8').read()):
        used.add(j.lstrip('/'))
        if not os.path.isfile(os.path.join(ROOT, j.lstrip('/'))):
            bad('site.webmanifest', 'missing ' + j)

    size = {}
    for top in ('img', 'fonts', 'games'):
        for d, _, fs in os.walk(os.path.join(ROOT, top)):
            for f in fs:
                rel = os.path.relpath(os.path.join(d, f), ROOT)
                size[rel] = os.path.getsize(os.path.join(d, f))
                if top == 'img' and rel not in used and f not in ('.DS_Store', 'icon-128.webp'):
                    bad(rel, 'is not used by any page')
    for n in names:
        size[n] = os.path.getsize(os.path.join(ROOT, n))
    total = sum(size.values()) / 1e6
    print('%d pages, %d App Store links, %d other links, %.1f MB without review/' % (len(pages), len(store), len(outside), total))
    big = sorted(size.items(), key=lambda x: -x[1])[:3]
    print('biggest files: ' + ', '.join('%s %d KB' % (k, v // 1000) for k, v in big))

    if '--store' in sys.argv:
        def ask(u):
            try:
                r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)'}), timeout=40)
                return u, r.status, r.geturl()
            except Exception as x:
                return u, str(x), ''
        with ThreadPoolExecutor(6) as ex:
            for u, status, end in ex.map(ask, sorted(store)):
                if status != 200:
                    bad(u, 'answers %s' % status)
        print('App Store links asked')

    print('\n'.join(problems) if problems else 'No problems found.')
    sys.exit(bool(problems))


if __name__ == '__main__':
    main()
