"""
Check Instagram token status
"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from apps.instagram.models import InstagramToken
from django.conf import settings

print("=" * 60)
print("INSTAGRAM TOKEN STATUS CHECK")
print("=" * 60)

# Check database token
token = InstagramToken.objects.first()
if token:
    print(f"\n✅ Token found in database:")
    print(f"   Account ID: {token.account_id}")
    print(f"   Expires: {token.token_expires_at}")
    print(f"   Days left: {token.days_until_expiration()}")
    print(f"   Is expired: {token.is_expired()}")
    print(f"   Needs refresh: {token.needs_refresh()}")
else:
    print("\n❌ NO TOKEN IN DATABASE")

# Check settings
print(f"\n📋 Settings:")
print(f"   INSTAGRAM_BUSINESS_ACCOUNT_ID: {settings.INSTAGRAM_BUSINESS_ACCOUNT_ID}")
print(f"   INSTAGRAM_USE_GRAPH_API: {settings.INSTAGRAM_USE_GRAPH_API}")

# Check match
if token:
    if token.account_id == settings.INSTAGRAM_BUSINESS_ACCOUNT_ID:
        print(f"\n✅ Account IDs MATCH - Service will use database token")
    else:
        print(f"\n❌ MISMATCH!")
        print(f"   DB has: {token.account_id}")
        print(f"   Settings expect: {settings.INSTAGRAM_BUSINESS_ACCOUNT_ID}")
        print(f"   Service will NOT use the database token!")

print("\n" + "=" * 60)
