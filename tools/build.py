#!/usr/bin/env python3
"""Builds dohalo.com.

    python3 tools/build.py             make missing pictures, write every page
    python3 tools/build.py --refresh   first read the public App Store data again
    python3 tools/build.py --force candy-swing-feed-the-pet
                                       also make the pictures of that game anew

One game is one line in tools/games.json. See tools/README.md.
"""
import datetime
import hashlib
import html
import json
import math
import os
import re
import sys
import time
import urllib.request

import pictures

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TODAY = datetime.date.today()


def e(s):
    return html.escape(str(s), quote=True)


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def write(rel, text):
    path = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path) and read(path) == text:
        return False
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    return True


def version(rel):
    with open(os.path.join(ROOT, rel), 'rb') as f:
        return hashlib.sha1(f.read()).hexdigest()[:8]


def day(iso, year=True):
    d = datetime.date.fromisoformat(iso)
    return '%d %s%s' % (d.day, d.strftime('%B'), ' %d' % d.year if year else '')


# ------------------------------------------------------------------ data

CFG = pictures.load('games.json')
SITE = CFG['site']
URL = SITE['url']
TYPES = [tuple(t) for t in SITE['types']]
TYPE_NAME = dict(TYPES)


def refresh():
    """Reads name, texts, age rating and pictures from the public App Store data."""
    ids = [g['id'] for g in CFG['games']]
    store = pictures.load('store.json', {})
    for i in range(0, len(ids), 40):
        u = 'https://itunes.apple.com/lookup?country=us&limit=200&id=' + ','.join(ids[i:i + 40]) + '&t=%d' % time.time()  # the t keeps old copies away
        for x in json.load(urllib.request.urlopen(u, timeout=60))['results']:
            key = str(x['trackId'])
            if key not in store:
                print('  new on the App Store:', x['trackName'])
            store[key] = dict(
                name=x['trackName'], released=x['releaseDate'][:10], updated=x['currentVersionReleaseDate'][:10],
                version=x['version'], age=x['contentAdvisoryRating'], genres=x['genres'], minimum=x['minimumOsVersion'],
                bytes=int(x['fileSizeBytes']), description=x['description'], icon=x['artworkUrl512'],
                shots=x['screenshotUrls'])
    pictures.save('store.json', store)


def games(store, colors):
    out = []
    for g in CFG['games']:
        g = dict(g)
        s = store.get(g['id'])
        g['live'] = bool(s)
        if s:
            g.update({k: s[k] for k in ('name', 'released', 'updated', 'version', 'age', 'minimum', 'bytes', 'genres')})
            g['text'] = s['description']
        else:
            g['text'] = read(os.path.join(HERE, 'texts', g['slug'] + '.txt'))
        if g.get('lead'):  # this paragraph of the store text comes first on the page
            parts = re.split(r'\n\s*\n', g['text'].strip())
            parts.insert(0, parts.pop(g['lead'] - 1))
            g['text'] = '\n\n'.join(parts)
        g['href'] = '/games/%s.html' % g['slug']
        g['img'] = '/img/g/%s/' % g['slug']
        g['head'], _, g['tail'] = g['name'].partition(': ')
        g.update(colors[g['slug']])
        g['shot_files'] = ['%02d.avif' % (i + 1) for i in range(len(g['shots']))]
        out.append(g)
    return out


# ------------------------------------------------------------------ store text to HTML

KEEP = {'DIY', 'CPU', 'PE', 'V8', '3D', '2D', 'GPS', 'VIP', 'OK', 'AI', 'XP', 'TV', 'UFO', 'I'}
HEADINGS = {  # lines where the rule in calm() guesses wrong
    'EASY, NORMAL OR HARD': 'Easy, normal or hard',
    'EARN AND UNLOCK': 'Earn and unlock',
    'PLAY TOGETHER IN BUDDY BAY': 'Play together in Buddy Bay',
}
DROP = re.compile(r'^(privacy policy|terms of use|terms|support)\b.*https?://', re.I)


def shouting(line):
    letters = [c for c in line if c.isalpha()]
    return len(letters) > 2 and all(c.isupper() for c in letters)


def calm(line, names):
    """RIDE AND FLY becomes Ride and fly, names keep their capitals."""
    out = []
    first = True
    for w in line.split(' '):
        core = re.sub(r'[^\w]', '', w)
        if core in KEEP:
            new = w
        elif core.lower() in names:
            new = w.lower().replace(core.lower(), names[core.lower()])
        else:
            new = w.lower()
            if first:
                new = re.sub(r'[^\W\d_]', lambda m: m.group(0).upper(), new, count=1)
        if core:
            first = core.isdigit() or w.endswith((':', '?', '!', '.'))
            if core.isdigit() and not w.endswith((':', '?', '!', '.')):
                first = False
        out.append(new)
    return ' '.join(out)


