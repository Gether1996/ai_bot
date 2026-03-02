"""
Telegram Bot Models
Stores conversation state and user interactions
"""
from django.db import models
from django.contrib.auth.models import User


class Conversation(models.Model):
    """Track ongoing conversations with users"""
    
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('waiting_confirmation', 'Waiting for Confirmation'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]
    
    telegram_user_id = models.BigIntegerField()
    telegram_username = models.CharField(max_length=255, blank=True, null=True)
    status = models.CharField(max_length=50, choices=STATUS_CHOICES, default='active')
    context = models.JSONField(default=dict, help_text="Stores conversation context and state")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['telegram_user_id', 'status']),
        ]
    
    def __str__(self):
        return f"Conversation {self.id} - User {self.telegram_user_id} ({self.status})"


class Message(models.Model):
    """Store messages from conversations"""
    
    MESSAGE_TYPE_CHOICES = [
        ('voice', 'Voice Message'),
        ('text', 'Text Message'),
        ('photo', 'Photo'),
        ('video', 'Video'),
        ('document', 'Document'),
    ]
    
    SENDER_CHOICES = [
        ('user', 'User'),
        ('bot', 'Bot'),
    ]
    
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='messages')
    sender = models.CharField(max_length=10, choices=SENDER_CHOICES)
    message_type = models.CharField(max_length=20, choices=MESSAGE_TYPE_CHOICES)
    content = models.TextField(help_text="Text content or transcribed speech")
    raw_data = models.JSONField(default=dict, help_text="Original Telegram message data")
    file_path = models.CharField(max_length=500, blank=True, null=True, help_text="Path to stored media file")
    confidence_score = models.FloatField(null=True, blank=True, help_text="Speech recognition confidence")
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['created_at']
    
    def __str__(self):
        return f"{self.sender} - {self.message_type} - {self.created_at}"


class PendingAction(models.Model):
    """Track actions waiting for user confirmation"""
    
    ACTION_TYPE_CHOICES = [
        ('instagram_post', 'Instagram Post'),
        ('instagram_schedule', 'Instagram Schedule Post'),
        ('instagram_story', 'Instagram Story'),
    ]
    
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('rejected', 'Rejected'),
        ('executed', 'Executed'),
        ('failed', 'Failed'),
    ]
    
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='pending_actions')
    action_type = models.CharField(max_length=50, choices=ACTION_TYPE_CHOICES)
    action_data = models.JSONField(help_text="Data needed to execute the action")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    scheduled_time = models.DateTimeField(null=True, blank=True)
    executed_at = models.DateTimeField(null=True, blank=True)
    error_message = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.action_type} - {self.status}"
