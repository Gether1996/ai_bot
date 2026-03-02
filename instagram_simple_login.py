"""
Instagram login with delays and retry
"""
import os
import django
import time

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.conf import settings
from instagrapi import Client

USERNAME = settings.INSTAGRAM_USERNAME
PASSWORD = settings.INSTAGRAM_PASSWORD

print(f"🔑 Prihlasovanie ako: {USERNAME}")
print("⏳ Použijem oneskorenia aby Instagram nepodozrievaval bot...")

cl = Client()

# Set delays to look more human
cl.delay_range = [3, 7]

time.sleep(2)

try:
    print("\n📱 Pokus o prihlásenie...")
    cl.login(USERNAME, PASSWORD)
    
    print("\n✅ ÚSPECH! Prihlásený!")
    
    # Save session
    cl.dump_settings('instagram_session.json')
    print("💾 Session uložená!")
    
    user_info = cl.account_info()
    print(f"\n📊 @{user_info.username}")
    print(f"  • Followers: {user_info.follower_count}")
    print(f"  • Posts: {user_info.media_count}")
    
except Exception as e:
    error = str(e)
    print(f"\n❌ Chyba: {error}")
    
    if "Two-factor" in error:
        print("\n💡 RIEŠENIE:")
        print("Najjednoduchšie je vytvoriť nový Instagram účet BEZ 2FA")
        print("Trvá to 5 minút a bude to fungovať perfektne!")
