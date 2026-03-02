from django.db import models
from datetime import datetime, timedelta


class GoogleCalendarCredentials(models.Model):
    """
    Uloženie Google OAuth credentials pre používateľa
    Umožňuje botovi pristupovať ku Google Calendar API
    """
    telegram_user_id = models.BigIntegerField(unique=True, db_index=True)
    
    # OAuth tokens
    access_token = models.TextField()
    refresh_token = models.TextField()
    token_uri = models.CharField(max_length=255, default='https://oauth2.googleapis.com/token')
    client_id = models.CharField(max_length=255)
    client_secret = models.CharField(max_length=255)
    
    # Token expiry
    token_expiry = models.DateTimeField()
    
    # Metadata
    scopes = models.JSONField(default=list)  # ['https://www.googleapis.com/auth/calendar']
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = 'Google Calendar Credentials'
        verbose_name_plural = 'Google Calendar Credentials'
    
    def __str__(self):
        return f"Credentials for Telegram user {self.telegram_user_id}"
    
    def is_token_expired(self):
        """Skontroluj či je token expirovaný"""
        return datetime.now() >= self.token_expiry
    
    def needs_refresh(self):
        """Skontroluj či treba refreshnúť token (5 min pred expiráciou)"""
        return datetime.now() >= (self.token_expiry - timedelta(minutes=5))


class CalendarEvent(models.Model):
    """
    Lokálna kópia Google Calendar eventov
    Pre rýchle queries a tracking
    """
    telegram_user_id = models.BigIntegerField(db_index=True)
    
    # Google Calendar identifikátory
    google_event_id = models.CharField(max_length=255, unique=True, db_index=True)
    calendar_id = models.CharField(max_length=255, default='primary')
    
    # Event details
    summary = models.CharField(max_length=255)  # Názov eventu
    description = models.TextField(blank=True, null=True)
    location = models.CharField(max_length=255, blank=True, null=True)
    
    # Timing
    start_time = models.DateTimeField(db_index=True)
    end_time = models.DateTimeField()
    timezone = models.CharField(max_length=50, default='Europe/Bratislava')
    
    # Reminder settings
    reminder_minutes = models.IntegerField(default=15)  # Pripomenúť X minút pred
    reminder_sent = models.BooleanField(default=False)
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    synced_at = models.DateTimeField(auto_now=True)
    
    # Status
    is_cancelled = models.BooleanField(default=False)
    
    class Meta:
        verbose_name = 'Calendar Event'
        verbose_name_plural = 'Calendar Events'
        ordering = ['start_time']
        indexes = [
            models.Index(fields=['telegram_user_id', 'start_time']),
            models.Index(fields=['google_event_id']),
        ]
    
    def __str__(self):
        return f"{self.summary} - {self.start_time.strftime('%d.%m.%Y %H:%M')}"
    
    def is_upcoming(self):
        """Je event v budúcnosti?"""
        return self.start_time > datetime.now() and not self.is_cancelled
    
    def time_until_start(self):
        """Koľko času zostáva do startu?"""
        if not self.is_upcoming():
            return None
        return self.start_time - datetime.now()
    
    def should_send_reminder(self):
        """Treba poslať reminder?"""
        if self.reminder_sent or self.is_cancelled:
            return False
        
        time_until = self.time_until_start()
        if not time_until:
            return False
        
        # Pošli reminder ak je čas menší alebo rovný reminder_minutes
        return time_until <= timedelta(minutes=self.reminder_minutes)


class CalendarSettings(models.Model):
    """
    Nastavenia kalendára pre používateľa
    """
    telegram_user_id = models.BigIntegerField(unique=True, db_index=True)
    
    # Default calendar ID (primary alebo specific)
    default_calendar_id = models.CharField(max_length=255, default='primary')
    
    # Default reminder time
    default_reminder_minutes = models.IntegerField(default=15)
    
    # Timezone
    timezone = models.CharField(max_length=50, default='Europe/Bratislava')
    
    # Auto-sync settings
    auto_sync_enabled = models.BooleanField(default=True)
    sync_interval_minutes = models.IntegerField(default=30)  # Sync každých X minút
    last_sync = models.DateTimeField(null=True, blank=True)
    
    # Notification preferences
    enable_reminders = models.BooleanField(default=True)
    enable_daily_summary = models.BooleanField(default=False)
    daily_summary_time = models.TimeField(default='08:00')  # Denný sumár o 8:00
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = 'Calendar Settings'
        verbose_name_plural = 'Calendar Settings'
    
    def __str__(self):
        return f"Settings for user {self.telegram_user_id}"
    
    def needs_sync(self):
        """Treba syncnúť kalendár?"""
        if not self.auto_sync_enabled:
            return False
        
        if not self.last_sync:
            return True
        
        time_since_sync = datetime.now() - self.last_sync
        return time_since_sync >= timedelta(minutes=self.sync_interval_minutes)
