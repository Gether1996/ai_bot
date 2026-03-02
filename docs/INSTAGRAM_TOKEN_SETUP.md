# Instagram Token Auto-Refresh Setup

## ✅ Fully Automated Token Management

Your Instagram access tokens will **automatically refresh forever** - no manual intervention needed!

## How It Works

1. **Automatic refresh before every API call**
   - Before posting to Instagram, token validity is checked
   - If token expires within 10 days, it's automatically refreshed
   
2. **Daily Celery Beat task (backup)**
   - Task `refresh_instagram_tokens` runs once daily
   - Ensures all tokens are refreshed proactively
   
3. **Long-lived tokens (60 days)**
   - Stored in database (model `InstagramToken`)
   - Automatically exchanged for new 60-day tokens before expiration
   - **Never expires** as long as app is running

---

## 🚀 Quick Setup (One-Time Only)

Follow these 3 simple steps to enable automatic token refresh:

### Step 1: Get Short-Lived Token (5 minutes)

1. Go to: https://developers.facebook.com/tools/explorer/
2. Select your App (top dropdown)
3. Click "User or Page" → Select your **Instagram Business Page**
4. Click "Add Permissions" → Select:
   - ✅ `instagram_basic`
   - ✅ `instagram_content_publish`
   - ✅ `pages_read_engagement`
5. Click **"Generate Access Token"**
6. **Copy the token** (valid ~1 hour)

### Step 2: Get App Credentials

1. Go to: https://developers.facebook.com/apps/
2. Select your App
3. Go to **Settings → Basic**
4. Copy:
   - **App ID**
   - **App Secret** (click "Show")

### Step 3: Run Setup Commands

Run these two commands in your terminal:

```bash
# Initialize the long-lived token
docker compose exec web python manage.py init_instagram_token \
  --token "YOUR_SHORT_LIVED_TOKEN" \
  --app-id "YOUR_APP_ID" \
  --app-secret "YOUR_APP_SECRET"

# Setup automatic daily refresh
docker compose exec web python manage.py setup_instagram_refresh
```

**That's it!** ✅ Your token will now automatically refresh every day, forever.

---

## Verification

Check token status:
```bash
docker compose exec web python manage.py shell
```
```python
from apps.instagram.models import InstagramToken
token = InstagramToken.objects.first()
print(f"Expires: {token.token_expires_at}")
print(f"Days left: {token.days_until_expiration()}")
print(f"Needs refresh: {token.needs_refresh()}")
```

Check periodic task is running:
```bash
docker compose ps  # Verify celery-beat is running
```

---

## For Customers: Complete Setup Script

You can provide customers with this simple one-liner (after they have Docker running):

```bash
# 1. Get their token, app-id, and app-secret (walk them through Steps 1-2 above)
# 2. Run this single command:
docker compose exec web bash -c "
  python manage.py init_instagram_token \
    --token 'THEIR_TOKEN' \
    --app-id 'THEIR_APP_ID' \
    --app-secret 'THEIR_APP_SECRET' && \
  python manage.py setup_instagram_refresh
"
```

This will:
- ✅ Convert short-lived token → 60-day token
- ✅ Save to database
- ✅ Enable automatic daily refresh
- ✅ They never have to think about it again

---

## Monitoring

Logs will show successful refreshes:
```
INFO: Token needs refresh (expires in 8 days)
INFO: Token refreshed successfully! New expiration: 2026-04-30
```

Check logs:
```bash
docker compose logs -f celery celery-beat
```

---

## Troubleshooting

### ❌ "Session has expired" error

**Solution:** Token expired - re-run setup:
```bash
docker compose exec web python manage.py init_instagram_token \
  --token "NEW_TOKEN" \
  --app-id "APP_ID" \
  --app-secret "APP_SECRET"
```

### ❌ Token refresh failed

**Check:**
1. Celery Beat is running: `docker compose ps celery-beat`
2. App Secret is correct
3. Instagram Business Account has proper permissions
4. Logs: `docker compose logs celery`

### ❌ Periodic task not running

**Solution:** Re-run setup:
```bash
docker compose exec web python manage.py setup_instagram_refresh
```

---

## Technical Details

**Token Lifecycle:**
- Short-lived token (1 hour) → Long-lived token (60 days)
- Long-lived token → New long-lived token (60 days) via refresh
- Refresh happens 10 days before expiration
- System checks on every API call + daily via Celery Beat

**Database:**
- Model: `InstagramToken`
- Fields: `access_token`, `token_expires_at`, `app_id`, `app_secret`, `account_id`

**Tasks:**
- `apps.instagram.tasks.refresh_instagram_tokens` - Daily Celery Beat task
- Runs via `django_celery_beat.schedulers.DatabaseScheduler`

**Management Commands:**
- `init_instagram_token` - Initialize/update token
- `setup_instagram_refresh` - Configure automatic refresh
