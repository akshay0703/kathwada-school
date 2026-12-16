import json

from rest_framework import serializers

from apps.assistant.contract import MAX_INTENT_JSON_LENGTH, MAX_MESSAGE_LENGTH


class PreviewRequestSerializer(serializers.Serializer):
    message = serializers.CharField(max_length=MAX_MESSAGE_LENGTH, allow_blank=False, trim_whitespace=True)
    # Structured request for the read-only planner. Until the AI provider
    # exists (Stage 2.3) this is how a request reaches the planner; later the
    # server will derive it from `message`. Safe either way: the planner is
    # read-only and this endpoint is Admin-only.
    intent = serializers.DictField(required=False)

    def validate_intent(self, value):
        if len(json.dumps(value, default=str)) > MAX_INTENT_JSON_LENGTH:
            raise serializers.ValidationError("The request is too large.")
        return value
