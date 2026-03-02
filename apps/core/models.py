"""
Photo Model - Ukladanie fotiek z Telegramu
"""
from django.db import models
from django.conf import settings


class TelegramPhoto(models.Model):
    """Fotky uploadnuté cez Telegram"""
    
    telegram_user_id = models.BigIntegerField()
    telegram_file_id = models.CharField(max_length=255, unique=True)
    
    # Django automaticky uloží do media/photos/
    image = models.ImageField(upload_to='photos/%Y/%m/%d/')
    
    caption = models.TextField(blank=True, null=True)
    original_filename = models.CharField(max_length=255, blank=True)
    
    # Instagram tracking
    posted_to_instagram = models.BooleanField(default=False)
    instagram_post_id = models.CharField(max_length=255, blank=True, null=True)
    instagram_url = models.URLField(blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['telegram_user_id', 'created_at']),
            models.Index(fields=['telegram_file_id']),
        ]
    
    def __str__(self):
        return f"Photo {self.id} from user {self.telegram_user_id}"
    
    def get_public_url(self) -> str:
        """
        Vráti verejne prístupnú URL pre fotku
        
        NOVÝ ENDPOINT: /api/photo/<id>/raw/
        - Bypasses ngrok warning page (free tier)
        - Pridáva ngrok-skip-browser-warning header
        - Instagram friendly headers
        
        Tento endpoint funguje aj s ngrok free tier! ✅
        """
        base_url = getattr(settings, 'PUBLIC_BASE_URL', 'http://localhost:8000')
        return f"{base_url.rstrip('/')}/api/photo/{self.id}/raw/"
    
    def get_local_path(self) -> str:
        """Vráti lokálnu cestu k súboru"""
        return self.image.path
    
    @property
    def file_size(self) -> int:
        """Veľkosť súboru v bytoch"""
        try:
            return self.image.size
        except:
            return 0
    
    @property
    def is_accessible(self) -> bool:
        """Test či súbor existuje"""
        try:
            return self.image.storage.exists(self.image.name)
        except:
            return False
