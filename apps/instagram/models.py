""" Instagram Models
Track scheduled posts and their status
"""
from django.db import models
from datetime import datetime, timedelta


class InstagramToken(models.Model):
    """
    Ukladá Instagram Access Token s automatickým refresh-ovaním
    
    Long-lived tokeny sú platné 60 dní. Tento model ich automaticky
    refreshuje pred expirovaním.
    """
    
    account_id = models.CharField(
        max_length=100,
        unique=True,
        help_text="Instagram Business Account ID"
    )
    
    access_token = models.TextField(
        help_text="Current long-lived access token"
    )
    
    token_expires_at = models.DateTimeField(
        help_text="Kedy token expiruje"
    )
    
    # Facebook App credentials (na refresh)
    app_id = models.CharField(max_length=100)
    app_secret = models.CharField(max_length=255)
    
    # Tracking
    last_refreshed = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Token for {self.account_id} (expires {self.token_expires_at})"
    
    def is_expired(self) -> bool:
        """Check if token is expired"""
        return datetime.now() >= self.token_expires_at
    
    def needs_refresh(self) -> bool:
        """
        Check if token should be refreshed
        Refreshujeme 10 dní pred expirovaním
        """
        refresh_threshold = self.token_expires_at - timedelta(days=10)
        return datetime.now() >= refresh_threshold
    
    def days_until_expiration(self) -> int:
        """Koľko dní ostáva do expirácie"""
        delta = self.token_expires_at - datetime.now()
        return max(0, delta.days)


class ScheduledPost(models.Model):
    """Track scheduled Instagram posts"""
    
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('scheduled', 'Scheduled'),
        ('posted', 'Posted'),
        ('failed', 'Failed'),
        ('cancelled', 'Cancelled'),
    ]
    
    POST_TYPE_CHOICES = [
        ('photo', 'Photo'),
        ('video', 'Video'),
        ('carousel', 'Carousel'),
        ('story', 'Story'),
    ]
    
    telegram_user_id = models.BigIntegerField()
    post_type = models.CharField(max_length=20, choices=POST_TYPE_CHOICES, default='photo')
    caption = models.TextField()
    media_paths = models.JSONField(help_text="List of media file paths")
    hashtags = models.JSONField(default=list)
    scheduled_time = models.DateTimeField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    instagram_post_id = models.CharField(max_length=255, blank=True, null=True)
    error_message = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    posted_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        ordering = ['-scheduled_time']
        indexes = [
            models.Index(fields=['telegram_user_id', 'status']),
            models.Index(fields=['scheduled_time', 'status']),
        ]
    
    def __str__(self):
        return f"Post {self.id} - {self.status} - {self.scheduled_time}"
