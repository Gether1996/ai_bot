"""
Management command pre autorizáciu Google Calendar prístupu
Usage: python manage.py authorize_calendar <telegram_user_id>
"""
from django.core.management.base import BaseCommand
from google_auth_oauthlib.flow import Flow
from django.conf import settings
from apps.calendar.models import GoogleCalendarCredentials


class Command(BaseCommand):
    help = 'Authorize Google Calendar access for a Telegram user'
    
    def add_arguments(self, parser):
        parser.add_argument(
            'telegram_user_id',
            type=int,
            help='Telegram user ID to authorize'
        )
        parser.add_argument(
            '--redirect-uri',
            type=str,
            default=None,
            help='OAuth redirect URI (if not set, will try to use NGROK_URL from settings)'
        )
    
    def handle(self, *args, **options):
        user_id = options['telegram_user_id']
        redirect_uri = options['redirect_uri']
        
        # If no redirect URI specified, try to use NGROK_URL
        if not redirect_uri:
            if hasattr(settings, 'NGROK_URL') and settings.NGROK_URL:
                redirect_uri = f"{settings.NGROK_URL}/calendar/oauth/callback/"
                self.stdout.write(f"📡 Používam ngrok URL: {redirect_uri}\n")
            else:
                self.stdout.write(self.style.ERROR(
                    '❌ NGROK_URL nie je nastavená!\n'
                    '   Pridaj do .env: NGROK_URL=https://your-ngrok-url.ngrok-free.dev\n'
                    '   Alebo použi --redirect-uri parameter\n'
                ))
                return
        
        self.stdout.write(f"\n🔐 Autorizácia Google Calendar pre používateľa {user_id}\n")
        
        # Check if settings are configured
        if not hasattr(settings, 'GOOGLE_CLIENT_ID'):
            self.stdout.write(self.style.ERROR(
                '❌ GOOGLE_CLIENT_ID not set in settings!\n'
                '   Add to .env: GOOGLE_CLIENT_ID=your-client-id'
            ))
            return
        
        if not hasattr(settings, 'GOOGLE_CLIENT_SECRET'):
            self.stdout.write(self.style.ERROR(
                '❌ GOOGLE_CLIENT_SECRET not set in settings!\n'
                '   Add to .env: GOOGLE_CLIENT_SECRET=your-secret'
            ))
            return
        
        try:
            # Create OAuth flow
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
            auth_url, _ = flow.authorization_url(
                prompt='consent',
                access_type='offline'
            )
            
            self.stdout.write(self.style.WARNING("\n📋 POSTUP:\n"))
            self.stdout.write("1. Otvor túto URL v prehliadači:")
            self.stdout.write(self.style.HTTP_INFO(f"\n{auth_url}\n"))
            self.stdout.write("2. Prihlás sa do Google účtu")
            self.stdout.write("3. Potvrď prístup k Calendar API")
            self.stdout.write("4. Budeš presmerovaný na callback stránku")
            self.stdout.write("5. Skopíruj authorization code z tej stránky\n")
            
            # Get authorization code from user
            code = input("📝 Vlož authorization code: ").strip()
            
            if not code:
                self.stdout.write(self.style.ERROR('❌ Prázdny code!'))
                return
            
            # Exchange code for credentials
            self.stdout.write("\n🔄 Vymieňam code za credentials...")
            flow.fetch_token(code=code)
            credentials = flow.credentials
            
            # Save to database
            self.stdout.write("💾 Ukladám do databázy...")
            
            creds_obj, created = GoogleCalendarCredentials.objects.update_or_create(
                telegram_user_id=user_id,
                defaults={
                    'access_token': credentials.token,
                    'refresh_token': credentials.refresh_token,
                    'token_uri': credentials.token_uri,
                    'client_id': credentials.client_id,
                    'client_secret': credentials.client_secret,
                    'token_expiry': credentials.expiry,
                    'scopes': list(credentials.scopes)
                }
            )
            
            if created:
                self.stdout.write(self.style.SUCCESS(f'\n✅ Používateľ {user_id} autorizovaný!'))
            else:
                self.stdout.write(self.style.SUCCESS(f'\n✅ Credentials pre {user_id} aktualizované!'))
            
            self.stdout.write(f"\n📅 Token expires: {credentials.expiry}")
            self.stdout.write(f"🔑 Has refresh token: {'Yes' if credentials.refresh_token else 'No'}")
            
            # Test connection
            self.stdout.write("\n🧪 Testujem pripojenie...")
            from apps.calendar.services import GoogleCalendarService
            
            calendar_service = GoogleCalendarService(telegram_user_id=user_id)
            
            if calendar_service.is_authenticated():
                # Try to get calendars
                try:
                    events = calendar_service.get_upcoming_events(max_results=1)
                    self.stdout.write(self.style.SUCCESS('✅ Pripojenie funguje!'))
                    self.stdout.write(f"📊 Kalendár má {len(events)}+ eventov")
                except Exception as test_error:
                    self.stdout.write(self.style.WARNING(
                        f'⚠️  Pripojenie OK, ale test zlyhal: {test_error}'
                    ))
            else:
                self.stdout.write(self.style.ERROR('❌ Autentifikácia zlyhala!'))
            
            self.stdout.write("\n" + "="*60)
            self.stdout.write("🎉 Hotovo! Používateľ môže teraz používať calendar funkcie.")
            self.stdout.write("="*60 + "\n")
            
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'\n❌ Chyba: {str(e)}'))
            import traceback
            self.stdout.write(traceback.format_exc())
