"""
Views for Google Calendar OAuth flow
"""
from django.shortcuts import redirect
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from google_auth_oauthlib.flow import Flow
from django.conf import settings
from .models import GoogleCalendarCredentials
import logging

logger = logging.getLogger(__name__)


@csrf_exempt
def oauth_callback(request):
    """
    OAuth2 callback handler for Google Calendar authorization
    """
    # Get authorization code from query parameters
    code = request.GET.get('code')
    state = request.GET.get('state')
    
    if not code:
        return HttpResponse(
            "❌ Chyba: authorization code nebol prijatý.<br>"
            "Skús authorization process znova.",
            status=400
        )
    
    # Get user_id from state (we'll pass it in the auth URL)
    # For now, we'll need to store it in session or use a different approach
    # Let's return the code for manual entry for now
    
    return HttpResponse(
        f"✅ <b>Autorizácia úspešná!</b><br><br>"
        f"📋 <b>Authorization Code:</b><br>"
        f"<code>{code}</code><br><br>"
        f"📝 Skopíruj tento code a vlož ho do terminálu kde beží authorize_calendar príkaz.<br><br>"
        f"🔒 Tento kód je platný len 10 minút!",
        content_type='text/html'
    )


@csrf_exempt
def oauth_start(request):
    """
    Start OAuth2 flow for Google Calendar
    Called from Telegram bot
    """
    telegram_user_id = request.GET.get('user_id')
    
    if not telegram_user_id:
        return HttpResponse("❌ Error: Missing user_id parameter", status=400)
    
    try:
        # Create OAuth flow
        redirect_uri = f"{settings.NGROK_URL}/calendar/oauth/callback/"
        
        flow = Flow.from_client_config(
            {
                "web": {
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "redirect_uris": [redirect_uri]
                }
            },
            scopes=['https://www.googleapis.com/auth/calendar'],
            redirect_uri=redirect_uri
        )
        
        # Generate authorization URL
        auth_url, state = flow.authorization_url(
            prompt='consent',
            access_type='offline',
            state=telegram_user_id  # Pass user_id in state
        )
        
        return redirect(auth_url)
        
    except Exception as e:
        logger.error(f"Error starting OAuth flow: {e}")
        return HttpResponse(f"❌ Error: {str(e)}", status=500)
