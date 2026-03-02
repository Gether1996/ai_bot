"""
Core Views
Servovanie fotiek pre Instagram (bypasses ngrok warning)
"""
from django.http import FileResponse, Http404, HttpResponse
from django.views.decorators.http import require_http_methods
from django.views.decorators.cache import cache_control
from .models import TelegramPhoto
import mimetypes


@require_http_methods(["GET", "HEAD"])
@cache_control(max_age=3600, public=True)
def serve_photo_for_instagram(request, photo_id):
    """
    Servuje fotku priamo pre Instagram Graph API
    
    Tento endpoint:
    - Pridáva ngrok-skip-browser-warning header (bypass pre ngrok free)
    - Nastavuje správne Content-Type pre obrazky
    - Umožňuje Instagramu stiahnuť fotku bez problémov
    
    URL: /api/photo/<id>/raw/
    """
    try:
        photo = TelegramPhoto.objects.get(id=photo_id)
    except TelegramPhoto.DoesNotExist:
        raise Http404("Photo not found")
    
    # Check if file exists
    if not photo.is_accessible:
        raise Http404("Photo file not found")
    
    # Get file path
    file_path = photo.get_local_path()
    
    # Determine content type
    content_type, _ = mimetypes.guess_type(file_path)
    if not content_type:
        content_type = 'image/jpeg'  # Default pre fotky
    
    # Open and serve file
    try:
        response = FileResponse(
            open(file_path, 'rb'),
            content_type=content_type
        )
        
        # CRITICAL: Pridaj ngrok bypass header
        # Toto umožní Instagramu pristúpiť k fotke cez ngrok free tier
        response['ngrok-skip-browser-warning'] = 'true'
        
        # Instagram friendly headers
        response['Access-Control-Allow-Origin'] = '*'
        response['Cache-Control'] = 'public, max-age=3600'
        
        # Set filename
        response['Content-Disposition'] = f'inline; filename="instagram_photo_{photo_id}.jpg"'
        
        return response
        
    except Exception as e:
        return HttpResponse(
            f"Error serving photo: {str(e)}", 
            status=500
        )


@require_http_methods(["HEAD"])
def photo_health_check(request, photo_id):
    """
    Quick health check - overí či fotka existuje
    Instagram niekedy robí HEAD request pred stiahnutím
    """
    try:
        photo = TelegramPhoto.objects.get(id=photo_id)
        if photo.is_accessible:
            response = HttpResponse()
            response['ngrok-skip-browser-warning'] = 'true'
            return response
        else:
            raise Http404()
    except TelegramPhoto.DoesNotExist:
        raise Http404()
