from PIL import Image

_session = None


def replace_background(img, bg_hex):
    """Remove the photo background with rembg and put a solid colour behind the person."""
    global _session
    from rembg import new_session, remove
    if _session is None:
        _session = new_session('u2net')
    cut = remove(
        img,
        session=_session,
        alpha_matting=True,
        alpha_matting_foreground_threshold=240,
        alpha_matting_background_threshold=10,
        alpha_matting_erode_size=10,
    ).convert('RGBA')
    bg = Image.new('RGBA', cut.size, bg_hex)
    bg.alpha_composite(cut)
    return bg.convert('RGB')
