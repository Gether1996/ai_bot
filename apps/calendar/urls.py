"""
URL Configuration for Calendar app
"""
from django.urls import path
from . import views

app_name = 'calendar'

urlpatterns = [
    path('oauth/callback/', views.oauth_callback, name='oauth_callback'),
    path('oauth/start/', views.oauth_start, name='oauth_start'),
]
