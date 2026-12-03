import os, json, django
os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings'
django.setup()
from pathlib import Path
from django.conf import settings
from agent.models import Template
from agent.engine import reference as R, person

t = Template.objects.filter(name='refrance image').order_by('id').last()
d = Path(settings.MEDIA_ROOT) / 'refs' / t.spec['ref_dir']
print('template id', t.id, 'folder', d)
cfg = json.loads((d / 'spec.json').read_text(encoding='utf-8'))
print('photo', cfg['photo'])
print('ensure ->', person.ensure(d))
photo = Path(settings.MEDIA_ROOT) / 'uploads' / '1767112625263.png'
out = Path(os.environ['USERPROFILE']) / 'Desktop' / 'test_out.png'
fields = {'title': 'EMPLOYEE OF THE YEAR', 'name': 'Owais Abdul Khaliq', 'role': 'AI ENGINEER',
          'message': 'I am truly honored to be considered for Employee of the Year.'}
print(R.render(d / 'spec.json', photo, fields, out))
