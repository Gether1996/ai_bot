#!/bin/bash

# Instagram Token Setup Script
# This script helps set up automatic Instagram token refresh

echo "=================================================="
echo "  Instagram Token Auto-Refresh Setup"
echo "=================================================="
echo ""
echo "This will enable automatic token refresh for your Instagram bot."
echo "You'll need:"
echo "  1. Short-lived token from Facebook Graph API Explorer"
echo "  2. Your Facebook App ID"
echo "  3. Your Facebook App Secret"
echo ""
echo "See docs/INSTAGRAM_TOKEN_SETUP.md for detailed instructions."
echo ""
echo "=================================================="
echo ""

# Read inputs
read -p "Enter your short-lived Instagram token: " TOKEN
read -p "Enter your Facebook App ID: " APP_ID
read -p "Enter your Facebook App Secret: " APP_SECRET

echo ""
echo "Setting up Instagram token..."
echo ""

# Initialize token
docker compose exec -T web python manage.py init_instagram_token \
  --token "$TOKEN" \
  --app-id "$APP_ID" \
  --app-secret "$APP_SECRET"

if [ $? -ne 0 ]; then
    echo ""
    echo "❌ Failed to initialize token. Please check your credentials and try again."
    exit 1
fi

echo ""
echo "Setting up automatic refresh..."
echo ""

# Setup periodic refresh
docker compose exec -T web python manage.py setup_instagram_refresh

if [ $? -ne 0 ]; then
    echo ""
    echo "❌ Failed to setup automatic refresh. Please check the logs."
    exit 1
fi

echo ""
echo "=================================================="
echo "  ✅ Setup Complete!"
echo "=================================================="
echo ""
echo "Your Instagram token will now automatically refresh every day."
echo "The token is valid for 60 days and will refresh 10 days before expiration."
echo ""
echo "You can verify the setup by checking:"
echo "  docker compose logs -f celery-beat"
echo ""
