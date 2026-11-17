from rest_framework import serializers
from .models import IssueReport


class IssueReportSerializer(serializers.ModelSerializer):
    reporter_name = serializers.CharField(source='reporter.display_name', read_only=True, default=None)
    reporter_role = serializers.CharField(source='reporter.get_role_display', read_only=True, default=None)
    handler_name = serializers.CharField(source='handler.display_name', read_only=True, default=None)
    type_display = serializers.CharField(source='get_type_display', read_only=True)
    severity_display = serializers.CharField(source='get_severity_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = IssueReport
        fields = [
            'id', 'type', 'type_display', 'severity', 'severity_display',
            'status', 'status_display', 'description', 'context',
            'reporter', 'reporter_name', 'reporter_role',
            'handler', 'handler_name', 'resolution_note',
            'created_at', 'updated_at',
        ]
        read_only_fields = [
            'reporter', 'created_at', 'updated_at',
            'reporter_name', 'reporter_role', 'handler_name',
            'type_display', 'severity_display', 'status_display',
        ]
