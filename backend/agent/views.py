import re

from io import BytesIO

from django.http import FileResponse
from PIL import Image, ImageOps
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .engine.palette import reference_theme
from .engine.pipeline import run_job
from .engine.planner import make_plan, revise_plan
from .models import Job, Template
from .serializers import JobSerializer, TemplateSerializer

HEX = re.compile(r'^#[0-9a-fA-F]{6}$')


def apply_colors(plan, data):
    for key in ('bg', 'accent'):
        value = data.get(key)
        if value and HEX.match(value):
            plan[key] = value
    return plan


class TemplateViewSet(viewsets.ModelViewSet):
    queryset = Template.objects.filter(is_active=True).order_by('id')
    serializer_class = TemplateSerializer

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save()


class JobViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                 mixins.ListModelMixin, viewsets.GenericViewSet):
    queryset = Job.objects.all().order_by('-id')
    serializer_class = JobSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def _process(self, job):
        try:
            run_job(job)
            job.status = 'done'
        except Exception as exc:
            job.status = 'failed'
            job.quality = {'error': str(exc)}
        job.save()

    def perform_create(self, serializer):
        job = serializer.save()
        job.plan = make_plan(job.template.spec, job.inputs, job.instruction)
        apply_colors(job.plan, self.request.data)
        self._process(job)
        serializer.instance = job

    @action(detail=True, methods=['post'])
    def revise(self, request, pk=None):
        job = self.get_object()
        job.plan = revise_plan(job.plan, request.data.get('instruction', ''))
        apply_colors(job.plan, request.data)
        job.status = 'processing'
        self._process(job)
        return Response(self.get_serializer(job).data)

    @action(detail=True, methods=['get'])
    def download(self, request, pk=None):
        job = self.get_object()
        fmt = request.query_params.get('fmt', 'png').lower()
        kinds = {'png': 'PNG', 'jpg': 'JPEG', 'jpeg': 'JPEG', 'webp': 'WEBP', 'pdf': 'PDF'}
        kind = kinds.get(fmt, 'PNG')
        ext = 'jpg' if kind == 'JPEG' else kind.lower()
        img = Image.open(job.result.path).convert('RGB')
        buf = BytesIO()
        opts = {'quality': 95} if kind in ('JPEG', 'WEBP') else {}
        if kind == 'PDF':
            opts = {'resolution': 150.0}
        img.save(buf, kind, **opts)
        buf.seek(0)
        return FileResponse(buf, as_attachment=True, filename='post_%s.%s' % (job.pk, ext))


class PaletteView(APIView):
    parser_classes = [MultiPartParser]

    def post(self, request):
        f = request.FILES.get('image')
        if not f:
            return Response({'error': 'image missing'}, status=400)
        try:
            img = ImageOps.exif_transpose(Image.open(f)).convert('RGB')
        except Exception:
            return Response({'error': 'Could not read the image'}, status=400)
        return Response(reference_theme(img))
