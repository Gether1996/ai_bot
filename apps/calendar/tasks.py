""" Celery tasks pre Google Calendar
- Remindery pre nadchádzajúce eventy
- Automatická synchronizácia kalendárov
"""
import logging
from celery import shared_task
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


@shared_task(name='calendar.send_reminders')
def send_event_reminders():
    """
    Pošli remindery pre nadchádzajúce eventy
    Runs každú minútu via Celery Beat
    """
    from .models import CalendarEvent, CalendarSettings
    from telegram import Bot
    from django.conf import settings
    
    try:
        # Nájdi všetky eventy čo potrebujú reminder
        now = datetime.now()
        
        # Get events that should trigger reminder
        events = CalendarEvent.objects.filter(
            reminder_sent=False,
            is_cancelled=False,
            start_time__gt=now
        ).select_related()
        
        bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
        reminders_sent = 0
        
        for event in events:
            # Check if user has reminders enabled
            try:
                user_settings = CalendarSettings.objects.get(
                    telegram_user_id=event.telegram_user_id
                )
                if not user_settings.enable_reminders:
                    continue
            except CalendarSettings.DoesNotExist:
                pass  # Default to enabled
            
            # Check if should send reminder
            if event.should_send_reminder():
                time_until = event.time_until_start()
                minutes = int(time_until.total_seconds() / 60)
                
                # Format reminder message
                message = (
                    f"⏰ **PRIPOMIENKA**\n\n"
                    f"📅 {event.summary}\n"
                    f"🕒 Začiatok: {event.start_time.strftime('%d.%m.%Y %H:%M')}\n"
                    f"⏱️ Za {minutes} minút\n"
                )
                
                if event.location:
                    message += f"📍 {event.location}\n"
                
                if event.description:
                    message += f"\n📝 {event.description}\n"
                
                try:
                    # Send reminder
                    bot.send_message(
                        chat_id=event.telegram_user_id,
                        text=message,
                        parse_mode='Markdown'
                    )
                    
                    # Mark as sent
                    event.reminder_sent = True
                    event.save()
                    
                    reminders_sent += 1
                    logger.info(f"Reminder sent for event {event.id} to user {event.telegram_user_id}")
                    
                except Exception as send_error:
                    logger.error(f"Error sending reminder to {event.telegram_user_id}: {send_error}")
        
        if reminders_sent > 0:
            logger.info(f"Sent {reminders_sent} event reminders")
        
        return f"Sent {reminders_sent} reminders"
        
    except Exception as e:
        logger.error(f"Error in send_event_reminders task: {e}")
        return f"Error: {str(e)}"


@shared_task(name='calendar.sync_calendars')
def sync_all_calendars():
    """
    Synchronizuj kalendáre všetkých používateľov
    Runs každých 30 minút via Celery Beat
    """
    from .models import CalendarSettings
    from .services import GoogleCalendarService
    
    try:
        # Get all users with auto-sync enabled
        settings_list = CalendarSettings.objects.filter(
            auto_sync_enabled=True
        )
        
        synced_count = 0
        
        for user_settings in settings_list:
            # Check if needs sync
            if user_settings.needs_sync():
                try:
                    calendar_service = GoogleCalendarService(
                        telegram_user_id=user_settings.telegram_user_id
                    )
                    
                    if calendar_service.is_authenticated():
                        calendar_service.sync_events(
                            calendar_id=user_settings.default_calendar_id
                        )
                        synced_count += 1
                        logger.info(f"Synced calendar for user {user_settings.telegram_user_id}")
                    
                except Exception as sync_error:
                    logger.error(f"Error syncing user {user_settings.telegram_user_id}: {sync_error}")
        
        if synced_count > 0:
            logger.info(f"Synced {synced_count} calendars")
        
        return f"Synced {synced_count} calendars"
        
    except Exception as e:
        logger.error(f"Error in sync_all_calendars task: {e}")
        return f"Error: {str(e)}"


@shared_task(name='calendar.send_daily_summary')
def send_daily_summaries():
    """
    Pošli denné súhrnyEventov
    Runs každú hodinu, kontroluje či je čas pre konkrétneho usera
    """
    from .models import CalendarSettings, CalendarEvent
    from .services import GoogleCalendarService
    from telegram import Bot
    from django.conf import settings
    from datetime import datetime, time
    
    try:
        bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
        now = datetime.now()
        current_time = now.time()
        
        # Find users who want daily summary at this time (±30 minutes)
        time_range_start = (datetime.combine(now.date(), current_time) - timedelta(minutes=30)).time()
        time_range_end = (datetime.combine(now.date(), current_time) + timedelta(minutes=30)).time()
        
        user_settings = CalendarSettings.objects.filter(
            enable_daily_summary=True,
            daily_summary_time__gte=time_range_start,
            daily_summary_time__lte=time_range_end
        )
        
        summaries_sent = 0
        
        for settings_obj in user_settings:
            try:
                # Get today's events
                today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
                today_end = today_start + timedelta(days=1)
                
                events = CalendarEvent.objects.filter(
                    telegram_user_id=settings_obj.telegram_user_id,
                    start_time__gte=today_start,
                    start_time__lt=today_end,
                    is_cancelled=False
                ).order_by('start_time')
                
                if not events.exists():
                    message = (
                        f"🌅 **Dnešný program**\n\n"
                        f"📅 {now.strftime('%d.%m.%Y')}\n\n"
                        f"✨ Dnes nemáš žiadne naplánované eventy!\n"
                        f"Uži si voľný deň! 😊"
                    )
                else:
                    message = (
                        f"🌅 **Dnešný program**\n\n"
                        f"📅 {now.strftime('%d.%m.%Y')}\n\n"
                    )
                    
                    for i, event in enumerate(events, 1):
                        message += (
                            f"{i}. **{event.summary}**\n"
                            f"   🕒 {event.start_time.strftime('%H:%M')} - {event.end_time.strftime('%H:%M')}\n"
                        )
                        if event.location:
                            message += f"   📍 {event.location}\n"
                        message += "\n"
                
                # Send summary
                bot.send_message(
                    chat_id=settings_obj.telegram_user_id,
                    text=message,
                    parse_mode='Markdown'
                )
                
                summaries_sent += 1
                logger.info(f"Daily summary sent to user {settings_obj.telegram_user_id}")
                
            except Exception as send_error:
                logger.error(f"Error sending daily summary to {settings_obj.telegram_user_id}: {send_error}")
        
        if summaries_sent > 0:
            logger.info(f"Sent {summaries_sent} daily summaries")
        
        return f"Sent {summaries_sent} daily summaries"
        
    except Exception as e:
        logger.error(f"Error in send_daily_summaries task: {e}")
        return f"Error: {str(e)}"
