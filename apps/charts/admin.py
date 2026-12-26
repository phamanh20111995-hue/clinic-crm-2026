from django.contrib import admin

from .models import (
    ChartCondition, ChartMapSetting, ChartMarker, ChartMedia, ChartNotePreset, ChartQuickTemplate, ChartRevision,
    ChartServiceRule, ChartStroke, TreatmentChart,
)


@admin.register(ChartMapSetting)
class ChartMapSettingAdmin(admin.ModelAdmin):
    list_display = ('map', 'is_active', 'billing', 'merge_sides', 'merge_front_back')
    list_editable = ('is_active', 'billing', 'merge_sides', 'merge_front_back')


@admin.register(ChartServiceRule)
class ChartServiceRuleAdmin(admin.ModelAdmin):
    list_display = ('service', 'billing')
    list_editable = ('billing',)
    list_select_related = ('service',)
    search_fields = ('service__name',)


@admin.register(ChartCondition)
class ChartConditionAdmin(admin.ModelAdmin):
    list_display = ('name', 'group', 'code', 'color', 'pattern', 'order', 'is_active')
    list_filter = ('group', 'is_active')
    list_editable = ('order', 'is_active')
    search_fields = ('name', 'code')


@admin.register(ChartQuickTemplate)
class ChartQuickTemplateAdmin(admin.ModelAdmin):
    list_display = ('condition', 'group', 'state', 'severity', 'order', 'is_active')
    list_filter = ('group', 'state', 'is_active')
    list_select_related = ('condition',)


@admin.register(ChartNotePreset)
class ChartNotePresetAdmin(admin.ModelAdmin):
    list_display = ('text', 'order', 'is_active')
    list_editable = ('order', 'is_active')


class ChartMarkerInline(admin.TabularInline):
    model = ChartMarker
    extra = 0
    raw_id_fields = ('condition', 'service', 'created_by')


@admin.register(TreatmentChart)
class TreatmentChartAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'chart_date', 'clinic', 'version', 'updated_by', 'updated_at', 'is_deleted')
    list_filter = ('is_deleted', 'clinic', 'chart_date')
    list_select_related = ('customer', 'clinic', 'updated_by')
    search_fields = ('customer__full_name', 'customer__phone')
    raw_id_fields = ('customer', 'appointment', 'created_by', 'updated_by')
    readonly_fields = ('version', 'created_at', 'updated_at')
    date_hierarchy = 'chart_date'
    inlines = [ChartMarkerInline]


@admin.register(ChartMarker)
class ChartMarkerAdmin(admin.ModelAdmin):
    list_display = ('id', 'chart', 'map', 'zone_name', 'item_name', 'state', 'unit_price')
    list_filter = ('map', 'kind', 'state')
    list_select_related = ('chart__customer',)
    search_fields = ('item_name', 'zone_name', 'chart__customer__full_name')
    raw_id_fields = ('chart', 'condition', 'service', 'created_by')


@admin.register(ChartStroke)
class ChartStrokeAdmin(admin.ModelAdmin):
    list_display = ('id', 'chart', 'map', 'side', 'color', 'created_at')
    list_filter = ('map',)
    list_select_related = ('chart__customer',)
    raw_id_fields = ('chart', 'created_by')


@admin.register(ChartMedia)
class ChartMediaAdmin(admin.ModelAdmin):
    list_display = ('id', 'chart', 'map', 'zone_name', 'media_type', 'uploaded_by', 'uploaded_at')
    list_filter = ('map', 'media_type')
    list_select_related = ('chart__customer', 'uploaded_by')
    raw_id_fields = ('chart', 'uploaded_by')


@admin.register(ChartRevision)
class ChartRevisionAdmin(admin.ModelAdmin):
    list_display = ('id', 'chart', 'version', 'saved_by', 'saved_at')
    list_select_related = ('chart__customer', 'saved_by')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
