"""
Instagram Tasks
Celery tasks for scheduling and posting
"""
from celery import shared_task
import logging
from django.conf import settings
from .services import InstagramService
from .models import ScheduledPost, InstagramToken
import requests

logger = logging.getLogger(__name__)


def send_telegram_notification(user_id: int, message: str):
    """
    Pošle Telegram notifikáciu používateľovi
    
    Args:
        user_id: Telegram user ID
        message: Text správy
    """
    try:
        bot_token = settings.TELEGRAM_BOT_TOKEN
        if not bot_token:
            logger.error("TELEGRAM_BOT_TOKEN not configured")
            return
        
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        data = {
            "chat_id": user_id,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": False
        }
        
        response = requests.post(url, json=data, timeout=10)
        if response.status_code == 200:
            logger.info(f"Telegram notification sent to user {user_id}")
        else:
            logger.error(f"Failed to send Telegram notification: {response.text}")
            
    except Exception as e:
        logger.error(f"Error sending Telegram notification: {e}")


@shared_task
def refresh_instagram_tokens():
    """
    Celery Beat task - refresh všetky tokeny čo potrebujú refresh
    Spúšťa sa raz denne
    """
    logger.info("Running Instagram token refresh task...")
    
    tokens = InstagramToken.objects.all()
    refreshed_count = 0
    
    for token in tokens:
        if token.needs_refresh() or token.is_expired():
            try:
                service = InstagramService(use_graph_api=True)
                service._refresh_token(token)
                refreshed_count += 1
                logger.info(f"Refreshed token for account {token.account_id}")
            except Exception as e:
                logger.error(f"Failed to refresh token for {token.account_id}: {e}")
    
    logger.info(f"Token refresh task completed. Refreshed {refreshed_count} tokens.")
    return refreshed_count


@shared_task
def execute_scheduled_posts():
    """
    Check for scheduled posts that need to be executed
    This task should be run periodically (e.g., every minute)
    """
    from datetime import datetime
    now = datetime.now()
    
    # Get posts that should be posted now
    posts_to_execute = ScheduledPost.objects.filter(
        status='scheduled',
        scheduled_time__lte=now
    )
    
    # Use settings value (False = instagrapi works with local files, no ngrok needed)
    instagram_service = InstagramService()
    
    from django.db import transaction
    
    for post in posts_to_execute:
        try:
            # 🔒 ATOMIC LOCK: Use select_for_update() for DB-level lock
            try:
                with transaction.atomic():
                    # Lock the row
                    locked_post = ScheduledPost.objects.select_for_update(nowait=True).filter(
                        id=post.id,
                        status='scheduled'
                    ).first()
                    
                    if not locked_post:
                        # Another worker already claimed or post status changed
                        logger.info(f"Post {post.id} already claimed or status changed")
                        continue
                    
                    # Change status while holding lock
                    locked_post.status = 'processing'
                    locked_post.save()
            except Exception as lock_error:
                # Row is locked by another worker or other DB error
                logger.info(f"Post {post.id} locked by another worker: {lock_error}")
                continue
            
            logger.info(f"Executing scheduled post {post.id} for user {post.telegram_user_id}")
            
            # Execute outside transaction (can take time)
            result = instagram_service.execute_scheduled_post(post.id)
            
            if result['success']:
                logger.info(f"Successfully posted {post.id}")
                
                # 🎉 POŠLI TELEGRAM NOTIFIKÁCIU
                # Refresh post z DB aby sme mali instagram_post_id
                post.refresh_from_db()
                
                if post.instagram_post_id:
                    # Získaj permalink z Instagram Graph API
                    instagram_url = None
                    
                    try:
                        # Skús získať permalink z Graph API (ak používame Graph API)
                        token = InstagramToken.objects.first()
                        if token:
                            import requests
                            url = f"https://graph.facebook.com/v18.0/{post.instagram_post_id}"
                            params = {
                                'fields': 'permalink',
                                'access_token': token.access_token
                            }
                            response = requests.get(url, params=params, timeout=10)
                            if response.status_code == 200:
                                data = response.json()
                                instagram_url = data.get('permalink')
                    except Exception as e:
                        logger.warning(f"Could not fetch permalink: {e}")
                    
                    # Fallback ak nemáme permalink
                    if not instagram_url:
                        instagram_url = f"https://www.instagram.com/"
                    
                    message = (
                        f"✅ <b>Príspevok úspešne publikovaný!</b>\n\n"
                        f"📅 Naplánovaný čas: {post.scheduled_time.strftime('%d.%m.%Y %H:%M')}\n"
                        f"🕐 Publikovaný: {post.posted_at.strftime('%d.%m.%Y %H:%M')}\n"
                        f"📝 Caption: {post.caption[:80]}{'...' if len(post.caption) > 80 else ''}\n\n"
                        f"🔗 <a href=\"{instagram_url}\">Zobraziť na Instagrame</a>"
                    )
                else:
                    message = (
                        f"✅ <b>Príspevok úspešne publikovaný!</b>\n\n"
                        f"📅 Naplánovaný čas: {post.scheduled_time.strftime('%d.%m.%Y %H:%M')}\n"
                        f"🕐 Publikovaný: {post.posted_at.strftime('%d.%m.%Y %H:%M')}\n"
                        f"📝 Caption: {post.caption[:100]}{'...' if len(post.caption) > 100 else ''}"
                    )
                
                send_telegram_notification(post.telegram_user_id, message)
                
            else:
                error_msg = result.get('error', 'Unknown error')
                logger.error(f"Failed to post {post.id}: {error_msg}")
                
                # Notifikácia o chybe
                message = (
                    f"❌ <b>Chyba pri publikovaní príspevku</b>\n\n"
                    f"📝 Caption: {post.caption[:100]}{'...' if len(post.caption) > 100 else ''}\n"
                    f"⚠️ Chyba: {error_msg}"
                )
                send_telegram_notification(post.telegram_user_id, message)
                
        except Exception as e:
            logger.error(f"Error executing post {post.id}: {e}")
            post.status = 'failed'
            post.error_message = str(e)
            post.save()
            
            # Notifikácia o neočakávanej chybe
            try:
                message = (
                    f"❌ <b>Neočakávaná chyba pri publikovaní</b>\n\n"
                    f"📝 Caption: {post.caption[:100]}{'...' if len(post.caption) > 100 else ''}\n"
                    f"⚠️ Chyba: {str(e)}"
                )
                send_telegram_notification(post.telegram_user_id, message)
            except:
                pass  # Ak aj notifikácia zlyhá, len zalogujeme


@shared_task
def post_to_instagram(scheduled_post_id: int):
    """
    Task to post a specific scheduled post
    
    Args:
        scheduled_post_id: ID of ScheduledPost to execute
    """
    instagram_service = InstagramService()
    result = instagram_service.execute_scheduled_post(scheduled_post_id)
    
    return result
