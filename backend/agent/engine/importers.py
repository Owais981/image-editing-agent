import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from django.conf import settings
from PIL import Image

from .labeler import label_lines
from ..models import Template

SERIF = ('serif', 'times', 'georgia', 'playfair', 'lora', 'garamond', 'merriweather',
         'baskerville', 'cambria', 'didot', 'bodoni', 'crimson', 'spectral')
SCRIPT = ('script', 'allura', 'brush', 'signature', 'handwrit', 'pacifico', 'vibes', 'cursive', 'dancing')


def _pick_font(name, flags):
    n = (name or '').lower()
    bold = 'bold' in n or 'black' in n or 'heavy' in n or bool(flags & 16)
    if any(h in n for h in SCRIPT):
        return 'Allura'
    if 'sans' not in n and (bool(flags & 4) or any(h in n for h in SERIF)):
        return 'PlayfairDisplay'
    return 'Poppins-Bold' if bold else 'Poppins-Regular'


def _rgb(c):
    return [(c >> 16) & 255, (c >> 8) & 255, c & 255]


def _soffice():
    for n in ('soffice', 'libreoffice'):
        p = shutil.which(n)
        if p:
            return p
    for p in (r'C:\Program Files\LibreOffice\program\soffice.exe',
              r'C:\Program Files (x86)\LibreOffice\program\soffice.exe'):
        if Path(p).exists():
            return p
    return None


def _to_pdf(src, workdir):
    if src.suffix.lower() == '.pdf':
        return src
    exe = _soffice()
    if not exe:
        raise ValueError('PPTX import needs LibreOffice installed. Or export the design as PDF and upload that.')
    subprocess.run([exe, '--headless', '--convert-to', 'pdf', '--outdir', str(workdir), str(src)],
                   check=True, timeout=180, capture_output=True)
    out = Path(workdir) / (src.stem + '.pdf')
    if not out.exists():
        raise ValueError('LibreOffice could not convert this file.')
    return out


def import_pdf(pdf_path, name):
    import fitz
    ref_id = uuid.uuid4().hex[:10]
    folder = Path(settings.MEDIA_ROOT) / 'refs' / ref_id
    folder.mkdir(parents=True)
    doc = fitz.open(str(pdf_path))
    try:
        page = doc[0]
        rect = page.rect
        zoom = min(1600.0 / max(rect.width, rect.height), 4.0)
        mat = fitz.Matrix(zoom, zoom)

        def raster():
            pix = page.get_pixmap(matrix=mat, alpha=False)
            return Image.frombytes('RGB', (pix.width, pix.height), pix.samples)

        full = raster()
        full.save(folder / 'template.png')
        W, H = full.size

        slot = None
        best = 0
        for info in page.get_image_info():
            x0, y0, x1, y1 = info['bbox']
            area = (x1 - x0) * (y1 - y0)
            frac = area / float(rect.width * rect.height)
            if 0.04 <= frac <= 0.85 and area > best:
                best = area
                x0, y0 = max(x0, 0), max(y0, 0)
                x1, y1 = min(x1, rect.width), min(y1, rect.height)
                w, h = int((x1 - x0) * zoom), int((y1 - y0) * zoom)
                slot = {'x': int(x0 * zoom), 'y': int(y0 * zoom), 'w': w, 'h': h,
                        'shape': 'rounded', 'radius': int(min(w, h) * 0.05),
                        'overlay': None, 'cutout': False}

        raw = []
        for b in page.get_text('dict')['blocks']:
            if b.get('type') != 0:
                continue
            for ln in b['lines']:
                spans = [s for s in ln['spans'] if s['text'].strip()]
                if not spans:
                    continue
                main = max(spans, key=lambda s: len(s['text']))
                x0, y0, x1, y1 = ln['bbox']
                raw.append({'text': ''.join(s['text'] for s in ln['spans']).strip(),
                            'box': [int(x0 * zoom), int(y0 * zoom), int(x1 * zoom), int(y1 * zoom)],
                            'size': main['size'] * zoom, 'font_name': main['font'],
                            'flags': main['flags'], 'color': _rgb(main['color'])})
        if not raw:
            raise ValueError('No selectable text found in this file (text may be outlines). Export with text kept as text, or upload a PNG.')
        raw.sort(key=lambda l: (l['box'][1], l['box'][0]))

        for L in raw:
            page.add_redact_annot(fitz.Rect(*[v / zoom for v in L['box']]), fill=False)
        try:
            page.apply_redactions(images=0, graphics=0)
        except TypeError:
            page.apply_redactions(images=0)
        raster().save(folder / 'clean.png')
    finally:
        doc.close()

    lines = []
    for i, L in enumerate(raw):
        bh = max(L['box'][3] - L['box'][1], 1)
        cx = (L['box'][0] + L['box'][2]) / 2.0
        lines.append({'i': i, 'text': L['text'], 'box': L['box'], 'field': None,
                      'font': _pick_font(L['font_name'], L['flags']),
                      'scale': round(max(0.3, min(1.2, L['size'] / bh)), 2),
                      'color': L['color'],
                      'align': 'center' if abs(cx - W / 2.0) < 0.06 * W else 'left'})
    labels = label_lines(lines, W, H, slot)
    for L in lines:
        L['field'] = labels.get(L['i'])

    cfg = {'template': 'template.png', 'size': [W, H], 'photo': slot, 'lines': lines,
           'background': 'clean.png', 'bg_clean': True}
    spec = {'mode': 'reference', 'ref_dir': ref_id, 'canvas': {'w': W, 'h': H, 'bg': '#ffffff'},
            'accent': '#fbbf24', 'layers': [], 'cfg': cfg}
    return Template.objects.create(slug='import-' + ref_id, name=name, spec=spec)


def import_document(upload, name):
    ext = Path(upload.name).suffix.lower()
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / ('upload' + ext)
        with open(src, 'wb') as fh:
            for chunk in upload.chunks():
                fh.write(chunk)
        return import_pdf(_to_pdf(src, d), name)
