from django.urls import path
from rest_framework.routers import DefaultRouter

from .assets_view import TemplateAssetView
from .import_view import TemplateFromImageView
from .quick_view import QuickEditView
from .views import JobViewSet, PaletteView, TemplateViewSet

router = DefaultRouter()
router.register('templates', TemplateViewSet, basename='template')
router.register('jobs', JobViewSet, basename='job')

urlpatterns = [
    path('quick-edit/', QuickEditView.as_view()),
    path('templates/from-image/', TemplateFromImageView.as_view()),
    path('palette/', PaletteView.as_view()),
    path('template-assets/', TemplateAssetView.as_view()),
] + router.urls
