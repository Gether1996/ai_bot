"""
Quick script to register core URLs in main config
Run this once to add the photo API endpoint
"""

# Add this line to config/urls.py in the urlpatterns list:
# path('api/', include('apps.core.urls')),

print("""
🔧 POTREBNÁ ÚPRAVA: config/urls.py

Pridaj tento riadok do urlpatterns (pred admin/):

    path('api/', include('apps.core.urls')),

Celý urlpatterns by mal vyzerať asi takto:

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('apps.core.urls')),      # ← PRIDAJ TOTO
    path('bot/', include('apps.bot.urls')),
    path('instagram/', include('apps.instagram.urls')),
]

✅ Potom reštartni: docker compose restart web bot
""")
