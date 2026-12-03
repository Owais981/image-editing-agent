"""Builds the reference config (text lines + labels + photo spot) from a design image."""
import json
from pathlib import Path

import cv2
import numpy as np

from . import reference as R
from .labeler import label_lines, merge_fragments

FONTS = Path(__file__).resolve().parents[2] / 'assets' / 'fonts'


def _clean_bg(img, cfg, out_path):
    """Remove the old person from the design: rembg mask inside the photo spot, then inpaint."""
    from rembg import remove
    slot = cfg['photo']
    from .person import session
    alpha = np.array(remove(img, session=session()).getchannel('A'))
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


def build_reference(img, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    img.save(folder / 'template.png')
    cfg, _ = R.detect(folder / 'template.png', folder / 'spec.json')
    W, H = cfg['size']
    cfg['lines'] = merge_fragments(cfg['lines'])
    labels = label_lines(cfg['lines'], W, H, cfg['photo'])
    allura = (FONTS / 'Allura.ttf').exists()
    style = {'title': ('Poppins-Bold', 1.3), 'name': ('Allura' if allura else 'Poppins-Bold', 0.6),
             'role': ('Poppins-Regular', 0.95), 'message': ('Poppins-Regular', 0.95),
             'month': ('Poppins-Bold', 0.95)}
    for L in cfg['lines']:
        f = labels.get(L['i'])
        L['field'] = f
        if f:
            L['font'], L['scale'] = style[f]
            cx = (L['box'][0] + L['box'][2]) / 2
            L['align'] = 'center' if abs(cx - W / 2) < 0.06 * W else 'left'
    if cfg['photo'] and cfg['photo'].get('cutout'):
        try:
            _clean_bg(img, cfg, folder / 'clean.png')
            cfg['background'] = 'clean.png'
        except Exception:
            pass
    (folder / 'spec.json').write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf-8')
    return cfg
