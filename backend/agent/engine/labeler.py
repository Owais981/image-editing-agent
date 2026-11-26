import re

TITLE_LONG = ('employee', 'month', 'award', 'performer', 'winner', 'champion', 'quarter',
              'excellence', 'achiever')
TITLE_SHORT = {'best', 'star', 'year', 'week', 'top', 'hero'}
ROLE_LONG = ('developer', 'engineer', 'manager', 'designer', 'consultant', 'analyst', 'director',
             'officer', 'executive', 'specialist', 'assistant', 'marketing', 'accountant',
             'architect', 'administrator', 'coordinator', 'supervisor', 'representative',
             'programmer', 'scientist', 'teacher')
ROLE_SHORT = {'lead', 'head', 'sales', 'hr', 'ceo', 'cto', 'cfo', 'qa', 'writer', 'editor'}
GREET = ('congrat', 'welcome', 'thankyou', 'welldone')
MONTH_RE = re.compile(r'(january|february|march|april|june|july|august|september|october|'
                      r'november|december)\s*\d{0,4}|may\s*20\d\d')


def _norm(t):
    return re.sub(r'[^a-z]', '', t.lower())


def _has(t, long_words, short_words):
    n = _norm(t)
    if any(w in n for w in long_words):
        return True
    return bool(set(re.findall(r'[a-z]+', t.lower())) & set(short_words))


def _is_upper(t):
    letters = [c for c in t if c.isalpha()]
    return bool(letters) and all(c.isupper() for c in letters)


def _kind(text):
    t = text.strip()
    low = t.lower()
    n = _norm(t)
    if (t.startswith('@') and len(t) <= 40) or 'www.' in low or '.com' in low:
        return 'handle'
    if MONTH_RE.search(low) and len(n) <= 20:
        return 'month'
    if len(n) <= 18 and any(w in n for w in GREET):
        return 'greet'
    return None


def merge_fragments(lines):
    """OCR often splits one visual line into pieces. Join boxes on the same row that touch."""
    items = sorted((dict(l) for l in lines), key=lambda l: (l['box'][1], l['box'][0]))
    out = []
    for l in items:
        b = l['box']
        hit = None
        for o in out:
            ob = o['box']
            h1, h2 = ob[3] - ob[1], b[3] - b[1]
            if h1 <= 0 or h2 <= 0:
                continue
            overlap = min(ob[3], b[3]) - max(ob[1], b[1])
            gap = max(b[0] - ob[2], ob[0] - b[2])
            ratio = h2 / h1
            if overlap > 0.6 * min(h1, h2) and gap < 0.8 * min(h1, h2) and 0.6 <= ratio <= 1.7:
                hit = o
                break
        if hit is None:
            out.append(l)
            continue
        first, second = (hit, l) if hit['box'][0] <= b[0] else (l, hit)
        hit['text'] = (first['text'] + ' ' + second['text']).strip()
        hit['box'] = [min(hit['box'][0], b[0]), min(hit['box'][1], b[1]),
                      max(hit['box'][2], b[2]), max(hit['box'][3], b[3])]
    out.sort(key=lambda l: (l['box'][1], l['box'][0]))
    for i, l in enumerate(out):
        l['i'] = i
    return out


def _color_close(a, b):
    c1, c2 = a.get('color'), b.get('color')
    if c1 and c2:
        return sum(abs(x - y) for x, y in zip(c1, c2)) < 150
    return True


def _blocks(lines, W):
    order = sorted(range(len(lines)), key=lambda k: (lines[k]['box'][1], lines[k]['box'][0]))
    blocks = []
    for k in order:
        l = lines[k]
        x0, y0, x1, y1 = l['box']
        h = max(y1 - y0, 1)
        kind = _kind(l['text'])
        up = _is_upper(l['text'])
        cur = blocks[-1] if blocks else None
        ok = False
        if cur and kind is None and cur['kind'] is None:
            pl = lines[cur['idx'][-1]]
            p = pl['box']
            ph = max(p[3] - p[1], 1)
            gap = y0 - p[3]
            aligned = (abs((x0 + x1) / 2 - (p[0] + p[2]) / 2) < 0.06 * W) or abs(x0 - p[0]) < 0.03 * W
            ok = (0.6 <= h / ph <= 1.7 and -ph <= gap <= 0.9 * ph and aligned
                  and cur['up'] == up and _color_close(l, pl))
        if ok:
            cur['idx'].append(k)
        else:
            blocks.append({'idx': [k], 'kind': kind, 'up': up})
    for b in blocks:
        ls = [lines[k] for k in b['idx']]
        b['n'] = len(ls)
        b['text'] = ' '.join(l['text'] for l in ls)
        b['words'] = len(b['text'].split())
        b['h'] = sum(l['box'][3] - l['box'][1] for l in ls) / float(len(ls))
        b['x0'] = min(l['box'][0] for l in ls)
        b['x1'] = max(l['box'][2] for l in ls)
        b['y0'] = min(l['box'][1] for l in ls)
        b['y1'] = max(l['box'][3] for l in ls)
        b['cx'] = (b['x0'] + b['x1']) / 2.0
        b['cy'] = (b['y0'] + b['y1']) / 2.0
    return blocks


def label_lines(lines, W, H, photo=None):
    """Returns {line_index: field}. Fields: title, name, role, month, message. Others stay untouched."""
    if not lines:
        return {}
    blocks = _blocks(lines, W)
    labels = {}
    done = set()

    def put(b, f):
        done.add(id(b))
        for k in b['idx']:
            labels[k] = f

    rest, handles = [], []
    for b in blocks:
        if b['kind'] == 'month':
            put(b, 'month')
        elif b['kind'] == 'handle':
            handles.append(b)
        elif b['kind'] == 'greet':
            done.add(id(b))
        else:
            rest.append(b)

    role = next((b for b in rest if b['n'] <= 2 and b['words'] <= 6
                 and _has(b['text'], ROLE_LONG, ROLE_SHORT)), None)
    if role is not None:
        put(role, 'role')
    elif handles:
        put(handles[0], 'role')

    rest = [b for b in rest if id(b) not in done]
    kw = [b for b in rest if _has(b['text'], TITLE_LONG, TITLE_SHORT) and b['words'] / float(b['n']) <= 7]
    if kw:
        main = max(kw, key=lambda b: b['h'])
        title = [main]
        changed = True
        while changed:
            changed = False
            for b in kw:
                if any(b is t for t in title) or not b['up']:
                    continue
                for t in title:
                    gap = max(b['y0'] - t['y1'], t['y0'] - b['y1'])
                    if gap < 1.5 * max(b['h'], t['h']):
                        title.append(b)
                        changed = True
                        break
        for b in title:
            put(b, 'title')

    rest = [b for b in rest if id(b) not in done]

    def dist(b):
        if not photo:
            return 0.0
        px = photo['x'] + photo['w'] / 2.0
        py = photo['y'] + photo['h'] / 2.0
        return (((b['cx'] - px) ** 2 + (b['cy'] - py) ** 2) ** 0.5) / float(max(W, H))

    def nscore(b):
        s = dist(b)
        ws = b['text'].split()
        if 2 <= len(ws) <= 3 and all(w[:1].isupper() for w in ws):
            s -= 0.3
        if not photo:
            s -= b['h'] / float(H)
        return s

    cands = [b for b in rest if b['n'] <= 2 and 1 <= b['words'] <= 3
             and not any(c.isdigit() for c in b['text'])]
    if cands:
        put(min(cands, key=nscore), 'name')

    for b in rest:
        if id(b) not in done and (b['words'] >= 5 or b['n'] >= 2):
            put(b, 'message')
    return labels
