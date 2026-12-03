import uuid
from pathlib import Path

from django.conf import settings

from .reference_build import build_reference
from ..models import Template


def create_from_image(img, name):
    ref_id = uuid.uuid4().hex[:10]
    cfg = build_reference(img, Path(settings.MEDIA_ROOT) / 'refs' / ref_id)
    W, H = cfg['size']
    spec = {'mode': 'reference', 'ref_dir': ref_id, 'canvas': {'w': W, 'h': H, 'bg': '#ffffff'},
            'accent': '#fbbf24', 'layers': [], 'cfg': cfg}
    return Template.objects.create(slug='import-' + ref_id, name=name, spec=spec)
