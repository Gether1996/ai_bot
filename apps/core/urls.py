"""
Core URLs
API endpoints pre fotky
"""
from django.urls import path
from . import views

app_name = 'core'

urlpatterns = [
    # Instagram photo endpoint - bypasses ngrok warning
    path('photo/<int:photo_id>/raw/', views.serve_photo_for_instagram, name='instagram_photo'),
    path('photo/<int:photo_id>/check/', views.photo_health_check, name='photo_check'),
]
