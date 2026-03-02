"""
Instagram Service
Handles Instagram posting and scheduling
"""
import logging
import requests
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from pathlib import Path
from django.conf import settings

from .models import ScheduledPost, InstagramToken

logger = logging.getLogger(__name__)


class InstagramService:
    """Service for Instagram operations"""
    
    def __init__(self, use_graph_api: bool = None):
        """
        Initialize Instagram service
        
        Args:
            use_graph_api: Use Instagram Graph API (requires Business account)
                          If None, uses settings.INSTAGRAM_USE_GRAPH_API
        """
        self.use_graph_api = use_graph_api if use_graph_api is not None else settings.INSTAGRAM_USE_GRAPH_API
        
        if self.use_graph_api:
            # Automaticky načíta/refresh token z databázy
            self.access_token = self._get_valid_token()
        else:
            # Use instagrapi for personal accounts
            from instagrapi import Client
            self.client = Client()
            self.username = settings.INSTAGRAM_USERNAME
            self.password = settings.INSTAGRAM_PASSWORD
    
    def _get_valid_token(self) -> str:
        """
        Získa platný access token - automaticky refresh ak treba
        """
        account_id = settings.INSTAGRAM_BUSINESS_ACCOUNT_ID
        
        try:
            token_obj = InstagramToken.objects.get(account_id=account_id)
            
            # Check if needs refresh (10 dní pred expirovaním)
            if token_obj.needs_refresh() or token_obj.is_expired():
                logger.info(f"Token needs refresh (expires in {token_obj.days_until_expiration()} days)")
                self._refresh_token(token_obj)
            
            return token_obj.access_token
            
        except InstagramToken.DoesNotExist:
            # Ak token neexistuje v DB, použije sa z .env (prvý run)
            logger.warning("No token in DB, using .env token. Please initialize token in admin.")
            return settings.INSTAGRAM_ACCESS_TOKEN
    
    def _refresh_token(self, token_obj: InstagramToken) -> None:
        """
        Refresh Instagram Access Token
        Long-lived token (60 dní) -> nový long-lived token (60 dní)
        """
        try:
            url = "https://graph.facebook.com/v18.0/oauth/access_token"
            params = {
                'grant_type': 'fb_exchange_token',
                'client_id': token_obj.app_id,
                'client_secret': token_obj.app_secret,
                'fb_exchange_token': token_obj.access_token
            }
            
            response = requests.get(url, params=params)
            data = response.json()
            
            if 'access_token' in data:
                # Update token
                token_obj.access_token = data['access_token']
                
                # Long-lived token je platný 60 dní
                expires_in_seconds = data.get('expires_in', 60 * 24 * 60 * 60)  # default 60 days
                token_obj.token_expires_at = datetime.now() + timedelta(seconds=expires_in_seconds)
                
                token_obj.save()
                
                logger.info(f"Token refreshed successfully! New expiration: {token_obj.token_expires_at}")
            else:
                error = data.get('error', {})
                logger.error(f"Token refresh failed: {error}")
                raise Exception(f"Token refresh failed: {error}")
                
        except Exception as e:
            logger.error(f"Error refreshing token: {e}")
            raise
    
    def initialize_token(self, short_lived_token: str, app_id: str, app_secret: str) -> InstagramToken:
        """
        Vytvorí long-lived token z krátkodobého tokenu a uloží do DB
        
        Toto sa volá raz pri setupovaní - dostaneš short-lived token z Graph API Explorera
        a tento ho prehodí na long-lived (60 dní) a uloží.
        """
        account_id = settings.INSTAGRAM_BUSINESS_ACCOUNT_ID
        
        # Step 1: Exchange short-lived for long-lived token
        url = "https://graph.facebook.com/v18.0/oauth/access_token"
        params = {
            'grant_type': 'fb_exchange_token',
            'client_id': app_id,
            'client_secret': app_secret,
            'fb_exchange_token': short_lived_token
        }
        
        response = requests.get(url, params=params)
        data = response.json()
        
        if 'access_token' not in data:
            error = data.get('error', {})
            raise Exception(f"Failed to get long-lived token: {error}")
        
        long_lived_token = data['access_token']
        expires_in = data.get('expires_in', 60 * 24 * 60 * 60)  # 60 dní
        expires_at = datetime.now() + timedelta(seconds=expires_in)
        
        # Save to database
        token_obj, created = InstagramToken.objects.update_or_create(
            account_id=account_id,
            defaults={
                'access_token': long_lived_token,
                'token_expires_at': expires_at,
                'app_id': app_id,
                'app_secret': app_secret
            }
        )
        
        logger.info(f"Token initialized! Expires: {expires_at} ({token_obj.days_until_expiration()} days)")
        return token_obj
    
    def login(self) -> bool:
        """Login to Instagram (for instagrapi)"""
        if self.use_graph_api:
            return True  # No login needed for Graph API
            
        try:
            self.client.login(self.username, self.password)
            logger.info(f"Successfully logged in to Instagram as {self.username}")
            return True
        except Exception as e:
            logger.error(f"Failed to login to Instagram: {e}")
            return False
    
    def create_scheduled_post(
        self,
        telegram_user_id: int,
        caption: str,
        media_paths: List[str],
        scheduled_time: datetime,
        post_type: str = 'photo',
        hashtags: List[str] = None
    ) -> ScheduledPost:
        """
        Create a scheduled post record
        
        Args:
            telegram_user_id: Telegram user ID
            caption: Post caption
            media_paths: List of media file paths
            scheduled_time: When to post
            post_type: 'photo', 'video', 'carousel', or 'story'
            hashtags: List of hashtags
            
        Returns:
            ScheduledPost instance
        """
        # Build full caption with hashtags
        full_caption = caption
        if hashtags:
            hashtag_str = ' '.join([f'#{tag.strip("#")}' for tag in hashtags])
            full_caption = f"{caption}\n\n{hashtag_str}"
        
        scheduled_post = ScheduledPost.objects.create(
            telegram_user_id=telegram_user_id,
            post_type=post_type,
            caption=full_caption,
            media_paths=media_paths,
            hashtags=hashtags or [],
            scheduled_time=scheduled_time,
            status='scheduled'
        )
        
        logger.info(f"Created scheduled post {scheduled_post.id} for {scheduled_time}")
        return scheduled_post
    
    def post_now(
        self,
        caption: str,
        media_paths: List[str],
        post_type: str = 'photo'
    ) -> Dict:
        """
        Post immediately to Instagram
        
        Args:
            caption: Post caption
            media_paths: List of media file paths
            post_type: 'photo', 'video', 'carousel', or 'story'
            
        Returns:
            Dict with 'success', 'post_id', and optionally 'error'
        """
        if self.use_graph_api:
            return self._post_graph_api(caption, media_paths, post_type)
        else:
            return self._post_instagrapi(caption, media_paths, post_type)
    
    def _post_instagrapi(self, caption: str, media_paths: List[str], post_type: str) -> Dict:
        """Post using instagrapi library"""
        try:
            if not self.login():
                return {
                    'success': False,
                    'error': 'Failed to login to Instagram'
                }
            
            if post_type == 'photo':
                if len(media_paths) == 1:
                    # Single photo
                    media = self.client.photo_upload(
                        path=media_paths[0],
                        caption=caption
                    )
                    post_id = media.pk
                else:
                    # Carousel/Album
                    media = self.client.album_upload(
                        paths=media_paths,
                        caption=caption
                    )
                    post_id = media.pk
                    
            elif post_type == 'video':
                media = self.client.video_upload(
                    path=media_paths[0],
                    caption=caption
                )
                post_id = media.pk
                
            elif post_type == 'story':
                media = self.client.photo_upload_to_story(
                    path=media_paths[0]
                )
                post_id = media.pk
            else:
                return {
                    'success': False,
                    'error': f'Unsupported post type: {post_type}'
                }
            
            # Try to get permalink
            try:
                media_info = self.client.media_info(post_id)
                permalink = f"https://www.instagram.com/p/{media_info.code}/"
            except Exception as pe:
                logger.warning(f"Could not fetch permalink: {pe}")
                permalink = 'https://instagram.com'
            
            logger.info(f"Successfully posted to Instagram: {post_id}")
            return {
                'success': True,
                'post_id': str(post_id),
                'permalink': permalink
            }
            
        except Exception as e:
            logger.error(f"Error posting to Instagram: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def _post_graph_api(self, caption: str, media_paths: List[str], post_type: str) -> Dict:
        """Post using Instagram Graph API (requires Business account)"""
        try:
            import requests
            
            # Note: This is a simplified implementation
            # Full Graph API implementation requires:
            # 1. Facebook App
            # 2. Instagram Business Account
            # 3. Page Access Token
            
            # For single photo/video
            if len(media_paths) == 1:
                # Step 1: Create media container
                container_url = f"https://graph.facebook.com/v18.0/{settings.INSTAGRAM_BUSINESS_ACCOUNT_ID}/media"
                container_params = {
                    'image_url': media_paths[0],  # Must be publicly accessible URL
                    'caption': caption,
                    'access_token': self.access_token
                }
                
                container_response = requests.post(container_url, data=container_params)
                container_data = container_response.json()
                
                if 'id' not in container_data:
                    return {
                        'success': False,
                        'error': container_data.get('error', {}).get('message', 'Unknown error')
                    }
                
                container_id = container_data['id']
                
                # Step 2: Wait for Instagram to process the media
                # Instagram needs time to download and process the image
                import time
                logger.info(f"Waiting for Instagram to process media container {container_id}...")
                
                # Check container status before publishing
                max_attempts = 10
                for attempt in range(max_attempts):
                    time.sleep(2)  # Check every 2 seconds
                    
                    status_url = f"https://graph.facebook.com/v18.0/{container_id}"
                    status_params = {
                        'fields': 'status_code',
                        'access_token': self.access_token
                    }
                    status_response = requests.get(status_url, params=status_params)
                    status_data = status_response.json()
                    status_code = status_data.get('status_code')
                    
                    logger.info(f"Container status check {attempt+1}/{max_attempts}: {status_code}")
                    
                    if status_code == 'FINISHED':
                        break
                    elif status_code == 'ERROR':
                        return {
                            'success': False,
                            'error': 'Instagram failed to process the image'
                        }
                    
                    if attempt == max_attempts - 1:
                        return {
                            'success': False,
                            'error': 'Timeout waiting for Instagram to process image'
                        }
                
                # Step 3: Publish media container
                publish_url = f"https://graph.facebook.com/v18.0/{settings.INSTAGRAM_BUSINESS_ACCOUNT_ID}/media_publish"
                publish_params = {
                    'creation_id': container_id,
                    'access_token': self.access_token
                }
                
                publish_response = requests.post(publish_url, data=publish_params)
                publish_data = publish_response.json()
                
                if 'id' not in publish_data:
                    return {
                        'success': False,
                        'error': publish_data.get('error', {}).get('message', 'Unknown error')
                    }
                
                post_id = publish_data['id']
                
                # Step 4: Get permalink
                try:
                    info_url = f"https://graph.facebook.com/v18.0/{post_id}"
                    info_params = {
                        'fields': 'permalink',
                        'access_token': self.access_token
                    }
                    info_response = requests.get(info_url, params=info_params)
                    info_data = info_response.json()
                    permalink = info_data.get('permalink', 'https://instagram.com')
                except Exception as pe:
                    logger.warning(f"Could not fetch permalink: {pe}")
                    permalink = 'https://instagram.com'
                
                return {
                    'success': True,
                    'post_id': post_id,
                    'permalink': permalink
                }
            
            # For carousel, implementation is more complex
            return {
                'success': False,
                'error': 'Carousel posts not yet implemented for Graph API'
            }
            
        except Exception as e:
            logger.error(f"Error posting via Graph API: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def execute_scheduled_post(self, scheduled_post_id: int) -> Dict:
        """
        Execute a scheduled post
        
        Args:
            scheduled_post_id: ScheduledPost ID
            
        Returns:
            Dict with 'success' and optionally 'error'
        """
        try:
            scheduled_post = ScheduledPost.objects.get(id=scheduled_post_id)
            
            if scheduled_post.status not in ['scheduled', 'processing']:
                return {
                    'success': False,
                    'error': f'Post status is {scheduled_post.status}, cannot execute'
                }
            
            # 🔧 PRE GRAPH API: Konvertuj lokálne paths na verejné URLs (ak ešte nie sú)
            media_input = scheduled_post.media_paths
            
            if self.use_graph_api:
                # Check if paths are already URLs or need conversion
                from apps.core.models import TelegramPhoto
                media_urls = []
                
                for path in scheduled_post.media_paths:
                    # If it's already a URL (starts with http), use it directly
                    if path.startswith('http://') or path.startswith('https://'):
                        media_urls.append(path)
                        logger.info(f"Using existing URL: {path}")
                    else:
                        # It's a file path - need to find TelegramPhoto and get URL
                        try:
                            # Najdi TelegramPhoto s týmto image path
                            photo = TelegramPhoto.objects.filter(image__icontains=path.split('/')[-1]).first()
                            if photo:
                                public_url = photo.get_public_url()
                                media_urls.append(public_url)
                                logger.info(f"Converted path to URL: {path} → {public_url}")
                            else:
                                logger.warning(f"Could not find TelegramPhoto for path: {path}")
                                media_urls.append(path)  # Fallback na pôvodné
                        except Exception as e:
                            logger.error(f"Error converting path to URL: {e}")
                            media_urls.append(path)  # Fallback na pôvodné
                
                media_input = media_urls
            
            # Post to Instagram
            result = self.post_now(
                caption=scheduled_post.caption,
                media_paths=media_input,
                post_type=scheduled_post.post_type
            )
            
            if result['success']:
                scheduled_post.status = 'posted'
                scheduled_post.instagram_post_id = result.get('post_id')
                scheduled_post.posted_at = datetime.now()
            else:
                scheduled_post.status = 'failed'
                scheduled_post.error_message = result.get('error')
            
            scheduled_post.save()
            
            return result
            
        except ScheduledPost.DoesNotExist:
            return {
                'success': False,
                'error': f'Scheduled post {scheduled_post_id} not found'
            }
        except Exception as e:
            logger.error(f"Error executing scheduled post: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def cancel_scheduled_post(self, scheduled_post_id: int) -> bool:
        """Cancel a scheduled post"""
        try:
            scheduled_post = ScheduledPost.objects.get(id=scheduled_post_id)
            
            if scheduled_post.status in ['posted', 'cancelled']:
                return False
            
            scheduled_post.status = 'cancelled'
            scheduled_post.save()
            
            return True
        except ScheduledPost.DoesNotExist:
            return False
    
    def get_scheduled_posts(self, telegram_user_id: int) -> List[ScheduledPost]:
        """Get user's scheduled posts"""
        return ScheduledPost.objects.filter(
            telegram_user_id=telegram_user_id,
            status='scheduled'
        ).order_by('scheduled_time')
