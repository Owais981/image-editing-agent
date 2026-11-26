def _lin(c):
    c = c / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_color):
    h = hex_color.lstrip('#')
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast(c1, c2):
    a, b = sorted([luminance(c1), luminance(c2)], reverse=True)
    return (a + 0.05) / (b + 0.05)


def auto_text_color(bg_hex):
    """White text on dark backgrounds, dark text on light backgrounds."""
    return '#ffffff' if contrast('#ffffff', bg_hex) >= contrast('#111827', bg_hex) else '#111827'
