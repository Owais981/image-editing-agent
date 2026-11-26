import json
from pathlib import Path

from django.core.management.base import BaseCommand

from agent.models import Template


class Command(BaseCommand):
    help = 'Loads templates from the templates_json folder into the database'

    def handle(self, *args, **options):
        folder = Path(__file__).resolve().parents[2] / 'templates_json'
        for f in sorted(folder.glob('*.json')):
            spec = json.loads(f.read_text(encoding='utf-8-sig'))
            obj, created = Template.objects.update_or_create(
                slug=spec['slug'], defaults={'name': spec['name'], 'spec': spec})
            self.stdout.write('%s %s' % ('created' if created else 'updated', obj.slug))
