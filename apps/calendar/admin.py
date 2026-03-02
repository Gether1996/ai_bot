from django.contrib import admin
from .models import GoogleCalendarCredentials, CalendarEvent, CalendarSettings


@admin.register(GoogleCalendarCredentials)
class GoogleCalendarCredentialsAdmin(admin.ModelAdmin):
    list_display = ['telegram_user_id', 'token_expiry', 'is_token_expired', 'created_at']
    list_filter = ['created_at', 'updated_at']
    search_fields = ['telegram_user_id']
    readonly_fields = ['created_at', 'updated_at', 'token_expiry']
    
    fieldsets = (
        ('User Info', {
            'fields': ('telegram_user_id',)
        }),
        ('OAuth Tokens', {
            'fields': ('access_token', 'refresh_token', 'token_uri', 'client_id', 'client_secret')
        }),
        ('Token Status', {
            'fields': ('token_expiry', 'scopes')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(CalendarEvent)
class CalendarEventAdmin(admin.ModelAdmin):
    list_display = ['summary', 'telegram_user_id', 'start_time', 'end_time', 'reminder_sent', 'is_cancelled']
    list_filter = ['is_cancelled', 'reminder_sent', 'start_time', 'created_at']
    search_fields = ['summary', 'description', 'telegram_user_id', 'google_event_id']
    readonly_fields = ['google_event_id', 'created_at', 'updated_at', 'synced_at']
    date_hierarchy = 'start_time'
    
    fieldsets = (
        ('User & Google Info', {
            'fields': ('telegram_user_id', 'google_event_id', 'calendar_id')
        }),
        ('Event Details', {
            'fields': ('summary', 'description', 'location')
        }),
        ('Timing', {
            'fields': ('start_time', 'end_time', 'timezone')
        }),
        ('Reminders', {
            'fields': ('reminder_minutes', 'reminder_sent')
        }),
        ('Status', {
            'fields': ('is_cancelled',)
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at', 'synced_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(CalendarSettings)
class CalendarSettingsAdmin(admin.ModelAdmin):
    list_display = ['telegram_user_id', 'default_calendar_id', 'enable_reminders', 'auto_sync_enabled', 'last_sync']
    list_filter = ['enable_reminders', 'enable_daily_summary', 'auto_sync_enabled']
    search_fields = ['telegram_user_id']
    readonly_fields = ['created_at', 'updated_at', 'last_sync']
    
    fieldsets = (
        ('User Info', {
            'fields': ('telegram_user_id',)
        }),
        ('Calendar Settings', {
            'fields': ('default_calendar_id', 'default_reminder_minutes', 'timezone')
        }),
        ('Sync Settings', {
            'fields': ('auto_sync_enabled', 'sync_interval_minutes', 'last_sync')
        }),
        ('Notifications', {
            'fields': ('enable_reminders', 'enable_daily_summary', 'daily_summary_time')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
