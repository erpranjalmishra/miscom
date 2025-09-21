"""
Django admin configuration for the Misinformation Detection Platform
"""

from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse
from django.utils.safestring import mark_safe
import json

from .models import (
    ContentSource, ContentAnalysis, FactCheck, UserProfile, 
    AnalysisReport, UserFeedback, AnalysisTag, ContentAnalysisTag
)


@admin.register(ContentSource)
class ContentSourceAdmin(admin.ModelAdmin):
    list_display = ['name', 'domain', 'source_type', 'credibility_rating', 'credibility_score', 'last_updated']
    list_filter = ['source_type', 'credibility_rating', 'created_at']
    search_fields = ['name', 'domain', 'description']
    readonly_fields = ['created_at', 'last_updated']
    ordering = ['-credibility_score', 'name']
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('name', 'domain', 'source_type', 'description')
        }),
        ('Credibility Assessment', {
            'fields': ('credibility_rating', 'credibility_score', 'known_biases')
        }),
        ('Metadata', {
            'fields': ('created_at', 'last_updated'),
            'classes': ('collapse',)
        })
    )


class FactCheckInline(admin.TabularInline):
    model = FactCheck
    extra = 0
    readonly_fields = ['created_at']
    fields = ['claim_text', 'verdict', 'accuracy_score', 'explanation']


@admin.register(ContentAnalysis)
class ContentAnalysisAdmin(admin.ModelAdmin):
    list_display = [
        'id_short', 'user', 'content_preview_short', 'content_type', 
        'risk_level_colored', 'credibility_score', 'confidence_level', 'analysis_date'
    ]
    list_filter = [
        'risk_level', 'content_type', 'is_public', 'is_flagged_for_review', 
        'analysis_date', 'ai_model_version'
    ]
    search_fields = ['original_content', 'user__username', 'fact_check_summary']
    readonly_fields = ['id', 'analysis_date', 'updated_at', 'raw_ai_response_pretty']
    date_hierarchy = 'analysis_date'
    inlines = [FactCheckInline]
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('id', 'user', 'content_type', 'source_url', 'source')
        }),
        ('Content', {
            'fields': ('original_content',),
            'classes': ('wide',)
        }),
        ('Analysis Results', {
            'fields': (
                'credibility_score', 'risk_level', 'confidence_level',
                'fact_check_summary'
            )
        }),
        ('Detailed Analysis', {
            'fields': (
                'misinformation_flags', 'bias_analysis', 
                'source_quality_indicators', 'recommendations'
            ),
            'classes': ('collapse',)
        }),
        ('AI Data', {
            'fields': ('ai_model_version', 'raw_ai_response_pretty'),
            'classes': ('collapse',)
        }),
        ('Metadata', {
            'fields': ('analysis_date', 'updated_at', 'is_public', 'is_flagged_for_review'),
            'classes': ('collapse',)
        })
    )
    
    actions = ['mark_as_public', 'mark_as_private', 'flag_for_review']
    
    def id_short(self, obj):
        return str(obj.id)[:8]
    id_short.short_description = 'ID'
    
    def content_preview_short(self, obj):
        return obj.content_preview[:50] + "..." if len(obj.content_preview) > 50 else obj.content_preview
    content_preview_short.short_description = 'Content Preview'
    
    def risk_level_colored(self, obj):
        colors = {
            'LOW': 'green',
            'MEDIUM': 'orange',
            'HIGH': 'red'
        }
        color = colors.get(obj.risk_level, 'black')
        return format_html(
            '<span style="color: {}; font-weight: bold;">{}</span>',
            color, obj.risk_level
        )
    risk_level_colored.short_description = 'Risk Level'
    
    def raw_ai_response_pretty(self, obj):
        if obj.raw_ai_response:
            return format_html(
                '<pre style="max-height: 300px; overflow-y: auto;">{}</pre>',
                json.dumps(obj.raw_ai_response, indent=2)
            )
        return "No response data"
    raw_ai_response_pretty.short_description = 'AI Response (JSON)'
    
    def mark_as_public(self, request, queryset):
        queryset.update(is_public=True)
        self.message_user(request, f"{queryset.count()} analyses marked as public.")
    mark_as_public.short_description = "Mark selected analyses as public"
    
    def mark_as_private(self, request, queryset):
        queryset.update(is_public=False)
        self.message_user(request, f"{queryset.count()} analyses marked as private.")
    mark_as_private.short_description = "Mark selected analyses as private"
    
    def flag_for_review(self, request, queryset):
        queryset.update(is_flagged_for_review=True)
        self.message_user(request, f"{queryset.count()} analyses flagged for review.")
    flag_for_review.short_description = "Flag selected analyses for review"


