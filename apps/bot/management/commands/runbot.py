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
    
    # ==== CALENDAR EVENT METHODS ====
    
    def set_pending_calendar_event(
        self, 
        user_id: int, 
        event_title: str, 
        start_time, 
        end_time=None,
        description: str = '',
        location: str = '',
        duration_minutes: int = 60
    ):
        """
        Nastav kalendárový event čo čaká na potvrdenie
        
        Args:
            user_id: Telegram user ID
            event_title: Názov eventu
            start_time: Začiatok eventu (datetime)
            end_time: Koniec eventu (optional)
            description: Popis eventu
            location: Lokácia
            duration_minutes: Trvanie v minútach (default 60)
        """
        state = self.get_state(user_id)
        state['pending_calendar'] = {
            'event_title': event_title,
            'start_time': start_time,
            'end_time': end_time,
            'description': description,
            'location': location,
            'duration_minutes': duration_minutes
        }
        state['waiting_for'] = 'calendar_confirmation'
        state['needs_confirmation'] = True
        logger.info(f"User {user_id} pending calendar event: {event_title} at {start_time}")
    
    def get_pending_calendar_event(self, user_id: int) -> dict:
        """Získaj pending calendar event info"""
        state = self.get_state(user_id)
        return state.get('pending_calendar', {})
    
    def clear_pending_calendar_event(self, user_id: int):
        """Vyčisti pending calendar event"""
        state = self.get_state(user_id)
        state['pending_calendar'] = None
        state['needs_confirmation'] = False
        state['waiting_for'] = None
    
    def update_pending_calendar_field(self, user_id: int, field: str, value):
        """Uprav konkrétne pole v pending calendar event"""
        state = self.get_state(user_id)
        if 'pending_calendar' in state and state['pending_calendar']:
            state['pending_calendar'][field] = value
            logger.info(f"Updated calendar field '{field}' for user {user_id}")


bot_state = BotState()
instagram_service = InstagramService()  # Respects INSTAGRAM_USE_GRAPH_API from settings


