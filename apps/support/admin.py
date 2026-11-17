from django.contrib import admin
from .models import IssueReport


@admin.register(IssueReport)
class IssueReportAdmin(admin.ModelAdmin):
    list_display = ('id', 'type', 'severity', 'status', 'short_desc', 'reporter', 'handler', 'created_at')
    list_filter = ('status', 'type', 'severity', 'created_at')
    search_fields = ('description', 'reporter__email', 'resolution_note')
    readonly_fields = ('reporter', 'context', 'created_at', 'updated_at')
    list_editable = ('status',)
    date_hierarchy = 'created_at'

    @admin.display(description='Mô tả')
    def short_desc(self, obj):
        return (obj.description or '')[:60]
