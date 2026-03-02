from django.contrib import admin
from .models import ScheduledPost


@admin.register(ScheduledPost)
class ScheduledPostAdmin(admin.ModelAdmin):
    list_display = ['id', 'telegram_user_id', 'post_type', 'status', 'scheduled_time', 'created_at']
    list_filter = ['status', 'post_type', 'created_at']
    search_fields = ['telegram_user_id', 'caption']
    readonly_fields = ['created_at', 'updated_at', 'posted_at', 'instagram_post_id']
    
    fieldsets = (
        ('Basic Info', {
            'fields': ('telegram_user_id', 'post_type', 'status')
        }),
        ('Content', {
            'fields': ('caption', 'media_paths', 'hashtags')
        }),
        ('Scheduling', {
            'fields': ('scheduled_time', 'posted_at')
        }),
        ('Instagram', {
            'fields': ('instagram_post_id', 'error_message')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at')
        }),
    )
