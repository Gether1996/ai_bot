"""
Management command to run Telegram bot
Usage: python manage.py runbot
"""
from django.core.management.base import BaseCommand
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from django.conf import settings
from django.core.files import File
from apps.core.models import TelegramPhoto
from apps.core.image_processor import InstagramImageProcessor
from apps.speech.whisper_service import WhisperSpeechService
from apps.ai_agent.groq_service import groq_ai
from apps.ai_agent.instagram_hashtags import get_random_hashtags
from apps.instagram.services import InstagramService
from asgiref.sync import sync_to_async
import logging
import os
import tempfile
import requests

logger = logging.getLogger(__name__)


class BotState:
    """
    Komplexný stavový systém pre používateľov
    Sleduje intent, caption, scheduled_time, waiting_for atď.
    """
    def __init__(self):
        self.user_states = {}  # {user_id: UserState}
    
    def get_state(self, user_id: int) -> dict:
        """Získaj stav používateľa"""
        if user_id not in self.user_states:
            self.user_states[user_id] = {
                'intent': None,              # 'post_now', 'schedule_post', 'generate_caption'
                'caption': None,             # Očakávaný caption pre ďalšiu fotku
                'scheduled_time': None,      # Datetime kedy má ísť post live
                'waiting_for': None,         # 'photo', 'time', 'caption', 'caption_confirmation', 'caption_edit'
                'conversation': [],          # História konverzácie
                'temp_photo_id': None,       # ID fotky čakajúcej na potvrdenie
                'temp_caption': None,        # Dočasný caption čo čaká na potvrdenie
                'needs_confirmation': False  # Či treba potvrdiť pred uploadom
            }
        return self.user_states[user_id]
    
    def set_intent(self, user_id: int, intent: str, **kwargs):
        """
        Nastav intent používateľa
        
        Args:
            intent: 'post_now', 'schedule_post', 'generate_caption', 'ask_question'
            **kwargs: caption, scheduled_time, waiting_for atď.
        """
        state = self.get_state(user_id)
        state['intent'] = intent
        state.update(kwargs)
        logger.info(f"User {user_id} intent: {intent}, state: {kwargs}")
    
    def set_caption(self, user_id: int, caption: str):
        """Ulož caption pre ďalšiu fotku"""
        state = self.get_state(user_id)
        state['caption'] = caption
        state['waiting_for'] = 'photo'
    
    def get_caption(self, user_id: int, clear: bool = True) -> str:
        """Získaj caption (a voliteľne vymaž)"""
        state = self.get_state(user_id)
        caption = state.get('caption')
        if clear and caption:
            state['caption'] = None
        return caption
    
    def set_scheduled_time(self, user_id: int, scheduled_time):
        """Ulož načasovaný čas"""
        state = self.get_state(user_id)
        state['scheduled_time'] = scheduled_time
        state['intent'] = 'schedule_post'
        state['waiting_for'] = 'photo'
    
    def get_scheduled_time(self, user_id: int, clear: bool = True):
        """Získaj scheduled time"""
        state = self.get_state(user_id)
        time = state.get('scheduled_time')
        if clear and time:
            state['scheduled_time'] = None
        return time
    
    def is_waiting_for_photo(self, user_id: int) -> bool:
        """Kontrola či používateľ čaká na fotku"""
        state = self.get_state(user_id)
        return state.get('waiting_for') == 'photo'
    
    def clear_state(self, user_id: int):
        """Vymaž celý stav používateľa"""
        if user_id in self.user_states:
            del self.user_states[user_id]
    
    def set_pending_upload(self, user_id: int, photo_id: int, caption: str, scheduled_time=None, caption_source: str = 'user'):
        """
        Nastav fotku a caption čo čakajú na potvrdenie
        
        Args:
            user_id: Telegram user ID
            photo_id: TelegramPhoto ID
            caption: Vygenerovaný/navrhovaný caption
            scheduled_time: Optional scheduled time
            caption_source: 'ai' (AI generated), 'user' (user provided), 'fallback' (basic)
        """
        state = self.get_state(user_id)
        state['temp_photo_id'] = photo_id
        state['temp_caption'] = caption
        state['scheduled_time'] = scheduled_time
        state['caption_source'] = caption_source
        state['waiting_for'] = 'caption_confirmation'
        state['needs_confirmation'] = True
        logger.info(f"User {user_id} pending upload: photo={photo_id}, caption_len={len(caption)}, source={caption_source}")
    
    def get_pending_upload(self, user_id: int) -> dict:
        """Získaj pending upload info"""
        state = self.get_state(user_id)
        return {
            'photo_id': state.get('temp_photo_id'),
            'caption': state.get('temp_caption'),
            'scheduled_time': state.get('scheduled_time'),
            'caption_source': state.get('caption_source', 'user')
        }
    
    def clear_pending_upload(self, user_id: int):
        """Vyčisti pending upload"""
        state = self.get_state(user_id)
        state['temp_photo_id'] = None
        state['temp_caption'] = None
        state['needs_confirmation'] = False
        state['waiting_for'] = None
    
    def get_full_context(self, user_id: int) -> str:
        """Debug info o stave používateľa"""
        state = self.get_state(user_id)
        return f"Intent: {state.get('intent')}, Caption: {bool(state.get('caption'))}, Scheduled: {bool(state.get('scheduled_time'))}, Waiting: {state.get('waiting_for')}"


bot_state = BotState()
instagram_service = InstagramService()  # Respects INSTAGRAM_USE_GRAPH_API from settings


def parse_scheduled_time(time_str: str):
    """Helper funkcia pre parsing načasovaného času"""
    from dateutil import parser
    from datetime import datetime, timedelta
    import re
    
    now = datetime.now()
    
    # Relatívny čas ("o 10 minút")
    if 'minút' in time_str or 'minute' in time_str.lower():
        minutes = re.findall(r'\d+', time_str)
        if minutes:
            return now + timedelta(minutes=int(minutes[0]))
    
    # Absolútny čas ("15:00", "zajtra 10:00")
    try:
        scheduled_time = parser.parse(time_str, fuzzy=True)
        
        # Ak je čas v minulosti, pridaj 1 deň
        if scheduled_time < now:
            scheduled_time += timedelta(days=1)
        
        return scheduled_time
    except:
        return None


