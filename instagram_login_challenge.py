"""
Instagram login with challenge resolver
"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.conf import settings
from instagrapi import Client
from instagrapi.exceptions import ChallengeRequired

USERNAME = settings.INSTAGRAM_USERNAME
PASSWORD = settings.INSTAGRAM_PASSWORD
SESSION_FILE = 'instagram_session.json'

def challenge_code_handler(username, choice):
    """Handle challenge code"""
    print(f"\n🔐 Instagram poslal kód cez: {choice}")
    code = input("Zadaj 6-ciferný kód: ").strip()
    return code

def login_user():
    """Login with challenge support"""
    cl = Client()
    cl.challenge_code_handler = challenge_code_handler
    
    # Try existing session
    if os.path.exists(SESSION_FILE):
        try:
            print("📂 Načítavam session...")
            cl.load_settings(SESSION_FILE)
            cl.get_timeline_feed()  # Test if session works
            print("✅ Session funguje!")
            
            user_info = cl.user_info(cl.user_id)
            print(f"\n📊 Prihlásený ako: @{user_info.username}")
            print(f"  • Sledovatelia: {user_info.follower_count}")
            print(f"  • Príspevky: {user_info.media_count}")
            return cl
        except Exception as e:
            print(f"⚠️ Session expirovala: {e}")
            os.remove(SESSION_FILE)
    
    # New login
    print(f"\n🔑 Prihlasovanie ako: {USERNAME}")
    
    try:
        cl.login(USERNAME, PASSWORD)
        print("✅ Prihlásený!")
        
    except ChallengeRequired as e:
        print("\n⚠️ Instagram vyžaduje challenge (bezpečnostné overenie)")
        print("Typ challenge:", e)
        
        # Resolve challenge
        try:
            cl.challenge_resolve(cl.last_json)
            print("✅ Challenge vyriešený!")
        except Exception as challenge_error:
            print(f"❌ Challenge error: {challenge_error}")
            return None
            
    except Exception as e:
        print(f"❌ Login error: {e}")
        return None
    
    # Save session
    cl.dump_settings(SESSION_FILE)
    print(f"💾 Session uložená!")
    
    user_info = cl.user_info(cl.user_id)
    print(f"\n📊 Úspešne prihlásený:")
    print(f"  • Používateľ: @{user_info.username}")
    print(f"  • Meno: {user_info.full_name}")
    print(f"  • Sledovatelia: {user_info.follower_count}")
    print(f"  • Príspevky: {user_info.media_count}")
    
    return cl

if __name__ == '__main__':
    print("=" * 50)
    print("  Instagram Login - Challenge Flow")
    print("=" * 50)
    
    client = login_user()
    
    if client:
        print("\n" + "=" * 50)
        print("✅ SUCCESS! Instagram connection ready!")
        print(f"📁 Session: {SESSION_FILE}")
        print("=" * 50)
    else:
        print("\n❌ Login failed")
