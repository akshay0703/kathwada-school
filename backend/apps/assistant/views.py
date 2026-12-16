from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasModulePermission
from apps.assistant.contract import STATUS_NOT_CONFIGURED
from apps.assistant.permissions import IsAdminRole
from apps.assistant.planner import plan
from apps.assistant.serializers import PreviewRequestSerializer


class AssistantPreviewView(APIView):
    """
    POST /api/v1/assistant/preview/  {"message": "..."}

    Admin-only. Validates the request. With a structured `intent` it returns a
    read-only preview from the planner (Stage 2.2); with only a `message` it
    reports that the AI is not enabled yet (the provider arrives in Stage 2.3).
    It never writes. Later stages add the read-only planner and the AI provider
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
        intent = serializer.validated_data.get("intent")
        if intent is not None:
            # Stage 2.2: read-only planner. Builds a preview only; writes nothing.
            return Response(plan(intent))
        return Response(
            {"status": STATUS_NOT_CONFIGURED, "detail": "The AI assistant is not enabled yet."},
        )