def simple_pattern_matching(text: str) -> dict:
    """
    Fallback pattern matching pre základné príkazy keď AI nie je dostupná
    Používa regex pre rozpoznanie základných vzor
    """
    import re
    text_lower = text.lower()
    
    # Detekcia plánovania (najvyššia priorita)
    schedule_keywords = ['naplánuj', 'naplanuj', 'naplánovať', 'načasuj', 'na dnes', 'o dnes', 'zajtra', 'o minút', 'za minút']
    time_pattern = r'\b\d{1,2}:\d{2}\b'  # HH:MM format
    
    has_schedule_keyword = any(keyword in text_lower for keyword in schedule_keywords)
    has_time_format = re.search(time_pattern, text)
    
    if has_schedule_keyword or has_time_format:
        # Extract time
        if has_time_format:
            scheduled_time = has_time_format.group(0)
        else:
            # Try to find relative time
            time_match = re.search(r'o\s+(\d+)\s+minút', text_lower)
            if time_match:
                scheduled_time = f"o {time_match.group(1)} minút"
            elif 'zajtra' in text_lower:
                scheduled_time = "zajtra"
            else:
                scheduled_time = None
        
        return {
            'intent': 'schedule_post',
            'caption': '',
            'scheduled_time': scheduled_time,
            'confidence': 0.7,
            'response': 'Naplánovanie príspevku. Pošli fotku!',
            'requires_photo': True
        }
    
    # Detekcia okamžitého postovania
    post_keywords = ['nahraj', 'postni', 'post', 'daj na instagram', 'pridaj na instagram']
    if any(keyword in text_lower for keyword in post_keywords):
        return {
            'intent': 'post_to_instagram',
            'caption': '',
            'confidence': 0.7,
            'response': 'V poriadku! Pošli fotku.',
            'requires_photo': True
        }
    
    # Detekcia caption generácie
    caption_keywords = ['vymysli caption', 'vymysli popis', 'ty vymysli', 'náhodný caption']
    if any(keyword in text_lower for keyword in caption_keywords):
        return {
            'intent': 'post_to_instagram',
            'caption': '',
            'confidence': 0.7,
            'response': 'Vymyslím pekný caption! Pošli fotku.',
            'requires_photo': True
        }
    
    # Unknown
    return {
        'intent': 'unknown',
        'caption': '',
        'confidence': 0.0,
        'response': 'Nerozumiem. Skús napríklad:\n• "Nahraj fotku"\n• "Naplánuj na 18:00"',
        'requires_photo': False
    }


