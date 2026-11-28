import json
from pathlib import Path

from django.conf import settings
from django.core.files import File

from . import reference as R


def run_reference_job(job):
    spec, plan = job.template.spec, job.plan
    folder = Path(settings.MEDIA_ROOT) / 'refs' / spec['ref_dir']
    spec_file = folder / 'spec.json'
    spec_file.write_text(json.dumps(spec['cfg'], ensure_ascii=False), encoding='utf-8')
    f = plan.get('fields', {})
    mapped = {'title': f.get('title'), 'name': f.get('name'),
              'role': f.get('designation') or f.get('role'), 'message': f.get('message'), 'month': f.get('month')}
    mapped = {k: v for k, v in mapped.items() if v}
    tmp = Path(settings.MEDIA_ROOT) / 'tmp'
    tmp.mkdir(parents=True, exist_ok=True)
    out = tmp / ('out_%s.png' % job.pk)
    info = R.render(spec_file, job.photo.path, mapped, out)
    if job.result:
        job.result.delete(save=False)
    with open(out, 'rb') as fh:
        job.result.save('job_%s.png' % job.pk, File(fh), save=False)
    job.quality = {'mode': 'reference', 'face_found': info.get('face_found'),
                   'warnings': info.get('warnings', [])}