def parse_scheduled_time(time_str: str):
    """
    Komplexný parser pre slovenské časové výrazy
    
    Podporuje:
    - Relatívne dni: dnes, zajtra, pozajtra, včera, predvčerom
    - Dni v týždni: pondelok, utorok, streda...
    - Relatívne úseky: o/za N minút/hodín/dní/týždňov/mesiacov
    - Modifikátory: budúci, minulý, tento, nasledujúci
    - Date ranges: od X do Y, X - Y
    - Absolútny čas: 15:00, 5.3.2026 14:00
    
    Returns:
    - Single datetime object pre jednoduchý event
    - Dictionary {'start': datetime, 'end': datetime, 'multi_day': True} pre multi-day event
    """
    from datetime import datetime, timedelta
    import re
    
    now = datetime.now()
    time_str_lower = time_str.lower().strip()
    
    # ======================
    # 1. DATE RANGE PATTERNS (multi-day events)
    # ======================
    range_patterns = [
        r'od\s+(.+?)\s+do\s+(.+)',  # "od zajtra do nedele"
        r'from\s+(.+?)\s+to\s+(.+)',  # "from tomorrow to sunday"
        r'(.+?)\s*-\s*(.+)',  # "5.3 - 10.3" or "zajtra - utorok"
        r'(.+?)\s+a[žz]\s+(.+)',  # "zajtra až utorok"
    ]
    
    for pattern in range_patterns:
        match = re.search(pattern, time_str_lower, re.IGNORECASE)
        if match:
            start_str = match.group(1).strip()
            end_str = match.group(2).strip()
            
            # Skip if it looks like a time range (e.g., "10 - 15" without context)
            if start_str.isdigit() and end_str.isdigit() and len(start_str) <= 2:
                continue
            
            logger.info(f"Detected date range: '{start_str}' to '{end_str}'")
            
            try:
                # Parse start date (recursive)
                start_time = parse_scheduled_time(start_str)
                if isinstance(start_time, dict):
                    start_time = start_time['start']
                
                # Parse end date (recursive)
                end_time = parse_scheduled_time(end_str)
                if isinstance(end_time, dict):
                    end_time = end_time['end']
                
                if start_time and end_time:
                    # Ensure start is before end
                    if end_time <= start_time:
                        # If end is before start, assume end is next occurrence (e.g., Fri-Mon)
                        end_time += timedelta(days=7)
                    
                    # For all-day events (no specific time), set end to 23:59
                    if start_time.hour == 0 and start_time.minute == 0:
                        end_time = end_time.replace(hour=23, minute=59, second=59)
                    
                    logger.info(f"Parsed date range: {start_time} to {end_time}")
                    return {
                        'start': start_time,
                        'end': end_time,
                        'multi_day': True
                    }
            except Exception as e:
                logger.error(f"Error parsing date range: {e}")
                # Fall through to regular parsing
    
    # ======================
    # 2. RELATIVE DAYS (priorita!)
    # ======================
    relative_days_map = {
        # Current
        'dnes': 0,
        'today': 0,
        
        # Future
        'zajtra': 1,
        'tomorrow': 1,
        'pozajtra': 2,
        'pozajtre': 2,
        'popozajtra': 3,
        'popozajtre': 3,
        
        # Past
        'včera': -1,
        'vcera': -1,
        'yesterday': -1,
        'predvčerom': -2,
        'predvcerom': -2,
        'prepredvčerom': -3,
        'prepredvcerom': -3,
    }
    
    # Check for exact match or word boundary match
    for slovak_word, days_offset in relative_days_map.items():
        # Match whole word or word followed by space/time
        if re.search(rf'\b{re.escape(slovak_word)}\b', time_str_lower):
            target_day = now + timedelta(days=days_offset)
            
            # Check if there's a time component (HH:MM)
            time_match = re.search(r'(\d{1,2})[:\.](\d{2})', time_str_lower)
            if time_match:
                hour = int(time_match.group(1))
                minute = int(time_match.group(2))
                return target_day.replace(hour=hour, minute=minute, second=0, microsecond=0)
            else:
                # No specific time - return start of day
                return target_day.replace(hour=0, minute=0, second=0, microsecond=0)
    
    # ======================
    # 3. DAYS OF WEEK
    # ======================
    slovak_weekdays = {
        'pondelok': 0, 'pondělok': 0, 'po': 0,
        'utorok': 1, 'útorok': 1, 'ut': 1,
        'streda': 2, 'středa': 2, 'st': 2, 'str': 2,
        'štvrtok': 3, 'stvrtok': 3, 'čtvrtek': 3, 'št': 3,
        'piatok': 4, 'pátek': 4, 'pi': 4, 'pia': 4,
        'sobota': 5, 'so': 5, 'sob': 5,
        'nedeľa': 6, 'nedela': 6, 'neděle': 6, 'ne': 6, 'ned': 6,
    }
    
    for slovak_day, target_weekday in slovak_weekdays.items():
        if re.search(rf'\b{re.escape(slovak_day)}\b', time_str_lower):
            # Calculate days until target weekday
            current_weekday = now.weekday()
            days_ahead = target_weekday - current_weekday
            
            # Check for modifiers
            if any(word in time_str_lower for word in ['budúci', 'buduci', 'nasledujúci', 'nasledujuci', 'ďalší', 'ďalsi', 'dalsi', 'next']):
                # Next week's occurrence
                days_ahead += 7
            elif any(word in time_str_lower for word in ['minulý', 'minuly', 'predošlý', 'predosly', 'posledný', 'posledny', 'last']):
                # Last week's occurrence
                days_ahead -= 7
            else:
                # Default: next occurrence (if today is Wed and you say "Mon", it means next Mon)
                if days_ahead <= 0:
                    days_ahead += 7
            
            target_day = now + timedelta(days=days_ahead)
            
            # Check for time component
            time_match = re.search(r'(\d{1,2})[:\.](\d{2})', time_str_lower)
            if time_match:
                hour = int(time_match.group(1))
                minute = int(time_match.group(2))
                return target_day.replace(hour=hour, minute=minute, second=0, microsecond=0)
            else:
                return target_day.replace(hour=0, minute=0, second=0, microsecond=0)
    
    # ======================
    # 4. RELATIVE TIME UNITS (o/za N jednotiek)
    # ======================
    # Patterns for relative time with proper Slovak declension
    relative_patterns = [
        # Minutes (minúta, minúty, minút)
        (r'[oz]a?\s+(\d+)\s+min[uúů]t[uúyaě]?', 'minutes'),
        # Hours (hodina, hodiny, hodín)
        (r'[oz]a?\s+(\d+)\s+hodin[uyaeěí]?', 'hours'),
        # Days (deň, dni, dní)
        (r'[oz]a?\s+(\d+)\s+d(eň|ni|ní|en|ny)', 'days'),
        # Weeks (týždeň, týždne, týždňov)
        (r'[oz]a?\s+(\d+)\s+t[yý][žz](deň|dne|dňov|den)', 'weeks'),
        # Months (mesiac, mesiace, mesiacov)
        (r'[oz]a?\s+(\d+)\s+mesia(c|ce|cov)', 'months'),
        # Years (rok, roky, rokov)
        (r'[oz]a?\s+(\d+)\s+rok[uyov]*', 'years'),
    ]
    
    for pattern, unit in relative_patterns:
        match = re.search(pattern, time_str_lower)
        if match:
            value = int(match.group(1))
            logger.info(f"Parsed relative time: {value} {unit}")
            
            if unit == 'minutes':
                return now + timedelta(minutes=value)
            elif unit == 'hours':
                return now + timedelta(hours=value)
            elif unit == 'days':
                return now + timedelta(days=value)
            elif unit == 'weeks':
                return now + timedelta(weeks=value)
            elif unit == 'months':
                return now + timedelta(days=value * 30)  # Approximation
            elif unit == 'years':
                return now + timedelta(days=value * 365)  # Approximation
    
    # ======================
    # 5. SPECIAL PHRASES
    # ======================
    special_phrases = {
        # Week-related
        r'\b(o|za)\s+t[yý][žz]de[ňn]\b': timedelta(weeks=1),
        r'\bbud[uú]ci\s+t[yý][žz]de[ňn]\b': timedelta(weeks=1),
        r'\bkoniec\s+t[yý][žz]d[ňn]a\b': timedelta(days=(6 - now.weekday()) if now.weekday() < 6 else 0),  # This/next Sunday
        
        # Month-related
        r'\b(o|za)\s+mesia[c]\b': timedelta(days=30),
        r'\bbud[uú]ci\s+mesia[c]\b': timedelta(days=30),
        
        # Year-related
        r'\b(o|za)\s+rok\b': timedelta(days=365),
        r'\bbud[uú]ci\s+rok\b': timedelta(days=365),
    }
    
    for phrase_pattern, delta in special_phrases.items():
        if re.search(phrase_pattern, time_str_lower):
            return now + delta
    
    # ======================
    # 6. ABSOLUTE DATE/TIME (fallback)
    # ======================
    try:
        from dateutil import parser as dateutil_parser
        
        # Last resort: try dateutil parser with English translations
        time_str_en = time_str_lower
        
        # Replace remaining Slovak words not caught above
        replacements = {
            'dnes': 'today',
            'zajtra': 'tomorrow',
            'pozajtra': 'in 2 days',
        }
        for sk, en in replacements.items():
            time_str_en = time_str_en.replace(sk, en)
        
        scheduled_time = dateutil_parser.parse(time_str_en, fuzzy=True, dayfirst=True)
        
        # If parsed time is in the past and no explicit date, assume next occurrence
        if scheduled_time < now and '.' not in time_str and '/' not in time_str:
            scheduled_time += timedelta(days=1)
        
        return scheduled_time
        
    except Exception as e:
        logger.error(f"Error parsing time '{time_str}': {e}")
        return None


