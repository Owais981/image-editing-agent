import colorsys

from .analysis import dominant_colors
from .quality import auto_text_color, contrast


def _sv(hex_color):
    h = hex_color.lstrip('#')
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    _, s, v = colorsys.rgb_to_hsv(r, g, b)
    return s, v


def reference_theme(img):
    """Suggest a background and accent colour from a reference image."""
    cols = dominant_colors(img.convert('RGB'), k=6)
    bg = cols[0]
    accent = max(cols[1:], key=lambda c: _sv(c)[0] * _sv(c)[1])
    if contrast(accent, bg) < 3:
        accent = '#fbbf24' if contrast('#fbbf24', bg) >= 3 else auto_text_color(bg)
    return {'bg': bg, 'accent': accent, 'colors': cols, 'text': auto_text_color(bg)}