def proper(text, name):
    """Words that the running text always writes with a capital, for the headings."""
    seen, low = {}, set()
    for para in text.split('\n'):
        if shouting(para):
            continue
        for m in re.finditer(r"(?<![.!?:]\s)(?<=\s)([A-Za-z][\w']*)", para):
            w = m.group(1)
            if w[0].isupper() and not w.isupper():
                seen[w.lower()] = seen.get(w.lower(), 0) + 1
            else:
                low.add(w.lower())
        for w in re.findall(r"[a-z][\w']*", para):
            low.add(w)
    return {k: k[0].upper() + k[1:] for k in seen if k not in low}


def words(s):
    """Escaped text in which words like T-rex stay on one line."""
    return re.sub(r'\b([A-Za-z]-[A-Za-z]+)', r'<span class="nb">\1</span>', e(s))


def story(text, name):
    """The store description as clean HTML: headings, paragraphs, lists."""
    names = proper(text, name)
    out, items = [], []

    def close():
        if items:
            out.append('<ul>' + ''.join('<li>%s</li>' % words(x) for x in items) + '</ul>')
            items.clear()

    for raw in text.replace('\r', '').split('\n'):
        line = re.sub(r'\s*[\u2013\u2014]\s*', ', ', raw.strip())
        if not line or DROP.match(line):
            close() if not line else None
            continue
        m = re.match(r'^[-*\u2022]\s+(.*)', line)
        if m:
            items.append(m.group(1))
            continue
        close()
        if shouting(line):
            out.append('<h3>%s</h3>' % e(HEADINGS.get(line) or calm(line, names)))
        else:
            out.append('<p>%s</p>' % words(line))
    close()
    while out and out[-1].startswith('<h3>'):
        out.pop()
    return out


def brief(text, limit=158):
    """First sentences of the description, for search results."""
    para = next(p.strip() for p in text.split('\n') if p.strip() and not shouting(p))
    para = re.sub(r'\s*[\u2013\u2014]\s*', ', ', para)
    out = ''
    for s in re.split(r'(?<=[.!?])\s+', para):
        if len(out) + len(s) + 1 > limit:
            break
        out = (out + ' ' + s).strip()
    if len(out) < min(80, len(para)):
        out = para[:limit - 3].rsplit(' ', 1)[0].rstrip(',;:.') + '...'
    return out


# ------------------------------------------------------------------ small parts

ARROW = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>'
LEFT = ARROW.replace('M5 12h14M13 6l6 6-6 6', 'M19 12H5M11 6l-6 6 6 6')
CROSS = ARROW.replace('M5 12h14M13 6l6 6-6 6', 'M6 6l12 12M18 6L6 18')
LENS = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 21 21"/></svg>'
HALO = ('<svg viewBox="0 0 46 20" aria-hidden="true"><ellipse class="o" cx="23" cy="10" rx="18" ry="6"/><ellipse class="b" cx="23" cy="10" rx="18" ry="6"/>'
        '<ellipse class="y" cx="23" cy="10" rx="18" ry="6" pathLength="100"/></svg>')
BADGE = '<img src="/img/app-store-badge.svg" alt="Download on the App Store" width="180" height="60">'


def store_link(g, cls='badge'):
    return '<a class="%s" href="https://apps.apple.com/app/id%s" aria-label="Download %s on the App Store">%s</a>' % (cls, g['id'], e(g['name']), BADGE)


def picture(g, i, sizes='', lazy=True, alt=None):
    """Screenshot i (from 1) of a game, the icon steps in on very old browsers."""
    tall = g.get('portrait')
    w, h = (571, 1240) if tall else (1400, 644)
    if alt is None:
        alt = '%s, screenshot %d of %d' % (g['name'], i, len(g['shots']))
    return ('<picture><source type="image/avif" srcset="%s%02d.avif">'
            '<img src="%sicon-384.webp" alt="%s" width="%d" height="%d"%s decoding="async"></picture>'
            % (g['img'], i, g['img'], e(alt), w, h, ' loading="lazy"' if lazy else ''))


def icon(g, size=384, css=None, lazy=True, alt=''):
    return '<img src="%sicon-%d.webp" alt="%s" width="%d" height="%d"%s decoding="async">' % (
        g['img'], size, e(alt), css or size, css or size, ' loading="lazy"' if lazy else '')


def title(g):
    return '<span class="nb">%s:</span> <span class="nb">%s</span>' % (e(g['head']), e(g['tail'])) if g['tail'] else e(g['head'])


