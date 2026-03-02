"""
Instagram URLs
"""
from django.urls import path
from . import views

app_name = 'instagram'

urlpatterns = [
    path('scheduled/', views.list_scheduled_posts, name='scheduled_posts'),
    path('schedule/', views.schedule_post, name='schedule_post'),
    path('cancel/<int:post_id>/', views.cancel_post, name='cancel_post'),
]
