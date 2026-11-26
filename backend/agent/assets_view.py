import uuid
from pathlib import Path

from django.conf import settings
from PIL import Image, ImageOps
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView


class TemplateAssetView(APIView):
    """Upload your own design (PNG/JPG) to use as a template background."""
    parser_classes = [MultiPartParser]

    def post(self, request):
        f = request.FILES.get('image')
        if not f:
            return Response({'error': 'image missing'}, status=400)
        try:
            img = ImageOps.exif_transpose(Image.open(f)).convert('RGB')
        except Exception:
            return Response({'error': 'Could not read the image'}, status=400)
        img.thumbnail((1920, 1920))
        folder = Path(settings.MEDIA_ROOT) / 'template_bg'
        folder.mkdir(parents=True, exist_ok=True)
        name = uuid.uuid4().hex[:10] + '.png'
        img.save(folder / name, 'PNG')
        url = request.build_absolute_uri(settings.MEDIA_URL + 'template_bg/' + name)
        return Response({'file': name, 'url': url, 'w': img.width, 'h': img.height})
