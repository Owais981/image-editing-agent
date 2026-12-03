"""Reference-image engine: edit only, no AI image generation.

detect(): reads a design -> finds text lines (OCR) and where the photo/product sits.
render(): replaces only the text you give, puts your photo/product in the photo spot.
"""
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .analysis import detect_face, load_image
from .quality import auto_text_color, contrast

FONT_DIR = Path(__file__).resolve().parents[2] / 'assets' / 'fonts'
_ocr = None
_rembg_session = None


def _hex(rgb):
    return '#%02x%02x%02x' % tuple(int(v) for v in rgb)


# ------------------------------------------------------------------ detect

def _ocr_lines(bgr):
    global _ocr
    from rapidocr_onnxruntime import RapidOCR
    if _ocr is None:
        _ocr = RapidOCR()
    result, _ = _ocr(bgr)
    out = []
    for pts, text, score in (result or []):
        if float(score) < 0.5 or not str(text).strip():
            continue
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        out.append({'text': str(text).strip(),
                    'box': [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))]})
    return out


def _text_color(rgb, box):
    x0, y0, x1, y1 = box
    crop = rgb[max(y0, 0):y1, max(x0, 0):x1].reshape(-1, 3).astype(int)
    if len(crop) == 0:
        return [255, 255, 255]
    bg = np.median(crop, axis=0)
    d = np.abs(crop - bg).sum(1)
    sel = crop[d >= np.percentile(d, 90)]
    return [int(v) for v in np.median(sel, axis=0)] if len(sel) else [255, 255, 255]


