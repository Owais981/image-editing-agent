import uuid

from django.utils.text import slugify
from rest_framework import serializers

from .models import Job, Template


class TemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Template
        fields = ['id', 'slug', 'name', 'spec']
        extra_kwargs = {'slug': {'required': False}}

    def validate_spec(self, value):
        if not isinstance(value, dict) or 'canvas' not in value or not isinstance(value.get('layers'), list):
            raise serializers.ValidationError('spec needs canvas and layers')
        return value

    def create(self, validated_data):
        if not validated_data.get('slug'):
            validated_data['slug'] = '%s-%s' % (slugify(validated_data['name']) or 'template', uuid.uuid4().hex[:6])
        return super().create(validated_data)


class JobSerializer(serializers.ModelSerializer):
    class Meta:
        model = Job
        fields = ['id', 'template', 'photo', 'inputs', 'instruction', 'plan',
                  'status', 'result', 'quality', 'created_at']
        read_only_fields = ['plan', 'status', 'result', 'quality', 'created_at']
