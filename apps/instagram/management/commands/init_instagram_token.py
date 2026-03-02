"""
Management command na inicializáciu Instagram tokenu

Usage:
    python manage.py init_instagram_token --token YOUR_SHORT_LIVED_TOKEN --app-id YOUR_APP_ID --app-secret YOUR_APP_SECRET
"""
from django.core.management.base import BaseCommand
from apps.instagram.services import InstagramService


class Command(BaseCommand):
    help = 'Initialize Instagram long-lived token from short-lived token'

    def add_arguments(self, parser):
        parser.add_argument('--token', type=str, required=True, help='Short-lived access token from Graph API Explorer')
        parser.add_argument('--app-id', type=str, required=True, help='Facebook App ID')
        parser.add_argument('--app-secret', type=str, required=True, help='Facebook App Secret')

    def handle(self, *args, **options):
        token = options['token']
        app_id = options['app_id']
        app_secret = options['app_secret']
        
        self.stdout.write('Initializing Instagram token...')
        
        try:
            service = InstagramService(use_graph_api=True)
            token_obj = service.initialize_token(token, app_id, app_secret)
            
            self.stdout.write(self.style.SUCCESS(
                f'✅ Token initialized successfully!\n'
                f'   Expires: {token_obj.token_expires_at}\n'
                f'   Days remaining: {token_obj.days_until_expiration()}\n'
                f'   Will auto-refresh 10 days before expiration'
            ))
            
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'❌ Failed to initialize token: {e}'))