@admin.register(FactCheck)
class FactCheckAdmin(admin.ModelAdmin):
    list_display = ['claim_preview', 'verdict_colored', 'accuracy_score', 'content_analysis_link', 'created_at']
    list_filter = ['verdict', 'accuracy_score', 'created_at']
    search_fields = ['claim_text', 'explanation', 'context']
    readonly_fields = ['created_at', 'updated_at']
    date_hierarchy = 'created_at'
    
    def claim_preview(self, obj):
        return obj.claim_text[:100] + "..." if len(obj.claim_text) > 100 else obj.claim_text
    claim_preview.short_description = 'Claim'
    
    def verdict_colored(self, obj):
        colors = {
            'TRUE': 'green',
            'MOSTLY_TRUE': 'lightgreen',
            'MIXED': 'orange',
            'MOSTLY_FALSE': 'lightcoral',
            'FALSE': 'red',
            'UNVERIFIABLE': 'gray'
        }
        color = colors.get(obj.verdict, 'black')
        return format_html(
            '<span style="color: {}; font-weight: bold;">{}</span>',
            color, obj.get_verdict_display()
        )
    verdict_colored.short_description = 'Verdict'
    
    def content_analysis_link(self, obj):
        url = reverse('admin:content_analyzer_contentanalysis_change', args=[obj.content_analysis.id])
        return format_html('<a href="{}">View Analysis</a>', url)
    content_analysis_link.short_description = 'Related Analysis'


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = [
        'user', 'role', 'total_analyses', 'current_api_usage', 
        'api_usage_limit', 'is_verified', 'last_activity'
    ]
    list_filter = ['role', 'is_verified', 'email_notifications', 'last_activity']
    search_fields = ['user__username', 'user__email', 'user__first_name', 'user__last_name']
    readonly_fields = ['date_joined', 'last_activity', 'total_analyses']
    
    fieldsets = (
        ('User Information', {
            'fields': ('user', 'role', 'is_verified')
        }),
        ('Preferences', {
            'fields': ('email_notifications', 'auto_analyze_links', 'default_content_type')
        }),
        ('Usage Statistics', {
            'fields': (
                'total_analyses', 'analyses_this_month', 'accuracy_feedback_score',
                'api_usage_limit', 'current_api_usage'
            )
        }),
        ('Account Information', {
            'fields': ('date_joined', 'last_activity'),
            'classes': ('collapse',)
        })
    )
    
    actions = ['reset_monthly_usage', 'verify_users', 'increase_api_limit']
    
    def reset_monthly_usage(self, request, queryset):
        queryset.update(current_api_usage=0, analyses_this_month=0)
        self.message_user(request, f"Reset monthly usage for {queryset.count()} users.")
    reset_monthly_usage.short_description = "Reset monthly usage statistics"
    
    def verify_users(self, request, queryset):
        queryset.update(is_verified=True)
        self.message_user(request, f"Verified {queryset.count()} users.")
    verify_users.short_description = "Verify selected users"
    
    def increase_api_limit(self, request, queryset):
        for profile in queryset:
            profile.api_usage_limit += 50
            profile.save()
        self.message_user(request, f"Increased API limit for {queryset.count()} users.")
    increase_api_limit.short_description = "Increase API limit by 50"


@admin.register(AnalysisReport)
class AnalysisReportAdmin(admin.ModelAdmin):
    list_display = ['title', 'user', 'report_type', 'status', 'created_at', 'completed_at']
    list_filter = ['report_type', 'status', 'created_at']
    search_fields = ['title', 'user__username', 'detailed_findings']
    readonly_fields = ['created_at', 'completed_at']
    date_hierarchy = 'created_at'
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('title', 'user', 'report_type', 'status')
        }),
        ('Configuration', {
            'fields': ('date_range_start', 'date_range_end', 'filters'),
            'classes': ('collapse',)
        }),
        ('Results', {
            'fields': ('summary_statistics', 'detailed_findings', 'recommendations'),
            'classes': ('collapse',)
        }),
        ('Files', {
            'fields': ('pdf_report', 'csv_export'),
            'classes': ('collapse',)
        }),
        ('Metadata', {
            'fields': ('created_at', 'completed_at'),
            'classes': ('collapse',)
        })
    )


@admin.register(UserFeedback)
class UserFeedbackAdmin(admin.ModelAdmin):
    list_display = [
        'user', 'content_analysis_short', 'accuracy_rating', 'usefulness_rating', 'created_at'
    ]
    list_filter = ['accuracy_rating', 'usefulness_rating', 'created_at']
    search_fields = ['user__username', 'additional_comments']
    readonly_fields = ['created_at']
    date_hierarchy = 'created_at'
    
    def content_analysis_short(self, obj):
        return str(obj.content_analysis.id)[:8]
    content_analysis_short.short_description = 'Analysis ID'


@admin.register(AnalysisTag)
class AnalysisTagAdmin(admin.ModelAdmin):
    list_display = ['name', 'description', 'color_display', 'is_system_tag', 'created_by', 'created_at']
    list_filter = ['is_system_tag', 'created_at']
    search_fields = ['name', 'description']
    readonly_fields = ['created_at']
    
    def color_display(self, obj):
        return format_html(
            '<span style="background-color: {}; padding: 5px; border-radius: 3px; color: white;">{}</span>',
            obj.color, obj.color
        )
    color_display.short_description = 'Color'


@admin.register(ContentAnalysisTag)
class ContentAnalysisTagAdmin(admin.ModelAdmin):
    list_display = ['content_analysis', 'tag', 'added_by', 'added_at']
    list_filter = ['tag', 'added_at']
    search_fields = ['content_analysis__id', 'tag__name', 'added_by__username']
    readonly_fields = ['added_at']
    date_hierarchy = 'added_at'


# Customize admin site headers
admin.site.site_header = "Misinformation Detection Platform Admin"
admin.site.site_title = "MDP Admin Portal"
admin.site.index_title = "Welcome to the Misinformation Detection Platform Administration"
