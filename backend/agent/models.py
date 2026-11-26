from django.db import models


class Template(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=120)
    spec = models.JSONField()
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class Job(models.Model):
    STATUS = [('processing', 'processing'), ('done', 'done'), ('failed', 'failed')]
    template = models.ForeignKey(Template, on_delete=models.PROTECT)
    photo = models.ImageField(upload_to='uploads/')
    inputs = models.JSONField(default=dict, blank=True)
    instruction = models.TextField(blank=True)
    plan = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=12, choices=STATUS, default='processing')
    result = models.ImageField(upload_to='outputs/', blank=True, null=True)
    quality = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
