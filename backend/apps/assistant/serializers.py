from rest_framework import serializers

from apps.assistant.contract import MAX_MESSAGE_LENGTH


class PreviewRequestSerializer(serializers.Serializer):
    message = serializers.CharField(max_length=MAX_MESSAGE_LENGTH, allow_blank=False, trim_whitespace=True)
