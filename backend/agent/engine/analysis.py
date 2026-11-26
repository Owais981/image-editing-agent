import cv2
import numpy as np
from PIL import Image, ImageOps
from sklearn.cluster import KMeans

_CASCADE = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')


def load_image(path):
    img = Image.open(path)
    img = ImageOps.exif_transpose(img)
    return img.convert('RGB')


def detect_face(img):
    gray = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2GRAY)
    faces = _CASCADE.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))
    if len(faces) == 0:
        return None
    x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
    return int(x), int(y), int(w), int(h)


def dominant_colors(img, k=3):
    data = np.array(img.resize((100, 100))).reshape(-1, 3)
    km = KMeans(n_clusters=k, n_init=10, random_state=0).fit(data)
    order = np.bincount(km.labels_, minlength=k).argsort()[::-1]
    return ['#%02x%02x%02x' % tuple(int(v) for v in km.cluster_centers_[i]) for i in order]


def blur_score(img):
    gray = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())
