from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasModulePermission
from apps.assistant.contract import STATUS_NOT_CONFIGURED
from apps.assistant.permissions import IsAdminRole
from apps.assistant.serializers import PreviewRequestSerializer


class AssistantPreviewView(APIView):
    """
    POST /api/v1/assistant/preview/  {"message": "..."}

    Stage 2.1 (skeleton): enforces Admin-only access and validates the
    request, then reports that the assistant is not enabled yet. It reads and
    writes nothing. Later stages add the read-only planner and the AI provider
    behind this same endpoint without changing who may call it.

    Two independent gates, both must pass: IsAdminRole (hard-coded Admin or
    superuser) and HasModulePermission for the `ai_assistant` module (seeded
    for Admin only).
    """

    permission_classes = [IsAdminRole, HasModulePermission]
    module_key = "ai_assistant"
    required_action = "view"

    def post(self, request):
        serializer = PreviewRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(
            {"status": STATUS_NOT_CONFIGURED, "detail": "The AI assistant is not enabled yet."},
        )
