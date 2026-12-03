import json
import tempfile
from pathlib import Path

from django.conf import settings
from django.http import FileResponse
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .engine.prompt import parse_prompt
from .engine.quick import quick_edit


def _save(upload, folder, name):
    p = Path(folder) / name
    with open(p, 'wb') as fh:
        for chunk in upload.chunks():
            fh.write(chunk)
    return p


class QuickEditView(APIView):
    """POST multipart: design (image, required), photo (image, optional), prompt (text),
    fields (JSON, optional: title/name/role/message/month), response=image to get the PNG directly."""
    parser_classes = [MultiPartParser]

    def post(self, request):
        design = request.FILES.get('design')
        if not design:
            return Response({'error': 'design image missing'}, status=400)
        fields = parse_prompt(request.data.get('prompt', ''))
        try:
            extra = json.loads(request.data.get('fields') or '{}')
            fields.update({k: v for k, v in extra.items() if v})
        except ValueError:
            return Response({'error': 'fields must be valid JSON'}, status=400)
        try:
            with tempfile.TemporaryDirectory() as d:
                dpath = _save(design, d, 'design' + (Path(design.name).suffix or '.png'))
                photo = request.FILES.get('photo')
                ppath = _save(photo, d, 'photo' + (Path(photo.name).suffix or '.jpg')) if photo else None
                out, info = quick_edit(dpath, ppath, fields, Path(settings.MEDIA_ROOT) / 'quick')
        except Exception as exc:
            return Response({'error': str(exc)}, status=400)
        if request.data.get('response') == 'image':
            return FileResponse(open(out, 'rb'), content_type='image/png')
        url = request.build_absolute_uri('%squick/%s/result.png' % (settings.MEDIA_URL, info['id']))
        return Response({'url': url, 'fields': fields, 'warnings': info['warnings'],
                         'applied': info['applied'], 'detected': info['detected']})
