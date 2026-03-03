"""
Google Calendar API Service
Handles all interactions with Google Calendar API
"""
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from django.conf import settings

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from .models import GoogleCalendarCredentials, CalendarEvent, CalendarSettings

logger = logging.getLogger(__name__)


class GoogleCalendarService:
    """
    Service pre prácu s Google Calendar API
    """
    
    SCOPES = ['https://www.googleapis.com/auth/calendar']
    
    def __init__(self, telegram_user_id: int):
        """
        Initialize service pre konkrétneho používateľa
        
        Args:
            telegram_user_id: Telegram user ID
        """
        self.telegram_user_id = telegram_user_id
        self.credentials = None
        self.service = None
        
    def _get_credentials(self) -> Optional[Credentials]:
        """
        Získaj OAuth credentials z databázy
        """
        try:
            creds_obj = GoogleCalendarCredentials.objects.get(
                telegram_user_id=self.telegram_user_id
            )
            
            # Create credentials object
            creds = Credentials(
                token=creds_obj.access_token,
                refresh_token=creds_obj.refresh_token,
                token_uri=creds_obj.token_uri,
                client_id=creds_obj.client_id,
                client_secret=creds_obj.client_secret,
                scopes=creds_obj.scopes
            )
            
            # Refresh token if needed
            if creds_obj.needs_refresh():
                logger.info(f"Refreshing token for user {self.telegram_user_id}")
                creds.refresh(Request())
                
                # Update database
                creds_obj.access_token = creds.token
                creds_obj.token_expiry = creds.expiry
                creds_obj.save()
                logger.info(f"Token refreshed for user {self.telegram_user_id}")
            
            return creds
            
        except GoogleCalendarCredentials.DoesNotExist:
            logger.warning(f"No credentials found for user {self.telegram_user_id}")
            return None
        except Exception as e:
            logger.error(f"Error getting credentials: {e}")
            return None
    
    def _get_service(self):
        """
        Získaj Google Calendar API service
        """
        if self.service:
            return self.service
        
        if not self.credentials:
            self.credentials = self._get_credentials()
        
        if not self.credentials:
            raise ValueError(f"No credentials for user {self.telegram_user_id}")
        
        try:
            self.service = build('calendar', 'v3', credentials=self.credentials)
            return self.service
        except Exception as e:
            logger.error(f"Error building calendar service: {e}")
            raise
    
    def is_authenticated(self) -> bool:
        """
        Skontroluj či je používateľ autentifikovaný
        """
        try:
            logger.info(f"Checking authentication for user {self.telegram_user_id}")
            creds = self._get_credentials()
            result = creds is not None
            logger.info(f"Authentication result for user {self.telegram_user_id}: {result}")
            return result
        except Exception as e:
            logger.error(f"Error checking authentication for user {self.telegram_user_id}: {e}")
            return False
    
    def create_event(
        self,
        summary: str,
        start_time: datetime,
        end_time: Optional[datetime] = None,
        description: str = '',
        location: str = '',
        reminder_minutes: int = 15,
        calendar_id: str = 'primary'
    ) -> Dict:
        """
        Vytvor nový event v Google Calendar
        
        Args:
            summary: Názov eventu
            start_time: Začiatok eventu
            end_time: Koniec eventu (default: +1 hodina)
            description: Popis eventu
            location: Lokácia
            reminder_minutes: Pripomenúť X minút pred
            calendar_id: ID kalendára (default: primary)
        
        Returns:
            Dict s informáciami o vytvorenom evente
        """
        try:
            service = self._get_service()
            
            # Default end time (+1 hour)
            if not end_time:
                end_time = start_time + timedelta(hours=1)
            
            # Get user settings for timezone
            try:
                settings_obj = CalendarSettings.objects.get(
                    telegram_user_id=self.telegram_user_id
                )
                tz = settings_obj.timezone
            except CalendarSettings.DoesNotExist:
                tz = 'Europe/Bratislava'
            
            # Prepare event data
            event_data = {
                'summary': summary,
                'description': description,
                'start': {
                    'dateTime': start_time.isoformat(),
                    'timeZone': tz,
                },
                'end': {
                    'dateTime': end_time.isoformat(),
                    'timeZone': tz,
                },
                'reminders': {
                    'useDefault': False,
                    'overrides': [
                        {'method': 'popup', 'minutes': reminder_minutes},
                    ],
                },
            }
            
            if location:
                event_data['location'] = location
            
            # Create event
            event = service.events().insert(
                calendarId=calendar_id,
                body=event_data
            ).execute()
            
            logger.info(f"Event created: {event.get('id')} for user {self.telegram_user_id}")
            
            # Save to local database
            calendar_event = CalendarEvent.objects.create(
                telegram_user_id=self.telegram_user_id,
                google_event_id=event['id'],
                calendar_id=calendar_id,
                summary=summary,
                description=description,
                location=location,
                start_time=start_time,
                end_time=end_time,
                timezone=tz,
                reminder_minutes=reminder_minutes
            )
            
            return {
                'success': True,
                'event_id': event['id'],
                'html_link': event.get('htmlLink'),
                'summary': summary,
                'start_time': start_time,
                'local_id': calendar_event.id
            }
            
        except HttpError as e:
            logger.error(f"Google Calendar API error: {e}")
            return {
                'success': False,
                'error': f"Google Calendar API error: {str(e)}"
            }
        except Exception as e:
            logger.error(f"Error creating event: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_upcoming_events(
        self,
        max_results: int = 10,
        days_ahead: int = 7,
        calendar_id: str = 'primary'
    ) -> List[Dict]:
        """
        Získaj nadchádzajúce eventy
        
        Args:
            max_results: Max počet eventov
            days_ahead: Koľko dní dopredu hľadať
            calendar_id: ID kalendára
        
        Returns:
            List eventov
        """
        try:
            service = self._get_service()
            
            # Time range with timezone
            from datetime import timezone
            now = datetime.now(timezone.utc)
            time_max = now + timedelta(days=days_ahead)
            
            # Query events
            events_result = service.events().list(
                calendarId=calendar_id,
                timeMin=now.isoformat(),
                timeMax=time_max.isoformat(),
                maxResults=max_results,
                singleEvents=True,
                orderBy='startTime'
            ).execute()
            
            events = events_result.get('items', [])
            
            logger.info(f"Found {len(events)} upcoming events for user {self.telegram_user_id}")
            
            # Parse events
            parsed_events = []
            for event in events:
                start = event['start'].get('dateTime', event['start'].get('date'))
                end = event['end'].get('dateTime', event['end'].get('date'))
                
                parsed_events.append({
                    'id': event['id'],
                    'summary': event.get('summary', 'No title'),
                    'description': event.get('description', ''),
                    'location': event.get('location', ''),
                    'start': start,
                    'end': end,
                    'html_link': event.get('htmlLink')
                })
            
            return parsed_events
            
        except HttpError as e:
            logger.error(f"Google Calendar API error: {e}")
            return []
        except Exception as e:
            logger.error(f"Error getting events: {e}")
            return []
    
    def delete_event(
        self,
        event_id: str,
        calendar_id: str = 'primary'
    ) -> Dict:
        """
        Zmaž event z kalendára
        
        Args:
            event_id: Google event ID
            calendar_id: ID kalendára
        
        Returns:
            Dict s výsledkom
        """
        try:
            service = self._get_service()
            
            # Delete from Google Calendar
            service.events().delete(
                calendarId=calendar_id,
                eventId=event_id
            ).execute()
            
            logger.info(f"Event {event_id} deleted for user {self.telegram_user_id}")
            
            # Update local database
            try:
                calendar_event = CalendarEvent.objects.get(google_event_id=event_id)
                calendar_event.is_cancelled = True
                calendar_event.save()
            except CalendarEvent.DoesNotExist:
                pass
            
            return {
                'success': True,
                'message': 'Event deleted successfully'
            }
            
        except HttpError as e:
            logger.error(f"Google Calendar API error: {e}")
            return {
                'success': False,
                'error': f"Google Calendar API error: {str(e)}"
            }
        except Exception as e:
            logger.error(f"Error deleting event: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def update_event(
        self,
        event_id: str,
        summary: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        description: Optional[str] = None,
        location: Optional[str] = None,
        calendar_id: str = 'primary'
    ) -> Dict:
        """
        Uprav existujúci event
        
        Args:
            event_id: Google event ID
            summary: Nový názov (optional)
            start_time: Nový začiatok (optional)
            end_time: Nový koniec (optional)
            description: Nový popis (optional)
            location: Nová lokácia (optional)
            calendar_id: ID kalendára
        
        Returns:
            Dict s výsledkom
        """
        try:
            service = self._get_service()
            
            # Get existing event
            event = service.events().get(
                calendarId=calendar_id,
                eventId=event_id
            ).execute()
            
            # Update fields
            if summary:
                event['summary'] = summary
            if description is not None:
                event['description'] = description
            if location is not None:
                event['location'] = location
            if start_time:
                event['start']['dateTime'] = start_time.isoformat()
            if end_time:
                event['end']['dateTime'] = end_time.isoformat()
            
            # Update event
            updated_event = service.events().update(
                calendarId=calendar_id,
                eventId=event_id,
                body=event
            ).execute()
            
            logger.info(f"Event {event_id} updated for user {self.telegram_user_id}")
            
            # Update local database
            try:
                calendar_event = CalendarEvent.objects.get(google_event_id=event_id)
                if summary:
                    calendar_event.summary = summary
                if description is not None:
                    calendar_event.description = description
                if location is not None:
                    calendar_event.location = location
                if start_time:
                    calendar_event.start_time = start_time
                if end_time:
                    calendar_event.end_time = end_time
                calendar_event.save()
            except CalendarEvent.DoesNotExist:
                pass
            
            return {
                'success': True,
                'event_id': event_id,
                'html_link': updated_event.get('htmlLink')
            }
            
        except HttpError as e:
            logger.error(f"Google Calendar API error: {e}")
            return {
                'success': False,
                'error': f"Google Calendar API error: {str(e)}"
            }
        except Exception as e:
            logger.error(f"Error updating event: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def sync_events(self, calendar_id: str = 'primary', days_ahead: int = 30):
        """
        Synchronizuj eventy z Google Calendar do lokálnej DB
        
        Args:
            calendar_id: ID kalendára
            days_ahead: Koľko dní dopredu syncnúť
        """
        try:
            events = self.get_upcoming_events(
                max_results=100,
                days_ahead=days_ahead,
                calendar_id=calendar_id
            )
            
            for event in events:
                # Parse datetime
                start_str = event['start']
                end_str = event['end']
                
                if 'T' in start_str:  # DateTime format
                    start_time = datetime.fromisoformat(start_str.replace('Z', '+00:00'))
                    end_time = datetime.fromisoformat(end_str.replace('Z', '+00:00'))
                else:  # Date only format
                    start_time = datetime.fromisoformat(start_str + 'T00:00:00')
                    end_time = datetime.fromisoformat(end_str + 'T23:59:59')
                
                # Update or create in DB
                CalendarEvent.objects.update_or_create(
                    google_event_id=event['id'],
                    defaults={
                        'telegram_user_id': self.telegram_user_id,
                        'calendar_id': calendar_id,
                        'summary': event['summary'],
                        'description': event.get('description', ''),
                        'location': event.get('location', ''),
                        'start_time': start_time,
                        'end_time': end_time,
                    }
                )
            
            # Update last sync time
            settings_obj, created = CalendarSettings.objects.get_or_create(
                telegram_user_id=self.telegram_user_id
            )
            settings_obj.last_sync = datetime.now()
            settings_obj.save()
            
            logger.info(f"Synced {len(events)} events for user {self.telegram_user_id}")
            
        except Exception as e:
            logger.error(f"Error syncing events: {e}")
