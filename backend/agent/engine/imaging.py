from PIL import Image


def smart_crop(img, face, w, h, padding=0.9):
    """Crop the photo to the slot's aspect ratio, keeping the face centred."""
    W, H = img.size
    aspect = w / h
    if face:
        x, y, fw, fh = face
        cx, cy = x + fw / 2, y + fh * 0.65
        ch = fh * (1 + padding * 2)
    else:
        cx, cy, ch = W / 2, H / 2, H
    cw = ch * aspect
    if cw > W:
        cw = W
        ch = cw / aspect
    if ch > H:
        ch = H
        cw = ch * aspect
    left = min(max(cx - cw / 2, 0), W - cw)
    top = min(max(cy - ch / 2, 0), H - ch)
    box = (round(left), round(top), round(left + cw), round(top + ch))
    return img.crop(box).resize((w, h), Image.LANCZOS)
