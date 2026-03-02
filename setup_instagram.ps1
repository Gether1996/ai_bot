# Instagram Token Setup Script (PowerShell)
# This script helps set up automatic Instagram token refresh

Write-Host "==================================================" -ForegroundColor Cyan
Write-Host "  Instagram Token Auto-Refresh Setup" -ForegroundColor Cyan
Write-Host "==================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "This will enable automatic token refresh for your Instagram bot."
Write-Host "You'll need:"
Write-Host "  1. Short-lived token from Facebook Graph API Explorer"
Write-Host "  2. Your Facebook App ID"
Write-Host "  3. Your Facebook App Secret"
Write-Host ""
Write-Host "See docs/INSTAGRAM_TOKEN_SETUP.md for detailed instructions."
Write-Host ""
Write-Host "==================================================" -ForegroundColor Cyan
Write-Host ""

# Read inputs
$TOKEN = Read-Host "Enter your short-lived Instagram token"
$APP_ID = Read-Host "Enter your Facebook App ID"
$APP_SECRET = Read-Host "Enter your Facebook App Secret"

Write-Host ""
Write-Host "Setting up Instagram token..." -ForegroundColor Yellow
Write-Host ""

# Initialize token
$initCommand = "docker compose exec -T web python manage.py init_instagram_token --token `"$TOKEN`" --app-id `"$APP_ID`" --app-secret `"$APP_SECRET`""
Invoke-Expression $initCommand

if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "❌ Failed to initialize token. Please check your credentials and try again." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Setting up automatic refresh..." -ForegroundColor Yellow
Write-Host ""

# Setup periodic refresh
docker compose exec -T web python manage.py setup_instagram_refresh

if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "❌ Failed to setup automatic refresh. Please check the logs." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "==================================================" -ForegroundColor Green
Write-Host "  ✅ Setup Complete!" -ForegroundColor Green
Write-Host "==================================================" -ForegroundColor Green
Write-Host ""
Write-Host "Your Instagram token will now automatically refresh every day."
Write-Host "The token is valid for 60 days and will refresh 10 days before expiration."
Write-Host ""
Write-Host "You can verify the setup by checking:"
Write-Host "  docker compose logs -f celery-beat"
Write-Host ""
