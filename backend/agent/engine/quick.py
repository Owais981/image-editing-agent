"""One-shot edit: take the design the user gives, replace text/photo, return the image. No template saving."""
import json
import uuid
from pathlib import Path

from PIL import Image, ImageOps

from . import reference as R
from .reference_build import build_reference


def _ensure_title(cfg):
    """Marketing designs often have a headline the labeler does not recognise: use the biggest text."""
    if any(L.get('field') == 'title' for L in cfg['lines']):
        return
    free = [L for L in cfg['lines'] if not L.get('field')]
    if not free:
        return
    big = max(free, key=lambda L: L['box'][3] - L['box'][1])
    big['field'], big['font'], big['scale'] = 'title', 'Poppins-Bold', 1.3


def quick_edit(design_file, photo_file, fields, out_root):
    """design_file / photo_file: paths. Returns (out_png_path, info)."""
    job_id = uuid.uuid4().hex[:12]
    folder = Path(out_root) / job_id
    img = ImageOps.exif_transpose(Image.open(design_file)).convert('RGB')
    cfg = build_reference(img, folder)
    if fields.get('title'):
        _ensure_title(cfg)
        (folder / 'spec.json').write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf-8')
    out = folder / 'result.png'
    info = R.render(folder / 'spec.json', photo_file, fields, out)
    info['id'] = job_id
    info['detected'] = [{'text': L['text'], 'field': L.get('field')} for L in cfg['lines']]
    return out, info
