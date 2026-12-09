from django.urls import path

from apps.assistant.views import AssistantPreviewView

urlpatterns = [
    path("preview/", AssistantPreviewView.as_view(), name="assistant-preview"),
]