def simple_pattern_matching(text: str) -> dict:
    """
    Fallback pattern matching pre základné príkazy keď AI nie je dostupná
    Používa regex pre rozpoznanie základných vzor
    
    PRIORITA:
    0. Explicitné zmienky služieb (kalendár/instagram)
    1. Google Calendar eventy
    2. Instagram plánovanie
    3. Instagram okamžité postovanie
    """
    import re
    text_lower = text.lower()
    
    logger.info(f"Pattern matching for: '{text}'")
    
    # ==============================================================
    # PRIORITA 0: EXPLICITNÉ ZMIENKY SLUŽIEB (najvyššia priorita!)
    # ==============================================================
    
    # Explicitné kalendár keywords (slovensky aj anglicky)
    explicit_calendar = [
        'kalendár', 'kalendar', 'calendar', 'kalendáru', 'kalendaru',
        'kalendári', 'kalendari', 'do kalendára', 'do kalendara',
        'v kalendári', 'v kalendari', 'na kalendár', 'na kalendar',
        'google calendar', 'google kalendár', 'gcal'
    ]
    
    # Explicitné instagram keywords
    explicit_instagram = [
        'instagram', 'insta', 'ig', 'instagramu', 'na instagram',
        'do instagramu', 'na insta', 'instagram post', 'insta post'
    ]
    
    has_explicit_calendar = any(keyword in text_lower for keyword in explicit_calendar)
    has_explicit_instagram = any(keyword in text_lower for keyword in explicit_instagram)
    
    # Ak je explicitne uvedený kalendár a NIE instagram → určite calendar
    if has_explicit_calendar and not has_explicit_instagram:
        logger.info("✓ EXPLICIT CALENDAR detected (no Instagram mention)")
        
        # Extract time if present
        time_pattern = r'\b\d{1,2}:\d{2}\b'
        time_match = re.search(time_pattern, text)
        scheduled_time = time_match.group(0) if time_match else None
        
        # Extract date/time expressions
        date_expressions = [
            'dnes', 'zajtra', 'pozajtra', 'včera', 'pozajtre',
            'pondelok', 'utorok', 'streda', 'štvrtok', 'stvrtok', 
            'piatok', 'sobota', 'sobotu', 'nedeľa', 'nedelu',
            'budúci', 'buduci', 'minulý', 'minuly', 'tento', 'túto', 'tuto',
            'nasledujúci', 'nasledujuci', 'o týždeň', 'o tyzden', 'o mesiac'
        ]
        found_date = None
        for expr in date_expressions:
            if expr in text_lower:
                found_date = expr
                break
        
        # Combine date and time if both present
        if found_date and scheduled_time:
            full_time = f"{found_date} {scheduled_time}"
        elif scheduled_time:
            full_time = scheduled_time
        elif found_date:
            full_time = found_date
        else:
            full_time = None
        
        return {
            'intent': 'create_calendar_event',
            'scheduled_time': full_time,
            'confidence': 0.9,  # High confidence for explicit mention
            'response': 'Vytvárám event v kalendári. Aký má byť názov?',
            'requires_clarification': True,
            'requires_photo': False
        }
    
    # Ak je explicitne uvedený instagram a NIE kalendár → určite instagram
    if has_explicit_instagram and not has_explicit_calendar:
        logger.info("✓ EXPLICIT INSTAGRAM detected (no Calendar mention)")
        
        # Check if scheduling or immediate post
        time_pattern = r'\b\d{1,2}:\d{2}\b'
        time_match = re.search(time_pattern, text)
        
        schedule_keywords = ['naplánuj', 'naplanuj', 'naplánovať', 'načasuj', 'na čas', 'na cas', 'o minút', 'za minút']
        has_schedule = any(keyword in text_lower for keyword in schedule_keywords) or time_match
        
        if has_schedule:
            # Scheduled post
            scheduled_time = time_match.group(0) if time_match else None
            if not scheduled_time:
                # Try relative time
                rel_match = re.search(r'o\s+(\d+)\s+minút', text_lower)
                if rel_match:
                    scheduled_time = f"o {rel_match.group(1)} minút"
                elif 'zajtra' in text_lower:
                    scheduled_time = "zajtra"
            
            return {
                'intent': 'schedule_post',
                'caption': '',
                'scheduled_time': scheduled_time,
                'confidence': 0.9,
                'response': 'Naplánovanie Instagram postu. Pošli fotku!',
                'requires_photo': True
            }
        else:
            # Immediate post
            return {
                'intent': 'post_to_instagram',
                'caption': '',
                'confidence': 0.9,
                'response': 'V poriadku! Pošli fotku pre Instagram.',
                'requires_photo': True
            }
    
    # Ak sú uvedené OBE služby (nejednoznačné) → rozhoduj podľa kontextu
    if has_explicit_calendar and has_explicit_instagram:
        logger.warning("⚠ Both Calendar AND Instagram mentioned - detecting based on context")
        # Check which service keyword is closer to action verbs
        calendar_verbs = ['pridaj', 'vytvor', 'naplánuj', 'zaznam', 'zaznamenaj', 'ulož']
        instagram_verbs = ['nahraj', 'postni', 'zdieľaj', 'publikuj', 'daj']
        
        has_calendar_verb = any(verb in text_lower for verb in calendar_verbs)
        has_instagram_verb = any(verb in text_lower for verb in instagram_verbs)
        
        if has_calendar_verb and not has_instagram_verb:
            logger.info("→ Context suggests CALENDAR")
            # Route to calendar (same as above)
            time_match = re.search(r'\b\d{1,2}:\d{2}\b', text)
            return {
                'intent': 'create_calendar_event',
                'scheduled_time': time_match.group(0) if time_match else None,
                'confidence': 0.7,
                'response': 'Vytvárám event v kalendári. Aký má byť názov?',
                'requires_clarification': True,
                'requires_photo': False
            }
        elif has_instagram_verb and not has_calendar_verb:
            logger.info("→ Context suggests INSTAGRAM")
            return {
                'intent': 'post_to_instagram',
                'caption': '',
                'confidence': 0.7,
                'response': 'V poriadku! Pošli fotku pre Instagram.',
                'requires_photo': True
            }
    
    # ==============================================================
    # PRIORITA 1: CALENDAR EVENT DETECTION (implicit keywords)
    # ==============================================================
    
    calendar_event_keywords = [
        'event', 'meeting', 'schôdza', 'schôdzka', 'schdza', 'schodzka',
        'stretnutie', 'stretko', 'stretka', 'termin', 'termín',
        'udalosť', 'udalost', 'akcia', 'konferencia', 'call',
        'videohovor', 'webinar', 'workshop', 'seminár', 'seminar',
        'prezentácia', 'prezentacia', 'deň', 'den', 'oslava'
    ]
    calendar_verbs = [
        'pridaj', 'vytvor', 'naplánuj', 'naplanuj', 'naplánovať',
        'začasuj', 'načasuj', 'zaznam', 'zaznamenaj', 'zaznamenat',
        'ulož', 'uloz', 'zapíš', 'zapis', 'poznač', 'poznac'
    ]
    
    has_calendar_keyword = any(keyword in text_lower for keyword in calendar_event_keywords)
    has_calendar_verb = any(verb in text_lower for verb in calendar_verbs)
    
    # Strong indicators for calendar (not Instagram)
    strong_calendar_indicators = [
        'pridaj event', 'vytvor event', 'nový event', 'novy event', 'nová udalosť',
        'meeting', 'schôdza', 'schdza', 'stretnutie', 'stretko',
        'zaznam', 'zaznamenaj', 'poznač si', 'poznac si'
    ]
    has_strong_calendar = any(indicator in text_lower for indicator in strong_calendar_indicators)
    
    if has_strong_calendar or (has_calendar_keyword and has_calendar_verb):
        logger.info("✓ IMPLICIT CALENDAR event detected")
        
        # Extract time if present
        time_pattern = r'\b\d{1,2}:\d{2}\b'
        time_match = re.search(time_pattern, text)
        scheduled_time = time_match.group(0) if time_match else None
        
        # Extract date/time expressions
        date_expressions = [
            'dnes', 'zajtra', 'pozajtra', 'včera', 'pozajtre',
            'pondelok', 'utorok', 'streda', 'štvrtok', 'stvrtok',
            'piatok', 'sobota', 'sobotu', 'nedeľa', 'nedelu',
            'budúci', 'buduci', 'minulý', 'minuly', 'tento', 'túto', 'tuto'
        ]
        found_date = None
        for expr in date_expressions:
            if expr in text_lower:
                found_date = expr
                break
        
        # Combine date and time
        if found_date and scheduled_time:
            full_time = f"{found_date} {scheduled_time}"
        elif scheduled_time:
            full_time = scheduled_time
        elif found_date:
            full_time = found_date
        else:
            full_time = None
        
        return {
            'intent': 'create_calendar_event',
            'scheduled_time': full_time,
            'confidence': 0.7,
            'response': 'Vytvárám event. Aký má byť názov?',
            'requires_clarification': True,
            'requires_photo': False
        }
    
    # ==============================================================
    # PRIORITA 2: INSTAGRAM SCHEDULING
    # ==============================================================
    
    schedule_keywords = [
        'naplánuj', 'naplanuj', 'naplánovať', 'načasuj', 'nacasuj',
        'na dnes', 'o dnes', 'na zajtra', 'o zajtra', 'o minút', 'za minút'
    ]
    time_pattern = r'\b\d{1,2}:\d{2}\b'  # HH:MM format
    
    has_schedule_keyword = any(keyword in text_lower for keyword in schedule_keywords)
    has_time_format = re.search(time_pattern, text)
    
    # Instagram-specific keywords (fotka, post, etc.)
    instagram_post_keywords = ['post', 'fotka', 'fotku', 'photo', 'obrázok', 'obrazok', 'pic']
    has_instagram_post = any(keyword in text_lower for keyword in instagram_post_keywords)
    
    # Only trigger Instagram scheduling if:
    # 1. Has schedule keyword OR time format
    # 2. AND (has Instagram keyword OR no Calendar keyword)
    if (has_schedule_keyword or has_time_format) and (has_instagram_post or not has_calendar_keyword):
        logger.info("✓ INSTAGRAM scheduling detected")
        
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
            'response': 'Naplánovanie Instagram postu. Pošli fotku!',
            'requires_photo': True
        }
    
    # ==============================================================
    # PRIORITA 3: INSTAGRAM IMMEDIATE POST
    # ==============================================================
    
    post_keywords = [
        'nahraj', 'postni', 'post', 'zdieľaj', 'zdielaj', 'publikuj',
        'daj na', 'pridaj na', 'uploadni', 'upload'
    ]
    if any(keyword in text_lower for keyword in post_keywords):
        logger.info("✓ INSTAGRAM immediate post detected")
        return {
            'intent': 'post_to_instagram',
            'caption': '',
            'confidence': 0.7,
            'response': 'V poriadku! Pošli fotku.',
            'requires_photo': True
        }
    
    # ==============================================================
    # CAPTION GENERATION
    # ==============================================================
    
    caption_keywords = ['vymysli caption', 'vymysli popis', 'ty vymysli', 'náhodný caption', 'nahodny caption']
    if any(keyword in text_lower for keyword in caption_keywords):
        logger.info("✓ Caption generation detected")
        return {
            'intent': 'post_to_instagram',
            'caption': '',
            'confidence': 0.7,
            'response': 'Vymyslím pekný caption! Pošli fotku.',
            'requires_photo': True
        }
    
    # ==============================================================
    # UNKNOWN - NO MATCH
    # ==============================================================
    
    logger.warning(f"✗ NO PATTERN MATCH for: '{text}'")
    return {
        'intent': 'unknown',
        'caption': '',
        'confidence': 0.0,
        'response': 'Nerozumiem. Skús napríklad:\n\n📸 Instagram:\n• "Nahraj fotku"\n• "Naplánuj post na 18:00"\n\n📅 Kalendár:\n• "Pridaj event zajtra o 10:00"\n• "Meeting budúci pondelok"',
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
        
        # Handle calendar event confirmation
        if state.get('waiting_for') == 'calendar_confirmation':
            response = text.lower().strip()
            pending = bot_state.get_pending_calendar_event(user.id)
            
            if not pending or not pending.get('event_title'):
                await update.message.reply_text(
                    f"❌ Nenašiel som žiadny event na potvrdenie.\n\n"
                    f"Skús zadať príkaz znova."
                )
                bot_state.clear_pending_calendar_event(user.id)
                return
            
            if response in ['áno', 'ano', 'ok', 'super', 'yes', 'potvrď', 'potvrdit', 'vytvor']:
                # User confirmed - create event
                from apps.calendar.services import GoogleCalendarService
                
                await update.message.reply_text(f"📅 Vytváram event v kalendári...")
                
                calendar_service = GoogleCalendarService(telegram_user_id=user.id)
                
                try:
                    result = await sync_to_async(calendar_service.create_event)(
                        summary=pending['event_title'],
                        start_time=pending['start_time'],
                        end_time=pending['end_time'],
                        description=pending.get('description', ''),
                        location=pending.get('location', '')
                    )
                    
                    if result.get('success'):
                        html_link = result.get('html_link', '')
                        await update.message.reply_text(
                            f"✅ **Event pridaný do kalendára!**\n\n"
                            f"📌 {pending['event_title']}\n"
                            f"🕒 {pending['start_time'].strftime('%d.%m.%Y %H:%M')}\n"
                            f"⏱️ Trvanie: {pending['duration_minutes']} min\n"
                            + (f"📝 {pending['description']}\n" if pending.get('description') else '')
                            + (f"📍 {pending['location']}\n" if pending.get('location') else '')
                            + f"\n🔗 {html_link}",
                            parse_mode='Markdown'
                        )
                        logger.info(f"✅ Calendar event created: {result.get('event_id')}")
                    else:
                        error_msg = result.get('error', 'Unknown error')
                        await update.message.reply_text(f"❌ Nepodarilo sa vytvoriť event: {error_msg}")
                    
                    bot_state.clear_pending_calendar_event(user.id)
                    
                except Exception as e:
                    logger.error(f"Error creating calendar event: {e}")
                    await update.message.reply_text(f"❌ Chyba: {str(e)}")
                    bot_state.clear_pending_calendar_event(user.id)
                return
            
            elif response in ['uprav', 'upraviť', 'upravit', 'zmen', 'zmeniť', 'zmenit', 'edit']:
                await update.message.reply_text(
                    f"✏️ Čo chceš upraviť?\n\n"
                    f"• **názov** - zmeň názov eventu\n"
                    f"• **čas** - zmeň dátum/čas\n"
                    f"• **trvanie** - zmeň dľžku\n"
                    f"• **popis** - pridaj/zmeň popis\n"
                    f"• **miesto** - pridaj/zmeň lokáciu\n"
                    f"• **zruš** - zruš celý event",
                    parse_mode='Markdown'
                )
                bot_state.set_intent(user.id, 'edit_calendar_event', waiting_for='edit_field')
                return
            
            elif response in ['nie', 'ne', 'not', 'no', 'zruš', 'zrus', 'cancel']:
                await update.message.reply_text(f"❌ V pohode, event som nezaložil.")
                bot_state.clear_pending_calendar_event(user.id)
                return
            
            else:
                # User responded with something else - try to understand
                await update.message.reply_text(
                    f"🤔 Nerozumiem. Odpovedz:\n\n"
                    f"✅ **Áno** - vytvor event\n"
                    f"✏️ **Uprav** - zmeň detaily\n"
                    f"❌ **Zruš** - nepridávaj",
                    parse_mode='Markdown'
                )
                return
        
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
        
        # Handle calendar event confirmation
        elif state.get('waiting_for') == 'confirmation' and state.get('intent') == 'create_calendar_event':
            response = text.lower().strip()
            calendar_data = state.get('calendar_data', {})
            
            if response in ['áno', 'ano', 'ok', 'super', 'yes', 'potvrdzujem', 'potvrdzjem']:
                # User confirmed - create event
                from apps.calendar.services import GoogleCalendarService
                from datetime import datetime, timedelta
                
                title = calendar_data.get('title', 'Event')
                description = calendar_data.get('description', '')
                location = calendar_data.get('location', '')
                start_time_str = calendar_data.get('start_time')
                is_multi_day = calendar_data.get('multi_day', False)
                
                if not start_time_str:
                    await update.message.reply_text("❌ Chyba: Chýba čas eventu.")
                    bot_state.clear_state(user.id)
                    return
                
                start_time = datetime.fromisoformat(start_time_str)
                
                # Determine end time
                if is_multi_day:
                    end_time_str = calendar_data.get('end_time')
                    if end_time_str:
                        end_time = datetime.fromisoformat(end_time_str)
                    else:
                        # Fallback - single day
                        duration = calendar_data.get('duration', 60)
                        end_time = start_time + timedelta(minutes=duration)
                else:
                    duration = calendar_data.get('duration', 60)
                    end_time = start_time + timedelta(minutes=duration)
                
                await update.message.reply_text(f"📅 Vytváram event v kalendári...")
                
                calendar_service = GoogleCalendarService(telegram_user_id=user.id)
                result = await sync_to_async(calendar_service.create_event)(
                    summary=title,
                    start_time=start_time,
                    end_time=end_time,
                    description=description,
                    location=location
                )
                
                if result.get('success'):
                    html_link = result.get('html_link', '')
                    
                    if is_multi_day:
                        days_count = (end_time - start_time).days + 1
                        await update.message.reply_text(
                            f"✅ Multi-day event pridaný do kalendára!\n\n"
                            f"📌 {title}\n"
                            f"📆 Od: {start_time.strftime('%d.%m.%Y %H:%M')}\n"
                            f"📆 Do: {end_time.strftime('%d.%m.%Y %H:%M')}\n"
                            f"🗓 Počet dní: {days_count}\n"
                            f"{f'📍 {location}' if location else ''}\n\n"
                            f"🔗 {html_link}"
                        )
                    else:
                        await update.message.reply_text(
                            f"✅ Event pridaný do kalendára!\n\n"
                            f"📌 {title}\n"
                            f"🕒 {start_time.strftime('%d.%m.%Y %H:%M')}\n"
                            f"⏱️ Trvanie: {duration} min\n"
                            f"{f'📍 {location}' if location else ''}\n\n"
                            f"🔗 {html_link}"
                        )
                else:
                    error_msg = result.get('error', 'Unknown error')
                    await update.message.reply_text(f"❌ Nepodarilo sa vytvoriť event: {error_msg}")
                
                # Clear state
                bot_state.clear_state(user.id)
                return
            
            elif response in ['uprav', 'upraviť', 'upravit', 'edit', 'zmeniť', 'zmenit', 'change']:
                # User wants to edit - show options
                start_time_str = calendar_data.get('start_time')
                from datetime import datetime
                start_time = datetime.fromisoformat(start_time_str) if start_time_str else None
                
                await update.message.reply_text(
                    f"✏️ **Úprava eventu**\n\n"
                    f"📌 Názov: {calendar_data.get('title')}\n"
                    f"🕒 Čas: {start_time.strftime('%d.%m.%Y %H:%M') if start_time else 'N/A'}\n"
                    f"⏱️ Trvanie: {calendar_data.get('duration', 60)} min\n\n"
                    f"Čo chceš zmeniť?\n"
                    f"• **názov** - zmeň názov eventu\n"
                    f"• **čas** - zmeň dátum a čas\n"
                    f"• **trvanie** - zmeň dĺžku eventu\n"
                    f"• **popis** - pridaj popis\n"
                    f"• **naspäť** - späť na potvrdenie",
                    parse_mode='Markdown'
                )
                
                bot_state.set_intent(user.id, 'create_calendar_event', waiting_for='edit_field_selection',
                                   calendar_data=calendar_data)
                return
                
            elif response in ['nie', 'ne', 'no', 'zruš', 'zrus', 'cancel']:
                await update.message.reply_text("❌ Event zrušený. Môžem ti ešte s niečím pomôcť?")
                bot_state.clear_state(user.id)
                return
            else:
                await update.message.reply_text(
                    "🤔 Neplatná odpoveď. Vyber:\n"
                    "• **áno** - vytvor event\n"
                    "• **uprav** - zmeň údaje\n"
                    "• **zruš** - zruš operáciu",
                    parse_mode='Markdown'
                )
                return
        
        # Handle calendar event details input (when name is missing)
        elif state.get('waiting_for') == 'event_details' and state.get('intent') == 'create_calendar_event':
            event_name = text.strip()
            calendar_data = state.get('calendar_data', {})
            scheduled_time_str = calendar_data.get('scheduled_time')
            duration = calendar_data.get('duration', 60)
            
            if not event_name:
                await update.message.reply_text("🤔 Názov eventu nemôže byť prázdny. Skús znova:")
                return
            
            # Parse time if available
            if scheduled_time_str:
                scheduled_time = parse_scheduled_time(scheduled_time_str)
                if scheduled_time:
                    # Check if it's a multi-day event
                    is_multi_day = isinstance(scheduled_time, dict) and scheduled_time.get('multi_day')
                    
                    if is_multi_day:
                        # Multi-day event
                        start_time = scheduled_time['start']
                        end_time = scheduled_time['end']
                        days_count = (end_time - start_time).days + 1
                        
                        await update.message.reply_text(
                            f"📅 **Potvrdenie multi-day eventu:**\n\n"
                            f"📌 Názov: {event_name}\n"
                            f"📆 Od: {start_time.strftime('%d.%m.%Y %H:%M')}\n"
                            f"📆 Do: {end_time.strftime('%d.%m.%Y %H:%M')}\n"
                            f"🗓 Počet dní: {days_count}\n\n"
                            f"✅ Vyber možnosť:\n"
                            f"• **áno** - vytvor event\n"
                            f"• **uprav** - zmeň údaje\n"
                            f"• **zruš** - zruš operáciu",
                            parse_mode='Markdown'
                        )
                        
                        bot_state.set_intent(user.id, 'create_calendar_event', waiting_for='confirmation',
                                           calendar_data={
                                               'title': event_name,
                                               'description': '',
                                               'location': '',
                                               'start_time': start_time.isoformat(),
                                               'end_time': end_time.isoformat(),
                                               'multi_day': True,
                                               'duration': 0  # Multi-day events don't use duration
                                           })
                    else:
                        # Single event
                        from datetime import timedelta
                        if isinstance(scheduled_time, dict):
                            scheduled_time = scheduled_time['start']  # Fallback
                        
                        end_time = scheduled_time + timedelta(minutes=duration)
                        
                        await update.message.reply_text(
                            f"📅 **Potvrdenie eventu:**\n\n"
                            f"📌 Názov: {event_name}\n"
                            f"🕒 Čas: {scheduled_time.strftime('%d.%m.%Y %H:%M')}\n"
                            f"⏱️ Trvanie: {duration} min\n\n"
                            f"✅ Vyber možnosť:\n"
                            f"• **áno** - vytvor event\n"
                            f"• **uprav** - zmeň údaje\n"
                            f"• **zruš** - zruš operáciu",
                            parse_mode='Markdown'
                        )
                        
                        bot_state.set_intent(user.id, 'create_calendar_event', waiting_for='confirmation',
                                           calendar_data={
                                               'title': event_name,
                                               'description': '',
                                               'location': '',
                                               'start_time': scheduled_time.isoformat(),
                                           'duration': duration
                                       })
                    return
            
            # Need time
            await update.message.reply_text(f"🕒 Na aký čas chceš vytvoriť '{event_name}'?\n\nNapríklad: zajtra o 14:00, dnes 16:30")
            bot_state.set_intent(user.id, 'create_calendar_event', waiting_for='event_time',
                               calendar_data={'title': event_name, 'duration': duration})
            return
        
        # Handle calendar event time input (when time is missing)
        elif state.get('waiting_for') == 'event_time' and state.get('intent') == 'create_calendar_event':
            time_text = text.strip()
            calendar_data = state.get('calendar_data', {})
            title = calendar_data.get('title', 'Event')
            duration = calendar_data.get('duration', 60)
            
            scheduled_time = parse_scheduled_time(time_text)
            
            if not scheduled_time:
                await update.message.reply_text(
                    f"🤔 Nerozumiem času \"{time_text}\".\n\n"
                    f"Skús napríklad:\n"
                    f"• Jednoduchý: \"zajtra o 14:00\", \"dnes 16:30\"\n"
                    f"• Multi-day: \"od zajtra do nedele\", \"5.3 - 10.3\""
                )
                return
            
            # Check if it's a multi-day event
            is_multi_day = isinstance(scheduled_time, dict) and scheduled_time.get('multi_day')
            
            if is_multi_day:
                # Multi-day event
                start_time = scheduled_time['start']
                end_time = scheduled_time['end']
                days_count = (end_time - start_time).days + 1
                
                await update.message.reply_text(
                    f"📅 **Potvrdenie multi-day eventu:**\n\n"
                    f"📌 Názov: {title}\n"
                    f"📆 Od: {start_time.strftime('%d.%m.%Y %H:%M')}\n"
                    f"📆 Do: {end_time.strftime('%d.%m.%Y %H:%M')}\n"
                    f"🗓 Počet dní: {days_count}\n\n"
                    f"✅ Vyber možnosť:\n"
                    f"• **áno** - vytvor event\n"
                    f"• **uprav** - zmeň údaje\n"
                    f"• **zruš** - zruš operáciu",
                    parse_mode='Markdown'
                )
                
                bot_state.set_intent(user.id, 'create_calendar_event', waiting_for='confirmation',
                                   calendar_data={
                                       'title': title,
                                       'description': calendar_data.get('description', ''),
                                       'location': calendar_data.get('location', ''),
                                       'start_time': start_time.isoformat(),
                                       'end_time': end_time.isoformat(),
                                       'multi_day': True,
                                       'duration': 0
                                   })
            else:
                # Single event
                from datetime import timedelta
                if isinstance(scheduled_time, dict):
                    scheduled_time = scheduled_time['start']  # Fallback
                
                end_time = scheduled_time + timedelta(minutes=duration)
                
                await update.message.reply_text(
                    f"📅 **Potvrdenie eventu:**\n\n"
                    f"📌 Názov: {title}\n"
                    f"🕒 Čas: {scheduled_time.strftime('%d.%m.%Y %H:%M')}\n"
                    f"⏱️ Trvanie: {duration} min\n\n"
                    f"✅ Vyber možnosť:\n"
                    f"• **áno** - vytvor event\n"
                    f"• **uprav** - zmeň údaje\n"
                    f"• **zruš** - zruš operáciu",
                parse_mode='Markdown'
            )
            
            bot_state.set_intent(user.id, 'create_calendar_event', waiting_for='confirmation',
                               calendar_data={
                                   'title': title,
                                   'description': calendar_data.get('description', ''),
                                   'location': calendar_data.get('location', ''),
                                   'start_time': scheduled_time.isoformat(),
                                   'duration': duration
                               })
            return
        
        # Handle calendar event field selection for editing
        elif state.get('waiting_for') == 'edit_field_selection' and state.get('intent') == 'create_calendar_event':
            field = text.lower().strip()
            calendar_data = state.get('calendar_data', {})
            
            if field in ['názov', 'nazov', 'title', 'name', 'meno']:
                await update.message.reply_text(
                    f"✏️ **Úprava názvu**\n\n"
                    f"Súčasný názov: {calendar_data.get('title')}\n\n"
                    f"Napíš nový názov:",
                    parse_mode='Markdown'
                )
                bot_state.set_intent(user.id, 'create_calendar_event', waiting_for='edit_title', calendar_data=calendar_data)
            elif field in ['čas', 'cas', 'time', 'datum', 'dátum']:
                from datetime import datetime
                start_time_str = calendar_data.get('start_time')
                start_time = datetime.fromisoformat(start_time_str) if start_time_str else None
                await update.message.reply_text(
                    f"⏰ **Úprava času**\n\n"
                    f"Súčasný čas: {start_time.strftime('%d.%m.%Y %H:%M') if start_time else 'N/A'}\n\n"
                    f"Napíš nový čas:\n"
                    f"Príklady: \"zajtra 14:00\", \"4.3.2026 16:30\", \"dnes 10:00\"",
                    parse_mode='Markdown'
                )
                bot_state.set_intent(user.id, 'create_calendar_event', waiting_for='edit_time', calendar_data=calendar_data)
            elif field in ['trvanie', 'dlzka', 'duration', 'dĺžka']:
                await update.message.reply_text(
                    f"⏱️ **Úprava trvania**\n\n"
                    f"Súčasné trvanie: {calendar_data.get('duration', 60)} min\n\n"
                    f"Napíš nové trvanie v minútach:\n"
                    f"Príklady: \"30\", \"60\", \"90\", \"120\"",
                    parse_mode='Markdown'
                )
                bot_state.set_intent(user.id, 'create_calendar_event', waiting_for='edit_duration', calendar_data=calendar_data)
            elif field in ['popis', 'description', 'note']:
                await update.message.reply_text(
                    f"📝 **Pridanie popisu**\n\n"
                    f"Súčasný popis: {calendar_data.get('description') or '(prázdny)'}\n\n"
                    f"Napíš nový popis:",
                    parse_mode='Markdown'
                )
                bot_state.set_intent(user.id, 'create_calendar_event', waiting_for='edit_description', calendar_data=calendar_data)
            elif field in ['naspäť', 'naspat', 'back', 'späť', 'spat', 'návrat', 'navrat']:
                # Return to confirmation
                from datetime import datetime
                start_time_str = calendar_data.get('start_time')
                start_time = datetime.fromisoformat(start_time_str) if start_time_str else None
                
                await update.message.reply_text(
                    f"📅 **Potvrdenie eventu:**\n\n"
                    f"📌 Názov: {calendar_data.get('title')}\n"
                    f"🕒 Čas: {start_time.strftime('%d.%m.%Y %H:%M') if start_time else 'N/A'}\n"
                    f"⏱️ Trvanie: {calendar_data.get('duration', 60)} min\n\n"
                    f"✅ Vyber možnosť:\n"
                    f"• **áno** - vytvor event\n"
                    f"• **uprav** - zmeň údaje\n"
                    f"• **zruš** - zruš operáciu",
                    parse_mode='Markdown'
                )
                bot_state.set_intent(user.id, 'create_calendar_event', waiting_for='confirmation', calendar_data=calendar_data)
            else:
                await update.message.reply_text(
                    f"🤔 Nerozumiem výberu \"{field}\".\n\n"
                    f"Vyber:\n"
                    f"• **názov** / **čas** / **trvanie** / **popis**\n"
                    f"• **naspäť** - späť na potvrdenie",
                    parse_mode='Markdown'
                )
            return
        
        # Handle editing specific calendar fields
        elif state.get('waiting_for') in ['edit_title', 'edit_time', 'edit_duration', 'edit_description'] and state.get('intent') == 'create_calendar_event':
            calendar_data = state.get('calendar_data', {})
            from datetime import datetime
            
            if state.get('waiting_for') == 'edit_title':
                new_title = text.strip()
                if not new_title:
                    await update.message.reply_text("❌ Názov nemôže byť prázdny. Skús znova:")
                    return
                
                calendar_data['title'] = new_title
                await update.message.reply_text(f"✅ Názov zmenený na: **{new_title}**", parse_mode='Markdown')
                
            elif state.get('waiting_for') == 'edit_time':
                scheduled_time = parse_scheduled_time(text)
                if not scheduled_time:
                    await update.message.reply_text(
                        f"🤔 Nerozumiem času \"{text}\".\n\n"
                        f"Skús napríklad: \"zajtra 14:00\", \"4.3.2026 16:30\""
                    )
                    return
                
                calendar_data['start_time'] = scheduled_time.isoformat()
                await update.message.reply_text(f"✅ Čas zmenený na: **{scheduled_time.strftime('%d.%m.%Y %H:%M')}**", parse_mode='Markdown')
                
            elif state.get('waiting_for') == 'edit_duration':
                try:
                    duration = int(text.strip())
                    if duration <= 0:
                        await update.message.reply_text("❌ Trvanie musí byť kladné číslo. Skús znova:")
                        return
                    calendar_data['duration'] = duration
                    await update.message.reply_text(f"✅ Trvanie zmenené na: **{duration} min**", parse_mode='Markdown')
                except ValueError:
                    await update.message.reply_text("❌ Trvanie musí byť číslo (v minútach). Skús znova:")
                    return
                    
            elif state.get('waiting_for') == 'edit_description':
                calendar_data['description'] = text.strip()
                await update.message.reply_text(f"✅ Popis pridaný!", parse_mode='Markdown')
            
            # Show updated confirmation
            start_time_str = calendar_data.get('start_time')
            start_time = datetime.fromisoformat(start_time_str) if start_time_str else None
            
            await update.message.reply_text(
                f"📅 **Aktualizovaný event:**\n\n"
                f"📌 Názov: {calendar_data.get('title')}\n"
                f"🕒 Čas: {start_time.strftime('%d.%m.%Y %H:%M') if start_time else 'N/A'}\n"
                f"⏱️ Trvanie: {calendar_data.get('duration', 60)} min\n"
                f"📝 Popis: {calendar_data.get('description') or '(žiadny)'}\n\n"
                f"✅ Vyber možnosť:\n"
                f"• **áno** - vytvor event\n"
                f"• **uprav** - zmeň ďalšie údaje\n"
                f"• **zruš** - zruš operáciu",
                parse_mode='Markdown'
            )
            
            bot_state.set_intent(user.id, 'create_calendar_event', waiting_for='confirmation', calendar_data=calendar_data)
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
                    f"Skús napríklad:\n\n"
                    f"📸 Instagram:\n"
                    f"• \"Nahraj fotku\"\n"
                    f"• \"Naplánuj post na 18:00\"\n\n"
                    f"📅 Kalendár:\n"
                    f"• \"Pridaj event zajtra o 10:00\"\n"
                    f"• \"Meeting budúci pondelok\""
                )
                return
            
            # Check if needs clarification
            if ai_result.get('requires_clarification'):
                # Calendar eventy majú otázku v 'response', ostatné v 'clarification_question'
                question = ai_result.get('clarification_question') or ai_result.get('response', 'Môžeš to upriesniť?')
                
                # Pre calendar eventy zachovaj správny kontext
                if ai_result.get('intent') == 'create_calendar_event':
                    scheduled_time_str = ai_result.get('scheduled_time')
                    duration_minutes = ai_result.get('duration_minutes', 60)
                    await update.message.reply_text(question)
                    bot_state.set_intent(user.id, 'create_calendar_event', waiting_for='event_details',
                                       calendar_data={'scheduled_time': scheduled_time_str, 'duration': duration_minutes})
                    return
                
                # Pre ostatné intenty použij všeobecný state
                await update.message.reply_text(f"🤔 {question}")
                bot_state.set_intent(user.id, 'awaiting_clarification', original_text=text)
                return
            
            # Unknown intent - požiadaj o objasnenie
            if ai_result.get('intent') == 'unknown':
                response = ai_result.get('response', 'Nerozumiem presne čo chceš.')
                await update.message.reply_text(
                    f"🤔 {response}\n\n"
                    f"💡 Pomoc:\n\n"
                    f"📸 Instagram:\n"
                    f"• \"Nahraj fotku\" (okamžite)\n"
                    f"• \"Post na 18:00\" (naplánovať)\n"
                    f"• \"Vymysli caption\"\n\n"
                    f"📅 Kalendár:\n"
                    f"• \"Pridaj event zajtra o 10:00\"\n"
                    f"• \"Meeting budúci pondelok\"\n"
                    f"• \"Dovolenka od zajtra do nedele\""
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
                
                event_title = ai_result.get('event_title', '').strip()
                event_description = ai_result.get('event_description', '')
                event_location = ai_result.get('event_location', '')
                scheduled_time_str = ai_result.get('scheduled_time')
                duration_minutes = ai_result.get('duration_minutes', 60)
                requires_clarification = ai_result.get('requires_clarification', False)
                
                # VALIDÁCIA: Názov eventu je povinný a musí byť konkrétny
                if requires_clarification or not event_title or event_title.lower() in ['event', 'udalosť', 'udalost']:
                    if scheduled_time_str:
                        await update.message.reply_text(
                            f"🤔 Aký má byť **názov eventu** na {scheduled_time_str}?\n\n"
                            f"Príklady:\n"
                            f"• Stretnutie s klientom\n"
                            f"• Obed s kolegami\n"
                            f"• Cvičenie\n"
                            f"• Zavolať doktorovi",
                            parse_mode='Markdown'
                        )
                    else:
                        await update.message.reply_text(
                            f"🤔 Potrebujem viac informácií:\n\n"
                            f"• Aký je **názov eventu**?\n"
                            f"• Na **aký čas**?\n\n"
                            f"Napríklad: 'Stretnutie s Petrom zajtra o 14:00'",
                            parse_mode='Markdown'
                        )
                    bot_state.set_intent(user.id, 'create_calendar_event', waiting_for='event_details', 
                                       calendar_data={'scheduled_time': scheduled_time_str, 'duration': duration_minutes})
                    return
                
                # VALIDÁCIA: Čas je povinný
                if not scheduled_time_str:
                    await update.message.reply_text(
                        f"🤔 Na **aký čas** chceš vytvoriť '{event_title}'?\n\n"
                        f"Napríklad:\n"
                        f"• zajtra o 14:00\n"
                        f"• dnes 16:30\n"
                        f"• o 2 hodiny",
                        parse_mode='Markdown'
                    )
                    bot_state.set_intent(user.id, 'create_calendar_event', waiting_for='event_time',
                                       calendar_data={'title': event_title, 'description': event_description, 
                                                     'location': event_location, 'duration': duration_minutes})
                    return
                
                # Parse time
                scheduled_time = parse_scheduled_time(scheduled_time_str)
                
                if not scheduled_time:
                    await update.message.reply_text(
                        f"🤔 Nerozumiem času \"{scheduled_time_str}\".\n\n"
                        f"Skús napríklad:\n"
                        f"• \"zajtra o 14:00\"\n"
                        f"• \"dnes 16:30\"\n"
                        f"• \"o 2 hodiny\""
                    )
                    return
                
                # Check if user is authenticated
                calendar_service = GoogleCalendarService(telegram_user_id=user.id)
                
                is_auth = await sync_to_async(calendar_service.is_authenticated)()
                if not is_auth:
                    await update.message.reply_text(
                        f"🔐 Najprv sa musíš pripojiť ku Google Calendar!\n\n"
                        f"Použi príkaz /connect_calendar"
                    )
                    return
                
                # Prepare event data
                from datetime import timedelta
                end_time = scheduled_time + timedelta(minutes=duration_minutes)
                
                # Store in pending state
                bot_state.set_pending_calendar_event(
                    user_id=user.id,
                    event_title=event_title,
                    start_time=scheduled_time,
                    end_time=end_time,
                    description=event_description,
                    location=event_location,
                    duration_minutes=duration_minutes
                )
                
                # Show beautiful confirmation like Instagram
                confirmation_message = (
                    f"📅 **Nový kalendárový event:**\n\n"
                    f"📌 {event_title}\n"
                    f"🕒 {scheduled_time.strftime('%d.%m.%Y (%A) o %H:%M')}\n"
                    f"⏱️ Trvanie: {duration_minutes} min\n"
                )
                
                if event_description:
                    confirmation_message += f"📝 {event_description}\n"
                if event_location:
                    confirmation_message += f"📍 {event_location}\n"
                
                confirmation_message += (
                    f"\n───────────────────\n"
                    f"✅ **Áno** - Vytvor event\n"
                    f"✏️ **Uprav** - Zmeň detaily\n"
                    f"❌ **Zruš** - Nepridávaj\n"
                )
                
                await update.message.reply_text(confirmation_message, parse_mode='Markdown')
                return
            # List calendar events
            elif ai_result.get('intent') == 'list_calendar_events':
                from apps.calendar.services import GoogleCalendarService
                
                calendar_service = GoogleCalendarService(telegram_user_id=user.id)
                
                is_auth = await sync_to_async(calendar_service.is_authenticated)()
                if not is_auth:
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