def tile(g, extra=''):
    words = ' '.join([g['name'], g['subtitle'], g['kind']] + [TYPE_NAME[t] for t in g['types']] + ([] if g['live'] else ['coming soon']))
    kind = e(g['kind']) if g['live'] else e(g['kind']) + ', <b class="nb">coming soon</b>'
    return ('<li class="tile%s" data-types="%s" data-words="%s"><a href="%s"><span class="ico">%s</span>'
            '<span class="t-name">%s</span><span class="t-kind">%s</span></a></li>'
            % (extra, ' '.join(g['types'] + ([] if g['live'] else ['soon'])), e(words.lower()), g['href'], icon(g), title(g), kind))


# ------------------------------------------------------------------ page frame

def frame(path, title, description, body, *, same_as=None, og=None, og_alt=None, data=(), cls='', style='', head='', noindex=False, active=''):
    canonical = URL + ('/' if path == 'index.html' else '/' + (same_as or path))
    og = URL + (og or '/img/og-image.jpg')
    og_alt = og_alt or 'The heroes of the Dohalo games together under a blue sky'
    ld = ''.join('<script type="application/ld+json">%s</script>\n' % json.dumps(d, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/') for d in data)
    nav = [('/#games', 'Games'), ('/#new', 'New'), ('/#coming-soon', 'Coming soon'), ('/#studio', 'Studio'), ('/support.html', 'Support')]
    links = ''.join('<a href="%s"%s>%s</a>' % (h, ' aria-current="page"' if active == h else '', t) for h, t in nav)
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
{'<meta name="robots" content="noindex">' if noindex else '<link rel="canonical" href="%s">' % canonical}
<meta name="theme-color" content="#ffffff">
<meta name="author" content="Dohalo Games">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Dohalo Games">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="{og}">
<meta property="og:image:width" content="{pictures.SHARE[0]}">
<meta property="og:image:height" content="{pictures.SHARE[1]}">
<meta property="og:image:alt" content="{e(og_alt)}">
<meta property="og:locale" content="en_US">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/favicon.ico" sizes="32x32">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/img/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
<link rel="preload" href="/fonts/unbounded-800.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fonts/figtree.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/style.css?v={version('style.css')}">
<script>document.documentElement.classList.add('js')</script>
<script src="/site.js?v={version('site.js')}" defer></script>
{head}{ld}</head>
<body{' class="%s"' % cls if cls else ''}{' style="%s"' % style if style else ''}>
<a class="skip" href="#main">Skip to content</a>
<header class="top">
  <div class="wrap top-in">
    <a class="brand" href="/" aria-label="Dohalo Games home"><img src="/logo.svg" alt="" width="48" height="48"><span>Dohalo <b>Games</b></span></a>
    <button class="burger" type="button" aria-expanded="false" aria-controls="menu"><span class="bars" aria-hidden="true"></span><span class="vh">Menu</span></button>
    <nav class="menu" id="menu" aria-label="Main">{links}</nav>
  </div>
</header>
<main id="main">
{body.strip()}
</main>
{FOOT}
</body>
</html>
'''


def footer():
    types = ''.join('<li><a href="/?type=%s#games">%s</a></li>' % (k, e(n)) for k, n in TYPES[:9])
    return f'''<footer class="foot">
  <div class="wrap foot-in">
    <div class="foot-brand">
      <a class="brand" href="/" aria-label="Dohalo Games home"><img src="/logo.svg" alt="" width="56" height="56"><span>Dohalo <b>Games</b></span></a>
      <p>Free games for iPhone and iPad, made by an independent developer.</p>
      <a class="mail" href="mailto:{SITE['email']}">{SITE['email']}</a>
    </div>
    <nav aria-label="Games by type">
      <h2>Games</h2>
      <ul class="two"><li><a href="/#games">All games</a></li><li><a href="/#new">New releases</a></li><li><a href="/#coming-soon">Coming soon</a></li>{types}</ul>
    </nav>
    <nav aria-label="Help">
      <h2>Help</h2>
      <ul><li><a href="/support.html">Support</a></li><li><a href="/support.html#faq">Common questions</a></li><li><a href="/support.html#data-deletion">Data deletion</a></li><li><a href="/#studio">About the studio</a></li></ul>
    </nav>
    <nav aria-label="Legal">
      <h2>Legal</h2>
      <ul><li><a href="/privacy.html">Privacy Policy</a></li><li><a href="/terms.html">Terms of Use</a></li><li><a href="/eula.html">EULA</a></li><li><a href="/legal.html">Legal information</a></li><li><a href="/credits.html">Credits and licenses</a></li></ul>
    </nav>
  </div>
  <div class="wrap foot-end">
    <p>&copy; {TODAY.year} {SITE['person']}, trading as {SITE['name']}. No cookies, no trackers on this website.</p>
    <p>Apple and the Apple logo are trademarks of Apple Inc., registered in the U.S. and other countries and regions. App Store is a service mark of Apple Inc.</p>
  </div>
</footer>'''


# ------------------------------------------------------------------ home

def home(all_games):
    by = {g['slug']: g for g in all_games}
    live = [g for g in all_games if g['live']]
    soon = [g for g in all_games if not g['live']]
    fresh = sorted(live, key=lambda g: g['released'], reverse=True)[:7]

    slides, dock = [], []
    slides.append(f'''<article class="slide key is-on" id="slide-0" role="tabpanel" aria-labelledby="dock-0">
      <picture class="key-art">
        <source media="(max-width: 599px)" type="image/avif" srcset="/img/hero/tall.avif">
        <source media="(max-width: 599px)" type="image/webp" srcset="/img/hero/tall.webp">
        <source media="(max-width: 959px) and (orientation: portrait)" type="image/avif" srcset="/img/hero/mid.avif">
        <source media="(max-width: 959px) and (orientation: portrait)" type="image/webp" srcset="/img/hero/mid.webp">
        <source type="image/avif" srcset="/img/hero/wide.avif">
        <img src="/img/hero/wide.webp" alt="Heroes of our games under a blue sky: a firefighter, a dragon rider, a young queen, a capybara, a police officer, a girl with pink hair, an axolotl and a blue race car" width="2244" height="887" fetchpriority="high">
      </picture>
      <div class="wrap words">
        <h1>Who will you be today?</h1>
        <p>A firefighter, a queen, a dragon rider or a very hungry axolotl? Pick a hero and play, free on iPhone and iPad.</p>
        <p class="acts"><a class="btn" href="#games">See all {len(live)} games</a></p>
      </div>
    </article>''')
    dock.append('<button type="button" role="tab" id="dock-0" aria-selected="true" aria-controls="slide-0"><img src="/img/hero/dock.webp" alt="All our heroes" width="64" height="64">%s</button>' % HALO)
    for i, h in enumerate(CFG['hero'], 1):
        g = by[h['slug']]
        act = store_link(g) if g['live'] else '<span class="soon-tag">Coming soon</span>'
        slides.append(f'''<article class="slide play" id="slide-{i}" role="tabpanel" aria-labelledby="dock-{i}" style="--g:{g['deep']}" inert>
      <div class="portal"><picture><source media="(max-width: 599px)" type="image/avif" srcset="/img/hero/{g['slug']}-tall.avif"><source media="(max-width: 959px) and (orientation: portrait)" type="image/avif" srcset="/img/hero/{g['slug']}-mid.avif"><source type="image/avif" srcset="/img/hero/{g['slug']}.avif"><img src="{g['img']}icon-384.webp" alt="Scene from {e(g['name'])}" width="1400" height="1044" loading="lazy" decoding="async"></picture></div>
      <div class="wrap words">
        <p class="which">{icon(g, 128, 56)}<span>{e(g['name'])}</span></p>
        <h2>{e(h['title'])}</h2>
        <p>{e(h['text'])}</p>
        <p class="acts">{act}<a class="btn line" href="{g['href']}">About the game</a></p>
      </div>
    </article>''')
        dock.append(f'<button type="button" role="tab" id="dock-{i}" aria-selected="false" aria-controls="slide-{i}" tabindex="-1">{icon(g, 128, 64, lazy=False, alt=g["name"])}{HALO}</button>')

    three = ''.join(icon(by[s], 128, 64) for s in ('craft-fire-rescue-city-heroes', 'cute-craft-pastel-block-world', 'craft-pirates-treasure-island'))
    say = (f'<p class="say"><span class="nr">{len(live)}</span> games <span class="trio" aria-hidden="true">{three}</span> are live on the App&nbsp;Store, '
           f'free on iPhone and iPad in <span class="nr">{SITE["countries"]}</span> countries and regions.'
           + (f' <span class="nr">{len(soon)}</span> more are on the way.' if soon else '') + '</p>')

    feats = []
    for n, f in enumerate(CFG['featured'], 1):
        g = by[f['slug']]
        fan = g.get('portrait')
        shots = ''.join(picture(g, i, alt='') for i in ((1, 2, 3) if fan else (f.get('shot', 1),)))
        feats.append(f'''<li class="feat f{n}{' fan' if fan else ''}" style="--g:{g['deep']}"><a href="{g['href']}">
        <span class="shot">{shots}</span>
        <span class="cap">{icon(g, 128, 76)}<span class="cap-t"><strong>{title(g)}</strong><span>{e(f['line'])}</span></span><span class="go">{ARROW}</span></span>
      </a></li>''')

    order = live + soon
    chips = ['<button type="button" class="chip is-on" data-type="all" aria-pressed="true">All games</button>']
    for k, n in TYPES:
        c = sum(k in g['types'] for g in order)
        if c:
            chips.append(f'<button type="button" class="chip" data-type="{k}" aria-pressed="false">{e(n)} <span>{c}</span></button>')
    if soon:
        chips.append(f'<button type="button" class="chip" data-type="soon" aria-pressed="false">Coming soon <span>{len(soon)}</span></button>')
    tiles = '\n'.join(tile(g) for g in order)

    rows = []
    for g in fresh:
        d = datetime.date.fromisoformat(g['released'])
        rows.append(f'''<li><a class="row" href="{g['href']}"><time datetime="{g['released']}"><b>{d.day}</b> {d.strftime('%b')}</time>{icon(g, 128, 72)}<span class="r-name">{title(g)}</span><span class="r-sub">{e(g['subtitle'])}</span><span class="r-pic{' up' if g.get('portrait') else ''}">{picture(g, 2, alt='')}</span><span class="go">{ARROW}</span></a></li>''')

    posters = []
    for g in soon:
        posters.append(f'''<li class="poster" style="--g:{g['deep']}"><a href="{g['href']}"><span class="p-art">{icon(g)}</span><span class="p-txt"><strong>{e(g['head'])}</strong><span>{e(g['tail'] or g['subtitle'])}</span></span></a></li>''')
    soon_html = f'''<section class="soon" id="coming-soon">
  <div class="wrap">
    <h2>Coming soon</h2>
    <p class="lead">These {len(soon)} are built and on their way to the App Store.</p>
  </div>
  <ul class="posters wrap" tabindex="0" aria-label="Games coming soon">{''.join(posters)}</ul>
</section>''' if soon else '<div id="coming-soon"></div>'

    orbit = ''
    for i, s in enumerate(CFG['orbit']):
        a = 2 * math.pi * (i + .3) / len(CFG['orbit'])
        orbit += '<span style="--x:%.3f;--y:%.3f;--s:%.3f;--z:%d">%s</span>' % (
            math.cos(a), math.sin(a), .82 + .18 * math.sin(a), 30 if math.sin(a) > 0 else 5, icon(by[s], 128, 128))

    body = f'''
<section class="hero" aria-roledescription="carousel" aria-label="Featured games">
  <div class="stage-hero">
    {''.join(slides)}
  </div>
  <div class="dock wrap">
    <div class="dock-tabs" role="tablist" aria-label="Featured games">{''.join(dock)}</div>
    <button type="button" class="hold" aria-pressed="false" aria-label="Pause the slides"><svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path class="p1" d="M7 5h4v14H7zM13 5h4v14h-4z"/><path class="p2" d="M8 5l11 7-11 7z"/></svg></button>
  </div>
</section>

<section class="wrap numbers">{say}</section>

<section class="wrap picks" aria-labelledby="picks-t">
  <h2 id="picks-t">Good places to start</h2>
  <ul class="mosaic">{''.join(feats)}</ul>
</section>

<section class="shelf" id="games" aria-labelledby="games-t">
  <div class="wrap">
    <div class="shelf-head">
      <h2 id="games-t">All games</h2>
      <form class="find" role="search" onsubmit="return false"><label class="vh" for="q">Search our games</label>{LENS}<input id="q" type="search" placeholder="Search {len(order)} games" autocomplete="off" enterkeyhint="search"></form>
    </div>
    <div class="chips" role="group" aria-label="Filter by type">{''.join(chips)}</div>
    <p class="count" role="status" aria-live="polite"></p>
    <ul class="tiles" id="tiles">
{tiles}
    </ul>
    <p class="none" hidden>No game found. Try another word, or <button type="button" class="link" data-reset>show all games</button>.</p>
    <p class="all"><button type="button" class="btn" data-all hidden>Show all {len(order)} games</button></p>
  </div>
</section>

<section class="fresh wrap" id="new" aria-labelledby="new-t">
  <div class="fresh-head">
    <h2 id="new-t">New on the App&nbsp;Store</h2>
    <p class="lead">Our latest releases, all free to download.</p>
  </div>
  <ol class="rows">{''.join(rows)}</ol>
</section>

{soon_html}

<section class="studio wrap" id="studio" aria-labelledby="studio-t">
  <div class="orbit" aria-hidden="true"><i class="ringed"></i>{orbit}<img class="sun" src="/logo.svg" alt="" width="300" height="300"><i class="ringed front"></i></div>
  <div class="studio-txt">
    <h2 id="studio-t">One small studio, a lot of worlds</h2>
    <p class="lead">Dohalo Games is the trading name of Doha Harf, an independent developer of games for iPhone and iPad. We like big ideas in small apps: a city made of blocks, a dinosaur you raise from an egg, a grandma you really should not wake up.</p>
    <dl class="ways" id="how-we-make-games">
      <div><dt>Free to play</dt><dd>Every game is free to download and supported by ads. In most games, one purchase removes the ad breaks.</dd></div>
      <div><dt>No account needed</dt><dd>No sign up, no email address. Your progress stays on your device.</dd></div>
      <div><dt>iPhone and iPad</dt><dd>Every game runs on both, from iOS 16 on. Most of them play offline too.</dd></div>
      <div><dt>Real replies</dt><dd>Write to us and you get an answer within 2 business days.</dd></div>
    </dl>
  </div>
</section>

<section class="talk" id="contact" aria-labelledby="talk-t">
  <div class="wrap talk-in">
    <div><h2 id="talk-t">Stuck, or found a bug?</h2><p>Tell us the game, your device and what happened. We will help.</p></div>
    <p class="acts"><a class="btn dark" href="/support.html">Get support</a><a class="btn line ink" href="mailto:{SITE['email']}">{SITE['email']}</a></p>
  </div>
</section>'''

    org = {'@type': 'Organization', '@id': URL + '/#studio', 'name': SITE['name'], 'legalName': SITE['person'], 'url': URL + '/',
           'logo': URL + '/img/icon-512.png', 'email': SITE['email'],
           'sameAs': ['https://apps.apple.com/us/developer/doha-harf/id' + SITE['artist']],
           'description': 'Dohalo Games is the trading name of Doha Harf, an independent developer of games for iPhone and iPad.'}
    data = [{'@context': 'https://schema.org', '@graph': [
        org,
        {'@type': 'WebSite', '@id': URL + '/#website', 'url': URL + '/', 'name': SITE['name'], 'inLanguage': 'en', 'publisher': {'@id': URL + '/#studio'}},
        {'@type': 'ItemList', 'name': 'Games by ' + SITE['name'], 'numberOfItems': len(live),
         'itemListElement': [{'@type': 'ListItem', 'position': i, 'name': g['name'], 'url': URL + g['href']} for i, g in enumerate(live, 1)]}]}]
    return frame('index.html', 'Dohalo Games: free games for iPhone and iPad',
                 'Blocky craft worlds, pets, dress up, racing, puzzles and a few good scares. %d free games for iPhone and iPad by Dohalo Games.' % len(live),
                 body, data=data, cls='home')


# ------------------------------------------------------------------ one page per game

def related(g, all_games, n=6):
    def score(o):
        same = set(g['types']) & set(o['types'])
        return (sum(1 if t == 'craft' else 3 for t in same) + (2 if o['kind'] == g['kind'] else 0) + (1.5 if o['live'] else 0)
                - .2 * abs(len(o['types']) - len(g['types'])))
    rest = [o for o in all_games if o is not g]
    return sorted(rest, key=lambda o: (-score(o), hashlib.md5((g['slug'] + o['slug']).encode()).hexdigest()))[:n]


def game_page(g, all_games):
    live = g['live']
    n = len(g['shots'])
    iap = g.get('iap', True)
    note = 'Free on iPhone and iPad. Contains ads%s.' % (' and optional purchases' if iap else '')
    if live:
        get = store_link(g) + '<p>%s</p>' % note
    else:
        get = '<span class="soon-tag">Coming soon to the App&nbsp;Store</span><p>Free on iPhone and iPad at launch.</p>'
    h1 = e(g['head']) + ('<span class="vh">: </span><span class="h1-b">%s</span>' % e(g['tail']) if g['tail'] else '')

    gallery = ''
    if n:
        shots = ''.join('<li><button type="button" class="shot" data-i="%d" aria-label="Open screenshot %d of %d">%s</button></li>'
                        % (i, i + 1, n, picture(g, i + 1, lazy=i > 1)) for i in range(n))
        gallery = f'''<section class="gallery{' tall' if g.get('portrait') else ''}" aria-label="Screenshots">
  <ul class="strip" tabindex="0">{shots}</ul>
  <p class="wrap strip-nav"><button type="button" data-step="-1" aria-label="Previous screenshots">{LEFT}</button><button type="button" data-step="1" aria-label="Next screenshots">{ARROW}</button></p>
</section>
<dialog class="viewer{' tall' if g.get('portrait') else ''}" aria-label="Screenshots of {e(g['name'])}">
  <div class="v-pic"></div>
  <p class="v-count" aria-live="polite"></p>
  <button type="button" class="v-x" data-close aria-label="Close">{CROSS}</button>
  <button type="button" class="v-l" data-step="-1" aria-label="Previous screenshot">{LEFT}</button>
  <button type="button" class="v-r" data-step="1" aria-label="Next screenshot">{ARROW}</button>
</dialog>'''

    facts = [('Price', 'Free'), ('Made for', 'iPhone and iPad')]
    facts.append(('Needs', 'iOS %s or later' % (g['minimum'].replace('.0', '') if live else '16')))
    if live:
        facts.append(('Age rating', g['age']))
    facts.append(('Ads', 'Yes'))
    facts.append(('In-app purchases', 'Optional' if iap else 'None'))
    if live:
        facts += [('Released', day(g['released'])), ('Last update', day(g['updated'])), ('Version', g['version']),
                  ('Size', '%d MB' % max(1, round(g['bytes'] / 1e6)))]
    else:
        facts.append(('Release', 'Coming soon'))
    facts = ''.join('<div><dt>%s</dt><dd>%s</dd></div>' % (e(a), e(b)) for a, b in facts)
    links = ['<li><a href="/privacy.html">Privacy Policy</a></li>', '<li><a href="/eula.html">License agreement</a></li>']
    if g.get('credits'):
        links.append('<li><a href="/%s">Credits and licenses</a></li>' % g['credits'])
    links.append('<li><a href="/support.html">Help with this game</a></li>')
    kinds = ''.join('<li><a href="/?type=%s#games">%s</a></li>' % (t, e(TYPE_NAME[t])) for t in g['types'])
    txt = story(g['text'], g['name'])
    more = ''.join(tile(o) for o in related(g, all_games))

    body = f'''
<section class="stage{'' if n else ' bare'}">
  <div class="wrap stage-in">
    <div class="big"><span class="halo" aria-hidden="true"></span><picture><source type="image/avif" srcset="{g['img']}icon-big.avif"><img src="{g['img']}icon-384.webp" alt="{e(g['name'])} app icon" width="720" height="720" fetchpriority="high"></picture></div>
    <div class="stage-txt">
      <nav class="crumbs" aria-label="Breadcrumb"><a href="/">Home</a><a href="/#games">Games</a></nav>
      <h1>{h1}</h1>
      <p class="sub">{e(g['subtitle'])}</p>
      <div class="get">{get}</div>
    </div>
  </div>
</section>
{gallery}
<div class="wrap about">
  <article class="story">
    <h2>About the game</h2>
    {''.join(txt)}
  </article>
  <aside class="facts" aria-labelledby="facts-t">
    <h2 id="facts-t">Good to know</h2>
    <dl>{facts}</dl>
    <ul class="kinds" aria-label="Types">{kinds}</ul>
    <ul class="papers">{''.join(links)}</ul>
  </aside>
</div>
<section class="more" aria-labelledby="more-t">
  <div class="wrap">
    <h2 id="more-t">More games like this</h2>
    <ul class="tiles">{more}</ul>
    <p class="all"><a class="btn" href="/#games">All games</a></p>
  </div>
</section>'''

    page = URL + g['href']
    ld = {'@type': 'VideoGame', '@id': page + '#game', 'name': g['name'], 'url': page, 'description': brief(g['text'], 300), 'image': URL + g['img'] + 'og.jpg',
          'genre': g['kind'], 'gamePlatform': ['iPhone', 'iPad'], 'operatingSystem': 'iOS 16.0', 'applicationCategory': 'GameApplication', 'inLanguage': 'en',
          'isAccessibleForFree': True, 'author': {'@type': 'Organization', 'name': SITE['name'], 'url': URL + '/'}, 'publisher': {'@id': URL + '/#studio'}}
    if live:
        ld.update({'operatingSystem': 'iOS ' + g['minimum'], 'datePublished': g['released'], 'dateModified': g['updated'], 'softwareVersion': g['version'], 'contentRating': g['age'],
                   'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'USD', 'availability': 'https://schema.org/InStock', 'url': 'https://apps.apple.com/app/id' + g['id']}})
    crumbs = {'@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': 1, 'name': 'Home', 'item': URL + '/'},
        {'@type': 'ListItem', 'position': 2, 'name': 'Games', 'item': URL + '/#games'},
        {'@type': 'ListItem', 'position': 3, 'name': g['name'], 'item': page}]}
    head = '<meta name="apple-itunes-app" content="app-id=%s">\n' % g['id'] if live else ''
    title = g['name'] + ' | Dohalo Games'
    return frame('games/%s.html' % g['slug'], title, brief(g['text']), body, og=g['img'] + 'og.jpg', og_alt=g['name'] + ' app icon and title',
                 data=[{'@context': 'https://schema.org', '@graph': [ld, crumbs]}], cls='game', style='--g:%s;--pale:%s' % (g['deep'], g['pale']), head=head)


# ------------------------------------------------------------------ text pages

TWINS = {'credits-maya-paper-doll-dress-up.html': 'credits-paper-doll-diy-dress-up-diary.html'}  # old address, still linked in an app


def text_pages(all_games):
    """Legal, support and credits pages. Their words live in tools/pages and stay as they are."""
    out = {}
    folder = os.path.join(HERE, 'pages')
    of_game = {g['credits']: g for g in all_games if g.get('credits')}
    for f in sorted(os.listdir(folder)):
        if not f.endswith('.html'):
            continue
        first, _, body = read(os.path.join(folder, f)).partition('\n')
        meta = json.loads(first[5:-4])
        g = of_game.get(f)
        desc = meta['description'] or (g and 'Credits and licenses of the third party work used in %s.' % g['name']) or meta['title']
        extra = ''
        if f.startswith('credits') and g:
            state = 'Free on iPhone and iPad' if g['live'] else 'Coming soon'
            extra = f'<aside class="doc-game wrap"><a href="{g["href"]}">{icon(g, 128, 72)}<span><strong>{e(g["name"])}</strong><span>{state}</span></span><span class="go">{ARROW}</span></a></aside>'
        if f == 'credits.html':
            rows = ''.join('<li><a href="/%s">%s<span>%s</span></a></li>' % (o['credits'], icon(o, 128, 40), e(o['name']))
                           for o in sorted(all_games, key=lambda o: o['name']) if o.get('credits') and o['credits'] != f)
            extra += f'<section class="wrap credit-list" aria-labelledby="cl-t"><h2 id="cl-t">Credits of our other games</h2><ul>{rows}</ul></section>'
        cls = 'text' + (' credit' if f.startswith('credits') else '')
        out[f] = frame(f, meta['title'], desc, body.strip() + '\n' + extra, same_as=TWINS.get(f), cls=cls, active='/support.html' if f == 'support.html' else '')
    return out


def lost(all_games):
    pick = [g for g in all_games if g['slug'] in ('craft-pirates-treasure-island', 'craft-sneak-out-grounded-kid', 'dino-craft-island-builder', 'craft-pet-world-rescue-town', 'mallow-virtual-pet', 'planet-smash-destruction-3d')]
    body = f'''
<section class="lost">
  <div class="wrap">
    <p class="code" aria-hidden="true">4<span></span>4</p>
    <h1>Wrong turn</h1>
    <p class="lead">This road does not go anywhere. The page may have moved, or the link may be wrong.</p>
    <p class="acts"><a class="btn" href="/">Back to home</a><a class="btn line ink" href="/support.html">Support</a></p>
    <h2>Or play something</h2>
    <ul class="tiles">{''.join(tile(g) for g in pick)}</ul>
  </div>
</section>'''
    return frame('404.html', 'Page not found | Dohalo Games', 'This page could not be found on dohalo.com.', body, noindex=True, cls='missing')


def sitemap(all_games, texts):
    rows = [('/', TODAY.isoformat())]
    rows += [(g['href'], max(g.get('updated', ''), g.get('released', '')) or TODAY.isoformat()) for g in all_games]
    rows += [('/' + f, None) for f in ('support.html', 'legal.html', 'privacy.html', 'terms.html', 'eula.html', 'credits.html')]
    rows += [('/' + f, None) for f in texts if f.startswith('credits-') and any(g.get('credits') == f for g in all_games)]
    body = ''.join('  <url><loc>%s%s</loc>%s</url>\n' % (URL, p, '<lastmod>%s</lastmod>' % d if d else '') for p, d in rows)
    return '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + body + '</urlset>\n'


# ------------------------------------------------------------------ run

def main():
    global FOOT
    args = sys.argv[1:]
    if '--refresh' in args:
        refresh()
    store = pictures.load('store.json', {})
    force = [a for a in args if not a.startswith('--')] if '--force' in args else []
    colors = pictures.run(CFG['games'], store, force)
    all_games = games(store, colors)
    FOOT = footer()
    texts = text_pages(all_games)
    pages = {'index.html': home(all_games), '404.html': lost(all_games), 'sitemap.xml': sitemap(all_games, texts), **texts}
    for g in all_games:
        pages['games/%s.html' % g['slug']] = game_page(g, all_games)
    pages['site.webmanifest'] = json.dumps({
        'name': SITE['name'], 'short_name': 'Dohalo', 'start_url': '/', 'display': 'browser', 'background_color': '#ffffff', 'theme_color': '#ffffff',
        'icons': [{'src': '/img/icon-192.png', 'sizes': '192x192', 'type': 'image/png'}, {'src': '/img/icon-512.png', 'sizes': '512x512', 'type': 'image/png'}]}, indent=1) + '\n'
    changed = sum(write(k, v) for k, v in pages.items())
    known = {'games/%s.html' % g['slug'] for g in all_games}
    for f in sorted(os.listdir(os.path.join(ROOT, 'games'))):
        if 'games/' + f not in known:
            print('  note: games/%s is not in games.json, left as it is' % f)
    print('%d pages, %d written. %d games live, %d coming soon.' % (len(pages) - 2, changed, sum(g['live'] for g in all_games), sum(not g['live'] for g in all_games)))


if __name__ == '__main__':
    main()