def _subject_box(rgb, lines):
    """No face: the main object is whatever differs most from the border colour."""
    H, W = rgb.shape[:2]
    s = 400.0 / max(W, H)
    sm = cv2.resize(rgb, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    h, w = sm.shape[:2]
    border = np.concatenate([sm[:3].reshape(-1, 3), sm[-3:].reshape(-1, 3),
                             sm[:, :3].reshape(-1, 3), sm[:, -3:].reshape(-1, 3)])
    bg = np.median(border, axis=0)
    diff = np.clip(np.abs(cv2.GaussianBlur(sm, (7, 7), 0).astype(int) - bg).sum(2), 0, 255).astype(np.uint8)
    _, m = cv2.threshold(diff, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    for L in lines:
        x0, y0, x1, y1 = [int(v * s) for v in L['box']]
        m[max(y0 - 3, 0):y1 + 3, max(x0 - 3, 0):x1 + 3] = 0
    k = np.ones((7, 7), np.uint8)
    m = cv2.morphologyEx(cv2.morphologyEx(m, cv2.MORPH_CLOSE, k), cv2.MORPH_OPEN, k)
    n, _, stats, _ = cv2.connectedComponentsWithStats(m)
    if n > 1:
        i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        x, y, bw, bh, area = stats[i]
        if area >= 0.03 * w * h:
            return [int(x / s), int(y / s), int((x + bw) / s), int((y + bh) / s)]
    return [int(W * .2), int(H * .2), int(W * .8), int(H * .8)]


def _frame_box(rgb, face):
    """Photo inside a frame: flood-fill the photo's own background around the face -> frame interior."""
    H, W = rgb.shape[:2]
    x, y, fw, fh = face
    seeds = [(x - int(fw * .35), y + fh // 2), (x + fw + int(fw * .35), y + fh // 2),
             (x + fw // 2, y - int(fh * .25))]
    for sx, sy in seeds:
        if not (0 <= sx < W and 0 <= sy < H):
            continue
        mask = np.zeros((H + 2, W + 2), np.uint8)
        cv2.floodFill(rgb.copy(), mask, (sx, sy), 0, (14, 14, 14), (14, 14, 14),
                      4 | cv2.FLOODFILL_MASK_ONLY | (255 << 8))
        bx, by, bw, bh = cv2.boundingRect(mask[1:-1, 1:-1])
        if bw * bh < 2.5 * fw * fh or bw * bh > 0.6 * W * H:
            continue
        if bx <= x and by <= y and bx + bw >= x + fw and by + bh >= y + fh:
            return bx, by, bw, bh
    return None


def detect_slot(img, lines):
    W, H = img.size
    face = detect_face(img)
    if face:
        fb = _frame_box(np.array(img), face)
        if fb:
            return ({'x': fb[0], 'y': fb[1], 'w': fb[2], 'h': fb[3], 'shape': 'rect', 'radius': 0,
                     'overlay': None, 'cutout': False}, 'person')
        x, y, fw, fh = face
        side = fw * 2.2
        cx, cy = x + fw / 2, y + fh * 0.6
        x0, y0 = int(max(cx - side / 2, 0)), int(max(cy - side / 2, 0))
        x1, y1 = int(min(cx + side / 2, W)), int(min(cy + side / 2, H))
        return ({'x': x0, 'y': y0, 'w': x1 - x0, 'h': y1 - y0, 'shape': 'circle', 'radius': 0,
                 'overlay': None, 'cutout': False}, 'person')
    x0, y0, x1, y1 = _subject_box(np.array(img), lines)
    return ({'x': x0, 'y': y0, 'w': x1 - x0, 'h': y1 - y0, 'shape': 'rect', 'radius': 0,
             'overlay': None, 'cutout': True}, 'object')


def detect(template_path, spec_path):
    img = load_image(template_path)
    W, H = img.size
    rgb = np.array(img)
    raw = _ocr_lines(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
    raw.sort(key=lambda l: (l['box'][1], l['box'][0]))
    lines = []
    for i, L in enumerate(raw):
        x0, y0, x1, y1 = L['box']
        cx = (x0 + x1) / 2.0
        lines.append({'i': i, 'text': L['text'], 'box': L['box'], 'field': None,
                      'font': 'Poppins-Regular', 'scale': 0.95, 'size': y1 - y0,
                      'color': _text_color(rgb, L['box']),
                      'align': 'center' if abs(cx - W / 2.0) < 0.06 * W else 'left'})
    slot, kind = detect_slot(img, lines)
    cfg = {'template': 'template.png', 'size': [W, H], 'photo': slot, 'lines': lines,
           'background': 'template.png', 'bg_clean': False, 'kind': kind}
    Path(spec_path).write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf-8')
    return cfg, kind


# ------------------------------------------------------------------ render

def _grabcut(img):
    w, h = img.size
    s = min(1.0, 640.0 / max(w, h))
    sm = np.array(img.resize((max(int(w * s), 1), max(int(h * s), 1))))
    mh, mw = sm.shape[:2]
    mask = np.zeros((mh, mw), np.uint8)
    rect = (int(mw * .05), int(mh * .05), int(mw * .9), int(mh * .9))
    bgd, fgd = np.zeros((1, 65)), np.zeros((1, 65))
    cv2.grabCut(cv2.cvtColor(sm, cv2.COLOR_RGB2BGR), mask, rect, bgd, fgd, 5, cv2.GC_INIT_WITH_RECT)
    a = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    a = cv2.erode(cv2.resize(a, (w, h)), np.ones((7, 7), np.uint8))
    a = cv2.GaussianBlur(a, (5, 5), 0)
    out = img.convert('RGBA')
    out.putalpha(Image.fromarray(a))
    return out


def cutout(img):
    """Subject on transparent background. rembg first, GrabCut if rembg/model is unavailable."""
    global _rembg_session
    try:
        from rembg import new_session, remove
        if _rembg_session is None:
            _rembg_session = new_session('u2net')
        return remove(img, session=_rembg_session).convert('RGBA'), 'rembg'
    except Exception:
        return _grabcut(img), 'grabcut'


def _shape_mask(size, shape, radius):
    w, h = size
    m = Image.new('L', (w * 2, h * 2), 0)
    d = ImageDraw.Draw(m)
    if shape == 'circle':
        d.ellipse([0, 0, w * 2 - 1, h * 2 - 1], fill=255)
    elif shape == 'rounded':
        d.rounded_rectangle([0, 0, w * 2 - 1, h * 2 - 1], radius=int(radius or min(w, h) * 0.05) * 2, fill=255)
    else:
        d.rectangle([0, 0, w * 2 - 1, h * 2 - 1], fill=255)
    return m.resize((w, h), Image.LANCZOS)


def _cover(img, w, h, face=None):
    from .imaging import smart_crop
    return smart_crop(img, face, w, h)


def _place_cutout(canvas, rgba, slot, face):
    sx, sy, sw, sh = [int(slot[k]) for k in ('x', 'y', 'w', 'h')]
    if face:
        canvas.alpha_composite(_cover(rgba, sw, sh, face), (sx, sy))
        return
    bbox = rgba.getchannel('A').point(lambda v: 255 if v > 20 else 0).getbbox()
    if bbox:
        rgba = rgba.crop(bbox)
    scale = min(sw / rgba.width, sh / rgba.height) * 0.96
    nw, nh = max(int(rgba.width * scale), 1), max(int(rgba.height * scale), 1)
    rgba = rgba.resize((nw, nh), Image.LANCZOS)
    x, y = sx + (sw - nw) // 2, sy + (sh - nh) // 2
    shadow = Image.new('RGBA', (nw, nh), (0, 0, 0, 0))
    shadow.putalpha(rgba.getchannel('A').point(lambda v: int(v * 0.38)))
    pad = 40
    layer = Image.new('RGBA', (nw + pad * 2, nh + pad * 2), (0, 0, 0, 0))
    layer.paste(shadow, (pad, pad + int(nh * 0.03)))
    layer = layer.filter(ImageFilter.GaussianBlur(max(nw, nh) * 0.025))
    canvas.alpha_composite(layer, (x - pad, y - pad))
    canvas.alpha_composite(rgba, (x, y))


def _font(name, size):
    try:
        return ImageFont.truetype(str(FONT_DIR / (name + '.ttf')), max(int(size), 8))
    except OSError:
        return ImageFont.load_default()


def _calibrate(fontname, text, target_h):
    """Font size at which `text` is as tall as the original line, whatever font the design used."""
    b = _font(fontname, 100).getbbox(text or 'Ag')
    return 100.0 * target_h / max(b[3] - b[1], 1)


def _wrap(draw, text, font, max_w):
    lines, cur = [], ''
    for w in text.split():
        t = (cur + ' ' + w).strip()
        if cur and draw.textlength(t, font=font) > max_w:
            lines.append(cur)
            cur = w
        else:
            cur = t
    lines.append(cur)
    return lines


def _fit(draw, text, fontname, size, max_w, max_h, wrap, min_size=14):
    size = float(size)
    while True:
        f = _font(fontname, size)
        lines = _wrap(draw, text, f, max_w) if wrap else [text]
        lh = size * 1.22
        widest = max(draw.textlength(l, font=f) for l in lines)
        if (widest <= max_w and len(lines) * lh <= max_h) or size <= min_size:
            return f, lines, lh
        size -= 2


def _erase_old_subject(img, slot):
    """Removes the reference's old product/person inside the photo spot (colour differs from surroundings)."""
    arr = np.array(img)
    H, W = arr.shape[:2]
    x, y, w, h = [int(slot[k]) for k in ('x', 'y', 'w', 'h')]
    g = 14
    X0, Y0, X1, Y1 = max(x - g, 0), max(y - g, 0), min(x + w + g, W), min(y + h + g, H)
    region = arr[Y0:Y1, X0:X1].astype(int)
    ring = np.ones(region.shape[:2], bool)
    ring[g:-g or None, g:-g or None] = False
    bg = np.median(region[ring], axis=0)
    diff = np.abs(region - bg).sum(2)
    m = (diff > 40).astype(np.uint8) * 255
    m = cv2.dilate(m, np.ones((15, 15), np.uint8))
    full = np.zeros((H, W), np.uint8)
    full[Y0:Y1, X0:X1] = m
    bgr = cv2.inpaint(cv2.cvtColor(arr, cv2.COLOR_RGB2BGR), full, 7, cv2.INPAINT_TELEA)
    return Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))


def _erase_boxes(img, boxes):
    if not boxes:
        return img
    bgr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    mask = np.zeros(bgr.shape[:2], np.uint8)
    for x0, y0, x1, y1 in boxes:
        mask[max(y0 - 5, 0):y1 + 5, max(x0 - 5, 0):x1 + 5] = 255
    bgr = cv2.inpaint(bgr, mask, 5, cv2.INPAINT_TELEA)
    return Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))


def _first_cluster(lines):
    """Lines of one field that sit together (same text block). Far-away lines are left alone."""
    lines = sorted(lines, key=lambda l: (l['box'][1], l['box'][0]))
    out = [lines[0]]
    for L in lines[1:]:
        p = out[-1]['box']
        ph = max(p[3] - p[1], 1)
        if L['box'][1] - p[3] <= 1.5 * ph:
            out.append(L)
        else:
            break
    return out


def _split_lines(text, n):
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


def render(spec_file, photo_path, fields, out_path):
    """photo_path may be None: then only the text is replaced and the design's own photo stays."""
    spec_file = Path(spec_file)
    folder = spec_file.parent
    cfg = json.loads(spec_file.read_text(encoding='utf-8'))
    W, H = cfg['size']
    warnings = []
    fields = {k: str(v).strip() for k, v in (fields or {}).items() if v and str(v).strip()}

    from . import person as _person
    slot = cfg.get('photo')
    pinfo = None
    if photo_path and slot and (slot.get('cutout') or slot.get('shape') == 'circle'):
        try:
            pinfo = _person.ensure(folder)
        except Exception as exc:
            warnings.append('Could not remove the old person (%s).' % str(exc)[:80])
        if pinfo and not slot.get('cutout'):
            b = pinfo['box']
            if (b[2] - b[0]) * (b[3] - b[1]) < 2.0 * slot['w'] * slot['h']:
                pinfo = None  # a normal photo spot, not a whole person standing in the design
            else:
                cfg['photo']['cutout'] = True  # whole person in the design: cut the new person out too
    person_mode = bool(pinfo)
    if person_mode:
        margins = [l['box'][0] for l in cfg['lines'] if l.get('field') in ('title', 'role', 'message', 'month')]
        for L in cfg['lines']:
            if (L.get('field') == 'name' and L.get('align') == 'left' and margins
                    and L['box'][0] > min(margins) + 0.08 * W):
                L['box'][0] = int(min(margins))

    groups = {}
    for f in {L.get('field') for L in cfg['lines'] if L.get('field') in fields}:
        groups[f] = _first_cluster([L for L in cfg['lines'] if L.get('field') == f])
    kept = sorted({L['field'] for L in cfg['lines'] if L.get('field') and L['field'] not in fields})
    if kept:
        warnings.append('Not provided, original text kept: %s.' % ', '.join(kept))

    bg_path = folder / (cfg.get('background') or 'template.png')
    base = Image.open(bg_path if bg_path.exists() else folder / 'template.png').convert('RGB')
    if base.size != (W, H):
        base = base.resize((W, H), Image.LANCZOS)
    if person_mode:
        base = Image.open(folder / pinfo['bg']).convert('RGB')
        if base.size != (W, H):
            base = base.resize((W, H), Image.LANCZOS)
    base = _person.erase_text_pixels(base, [L['box'] for ls in groups.values() for L in ls])
    slot = cfg.get('photo')
    if (photo_path and slot and slot.get('cutout') and cfg.get('kind') == 'object'
            and cfg.get('background') in (None, 'template.png')):
        base = _erase_old_subject(base, slot)
    canvas = base.convert('RGBA')

    face, method = None, None
    if photo_path and slot:
        photo = load_image(photo_path)
        face = detect_face(photo)
        sx, sy, sw, sh = [int(slot[k]) for k in ('x', 'y', 'w', 'h')]
        if slot.get('cutout'):
            rgba, method = cutout(photo)
            if method == 'grabcut':
                warnings.append('Background removal model not available, used a simpler cutout.')
            if person_mode and face:
                _person.place_person(canvas, rgba, face, pinfo['face'], pinfo['box'])
            else:
                _place_cutout(canvas, rgba, slot, face)
        else:
            piece = _cover(photo, sw, sh, face).convert('RGBA')
            piece.putalpha(_shape_mask((sw, sh), slot.get('shape', 'rect'), slot.get('radius')))
            canvas.alpha_composite(piece, (sx, sy))
        ov = slot.get('overlay')
        if ov and (folder / ov).exists():
            canvas.alpha_composite(Image.open(folder / ov).convert('RGBA').resize((W, H)))
    elif photo_path and not slot:
        warnings.append('No photo spot in this design.')

    out = canvas.convert('RGB')
    draw = ImageDraw.Draw(out)
    base_arr = np.array(base)
    for field, lines in groups.items():
        text = fields[field]
        if field == 'title' and len(lines) > 1:
            _draw_title_lines(draw, base_arr, lines, text, W)
            continue
        first = lines[0]
        ux0, uy0 = min(l['box'][0] for l in lines), min(l['box'][1] for l in lines)
        ux1, uy1 = max(l['box'][2] for l in lines), max(l['box'][3] for l in lines)
        uw, uh = max(ux1 - ux0, 1), max(uy1 - uy0, 1)
        avgh = sum(l['box'][3] - l['box'][1] for l in lines) / float(len(lines))
        cx = (ux0 + ux1) / 2.0
        src = ' '.join(l.get('text', '') for l in lines)
        if len(src) > 3 and src.isupper():  # design uses CAPS -> keep that style
            text = text.upper()
        multi = len(lines) > 1
        wrap = multi or field in ('message', 'title')
        if first.get('align') == 'center':
            limit = 2 * min(cx, W - cx) * 0.96
        else:
            limit = W - ux0 - 0.04 * W
        max_w = min(max(uw * (1.25 if wrap else 1.8), uw), limit)
        if person_mode and first.get('align') != 'center':
            max_w = min(max_w, max(pinfo['face'][0] - 10 - ux0, uw))
        fname = first.get('font', 'Poppins-Regular')
        start = min(_calibrate(fname, first.get('text', ''), avgh), 0.07 * H if wrap else 0.2 * H)
        max_h = uh * 1.15 if multi else avgh * 1.6
        f, wl, lh = _fit(draw, text, fname, start, max_w, max_h, wrap)
        local = np.median(base_arr[max(uy0, 0):uy1, max(ux0, 0):ux1].reshape(-1, 3), axis=0)
        color = _hex(first.get('color') or [255, 255, 255])
        if contrast(color, _hex(local)) < 3:
            color = auto_text_color(_hex(local))
        y = uy0 + (uh - lh * len(wl)) / 2
        for ln in wl:
            if first.get('align') == 'center':
                draw.text((cx, y), ln, font=f, fill=color, anchor='ma')
            else:
                draw.text((ux0, y), ln, font=f, fill=color, anchor='la')
            y += lh

    out.save(out_path, 'PNG')
    return {'warnings': warnings, 'face_found': bool(face), 'cutout_method': method,
            'applied': sorted(groups)}
