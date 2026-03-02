"""
Auto-patch config/urls.py to include photo API
"""
import re

urls_file = 'config/urls.py'

# Read current content
with open(urls_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Check if already patched
if "apps.core.urls" in content:
    print("✅ Photo API už je zaregistrované!")
    exit(0)

# Add import if missing
if "from django.urls import" in content and "include" not in content:
    content = content.replace(
        "from django.urls import path",
        "from django.urls import path, include"
    )

# Find urlpatterns and add our API
pattern = r"(urlpatterns\s*=\s*\[)"
replacement = r"\1\n    path('api/', include('apps.core.urls')),"

if re.search(pattern, content):
    content = re.sub(pattern, replacement, content, count=1)
    
    # Write back
    with open(urls_file, 'w', encoding='utf-8') as f:
        f.write(content)
    
    print("✅ Photo API úspešne zaregistrované!")
    print("   Endpoint: /api/photo/<id>/raw/")
    print("   Reštartni: docker compose restart web bot")
else:
    print("❌ Nie je možné automaticky upraviť urls.py")
    print("   Pridaj manuálne: path('api/', include('apps.core.urls')),")
