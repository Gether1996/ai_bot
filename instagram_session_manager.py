"""
Instagram Session Manager - Prihlásenie bez opakovaných API volení
"""
from instagrapi import Client
from instagrapi.exceptions import TwoFactorRequired, ChallengeRequired, BadPassword
import os
from pathlib import Path
import time

def login_with_session():
    """Prihlásiť sa s uloženou session alebo vytvoriť novú"""
    
    username = os.getenv('INSTAGRAM_USERNAME')
    password = os.getenv('INSTAGRAM_PASSWORD')
    
    if not username or not password:
        print("❌ Chýbajú INSTAGRAM_USERNAME alebo INSTAGRAM_PASSWORD v .env")
        return None
    
    # Cesta k session súboru
    session_file = Path(f"instagram_session_{username}.json")
    
    cl = Client()
    cl.delay_range = [2, 5]  # Dlhšie pauzy medzi requestami
    
    # Skús načítať existujúcu session
    if session_file.exists():
        print(f"📂 Načítavam uloženú session z {session_file}")
        try:
            cl.load_settings(session_file)
            cl.login(username, password)
            
            # Overenie že session funguje
            cl.get_timeline_feed()
            print("✅ Session je platná!")
            return cl
        except Exception as e:
            print(f"⚠️  Stará session nefunguje: {e}")
            print("🔄 Skúšam nové prihlásenie...")
    
    # Nové prihlásenie
    print(f"🔑 Prihlasovanie ako: {username}")
    
    try:
        cl.login(username, password)
        
        # Ulož session pre budúce použitie
        cl.dump_settings(session_file)
        print(f"💾 Session uložená do {session_file}")
        print("✅ Prihlásenie úspešné!")
        
        return cl
        
    except TwoFactorRequired:
        print("\n🔐 Potrebujem 2FA kód!")
        print("   1. Skontroluj SMS/Email/Authenticator app")
        print("   2. Zadaj 6-ciferný kód:")
        verification_code = input("   Kód: ").strip()
        
        try:
            cl.login(username, password, verification_code=verification_code)
            cl.dump_settings(session_file)
            print(f"💾 Session uložená do {session_file}")
            print("✅ Prihlásenie s 2FA úspešné!")
            return cl
        except Exception as e:
            print(f"❌ 2FA zlyhalo: {e}")
            return None
            
    except ChallengeRequired as e:
        print("\n🔐 Instagram vyžaduje challenge (security check)")
        print("   Choď na instagram.com a dokonči overenie")
        return None
        
    except BadPassword:
        print("❌ Zlé heslo")
        return None
        
    except Exception as e:
        print(f"❌ Chyba: {e}")
        return None


def test_post():
    """Test nahratia fotky"""
    
    cl = login_with_session()
    if not cl:
        print("❌ Prihlásenie zlyhalo")
        return
    
    print("\n📊 Informácie o účte:")
    user_id = cl.user_id_from_username(cl.username)
    info = cl.user_info(user_id)
    print(f"   Username: {info.username}")
    print(f"   Full name: {info.full_name}")
    print(f"   Followers: {info.follower_count}")
    print(f"   Following: {info.following_count}")
    print(f"   Posts: {info.media_count}")


if __name__ == "__main__":
    # Načítaj Django settings
    import django
    import sys
    sys.path.insert(0, '/app')
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    django.setup()
    
    from django.conf import settings
    os.environ['INSTAGRAM_USERNAME'] = settings.INSTAGRAM_USERNAME
    os.environ['INSTAGRAM_PASSWORD'] = settings.INSTAGRAM_PASSWORD
    
    test_post()