class Command(BaseCommand):
    help = 'Run Telegram bot with long polling'

    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /start command"""
        user = update.effective_user
        welcome_message = (
            f"👋 Vitaj {user.first_name}!\n\n"
            "Som tvoj AI asistent pre správu sociálnych sietí.\n\n"
            "Môžeš mi:\n"
            "• Posielať hlasové správy v slovenčine\n"
            "• Zadávať príkazy textom\n"
            "• Nahrávať fotky pre Instagram\n\n"
            "Príklad: 'Naplánuj mi príspevok na Instagram zajtra o 10:00'\n\n"
            f"Tvoje ID: {user.id}"
        )
        await update.message.reply_text(welcome_message)
    
    async def connect_calendar_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /connect_calendar command - Guide user to connect Google Calendar"""
        user = update.effective_user
        
        message = (
            f"📅 **Google Calendar pripojenie**\n\n"
            f"Pre použitie kalendárových funkcií potrebuješ pripojiť svoj Google účet.\n\n"
            f"🔐 **Postup:**\n"
            f"1. Administrátor ti zriadi OAuth prístup\n"
            f"2. Dostaneš odkaz na autorizáciu\n"
            f"3. Potvrdíš prístup k svojmu kalendáru\n\n"
            f"⚙️ **Dostupné funkcie po pripojení:**\n"
            f"• Vytváranie eventov ('Naplánuj stretnutie zajtra o 14:00')\n"
            f"• Zobrazenie programu ('Čo mám dnes v kalendári?')\n"
            f"• Automatické remindery pred eventami\n\n"
            f"📧 Kontaktuj administrátora pre setup.\n"
            f"Tvoje Telegram ID: `{user.id}`"
        )
        await update.message.reply_text(message, parse_mode='Markdown')
        logger.info(f"User {user.id} started bot")

    async def text_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle text messages - AI conversation with intent detection"""
        text = update.message.text
        user = update.effective_user
        logger.info(f"User {user.id} sent: {text}")
        
        # Get current user state
        state = bot_state.get_state(user.id)
        
        # Handle caption confirmation
        if state.get('waiting_for') == 'caption_confirmation':
            response = text.lower().strip()
            pending = bot_state.get_pending_upload(user.id)
            
            # Edge case: pending upload doesn't exist
            if not pending or not pending.get('photo_id'):
                await update.message.reply_text(
                    f"❌ Nepodarilo sa nájsť čakajúci príspevok.\n\n"
                    f"Pošli mi fotku znova a potom potvrdím."
                )
                bot_state.clear_pending_upload(user.id)
                return
            
            if response in ['áno', 'ano', 'ok', 'super', 'yes', 'poslať', 'poslat']:
                # User confirmed - execute upload
                photo_id = pending.get('photo_id')
                caption = pending.get('caption')
                scheduled_time = pending.get('scheduled_time')
                
                try:
                    from apps.core.models import TelegramPhoto
                    telegram_photo = await sync_to_async(TelegramPhoto.objects.get)(id=photo_id)
                    
                    # Get public URL for Instagram upload (Graph API needs public URL)
                    media_url = telegram_photo.get_public_url()
                    
                    if scheduled_time:
                        # Create scheduled post
                        await update.message.reply_text(
                            f"⏰ Vytváram naplánovaný príspevok na {scheduled_time.strftime('%d.%m. %H:%M')}..."
                        )
                        
                        scheduled_post = await sync_to_async(instagram_service.create_scheduled_post)(
                            telegram_user_id=user.id,
                            caption=caption,
                            media_paths=[media_url],
                            scheduled_time=scheduled_time
                        )
                        
                        # Clear state after successful scheduling
                        bot_state.clear_pending_upload(user.id)
                        bot_state.get_scheduled_time(user.id, clear=True)  # Clear scheduled time
                        
                        await update.message.reply_text(
                            f"✅ Príspevok naplánovaný!\n\n"
                            f"⏰ Publikuje sa: {scheduled_time.strftime('%d.%m. %H:%M')}\n"
                            f"📝 Caption: \"{caption}\"\n\n"
                            f"📌 ID: {scheduled_post.id}"
                        )
                        logger.info(f"✅ Scheduled post created: {scheduled_post.id} for {scheduled_time}")
                    else:
                        # Post immediately
                        await update.message.reply_text(
                            f"📤 Nahrávam na Instagram..."
                        )
                        
                        result = await sync_to_async(instagram_service.post_now)(
                            caption=caption,
                            media_paths=[media_url],
                            post_type='photo'
                        )
                        
                        if result.get('success'):
                            permalink = result.get('permalink', 'Instagram')
                            post_id = result.get('post_id', 'N/A')
                            
                            # Update database
                            telegram_photo.posted_to_instagram = True
                            telegram_photo.instagram_post_id = str(post_id)
                            telegram_photo.instagram_url = permalink
                            await sync_to_async(telegram_photo.save)()
                            
                            await update.message.reply_text(
                                f"🎉 Hotovo! Príspevok je publikovaný!\n\n"
                                f"📝 Caption:\n{caption}\n\n"
                                f"🔗 {permalink}"
                            )
                            logger.info(f"✅ Photo uploaded to Instagram: {post_id}")
                        else:
                            error_msg = result.get('error', 'Unknown error')
                            await update.message.reply_text(
                                f"❌ Niečo sa nepodarilo: {error_msg}"
                            )
                            logger.error(f"Instagram upload error: {error_msg}")
                        
                        # Clear state
                        bot_state.clear_pending_upload(user.id)
                    
                except Exception as e:
                    logger.error(f"Error executing upload: {e}")
                    await update.message.reply_text(f"❌ Chyba pri ukladaní: {str(e)}")
                    bot_state.clear_pending_upload(user.id)
                return
            
            elif response in ['znovu', 'znova', 'regeneruj', 'regenerovat', 'iny', 'iný', 'dalsi', 'ďalší']:
                # User wants new AI-generated caption
                await update.message.reply_text("🔄 Generujem nový caption...")
                
                try:
                    from apps.core.models import TelegramPhoto
                    
                    # Generate new caption with AI
                    if groq_ai.is_available():
                        try:
                            new_caption = groq_ai.generate_caption(
                                "Pekná fotka", 
                                photo_context="fotka z Telegramu"
                            )
                            # Check if AI actually returned a useful caption (not just the input)
                            if new_caption == "Pekná fotka" or len(new_caption) < 20:
                                raise Exception("AI returned insufficient caption")
                            logger.info(f"✨ Regenerated caption: {new_caption}")
                            caption_source = 'ai'
                        except Exception as ai_error:
                            # AI failed (rate limit or error) - use random hashtags
                            logger.warning(f"AI regeneration failed: {ai_error}, using random hashtags")
                            new_caption = get_random_hashtags(10)
                            caption_source = 'fallback'
                    else:
                        # AI not available - use random hashtags
                        logger.warning("AI unavailable for regeneration, using random hashtags")
                        new_caption = get_random_hashtags(10)
                        caption_source = 'fallback'
                    
                    # Update pending upload with new caption
                    bot_state.set_pending_upload(
                        user.id,
                        pending.get('photo_id'),
                        new_caption,
                        pending.get('scheduled_time'),
                        caption_source
                    )
                    
                    # Show new preview
                    telegram_photo = await sync_to_async(TelegramPhoto.objects.get)(id=pending.get('photo_id'))
                    scheduled_time = pending.get('scheduled_time')
                    
                    if scheduled_time:
                        time_info = f"⏰ Načasované na: {scheduled_time.strftime('%d.%m.%Y %H:%M')}"
                    else:
                        time_info = "⏰ Okamžité publikovanie"
                    
                    # Caption info based on source
                    if caption_source == 'ai':
                        caption_info = "🤖 Nový AI caption"
                    else:
                        caption_info = "🔖 Náhodné hashtagy"
                    
                    await update.message.reply_photo(
                        photo=telegram_photo.telegram_file_id,
                        caption=(
                            f"{caption_info}\n"
                            f"──────────\n"
                            f"{new_caption}\n"
                            f"──────────\n"
                            f"{time_info}\n\n"
                            f"👉 Tento caption sa použije pre príspevok.\n\n"
                            f"✅ Áno / 🔄 Znovu / ✏️ Uprav / ❌ Zruš"
                        )
                    )
                    return
                    
                except Exception as e:
                    # Critical error - notify user
                    logger.error(f"Critical error in caption regeneration: {e}")
                    await update.message.reply_text(
                        f"❌ Nastala chyba pri generovaní caption.\n"
                        f"Skús to znovu alebo napíš vlastný text (✏️ Uprav)."
                    return
                    
                await update.message.reply_text(
                        f"❌ Chyba pri generovaní nového caption.\n\n"
                        f"Skús to znova alebo použiť 'Uprav' na vlastný text."
                    )
                return
            
            elif response in ['uprav', 'upraviť', 'upravit', 'zmen', 'zmeniť', 'zmenit', 'edit']:
                # User wants to edit caption
                state['waiting_for'] = 'caption_edit'
                await update.message.reply_text(
                    f"✏️ V poriadku! Napíš nový caption:\n\n"
                    f"(Pôvodný: \"{pending.get('caption')}\")"
                )
                return
            
            elif response in ['zruš', 'zrus', 'zrušiť', 'zrusit', 'cancel', 'nie', 'ne']:
                # User cancelled
                bot_state.clear_pending_upload(user.id)
                await update.message.reply_text("❌ Zrušené. Príspevok nebude publikovaný.")
                return
            
            else:
                # Invalid response
                await update.message.reply_text(
                    f"🤔 Nerozumiem. Odpovež prosím:\n"
                    f"✅ Áno (potvrdiť)\n"
                    f"🔄 Znovu (nový caption)\n"
                    f"✏️ Uprav (vlastný text)\n"
                    f"❌ Zruš (zrušiť)"
                )
                return
        
        # Handle caption editing
        elif state.get('waiting_for') == 'caption_edit':
            new_caption = text.strip()
            pending = bot_state.get_pending_upload(user.id)
            
            # Edge case: pending upload doesn't exist
            if not pending or not pending.get('photo_id'):
                await update.message.reply_text(
                    f"❌ Nepodarilo sa nájsť čakajúci príspevok.\n\n"
                    f"Pošli mi fotku znova."
                )
                bot_state.clear_pending_upload(user.id)
                return
            
            # Validate new caption
            if len(new_caption) > 2200:
                await update.message.reply_text(
                    f"⚠️ Caption je príliš dlhý ({len(new_caption)} znakov).\n"
                    f"Instagram povoľuje max 2200 znakov.\n\n"
                    f"Napíš kratší caption:"
                )
                return
            
            if not new_caption:
                await update.message.reply_text(
                    f"❌ Caption nemôže byť prázdny.\n\n"
                    f"Napíš nový caption alebo napíš 'zruš' pre zrušenie:"
                )
                return
            
            # Update caption in pending upload
            bot_state.set_pending_upload(
                user.id,
                pending.get('photo_id'),
                new_caption,
                pending.get('scheduled_time'),
                'user'  # Mark as user-provided
            )
            
            # Show confirmation again
            from apps.core.models import TelegramPhoto
            telegram_photo = TelegramPhoto.objects.get(id=pending.get('photo_id'))
            
            scheduled_time = pending.get('scheduled_time')
            if scheduled_time:
                time_info = f"⏰ Načasované na: {scheduled_time.strftime('%d.%m.%Y %H:%M')}"
            else:
                time_info = "⏰ Okamžité publikovanie"
            
            await update.message.reply_photo(
                photo=telegram_photo.telegram_file_id,
                caption=(
                    f"📝 Tvoj caption\n"
                    f"\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\n"
                    f"{new_caption}\n"
                    f"\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\n"
                    f"{time_info}\n\n"
                    f"👉 Tento caption sa použije pre príspevok.\n\n"
                    f"✅ Áno / 🔄 Znovu / ✏️ Uprav / ❌ Zruš"
                )
            )
            return
        
        # Check if user is waiting for schedule time
        if state.get('waiting_for') == 'schedule_time':
            # User odpovedá na otázku kedy má ísť post
            caption = state.get('caption')
            
            scheduled_time = parse_scheduled_time(text)
            
            if scheduled_time:
                bot_state.set_scheduled_time(user.id, scheduled_time)
                bot_state.set_caption(user.id, caption)
                
                await update.message.reply_text(
                    f"⏰ Skvelé! Načasujem na {scheduled_time.strftime('%d.%m. %H:%M')}\n\n"
                    f"📝 Caption: \"{caption}\"\n\n"
                    f"📸 Teraz mi pošli fotku!"
                )
            else:
                await update.message.reply_text(
                    f"🤔 Nerozumiem času. Skús napríklad:\n"
                    f"- \"o 10 minút\"\n"
                    f"- \"15:00\"\n"
                    f"- \"zajtra 10:00\""
                )
            return
        
        # Smart AI intent detection (rovnaké ako voice)
        if groq_ai.is_available():
            try:
                ai_result = groq_ai.process_voice_command(text)
                
                # Log AI decision for debugging
                logger.info(f"AI decision for '{text}': intent={ai_result.get('intent')}, scheduled_time={ai_result.get('scheduled_time')}, caption_len={len(ai_result.get('caption', ''))}")
                
                # If AI returned 'unknown' due to rate limit, try pattern matching
                if ai_result.get('intent') == 'unknown' and 'limit' in ai_result.get('response', '').lower():
                    logger.warning(f"AI rate limited, trying pattern matching for: {text}")
                    pattern_result = simple_pattern_matching(text)
                    
                    if pattern_result.get('intent') != 'unknown':
                        # Pattern matching succeeded - use it but inform user about AI limit
                        await update.message.reply_text(
                            f"ℹ️ AI je dočasne limited, používam zjednodušený režim.\n\n"
                            f"{ai_result.get('response', '')}"
                        )
                        # Use pattern matching result instead
                        ai_result = pattern_result
                    
            except Exception as e:
                logger.error(f"AI processing failed: {e}")
                await update.message.reply_text(
                    f"❌ Prepáč, mám problém spracovať tvoju požiadavku.\n\n"
                    f"Skús napríklad:\n"
                    f"• \"Nahraj fotku\"\n"
                    f"• \"Naplánuj post na 18:00\"\n"
                    f"• \"Vymysli caption\""
                )
                return
            
            # Check if needs clarification
            if ai_result.get('requires_clarification'):
                question = ai_result.get('clarification_question', 'Môžeš to upriesniť?')
                await update.message.reply_text(f"🤔 {question}")
                # Ulož kontext pre follow-up
                bot_state.set_intent(user.id, 'awaiting_clarification', original_text=text)
                return
            
            # Unknown intent - požiadaj o objasnenie
            if ai_result.get('intent') == 'unknown':
                response = ai_result.get('response', 'Nerozumiem presne čo chceš.')
                await update.message.reply_text(
                    f"🤔 {response}\n\n"
                    f"💡 Pomoc:\n"
                    f"• Pre okamžité nahratie: \"Nahraj fotku\"\n"
                    f"• Pre plánovanie: \"Naplánuj na 18:00\"\n"
                    f"• Pre vygenerovanie textu: \"Vymysli caption\""
                )
                return
            
            # Post to Instagram (immediately)
            if ai_result.get('intent') == 'post_to_instagram':
                # Use AI caption explicitly - don't fall back to full text if empty
                caption = ai_result.get('caption', '')
                response = ai_result.get('response', 'Pošli mi fotku!')
                requires_photo = ai_result.get('requires_photo', True)
                
                # If user just wants caption generation (no photo upload)
                if not requires_photo and caption:
                    await update.message.reply_text(
                        f"📝 Vytvoril som caption:\n\n"
                        f"──────────\n"
                        f"{caption}\n"
                        f"──────────\n\n"
                        f"💡 Môžeš ho použiť pre svoj príspevok!\n\n"
                        f"📸 Ak chceš, pošli mi fotku a nahrám ju s týmto caption."
                    )
                    # Save caption for potential photo upload
                    bot_state.set_caption(user.id, caption)
                    bot_state.set_intent(user.id, 'post_now', waiting_for='photo')
                else:
                    # User wants to upload photo
                    bot_state.set_caption(user.id, caption)
                    bot_state.set_intent(user.id, 'post_now', waiting_for='photo')
                    
                    # Build response message
                    if caption:
                        caption_text = f"\n\n📝 Caption: \"{caption}\""
                    else:
                        caption_text = "\n\n💡 Vymyslím pekný caption keď pošleš fotku!"
                    
                    await update.message.reply_text(
                        f"✅ {response}{caption_text}\n\n📸 Teraz mi pošli fotku!"
                    )
            
            # Schedule post
            elif ai_result.get('intent') == 'schedule_post':
                # Use AI caption explicitly - don't fall back to full text if empty
                caption = ai_result.get('caption', '')
                scheduled_time_str = ai_result.get('scheduled_time')
                
                bot_state.set_caption(user.id, caption)
                
                # Parse time
                if scheduled_time_str:
                    scheduled_time = parse_scheduled_time(scheduled_time_str)
                    
                    if scheduled_time:
                        bot_state.set_scheduled_time(user.id, scheduled_time)
                        
                        # Build response with caption status
                        if caption:
                            caption_text = f"\n📝 Caption: \"{caption}\""
                        else:
                            caption_text = "\n💡 Caption: Vymyslím automaticky pri fotke"
                        
                        await update.message.reply_text(
                            f"⏰ Načasujem príspevok na {scheduled_time.strftime('%d.%m. %H:%M')}{caption_text}\n\n📸 Teraz mi pošli fotku!"
                        )
                        return
                    else:
                        # Time parsing failed - ask for clarification
                        await update.message.reply_text(
                            f"🤔 Nerozumiem času \"{scheduled_time_str}\".\n\n"
                            f"Skús napríklad:\n"
                            f"• \"o 10 minút\"\n"
                            f"• \"15:00\"\n"
                            f"• \"zajtra o 10:00\"\n"
                            f"• \"dnes 18:30\""
                        )
                        bot_state.set_intent(user.id, 'schedule_post', waiting_for='schedule_time', caption=caption)
                        return
                
                # Ak sa nepodarilo parsovať čas
                await update.message.reply_text(
                    f"🤔 Na aký čas chceš naplánovať príspevok?\n\n"
                    f"Napríklad:\n"
                    f"- \"o 10 minút\"\n"
                    f"- \"15:00\"\n"
                    f"- \"zajtra o 10:00\""
                )
                bot_state.set_intent(user.id, 'schedule_post', waiting_for='schedule_time', caption=caption)
            
            # Create calendar event
            elif ai_result.get('intent') == 'create_calendar_event':
                from apps.calendar.services import GoogleCalendarService
                
                event_title = ai_result.get('event_title', 'Event')
                event_description = ai_result.get('event_description', '')
                event_location = ai_result.get('event_location', '')
                scheduled_time_str = ai_result.get('scheduled_time')
                duration_minutes = ai_result.get('duration_minutes', 60)
                
                if not scheduled_time_str:
                    await update.message.reply_text(
                        f"🤔 Na aký čas chceš vytvoriť event '{event_title}'?\n\n"
                        f"Napríklad: 'zajtra o 14:00', 'dnes 16:30', 'o 2 hodiny'"
                    )
                    return
                
                # Parse time
                scheduled_time = parse_scheduled_time(scheduled_time_str)
                
                if not scheduled_time:
                    await update.message.reply_text(
                        f"🤔 Nerozumiem času \"{scheduled_time_str}\".\n\n"
                        f"Skús napríklad: \"zajtra o 14:00\", \"dnes 16:30\""
                    )
                    return
                
                # Check if user is authenticated
                calendar_service = GoogleCalendarService(telegram_user_id=user.id)
                
                if not calendar_service.is_authenticated():
                    await update.message.reply_text(
                        f"🔐 Najprv sa musíš pripojiť ku Google Calendar!\n\n"
                        f"Použi príkaz /connect_calendar"
                    )
                    return
                
                await update.message.reply_text(f"📅 Vytváram event v kalendári...")
                
                # Create event
                from datetime import timedelta
                end_time = scheduled_time + timedelta(minutes=duration_minutes)
                
                result = await sync_to_async(calendar_service.create_event)(
                    summary=event_title,
                    start_time=scheduled_time,
                    end_time=end_time,
                    description=event_description,
                    location=event_location
                )
                
                if result.get('success'):
                    html_link = result.get('html_link', '')
                    await update.message.reply_text(
                        f"✅ Event pridaný do kalendára!\n\n"
                        f"📌 {event_title}\n"
                        f"🕒 {scheduled_time.strftime('%d.%m.%Y %H:%M')}\n"
                        f"⏱️ Trvanie: {duration_minutes} min\n"
                        f"{f'📍 {event_location}' if event_location else ''}\n\n"
                        f"🔗 {html_link}"
                    )
                else:
                    error_msg = result.get('error', 'Unknown error')
                    await update.message.reply_text(
                        f"❌ Nepodarilo sa vytvoriť event: {error_msg}"
                    )
            
            # List calendar events
            elif ai_result.get('intent') == 'list_calendar_events':
                from apps.calendar.services import GoogleCalendarService
                
                calendar_service = GoogleCalendarService(telegram_user_id=user.id)
                
                if not calendar_service.is_authenticated():
                    await update.message.reply_text(
                        f"🔐 Najprv sa musíš pripojiť ku Google Calendar!\n\n"
                        f"Použi príkaz /connect_calendar"
                    )
                    return
                
                await update.message.reply_text(f"📅 Kontrolujem kalendár...")
                
                # Get time filter
                time_filter = ai_result.get('time_filter', None)
                if time_filter == 'dnes':
                    days_ahead = 1
                elif time_filter == 'zajtra':
                    days_ahead = 2
                elif time_filter == 'týždeň':
                    days_ahead = 7
                else:
                    days_ahead = 7  # Default week
                
                events = await sync_to_async(calendar_service.get_upcoming_events)(
                    max_results=10,
                    days_ahead=days_ahead
                )
                
                if not events:
                    await update.message.reply_text(
                        f"📅 Nemáš žiadne nadchádzajúce eventy!\n\n"
                        f"✨ Užij si voľný čas! 😊"
                    )
                    return
                
                # Build events list
                message = f"📅 **Tvoje eventy:**\n\n"
                for i, event in enumerate(events[:10], 1):
                    from dateutil import parser as date_parser
                    start_str = event['start']
                    
                    if 'T' in start_str:
                        start_dt = date_parser.parse(start_str)
                        time_str = start_dt.strftime('%d.%m. %H:%M')
                    else:
                        time_str = start_str
                    
                    message += f"{i}. **{event['summary']}**\n"
                    message += f"   🕒 {time_str}\n"
                    if event.get('location'):
                        message += f"   📍 {event['location']}\n"
                    message += "\n"
                
                await update.message.reply_text(message, parse_mode='Markdown')
            
            # Delete calendar event
            elif ai_result.get('intent') == 'delete_calendar_event':
                await update.message.reply_text(
                    f"🗑️ Zmazanie eventu\n\n"
                    f"Momentálne prosím použi Google Calendar aplikáciu.\n"
                    f"Funkcia mazania cez bota je vo vývoji! 🚧"
                )
            
            # Other intents (questions, etc.)
            else:
                response = ai_result.get('response', 'Rozumiem!')
                await update.message.reply_text(f"💬 {response}")
        else:
            # Fallback without AI
            response = f"📝 Dostal som tvoju správu:\n\n{text}\n\n✅ Bot funguje správne!"
            await update.message.reply_text(response)

    async def voice_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle voice messages - transcribe and use AI to understand intent"""
        user = update.effective_user
        logger.info(f"User {user.id} sent voice message")
        
        await update.message.reply_text("🎤 Prijímam hlasovú správu...")
        
        try:
            # Download voice file
            voice_file = await update.message.voice.get_file()
            
            # Save to temp file
            with tempfile.NamedTemporaryFile(suffix='.ogg', delete=False) as tmp_file:
                await voice_file.download_to_drive(tmp_file.name)
                voice_path = tmp_file.name
            
            await update.message.reply_text("🔄 Prepísujem hlasovku...")
            
            # Transcribe using Whisper
            whisper = WhisperSpeechService()
            text = whisper.transcribe_audio(voice_path)
            
            # Clean up temp file
            os.unlink(voice_path)
            
            if not text:
                await update.message.reply_text("❌ Nepodarilo sa prepísať hlasovku")
                return
            
            text = text.strip()
            logger.info(f"User {user.id} transcription: {text}")
            
            # Show transcription
            await update.message.reply_text(f"📝 Prepis: \"{text}\"\n\n🤖 Premýšľam...")
            
            # Process with AI
            if groq_ai.is_available():
                try:
                    ai_result = groq_ai.process_voice_command(text)
                    
                    # If AI returned 'unknown' due to rate limit, try pattern matching
                    if ai_result.get('intent') == 'unknown' and 'limit' in ai_result.get('response', '').lower():
                        logger.warning(f"AI rate limited, trying pattern matching for voice: {text}")
                        pattern_result = simple_pattern_matching(text)
                        
                        if pattern_result.get('intent') != 'unknown':
                            # Pattern matching succeeded
                            await update.message.reply_text(
                                f"ℹ️ AI je dočasne limited, používam zjednodušený režim.\n\n"
                                f"{pattern_result.get('response', '')}"
                            )
                            # Use pattern matching result
                            ai_result = pattern_result
                    
                    # Check if needs clarification
                    if ai_result.get('requires_clarification'):
                        question = ai_result.get('clarification_question', 'Môžeš to upriesniť?')
                        await update.message.reply_text(f"🤔 {question}")
                        bot_state.set_intent(user.id, 'clarification', waiting_for='clarification')
                        return
                    
                    # If wants to post to Instagram (immediately)
                    if ai_result.get('intent') == 'post_to_instagram' and ai_result.get('requires_photo'):
                        caption = ai_result.get('caption', text)
                        response = ai_result.get('response', 'Pošli mi fotku!')
                        
                        bot_state.set_caption(user.id, caption)
                        bot_state.set_intent(user.id, 'post_now', waiting_for='photo')
                        
                        await update.message.reply_text(
                            f"✅ {response}\n\n"
                            f"📸 Caption pripravený:\n\"{caption}\"\n\n"
                            f"Teraz mi pošli fotku!"
                        )
                    
                    # If wants to schedule post
                    elif ai_result.get('intent') == 'schedule_post':
                        caption = ai_result.get('caption', text)
                        scheduled_time_str = ai_result.get('scheduled_time')
                        
                        bot_state.set_caption(user.id, caption)
                        
                        # Parse time
                        if scheduled_time_str:
                            scheduled_time = parse_scheduled_time(scheduled_time_str)
                            
                            if scheduled_time:
                                bot_state.set_scheduled_time(user.id, scheduled_time)
                                await update.message.reply_text(
                                    f"⏰ Načasujem príspevok na {scheduled_time.strftime('%d.%m. %H:%M')}\n\n"
                                    f"📝 Caption: \"{caption}\"\n\n"
                                    f"📸 Teraz mi pošli fotku!"
                                )
                                return
                        
                        # Ak sa nepodarilo parsovať čas, opýtaj sa
                        await update.message.reply_text(
                            f"🤔 Na aký čas chceš naplánovať príspevok?\n\n"
                            f"Napríklad:\n"
                            f"- \"o 10 minút\"\n"
                            f"- \"15:00\"\n"
                            f"- \"zajtra o 10:00\""
                        )
                        bot_state.set_intent(user.id, 'schedule_post', waiting_for='schedule_time', caption=caption)
                    else:
                        # Other intents (questions, etc.)
                        response = ai_result.get('response', 'Rozumiem!')
                        await update.message.reply_text(f"💬 {response}")
                        
                except Exception as e:
                    logger.error(f"AI processing failed for voice: {e}")
                    # Fallback to simple text storage
                    bot_state.set_caption(user.id, text)
                    await update.message.reply_text(
                        f"⚠️ AI momentálne nedostupné, používam jednoduchý režim.\n\n"
                        f"✅ Text uložený ako caption:\n\"{text}\"\n\n"
                        f"📸 Teraz mi pošli fotku a nahrám ju na Instagram!"
                    )
            else:
                # Fallback without AI
                bot_state.set_caption(user.id, text)
                await update.message.reply_text(
                    f"✅ Text uložený ako caption:\n\n\"{text}\"\n\n"
                    f"📸 Teraz mi pošli fotku a nahrám ju na Instagram!"
                )
                
        except Exception as e:
            logger.error(f"Voice processing error: {e}")
            await update.message.reply_text(f"❌ Chyba pri spracovaní hlasovky: {str(e)}")

    async def photo_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle photo messages - upload to Instagram (immediate or scheduled)"""
        user = update.effective_user
        logger.info(f"User {user.id} sent photo")
        
        # Debug: Log current state
        state_info = bot_state.get_full_context(user.id)
        logger.info(f"User {user.id} state: {state_info}")
        
        await update.message.reply_text("📸 Prijímam fotku...")
        
        try:
            # Get largest photo
            photo = update.message.photo[-1]
            photo_file = await photo.get_file()
            
            # Download to temp file with error handling
            try:
                with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp_file:
                    await photo_file.download_to_drive(tmp_file.name)
                    temp_path = tmp_file.name
            except Exception as download_error:
                logger.error(f"Photo download failed: {download_error}")
                await update.message.reply_text(
                    f"❌ Nepodarilo sa stiahnuť fotku.\n\n"
                    f"Skús to prosím znova alebo použi inú fotku."
                )
                return
            
            # Get caption (from bot state or message)
            caption = bot_state.get_caption(user.id, clear=True)  # Clear after getting
            caption_source = 'user'  # Default: user provided
            
            if not caption and update.message.caption:
                caption = update.message.caption
                caption_source = 'user'
            
            # 🤖 AUTOMATICKÁ GENERÁCIA CAPTION
            # Ak je caption prázdny ALEBO príliš dlhý (AI zlyhalo a použilo celý input)
            if not caption or len(caption) > 150:
                if caption and len(caption) > 150:
                    logger.info(f"⚠️ Caption too long ({len(caption)} chars), generating new one")
                    original_prompt = caption
                else:
                    logger.info(f"⚠️ No caption found for user {user.id}, generating automatically")
                    original_prompt = None
                
                # Inform user about AI generation
                await update.message.reply_text("🤖 Vytváram popis pre fotku...")
                
                # Vygeneruj pekný caption pomocou AI
                try:
                    if groq_ai.is_available():
                        if original_prompt:
                            caption = groq_ai.generate_caption(original_prompt, photo_context="fotka z Telegramu")
                        else:
                            caption = groq_ai.generate_caption("Pekná fotka", photo_context="fotka z Telegramu")
                        logger.info(f"✨ AI generated caption: {caption}")
                        caption_source = 'ai'
                    else:
                        # AI nedostupné - použijem random hashtagy
                        logger.warning("AI not available for caption generation, using random hashtags")
                        caption = get_random_hashtags(10)
                        caption_source = 'fallback'
                        await update.message.reply_text(
                            f"💡 AI je momentálne nedostupné, použijem náhodné hashtagy.\n"
                            f"Môžeš ho upraviť pred publikováním."
                        )
                except Exception as e:
                    # Fallback na random hashtagy pri akejkoľvek chybe (aj rate limit)
                    logger.error(f"Caption generation error: {e}, using random hashtags")
                    caption = get_random_hashtags(10)
                    caption_source = 'fallback'
                    await update.message.reply_text(
                        f"⚠️ AI je preťažené (rate limit). Použijem náhodné hashtagy.\n"
                        f"Môžeš ho upraviť kliknutím na ✏️ Uprav."
                    )
            
            logger.info(f"Caption for user {user.id}: {caption}")
            
            # Check if photo already exists, if yes update it
            telegram_photo, created = await sync_to_async(TelegramPhoto.objects.get_or_create)(
                telegram_file_id=photo.file_id,
                defaults={
                    'telegram_user_id': user.id,
                    'caption': caption
                }
            )
            
            # Update caption if not created (already exists)
            if not created:
                telegram_photo.caption = caption
                await sync_to_async(telegram_photo.save)()
            
            # Save the actual file (skip if already exists)
            if created or not telegram_photo.image:
                with open(temp_path, 'rb') as f:
                    await sync_to_async(telegram_photo.image.save)(
                        f'photo_{user.id}_{photo.file_id[:20]}.jpg',
                        File(f),
                        save=True
                    )
            
            # 🎨 AUTOMATICKÉ PRISPÔSOBENIE PRE INSTAGRAM
            # Skontroluj a uprav aspect ratio ak treba
            try:
                image_path = await sync_to_async(telegram_photo.get_local_path)()
                
                # Získaj info o fotke
                def get_info():
                    return InstagramImageProcessor.get_image_info(image_path)
                image_info = await sync_to_async(get_info)()
                
                if image_info and image_info['needs_adjustment']:
                    logger.info(f"📐 Image needs adjustment: {image_info['aspect_ratio']:.2f}")
                    await update.message.reply_text(
                        f"📐 Prispôsobujem fotku pre Instagram...\n"
                        f"   Pôvodný formát: {image_info['width']}x{image_info['height']}"
                    )
                    
                    # Process image
                    def process_image():
                        return InstagramImageProcessor.process_for_instagram(image_path)
                    await sync_to_async(process_image)()
                    
                    logger.info(f"✅ Image processed for Instagram")
                else:
                    logger.info(f"✅ Image aspect ratio OK: {image_info['aspect_ratio']:.2f}")
                    
            except Exception as e:
                logger.error(f"Image processing error: {e}")
                # Pokračuj aj keď processing zlyhá
            
            # Clean up temp file
            os.unlink(temp_path)
            
            # Get scheduled time (don't clear yet - need it for confirmation)
            scheduled_time = bot_state.get_scheduled_time(user.id, clear=False)
            
            # Store pending upload and request confirmation
            bot_state.set_pending_upload(user.id, telegram_photo.id, caption, scheduled_time, caption_source)
            
            # Prepare time info
            if scheduled_time:
                time_info = f"⏰ Načasované na: {scheduled_time.strftime('%d.%m.%Y %H:%M')}"
                logger.info(f"🕒 User {user.id} has scheduled_time: {scheduled_time}")
            else:
                time_info = "⏰ Okamžité publikovanie"
                logger.info(f"📤 User {user.id} - immediate upload requested")
            
            # Prepare caption source info
            if caption_source == 'ai':
                caption_info = "🤖 Caption vygenerovaný AI"
            elif caption_source == 'fallback':
                caption_info = "� Náhodné hashtagy"
            else:
                caption_info = "📝 Tvoj caption"
            
            # Show photo preview with caption and confirmation buttons
            await update.message.reply_photo(
                photo=photo.file_id,
                caption=(
                    f"{caption_info}\n"
                    f"\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\n"
                    f"{caption}\n"
                    f"\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\n"
                    f"{time_info}\n\n"
                    f"👉 Tento caption sa použije pre príspevok.\n\n"
                    f"✅ Áno (publikováť tak\u00fdto)\n"
                    f"🔄 Znovu (vygenerovať iný)\n"
                    f"✏️ Uprav (napísať vlastný)\n"
                    f"❌ Zruš (nepublikovať)"
                )
            )
            
            logger.info(f"✅ Pending upload stored for user {user.id}, waiting for confirmation")
                
        except Exception as e:
            logger.error(f"Photo processing error: {e}")
            await update.message.reply_text(f"❌ Chyba pri spracovaní fotky: {str(e)}")

    def handle(self, *args, **options):
        self.stdout.write('🤖 Starting Telegram bot...')
        
        # Check required settings
        if not settings.TELEGRAM_BOT_TOKEN:
            self.stdout.write(self.style.ERROR('❌ TELEGRAM_BOT_TOKEN not set'))
            return
        
        if settings.INSTAGRAM_USE_GRAPH_API:
            # Check if token exists in database or env
            from apps.instagram.models import InstagramToken
            token_in_db = InstagramToken.objects.filter(
                account_id=settings.INSTAGRAM_BUSINESS_ACCOUNT_ID
            ).exists()
            
            if not token_in_db and not settings.INSTAGRAM_ACCESS_TOKEN:
                self.stdout.write(self.style.WARNING(
                    '⚠️  No Instagram token found in database or .env\n'
                    '   Run: python manage.py init_instagram_token --help'
                ))
            if not settings.INSTAGRAM_BUSINESS_ACCOUNT_ID:
                self.stdout.write(self.style.WARNING('⚠️  INSTAGRAM_BUSINESS_ACCOUNT_ID not set'))
        
        if not settings.PUBLIC_BASE_URL or settings.PUBLIC_BASE_URL == 'http://localhost:8000':
            self.stdout.write(self.style.WARNING(
                '⚠️  PUBLIC_BASE_URL is localhost - Instagram won\'t be able to access photos!\n'
                '   Set PUBLIC_BASE_URL to your ngrok/public URL in .env'
            ))
        
        # Create application
        application = Application.builder().token(settings.TELEGRAM_BOT_TOKEN).build()
        
        # Add handlers
        application.add_handler(CommandHandler("start", self.start_command))
        application.add_handler(CommandHandler("connect_calendar", self.connect_calendar_command))
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.text_message))
        application.add_handler(MessageHandler(filters.VOICE, self.voice_message))
        application.add_handler(MessageHandler(filters.PHOTO, self.photo_message))
        
        # Start polling
        self.stdout.write(self.style.SUCCESS('✅ Bot started successfully!'))
        self.stdout.write('📱 Ready to receive messages...')
        application.run_polling(allowed_updates=["message"])
