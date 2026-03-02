from django.contrib import admin
from .models import Conversation, Message, PendingAction


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ['id', 'telegram_user_id', 'telegram_username', 'status', 'created_at', 'updated_at']
    list_filter = ['status', 'created_at']
    search_fields = ['telegram_user_id', 'telegram_username']
    readonly_fields = ['created_at', 'updated_at']


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ['id', 'conversation', 'sender', 'message_type', 'created_at']
    list_filter = ['sender', 'message_type', 'created_at']
    search_fields = ['content', 'conversation__telegram_user_id']
    readonly_fields = ['created_at']


@admin.register(PendingAction)
class PendingActionAdmin(admin.ModelAdmin):
    list_display = ['id', 'conversation', 'action_type', 'status', 'scheduled_time', 'created_at']
    list_filter = ['action_type', 'status', 'created_at']
    readonly_fields = ['created_at', 'updated_at', 'executed_at']
