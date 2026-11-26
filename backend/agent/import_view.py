from pathlib import Path

from PIL import Image, ImageOps
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .engine.autotemplate import create_from_image
from .engine.importers import import_document
from .serializers import TemplateSerializer

IMAGE_EXT = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')
DOC_EXT = ('.pdf', '.pptx', '.ppt', '.odp')


class TemplateFromImageView(APIView):
    """File type router: picks the importer from the file extension."""
    parser_classes = [MultiPartParser]

    def post(self, request):
        f = request.FILES.get('image') or request.FILES.get('file')
        if not f:
            return Response({'error': 'file missing'}, status=400)
        ext = Path(f.name).suffix.lower()
        name = request.data.get('name') or Path(f.name).stem
        try:
            if ext in IMAGE_EXT:
                img = ImageOps.exif_transpose(Image.open(f)).convert('RGB')
                t = create_from_image(img, name)
            elif ext in DOC_EXT:
                t = import_document(f, name)
            else:
                return Response({'error': 'Unsupported file type %s. Use PNG, JPG, PDF or PPTX.' % ext}, status=400)
        except Exception as exc:
            return Response({'error': str(exc)}, status=400)
        return Response(TemplateSerializer(t).data, status=201)
