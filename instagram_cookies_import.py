"""
Create Instagram session from browser cookies
"""
import os
import django
import json

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.conf import settings
from instagrapi import Client

USERNAME = settings.INSTAGRAM_USERNAME
SESSION_FILE = 'instagram_session.json'

def create_session_from_cookies():
    """Create session from browser cookies"""
    print("=" * 50)
    print("  Instagram Session from Browser Cookies")
    print("=" * 50)
    print("\nNávod:")
    print("1. Prihlás sa na instagram.com v browseri")
    print("2. Nainštaluj EditThisCookie (Chrome) alebo Cookie-Editor (Firefox)")
    print("3. Klikni na rozšírenie → Export → Copy JSON")
    print("4. Vlož sem cookies JSON a stlač Enter 2x:")
    print()
    
    # Read cookies JSON from input
    lines = []
    print("Vlož cookies JSON (stlač Enter 2x na koniec):")
    while True:
        line = input()
        if line == "":
            break
        lines.append(line)
    
    cookies_json = "\n".join(lines)
    
    if not cookies_json.strip():
        print("\n❌ Nevložil si žiadne cookies!")
        return False
    
    try:
        cookies = json.loads(cookies_json)
        
        # Convert to instagrapi format
        cl = Client()
        
        # Set cookies
        cookie_dict = {}
        if isinstance(cookies, list):
            # EditThisCookie format (list of cookie objects)
            for cookie in cookies:
                if 'name' in cookie and 'value' in cookie:
                    cookie_dict[cookie['name']] = cookie['value']
        elif isinstance(cookies, dict):
            # Simple dict format
            cookie_dict = cookies
        
        # Essential Instagram cookies
        required = ['sessionid', 'ds_user_id', 'csrftoken']
        missing = [c for c in required if c not in cookie_dict]
        
        if missing:
            print(f"\n❌ Chýbajú potrebné cookies: {', '.join(missing)}")
            print("Uisti sa že si prihlásený na instagram.com")
            return False
        
        # Create settings dict
        settings_dict = {
            "uuids": {
                "phone_id": cl.phone_id,
                "uuid": cl.uuid,
                "client_session_id": cl.client_session_id,
                "advertising_id": cl.advertising_id,
                "device_id": cl.device_id
            },
            "cookies": cookie_dict,
            "last_login": None,
            "device_settings": cl.device_settings,
            "user_agent": cl.user_agent
        }
        
        # Save to file
        with open(SESSION_FILE, 'w') as f:
            json.dump(settings_dict, f, indent=2)
        
        print(f"\n✅ Session vytvorená!")
        print(f"📁 Uložená do: {SESSION_FILE}")
        
        # Test session
        print("\n🧪 Testujem session...")
        cl.load_settings(SESSION_FILE)
        
        try:
            user_info = cl.account_info()
            print("\n✅ Session funguje!")
            print(f"\n📊 Prihlásený ako:")
            print(f"  • Username: @{user_info.username}")
            print(f"  • Full Name: {user_info.full_name}")
            print(f"  • User ID: {user_info.pk}")
            return True
            
        except Exception as e:
            print(f"\n❌ Session test failed: {e}")
            print("Skús sa znova prihlásiť na instagram.com")
            return False
            
    except json.JSONDecodeError as e:
        print(f"\n❌ Invalid JSON: {e}")
        print("Uisti sa že si skopíroval celý JSON výstup")
        return False
    except Exception as e:
        print(f"\n❌ Error: {e}")
        return False

if __name__ == '__main__':
    success = create_session_from_cookies()
    
    if success:
        print("\n" + "=" * 50)
        print("✅ HOTOVO! Môžeš používať Instagram API")
        print(f"📁 Session file: {SESSION_FILE}")
        print("=" * 50)
    else:
        print("\n" + "=" * 50)
        print("❌ Nepodarilo sa vytvoriť session")
        print("Skús to znova alebo kontaktuj support")
        print("=" * 50)
