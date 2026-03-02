"""
Media Storage Handler - Flexible media URL generation
"""
from django.conf import settings
from pathlib import Path
import os


class MediaStorageHandler:
    """
    Spravuje verejné URLs pre media súbory
    
    Development: ngrok/localtunnel
    Production: vlastná doména
    """
    
    @staticmethod
    def get_public_url(media_path: str) -> str:
        """
        Vytvor verejnú URL pre media súbor
        
        Args:
            media_path: Cesta k súboru v media/, napr. 'photos/image123.jpg'
                       alebo absolútna cesta '/app/media/photos/image123.jpg'
        
        Returns:
            Verejná HTTPS URL
        
        Example:
            >>> get_public_url('/app/media/photos/photo.jpg')
            'https://tvoja-domena.sk/media/photos/photo.jpg'
        """
        # Ak je absolútna cesta, extrahuj relatívnu časť
        if media_path.startswith('/app/media/'):
            relative_path = media_path.replace('/app/media/', '')
        elif media_path.startswith(str(settings.MEDIA_ROOT)):
            relative_path = media_path.replace(str(settings.MEDIA_ROOT) + '/', '')
        else:
            # Už je relatívna
            relative_path = media_path.lstrip('/')
        
        # Vytvor verejnú URL
        base_url = settings.PUBLIC_BASE_URL.rstrip('/')
        media_url = settings.MEDIA_URL.strip('/')
        
        public_url = f"{base_url}/{media_url}/{relative_path}"
        
        return public_url
    
    @staticmethod
    def is_url_accessible(url: str) -> bool:
        """Test či je URL verejne prístupná"""
        import requests
        try:
            response = requests.head(url, timeout=5, allow_redirects=True)
            return response.status_code == 200
        except:
            return False
    
    @staticmethod
    def save_telegram_photo(file_path: str, telegram_file_id: str) -> str:
        """
        Ulož fotku z Telegramu do media/photos/
        
        Args:
            file_path: Dočasná cesta kde Telegram uložil súbor
            telegram_file_id: Unique ID od Telegramu
        
        Returns:
            Absolútna cesta k uloženému súboru
        """
        from pathlib import Path
        import shutil
        from datetime import datetime
        
        # Vytvor photos folder
        photos_dir = settings.MEDIA_ROOT / 'photos'
        photos_dir.mkdir(parents=True, exist_ok=True)
        
        # Generate unique filename
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"tg_{telegram_file_id}_{timestamp}.jpg"
        
        destination = photos_dir / filename
        
        # Copy súbor
        shutil.copy2(file_path, destination)
        
        return str(destination)
    
    @staticmethod
    def cleanup_old_photos(days: int = 7):
        """Vymaž fotky staršie ako X dní"""
        from datetime import datetime, timedelta
        import time
        
        photos_dir = settings.MEDIA_ROOT / 'photos'
        if not photos_dir.exists():
            return
        
        cutoff = time.time() - (days * 86400)
        deleted_count = 0
        
        for photo in photos_dir.glob('*.jpg'):
            if photo.stat().st_mtime < cutoff:
                photo.unlink()
                deleted_count += 1
        
        return deleted_count


# Singleton instance
storage = MediaStorageHandler()
