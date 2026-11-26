import uuid
from pathlib import Path

import cv2
import numpy as np
from django.conf import settings

from . import reference as R
from .labeler import label_lines, merge_fragments
from ..models import Template


def _label(lines, W):
    """Group OCR lines into title / name / role / message by position and size."""
    n = len(lines)
    if n == 0:
        return {}
    hs = [l['box'][3] - l['box'][1] for l in lines]
    start = n
    while start > 0:
        i = start - 1
        same_h = abs(hs[i] - hs[n - 1]) <= 8
        same_x = abs(lines[i]['box'][0] - lines[n - 1]['box'][0]) <= 25
        gap_ok = start == n or (lines[start]['box'][1] - lines[i]['box'][3]) <= 0.5 * hs[i]
        if same_h and same_x and gap_ok:
            start -= 1
        else:
            break
    if n - start < 2:
        start = n
    labels = {i: 'message' for i in range(start, n)}
    rest = list(range(start))
    if len(rest) >= 3:
        labels[rest[-1]] = 'role'
        labels[rest[-2]] = 'name'
        for i in rest[:-2]:
            labels[i] = 'title'
    elif len(rest) == 2:
        labels[rest[0]] = 'name'
        labels[rest[1]] = 'role'
    elif len(rest) == 1:
        labels[rest[0]] = 'name'
    return labels


def _clean_bg(img, cfg, out_path):
    """Remove the old person from the template: rembg mask inside the photo slot, then inpaint."""
    from rembg import remove
    slot = cfg['photo']
    alpha = np.array(remove(img).getchannel('A'))
    m = (alpha > 20).astype(np.uint8) * 255
    keep = np.zeros_like(m)
    H, W = m.shape
    keep[max(slot['y'] - 10, 0):min(slot['y'] + slot['h'] + 10, H),
         max(slot['x'] - 10, 0):min(slot['x'] + slot['w'] + 10, W)] = 255
    m = cv2.bitwise_and(m, keep)
    for L in cfg['lines']:
        x0, y0, x1, y1 = L['box']
        m[max(y0 - 4, 0):y1 + 4, max(x0 - 4, 0):x1 + 4] = 0
    m = cv2.dilate(m, np.ones((15, 15), np.uint8))
    bgr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    cv2.imwrite(str(out_path), cv2.inpaint(bgr, m, 9, cv2.INPAINT_TELEA))


def create_from_image(img, name):
    ref_id = uuid.uuid4().hex[:10]
    folder = Path(settings.MEDIA_ROOT) / 'refs' / ref_id
    folder.mkdir(parents=True)
    img.save(folder / 'template.png')
    cfg, _ = R.detect(folder / 'template.png', folder / 'spec.json')
    W, H = cfg['size']
    if not cfg.get('photo'):
        raise ValueError('No face found in the template, cannot locate the photo slot.')
    cfg['lines'] = merge_fragments(cfg['lines'])
    labels = label_lines(cfg['lines'], W, H, cfg['photo'])
    allura = (Path(settings.BASE_DIR) / 'assets' / 'fonts' / 'Allura.ttf').exists()
    style = {'title': ('Poppins-Bold', 1.3), 'name': ('Allura' if allura else 'Poppins-Bold', 0.6),
             'role': ('Poppins-Regular', 0.95), 'message': ('Poppins-Regular', 0.95), 'month': ('Poppins-Bold', 0.95)}
    for L in cfg['lines']:
        f = labels.get(L['i'])
        L['field'] = f
        if f:
            L['font'], L['scale'] = style[f]
            cx = (L['box'][0] + L['box'][2]) / 2
            L['align'] = 'center' if abs(cx - W / 2) < 0.06 * W else 'left'
    cfg['photo']['cutout'] = True
    try:
        _clean_bg(img, cfg, folder / 'clean.png')
        cfg['background'] = 'clean.png'
    except Exception:
        pass
    spec = {'mode': 'reference', 'ref_dir': ref_id, 'canvas': {'w': W, 'h': H, 'bg': '#ffffff'},
            'accent': '#fbbf24', 'layers': [], 'cfg': cfg}
    return Template.objects.create(slug='import-' + ref_id, name=name, spec=spec)
