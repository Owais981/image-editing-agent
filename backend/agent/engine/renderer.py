import html
import os
import re
import shutil
import sys
import tempfile
from io import BytesIO
from pathlib import Path

from django.conf import settings
from PIL import Image
from playwright.sync_api import sync_playwright

FONT_DIR = Path(settings.BASE_DIR) / 'assets' / 'fonts'

FIT_JS = """() => {
  document.querySelectorAll('[data-fit]').forEach(el => {
    const min = parseFloat(el.dataset.min);
    let s = parseFloat(getComputedStyle(el).fontSize);
    while (el.scrollWidth > el.clientWidth && s > min) { s -= 2; el.style.fontSize = s + 'px'; }
  });
}"""


def _fill(text, fields):
    return re.sub(r'[{][{]([A-Za-z_]+)[}][}]', lambda m: str(fields.get(m.group(1), '')), text)


def build_html(spec, plan, theme, photo_path, logo_path):
    c = spec['canvas']
    css = []
    for f in FONT_DIR.glob('*.ttf'):
        css.append("@font-face{font-family:'%s';src:url('%s');}" % (f.stem, f.as_uri()))
    body = []
    if c.get('bg_image'):
        bgp = Path(settings.MEDIA_ROOT) / 'template_bg' / Path(c['bg_image']).name
        if bgp.exists():
            body.append('<img src="%s" style="position:absolute;left:0;top:0;width:%spx;height:%spx;">'
                        % (bgp.resolve().as_uri(), c['w'], c['h']))
    for L in spec['layers']:
        t = L['type']
        if t == 'text':
            text = _fill(L['text'], plan['fields']).strip()
            if not text:
                continue
            size = L.get('size', 32) * plan.get('scales', {}).get(L.get('id'), 1.0)
            width = L.get('max_w', 900)
            align = L.get('align', 'left')
            left = L['x'] - width / 2 if align == 'center' else L['x']
            wrap = L.get('wrap', False)
            color = theme.get(L.get('color', 'text'), L.get('color', 'text'))
            style = ('position:absolute;left:%spx;top:%spx;width:%spx;text-align:%s;font-family:%s;'
                     'font-size:%spx;color:%s;white-space:%s;overflow:hidden;line-height:1.25;'
                     % (left, L['y'], width, align, L.get('font', 'sans-serif'), size, color,
                        'normal' if wrap else 'nowrap'))
            fit = '' if wrap else ' data-fit="1" data-min="%s"' % L.get('min_size', 24)
            body.append('<div%s style="%s">%s</div>' % (fit, style, html.escape(text)))
        elif t == 'image_slot':
            radius = '50%' if L.get('shape') == 'circle' else '%spx' % L.get('radius', 0)
            border = theme.get(L.get('border', 'accent'), L.get('border', 'accent'))
            body.append('<img src="%s" style="position:absolute;left:%spx;top:%spx;width:%spx;height:%spx;'
                        'object-fit:cover;border-radius:%s;border:%spx solid %s;box-sizing:border-box;">'
                        % (photo_path.as_uri(), L['x'], L['y'], L['w'], L['h'], radius,
                           L.get('border_w', 8), border))
        elif t == 'shape':
            fill = theme.get(L.get('fill', 'accent'), L.get('fill', 'accent'))
            body.append('<div style="position:absolute;left:%spx;top:%spx;width:%spx;height:%spx;'
                        'background:%s;border-radius:%spx;opacity:%s;"></div>'
                        % (L['x'], L['y'], L['w'], L['h'], fill, L.get('radius', 0), L.get('opacity', 1)))
        elif t == 'logo' and logo_path.exists():
            body.append('<img src="%s" style="position:absolute;left:%spx;top:%spx;width:%spx;">'
                        % (logo_path.as_uri(), L['x'], L['y'], L['w']))
    return ('<!doctype html><html><head><meta charset="utf-8"><style>%s body{margin:0}'
            '#c{position:relative;width:%spx;height:%spx;background:%s;overflow:hidden}</style></head>'
            '<body><div id="c">%s</div></body></html>'
            % (''.join(css), c['w'], c['h'], theme['bg'], ''.join(body)))


def _launch(p):
    """Start Chromium. Falls back to a system Chrome if Playwright's own Chromium is missing."""
    args = ['--no-sandbox'] if sys.platform.startswith('linux') else []
    try:
        return p.chromium.launch(args=args)
    except Exception:
        exe = os.environ.get('CHROME_PATH') or next(
            (shutil.which(n) for n in ('google-chrome', 'chromium', 'chromium-browser') if shutil.which(n)), None)
        if not exe:
            raise
        return p.chromium.launch(executable_path=exe, args=args)


def render_png(html_text, w, h, out_path, scale=2):
    """Render at 2x, then downscale: edges come out smooth."""
    with tempfile.TemporaryDirectory() as d:
        page_file = Path(d) / 'index.html'
        page_file.write_text(html_text, encoding='utf-8')
        with sync_playwright() as p:
            browser = _launch(p)
            page = browser.new_page(viewport={'width': w, 'height': h}, device_scale_factor=scale)
            page.goto(page_file.as_uri())
            page.wait_for_load_state('load')
            page.evaluate('document.fonts.ready.then(() => true)')
            page.evaluate(FIT_JS)
            png = page.screenshot(type='png')
            browser.close()
    img = Image.open(BytesIO(png)).convert('RGB').resize((w, h), Image.LANCZOS)
    img.save(out_path, 'PNG')
