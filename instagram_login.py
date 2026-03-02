"""
Instagram login with 2FA and session management
"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.conf import settings
from instagrapi import Client
import json

USERNAME = settings.INSTAGRAM_USERNAME
PASSWORD = settings.INSTAGRAM_PASSWORD
SESSION_FILE = 'instagram_session.json'

def login_with_2fa():
    """Login with 2FA support and save session"""
    cl = Client()
    
    # Try to load existing session
    if os.path.exists(SESSION_FILE):
        try:
            print("📂 Načítavam uloženú session...")
            cl.load_settings(SESSION_FILE)
            cl.login(USERNAME, PASSWORD)
            print("✅ Prihlásený z uloženej session!")
            return cl
        except Exception as e:
            print(f"⚠️ Session expired: {e}")
            os.remove(SESSION_FILE)
    
    # New login
    print(f"🔑 Prihlasovanie ako: {USERNAME}")
    
    try:
        cl.login(USERNAME, PASSWORD)
        print("✅ Prihlásenie úspešné!")
    except Exception as e:
        if "Two-factor" in str(e) or "verification_code" in str(e):
            print("\n🔐 Instagram vyžaduje 2FA kód!")
            print("👉 Otvor túto konzolu a zadaj kód:\n")
            code = input("Zadaj 6-ciferný kód z SMS/Email/App: ").strip()
            
            if not code:
                print("❌ Nezadal si kód")
                return None
                
            cl.login(USERNAME, PASSWORD, verification_code=code)
            print("✅ Prihlásenie s 2FA úspešné!")
        else:
            print(f"❌ Chyba: {e}")
            return None
    
    # Save session for next time
    cl.dump_settings(SESSION_FILE)
    print(f"💾 Session uložená do {SESSION_FILE}")
    
    # Test - get account info
    user_id = cl.user_id
    user_info = cl.user_info(user_id)
    
    print(f"\n📊 Info o účte:")
    print(f"  • Používateľ: @{user_info.username}")
    print(f"  • Meno: {user_info.full_name}")
    print(f"  • Sledovatelia: {user_info.follower_count}")
    print(f"  • Príspevky: {user_info.media_count}")
    
    return cl

if __name__ == '__main__':
    client = login_with_2fa()
    if client:
        print("\n✅ Instagram pripojenie funguje!")
        print(f"📁 Session uložená - ďalšie prihlásenie bude automatické")
    else:
        print("\n❌ Prihlásenie zlyhalo")
