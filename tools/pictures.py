"""Pictures of the Dohalo website.

Makes every web picture of a game from the store pictures and never touches a
picture that exists already (delete it, or pass --force <slug>, to make it anew).

  icon-big.avif   big icon on the game page
  icon-384.webp   icon in the catalogue, also the fallback for old browsers
  icon-128.webp   small icon in lists and in the hero dock
  01.avif ...     screenshots, in the order given in games.json
  og.jpg          picture for shared links
"""
import io, json, math, os, re, sys, urllib.request
from concurrent.futures import ProcessPoolExecutor
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CACHE = os.path.join(HERE, '.cache')
IMG = os.path.join(ROOT, 'img', 'g')
INK = (18, 21, 43)
HALO = (255, 210, 63)
SHARE = (1080, 567)


def load(name, default=None):
    p = os.path.join(HERE, name)
    if not os.path.exists(p):
        return default
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def save(name, data):
    with open(os.path.join(HERE, name), 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=1, ensure_ascii=False, sort_keys=True)
        f.write('\n')


# ---------------------------------------------------------------- sources

def fetch(url, path):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        data = urllib.request.urlopen(req, timeout=60).read()
        with open(path, 'wb') as f:
            f.write(data)
    return path


def cdn(url, size):
    return re.sub(r'/[^/]+$', '/' + size, url)


def source_icon(g, store, local):
    own = local.get(g['slug'], {})
    if own.get('icon'):
        return os.path.expanduser(own['icon'])
    s = store.get(g['id'])
    return fetch(cdn(s['icon'], '1024x1024bb.jpg'), os.path.join(CACHE, g['id'] + '_icon.jpg'))


def source_shot(g, n, store, local):
    own = local.get(g['slug'], {})
    if own.get('shots'):
        return os.path.expanduser(own['shots'][n - 1])
    s = store.get(g['id'])
    url = s['shots'][n - 1]
    tall = g.get('portrait')
    return fetch(cdn(url, '644x1400bb.jpg' if tall else '1400x644bb.jpg'),
                 os.path.join(CACHE, '%s_ph%02d.jpg' % (g['id'], n)))


# ---------------------------------------------------------------- colour

def lin(c):
    c /= 255
    return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4


def oklch(rgb):
    r, g, b = (lin(c) for c in rgb)
    l = (.4122214708 * r + .5363325363 * g + .0514459929 * b) ** (1 / 3)
    m = (.2119034982 * r + .6806995451 * g + .1073969566 * b) ** (1 / 3)
    s = (.0883024619 * r + .2817188376 * g + .6299787005 * b) ** (1 / 3)
    L = .2104542553 * l + .7936177850 * m - .0040720468 * s
    A = 1.9779984951 * l - 2.4285922050 * m + .4505937099 * s
    B = .0259040371 * l + .7827717662 * m - .8086757660 * s
    return L, math.hypot(A, B), math.degrees(math.atan2(B, A)) % 360


def rgb_of(L, C, h):
    """OKLCH to sRGB, the chroma goes down until the colour exists."""
    while True:
        a, b = C * math.cos(math.radians(h)), C * math.sin(math.radians(h))
        l = (L + .3963377774 * a + .2158037573 * b) ** 3
        m = (L - .1055613458 * a - .0638541728 * b) ** 3
        s = (L - .0894841775 * a - 1.2914855480 * b) ** 3
        out = (4.0767416621 * l - 3.3077115913 * m + .2309699292 * s,
               -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s,
               -.0041960863 * l - .7034186147 * m + 1.7076147010 * s)
        if all(-.0005 <= c <= 1.0005 for c in out) or C <= 0:
            break
        C -= .004
    f = lambda c: 12.92 * c if c <= .0031308 else 1.055 * max(c, 0) ** (1 / 2.4) - .055
    return tuple(max(0, min(255, round(f(c) * 255))) for c in out)


def contrast(a, b):
    y = lambda c: .2126 * lin(c[0]) + .7152 * lin(c[1]) + .0722 * lin(c[2])
    x, z = sorted((y(a), y(b)), reverse=True)
    return (x + .05) / (z + .05)


