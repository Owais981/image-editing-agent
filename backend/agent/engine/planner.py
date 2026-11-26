import copy
import json
import os
import re
from datetime import date

import requests

MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July',
          'August', 'September', 'October', 'November', 'December']
ACCENTS = {'green': '#22c55e', 'blue': '#3b82f6', 'red': '#ef4444', 'gold': '#fbbf24',
           'yellow': '#fbbf24', 'purple': '#a855f7', 'pink': '#ec4899', 'orange': '#f97316'}
BGS = {'dark': '#0f172a', 'black': '#000000', 'white': '#ffffff', 'navy': '#1e3a8a',
       'green': '#14532d', 'blue': '#1e40af', 'red': '#7f1d1d'}

# Optional local LLM (Ollama). Off by default. Enable with: $env:USE_OLLAMA=1
OLLAMA_URL = os.environ.get('OLLAMA_URL', 'http://localhost:11434/api/generate')
OLLAMA_MODEL = os.environ.get('OLLAMA_MODEL', 'qwen2.5:3b')


def parse_instruction(text):
    """Rule-based parsing: 'Ali Khan ko November ka Employee of the Month bana do'."""
    out = {}
    if not text:
        return out
    t = text.strip()
    m = re.match(r'^(.+?)\s+ko\s', t, re.I) or re.search(r'make\s+(.+?)\s+(?:the\s+)?employee', t, re.I)
    if m:
        out['name'] = m.group(1).strip().title()
    for mon in MONTHS:
        if mon.lower() in t.lower():
            out['month'] = '%s %s' % (mon, date.today().year)
            break
    return out


def llm_parse(instruction):
    prompt = ('Extract fields from the instruction. Reply ONLY with JSON with keys '
              'name, designation, month, message (empty string if missing).\nInstruction: ' + instruction)
    try:
        r = requests.post(OLLAMA_URL, timeout=90,
                          json={'model': OLLAMA_MODEL, 'prompt': prompt, 'stream': False, 'format': 'json'})
        data = json.loads(r.json()['response'])
        allowed = ('name', 'designation', 'month', 'message')
        return {k: str(v) for k, v in data.items() if k in allowed and v}
    except Exception:
        return {}


def make_plan(spec, inputs, instruction=''):
    fields = parse_instruction(instruction)
    if instruction and not fields.get('name') and os.environ.get('USE_OLLAMA') == '1':
        fields.update(llm_parse(instruction))
    fields.update({k: v for k, v in (inputs or {}).items() if v})
    return {
        'fields': fields,
        'remove_bg': False,
        'bg': spec['canvas'].get('bg', '#0f172a'),
        'accent': spec.get('accent', '#fbbf24'),
        'scales': {'name': 1.0},
    }


def revise_plan(plan, instruction):
    """Understands e.g. 'make name bigger', 'green theme', 'dark background', 'remove background'."""
    p = copy.deepcopy(plan)
    t = (instruction or '').lower()
    has_name = 'name' in t or 'naam' in t
    if any(w in t for w in ('bara', 'bada', 'bigger', 'larger', 'increase')) and has_name:
        p['scales']['name'] = round(p['scales'].get('name', 1.0) * 1.15, 3)
    if any(w in t for w in ('chhota', 'chota', 'smaller', 'decrease')) and has_name:
        p['scales']['name'] = round(p['scales'].get('name', 1.0) / 1.15, 3)
    if 'remove background' in t or 'background hata' in t or 'bg hata' in t:
        p['remove_bg'] = True
    if 'keep background' in t or 'original background' in t:
        p['remove_bg'] = False
    for word, hex_color in BGS.items():
        if word in t and ('background' in t or 'bg' in t):
            p['bg'] = hex_color
            break
    else:
        for word, hex_color in ACCENTS.items():
            if word in t:
                p['accent'] = hex_color
                break
    return p
