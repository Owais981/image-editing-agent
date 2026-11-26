from pathlib import Path

from django.conf import settings
from django.core.files import File

from .analysis import blur_score, detect_face, load_image
from .bgremove import replace_background
from .imaging import smart_crop
from .quality import auto_text_color, contrast
from .renderer import build_html, render_png

SCALE = 2


def run_job(job):
    spec, plan = job.template.spec, job.plan
    if spec.get('mode') == 'reference':
        from .reference_job import run_reference_job
        return run_reference_job(job)
    warnings = []

    img = load_image(job.photo.path)
    if min(img.size) < 500:
        warnings.append('Photo resolution is low (under 500px).')

    face = detect_face(img)
    if not face:
        warnings.append('No face detected, used centre crop.')

    if plan.get('remove_bg'):
        img = replace_background(img, plan['bg'])
        face = detect_face(img) or face

    slot = next(layer for layer in spec['layers'] if layer['type'] == 'image_slot')
    crop = smart_crop(img, face, slot['w'] * SCALE, slot['h'] * SCALE)
    sharp = blur_score(crop)
    if sharp < 100:
        warnings.append('Photo is slightly blurry (score %.0f).' % sharp)

    tmp_dir = Path(settings.MEDIA_ROOT) / 'tmp'
    tmp_dir.mkdir(parents=True, exist_ok=True)
    crop_path = tmp_dir / ('crop_%s.png' % job.pk)
    crop.save(crop_path, 'PNG')

    theme = {'bg': plan['bg'], 'accent': plan['accent'], 'text': auto_text_color(plan['bg'])}
    logo_path = Path(settings.BASE_DIR) / 'assets' / 'logo.png'
    html_text = build_html(spec, plan, theme, crop_path.resolve(), logo_path.resolve())

    out_path = tmp_dir / ('out_%s.png' % job.pk)
    render_png(html_text, spec['canvas']['w'], spec['canvas']['h'], out_path, scale=SCALE)

    if job.result:
        job.result.delete(save=False)
    with open(out_path, 'rb') as f:
        job.result.save('job_%s.png' % job.pk, File(f), save=False)

    job.quality = {
        'face_found': bool(face),
        'blur_score': round(sharp, 1),
        'text_contrast': round(contrast(theme['text'], plan['bg']), 2),
        'warnings': warnings,
    }
