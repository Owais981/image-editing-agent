from pathlib import Path

p = Path('agent/engine/reference.py')
ref = p.read_text(encoding='utf-8')
if '_draw_title_lines' in ref:
    raise SystemExit('Already patched.')

func = '''def _split_lines(text, n):
    """Split the title into n consecutive chunks of words with the shortest possible longest chunk."""
    import itertools
    words = text.split()
    n = max(1, min(n, len(words)))
    best = None
    for cuts in itertools.combinations(range(1, len(words)), n - 1):
        idx = (0,) + cuts + (len(words),)
        chunks = [' '.join(words[idx[i]:idx[i + 1]]) for i in range(n)]
        cost = max(len(c) for c in chunks)
        if best is None or cost < best[0]:
            best = (cost, chunks)
    return best[1] if best else [text]


def _draw_title_lines(draw, base_arr, lines, text, W):
    """Title made of several lines (maybe different colours / on a coloured bar): one chunk of words per line."""
    lines = sorted(lines, key=lambda l: (l['box'][1], l['box'][0]))
    src = ' '.join(l.get('text', '') for l in lines)
    if len(src) > 3 and src.isupper():
        text = text.upper()
    for L, part in zip(lines, _split_lines(text, len(lines))):
        x0, y0, x1, y1 = L['box']
        bw, bh = max(x1 - x0, 1), max(y1 - y0, 1)
        cx = (x0 + x1) / 2.0
        fname = L.get('font', 'Poppins-Bold')
        center = L.get('align') == 'center'
        limit = 2 * min(cx, W - cx) * 0.96 if center else W - x0 - 0.04 * W
        max_w = min(max(bw * 1.25, bw), limit)
        f, wl, lh = _fit(draw, part, fname, _calibrate(fname, L.get('text', ''), bh), max_w, bh * 1.6, False)
        local = np.median(base_arr[max(y0, 0):y1, max(x0, 0):x1].reshape(-1, 3), axis=0)
        color = _hex(L.get('color') or [255, 255, 255])
        if contrast(color, _hex(local)) < 3:
            color = auto_text_color(_hex(local))
        y = y0 + (bh - lh) / 2
        if center:
            draw.text((cx, y), part, font=f, fill=color, anchor='ma')
        else:
            draw.text((x0, y), part, font=f, fill=color, anchor='la')


def render(spec_file, photo_path, fields, out_path):'''
old_def = 'def render(spec_file, photo_path, fields, out_path):'
old_loop = "    for field, lines in groups.items():\n        text = fields[field]\n"
new_loop = old_loop + "        if field == 'title' and len(lines) > 1:\n            _draw_title_lines(draw, base_arr, lines, text, W)\n            continue\n"
if ref.count(old_def) != 1 or ref.count(old_loop) != 1:
    raise SystemExit('Patch anchors not found. Nothing was changed.')
ref = ref.replace(old_def, func).replace(old_loop, new_loop)
p.write_text(ref, encoding='utf-8')
print('Patched OK')
