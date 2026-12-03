"""Turns a free-text prompt into fields: title, name, role, message, month."""
import re

MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
          'September', 'October', 'November', 'December']
KEYS = {'title': 'title', 'heading': 'title', 'name': 'name', 'role': 'role', 'designation': 'role',
        'position': 'role', 'message': 'message', 'month': 'month', 'date': 'month'}
KEY_RE = '|'.join(KEYS)
PAIR = re.compile(r'\b(%s)\s*[:=]\s*(.+?)(?=(?:[;\n,]\s*(?:%s)\s*[:=])|$)' % (KEY_RE, KEY_RE),
                  re.I | re.S)
OF_THE = re.compile(r"\b((?:[A-Za-z']+\s+){0,2}of\s+the\s+[A-Za-z]+)", re.I)
SMALL = {'of', 'the', 'a', 'an', 'in', 'on', 'at', 'to', 'for', 'and', 'or', 'vs'}
FILLER = {'ka', 'ki', 'ke', 'ko', 'bana', 'banao', 'do', 'make', 'create', 'the', 'as', 'for', 'a', 'an',
          'write', 'is', 'ek'} | {m.lower() for m in MONTHS}


def _smart_title(text):
    out = []
    for i, w in enumerate(text.split()):
        if i and w.lower() in SMALL:
            out.append(w.lower())
        elif w.islower() or w.isupper():
            out.append(w[:1].upper() + w[1:].lower())
        else:
            out.append(w)
    return ' '.join(out)


COMMAND = re.compile(r'^\s*(please\s+)?(make|create|edit|change|write|put|set|add|banao|bana)\b', re.I)


def parse_prompt(text):
    t = (text or '').strip()
    out = {}
    if not t:
        return out
    pairs = PAIR.findall(t)
    if pairs:
        for k, v in pairs:
            out[KEYS[k.lower()]] = v.strip(' ;,\n')
        return out

    m = re.search(r'\(([^)]{3,40})\)', t)  # (Senior Developer) -> role
    if m:
        out['role'] = m.group(1).strip()
        t = t.replace(m.group(0), ' ')

    m = re.match(r'^(.+?)\s+ko\s', t, re.I) or re.search(r'make\s+(.+?)\s+(?:the\s+)?(?:employee|star|best)', t, re.I)
    if m:
        out['name'] = m.group(1).strip().title()
    else:
        m = re.search(r'(?i:\bfor)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})', t)
        if m:
            out['name'] = m.group(1).strip()
    if out.get('name'):
        words = [w for w in out['name'].split() if w.lower() not in {x.lower() for x in MONTHS}]
        if words:
            out['name'] = ' '.join(words)
        else:
            out.pop('name')

    for mon in MONTHS:
        if re.search(r'\b%s\b' % mon, t, re.I):
            y = re.search(r'\b%s\s+(20\d\d)\b' % mon, t, re.I)
            out['month'] = '%s %s' % (mon, y.group(1)) if y else mon
            break

    m = OF_THE.search(t)
    if m:
        words = m.group(1).split()
        while words and words[0].lower() in FILLER:
            words.pop(0)
        out['title'] = _smart_title(' '.join(words))
    elif not out.get('name') and len(t.split()) <= 8 and not COMMAND.match(t):
        out['title'] = _smart_title(t.strip(' .')) if t.islower() else t.strip(' .')
    return out