def hue_of(icon):
    m = Image.open(icon).convert('RGB').resize((64, 64), Image.LANCZOS)
    bins = [0.0] * 36
    chroma = [0.0] * 36
    for p in m.getdata():
        L, C, h = oklch(p)
        if C < .05 or not .2 < L < .95:
            continue
        w = C * C
        bins[int(h // 10) % 36] += w
        chroma[int(h // 10) % 36] += w * C
    if not sum(bins):
        return 265, .05
    soft = [bins[i - 1] * .6 + bins[i] + bins[(i + 1) % 36] * .6 for i in range(36)]
    i = max(range(36), key=lambda k: soft[k])
    return i * 10 + 5, .14


def palette(icon, given=None):
    """The deep colour of a game page (white text on it) and a pale tint."""
    if given:
        rgb = tuple(int(given[i:i + 2], 16) for i in (1, 3, 5))
        L, C, h = oklch(rgb)
    else:
        h, C = hue_of(icon)
        L = .46
        rgb = rgb_of(L, C, h)
        while contrast(rgb, (255, 255, 255)) < 5.2:
            L -= .01
            rgb = rgb_of(L, C, h)
    pale = rgb_of(.965, min(C, .14) * .16, h)
    return {'deep': '#%02x%02x%02x' % rgb, 'pale': '#%02x%02x%02x' % pale}


# ---------------------------------------------------------------- encoding

def avif(im, path, quality):
    im.save(path, 'AVIF', quality=quality, speed=4)


def rounded(im, r=.2237):
    """App icon shape, drawn at four times the size for clean edges."""
    w = im.width
    m = Image.new('L', (w * 4, w * 4), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * 4 - 1, w * 4 - 1), radius=int(w * 4 * r), fill=255)
    out = im.convert('RGBA')
    out.putalpha(m.resize((w, w), Image.LANCZOS))
    return out


def ring(size, box, width, tilt):
    """The Dohalo halo: a yellow ellipse ring."""
    k = 3
    im = Image.new('RGBA', (size[0] * k, size[1] * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = (v * k for v in box)
    d.ellipse((x0, y0, x1, y1), outline=HALO + (255,), width=int(width * k))
    im = im.rotate(tilt, resample=Image.BICUBIC, center=((x0 + x1) / 2, (y0 + y1) / 2))
    return im.resize(size, Image.LANCZOS)


def wrap(d, text, font, width):
    lines, cur = [], ''
    for w in text.split():
        t = (cur + ' ' + w).strip()
        if d.textlength(t, font=font) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + [cur]


def share_picture(name, sub, icon, deep, live, path):
    W, H = 1200, 630
    bg = tuple(int(deep[i:i + 2], 16) for i in (1, 3, 5))
    im = Image.new('RGB', (W, H), bg)
    fonts = os.path.join(HERE, 'fonts')
    big = lambda s: ImageFont.truetype(os.path.join(fonts, 'Unbounded-ExtraBold.ttf'), s)
    txt = lambda s: ImageFont.truetype(os.path.join(fonts, 'Figtree-SemiBold.ttf'), s)
    ic = rounded(Image.open(icon).convert('RGB').resize((452, 452), Image.LANCZOS))
    ic = ic.rotate(4, resample=Image.BICUBIC, expand=True)
    im.paste(ic, (44, 116), ic)
    halo = ring((W, H), (142, 26, 446, 110), 17, 4)
    im.paste(halo, (0, 0), halo)
    d = ImageDraw.Draw(im)
    left, width = 576, 580
    head, _, rest = name.partition(': ')
    for s in (78, 72, 66, 60, 54, 48, 42):
        l1 = wrap(d, head, big(s), width)
        if len(l1) <= 3 and all(d.textlength(t, font=big(s)) <= width for t in l1):
            break
    l2 = wrap(d, rest or sub, txt(44), width)
    high = len(l1) * s * 1.14 + 18 + len(l2) * 54
    y = max(70, (H - 110 - high) / 2)
    for t in l1:
        d.text((left, y), t, font=big(s), fill='white')
        y += s * 1.14
    y += 18
    for t in l2:
        d.text((left, y), t, font=txt(44), fill=HALO)
        y += 54
    d.text((left, 536), 'Free on iPhone and iPad' if live else 'Coming soon to iPhone and iPad', font=txt(34), fill='white')
    im.resize(SHARE, Image.LANCZOS).save(path, 'JPEG', quality=48, optimize=True, progressive=True)


def make(job):
    g, live, name, sub, icon, shots, deep, force, news = job
    out = os.path.join(IMG, g['slug'])
    os.makedirs(out, exist_ok=True)
    done = []

    def need(f):
        p = os.path.join(out, f)
        return p if force or not os.path.exists(p) else None

    im = Image.open(icon).convert('RGB')
    p = need('icon-big.avif')
    if p:
        avif(im.resize((720, 720), Image.LANCZOS), p, 45)
        done.append(p)
    for w, q in ((384, 67), (128, 72)):
        p = need('icon-%d.webp' % w)
        if p:
            im.resize((w, w), Image.LANCZOS).save(p, 'WEBP', quality=q, method=6)
            done.append(p)
    for i, s in enumerate(shots, 1):
        p = need('%02d.avif' % i)
        if p:
            m = Image.open(s).convert('RGB')
            k = min(1, (1400 if m.width > m.height else 1240) / max(m.size))
            m = m.resize((round(m.width * k), round(m.height * k)), Image.LANCZOS)
            for q in (40, 36, 32, 29, 26):  # very busy pictures get a little less quality
                avif(m, p, q)
                if os.path.getsize(p) < 52000:
                    break
            done.append(p)
    p = os.path.join(out, 'og.jpg')
    if force or news or not os.path.exists(p):
        share_picture(name, sub, icon, deep, live, p)
        done.append(p)
    return g['slug'], len(done), sum(os.path.getsize(x) for x in done)


def run(games, store, force=()):
    """games: the list of games.json. Returns the colours of all games."""
    local = load('local.json', {})
    colors = load('colors.json', {})
    jobs = []
    for g in games:
        s = store.get(g['id'])
        have = os.path.join(IMG, g['slug'])
        again = g['slug'] in force
        want = ['icon-big.avif', 'icon-384.webp', 'icon-128.webp', 'og.jpg'] + ['%02d.avif' % i for i in range(1, len(g['shots']) + 1)]
        if not again and g['slug'] in colors and all(os.path.exists(os.path.join(have, f)) for f in want) \
                and (not g.get('color') or colors[g['slug']]['deep'] == g['color']) and colors[g['slug']].get('live') == bool(s):
            continue
        icon = source_icon(g, store, local)
        shots = [source_shot(g, n, store, local) for n in g['shots']]
        old = colors.get(g['slug'], {})
        new = dict(palette(icon, g.get('color')), live=bool(s))  # a game that goes live or changes its colour gets a new og.jpg
        colors[g['slug']] = new
        jobs.append((g, bool(s), s['name'] if s else g['name'], g['subtitle'], icon, shots, new['deep'], again, bool(old) and old != new))
    if jobs:
        with ProcessPoolExecutor(4) as ex:
            for slug, n, size in ex.map(make, jobs):
                print('  %-40s %2d pictures %5d KB' % (slug, n, size // 1024), flush=True)
        save('colors.json', colors)
    return colors
