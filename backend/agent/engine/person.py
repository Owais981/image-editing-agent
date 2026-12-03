"""Whole-person replace: find the old person in the template, remove them, put the new person in their place."""
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

_sess = None


def session():
    global _sess
    if _sess is None:
        from rembg import new_session
        _sess = new_session('u2net')
    return _sess


def find_person(img, face):
    """Mask of the whole old person (hair, body, arms): the foreground region that touches the face."""
    from rembg import remove
    alpha = np.array(remove(img.convert('RGB'), session=session()).getchannel('A'))
    m = (alpha > 40).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(m)
    x, y, w, h = face
    fx, fy = int(x + w / 2), int(y + h / 2)
    probe = labels[max(fy - h // 4, 0):fy + h // 4 + 1, max(fx - w // 4, 0):fx + w // 4 + 1]
    ids = set(int(v) for v in np.unique(probe)) - {0}
    if not ids and n > 1:
        ids = {1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))}
    if not ids:
        return None, None
    keep = np.isin(labels, list(ids)).astype(np.uint8) * 255
    ys, xs = np.where(keep > 0)
    return keep, [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]


def _dominant_bg(arr, mask):
    """The most common colour outside the removed area (the flat background colour)."""
    px = arr[::4, ::4].reshape(-1, 3)
    keep = (mask[::4, ::4] == 0).reshape(-1)
    px = px[keep] if keep.any() else px
    q = (px // 16).astype(np.int32)
    key = q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2]
    vals, counts = np.unique(key, return_counts=True)
    return np.median(px[key == vals[np.argmax(counts)]], axis=0)


def fill_region(img, mask, grow=25):
    """Fill the removed person: real background near the edges, flat background colour deeper inside."""
    arr = cv2.cvtColor(np.array(img.convert('RGB')), cv2.COLOR_RGB2BGR)
    H, W = mask.shape
    m = cv2.dilate(mask, np.ones((grow, grow), np.uint8))
    s = 0.25
    sw, sh = max(int(W * s), 1), max(int(H * s), 1)
    small = cv2.resize(arr, (sw, sh), interpolation=cv2.INTER_AREA)
    ms = (cv2.resize(m, (sw, sh), interpolation=cv2.INTER_NEAREST) > 0).astype(np.uint8) * 255
    filled = cv2.inpaint(small, ms, 7, cv2.INPAINT_TELEA)
    up = cv2.resize(filled, (W, H), interpolation=cv2.INTER_CUBIC).astype(np.float32)
    flat = _dominant_bg(arr, m).astype(np.float32)
    dist = cv2.distanceTransform((m > 0).astype(np.uint8), cv2.DIST_L2, 5)
    w = np.clip(dist / (max(W, H) * 0.035), 0, 1)[..., None]
    mix = up * (1 - w) + flat * w
    soft = (cv2.GaussianBlur(m, (11, 11), 0).astype(np.float32) / 255.0)[..., None]
    out = (arr * (1 - soft) + mix * soft).astype(np.uint8)
    return Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB))


def _band(rgb, ya, yb, x0, x1):
    H = rgb.shape[0]
    ya, yb = max(ya, 0), min(yb, H)
    if yb - ya < 1:
        return None
    return np.median(rgb[ya:yb, x0:x1].reshape(-1, 3), axis=0).astype(np.float32)


def erase_text_pixels(img, boxes):
    """Remove text: the background behind a line is estimated from just above and below it (where there is
    no text), then every pixel that differs from it is painted with that background colour."""
    rgb = np.array(img.convert('RGB'))
    H, W = rgb.shape[:2]
    for x0, y0, x1, y1 in boxes:
        pad = 2
        x0, y0, x1, y1 = max(x0 - pad, 0), max(y0 - pad, 0), min(x1 + pad, W), min(y1 + pad, H)
        if x1 - x0 < 4 or y1 - y0 < 4:
            continue
        top = _band(rgb, y0 - 9, y0 - 2, x0, x1)
        bot = _band(rgb, y1 + 2, y1 + 9, x0, x1)
        if top is None and bot is None:
            continue
        top = top if top is not None else bot
        bot = bot if bot is not None else top
        t = np.linspace(0, 1, y1 - y0, dtype=np.float32)[:, None, None]
        bg = top[None, None, :] * (1 - t) + bot[None, None, :] * t          # (h, 1, 3)
        region = rgb[y0:y1, x0:x1]
        bgfull = np.broadcast_to(bg, region.shape)
        diff = np.abs(region.astype(np.float32) - bgfull).sum(2)
        mask = cv2.dilate((diff > 60).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        region[mask] = bgfull[mask].astype(np.uint8)
        rgb[y0:y1, x0:x1] = region
    return Image.fromarray(rgb)


def place_person(canvas, rgba, new_face, old_face, old_box):
    """Put the new person where the old one was: same head size and position, body down to the old bottom."""
    nx, ny, nw, nh = new_face
    ox, oy, ow, oh = old_face
    ncx, ncy = nx + nw / 2.0, ny + nh / 2.0
    ocx, ocy = ox + ow / 2.0, oy + oh / 2.0
    s = ow / float(nw)
    bbox = rgba.getchannel('A').point(lambda v: 255 if v > 20 else 0).getbbox()
    a_bottom = bbox[3] if bbox else rgba.height
    if a_bottom - ncy > 0:
        need = (old_box[3] - ocy) / float(a_bottom - ncy)  # scale at which the body reaches the old bottom
        if need > s:
            s = min(need, s * 1.4)
    w, h = max(int(rgba.width * s), 1), max(int(rgba.height * s), 1)
    big = rgba.resize((w, h), Image.LANCZOS)
    px, py = int(round(ocx - ncx * s)), int(round(ocy - ncy * s))
    ab = int(bbox[3] * s) if bbox else h
    if py + ab < canvas.height - 3:  # photo ends above the canvas bottom: soften its straight cut edge
        a = np.array(big.getchannel('A')).astype(np.float32)
        y1 = min(ab, a.shape[0])
        y0 = max(y1 - max(int(h * 0.06), 12), 0)
        a[y0:y1] *= np.linspace(1, 0, y1 - y0)[:, None]
        a[y1:] = 0
        big.putalpha(Image.fromarray(a.astype(np.uint8)))
    layer = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
    layer.paste(big, (px, py), big)
    canvas.alpha_composite(layer)


def ensure(folder):
    """Info about the old person in a template (face, body box, clean background). Built once, then cached."""
    folder = Path(folder)
    meta = folder / 'person.json'
    if meta.exists() and (folder / 'clean_person.png').exists():
        cached = json.loads(meta.read_text(encoding='utf-8'))
        if cached.get('v') == 2:
            return cached
    tpl = folder / 'template.png'
    if not tpl.exists():
        return None
    from .analysis import detect_face, load_image
    img = load_image(tpl)
    face = detect_face(img)
    if not face:
        return None
    mask, bbox = find_person(img, face)
    if mask is None:
        return None
    fill_region(img, mask).save(folder / 'clean_person.png')
    info = {'v': 2, 'face': [int(v) for v in face], 'box': bbox, 'bg': 'clean_person.png'}
    meta.write_text(json.dumps(info), encoding='utf-8')
    return info
