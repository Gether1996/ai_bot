# AI Voice-Controlled Instagram Bot

Voice-controlled AI agent for Instagram automation with Slovak language support. Users can send voice messages in Slovak via Telegram to schedule Instagram posts, create captions, and manage content.

## 🚀 Features

- **Voice Recognition**: Slovak language speech-to-text using OpenAI Whisper, Google Speech-to-Text, or Azure Speech Services
- **AI Agent**: Conversational AI with GPT-4 or Claude for natural interaction
- **Instagram Integration**: Schedule and post content automatically
- **Multi-format Support**: Photos, videos, carousels, and stories
- **Task Scheduling**: Celery-based scheduling for timed posts
- **Telegram Bot**: User-friendly interface through Telegram
- **Docker Support**: Easy deployment with Docker Compose

## 📋 Prerequisites

- Python 3.11+
- Docker & Docker Compose (for containerized deployment)
- Telegram Bot Token (from [@BotFather](https://t.me/botfather))
- OpenAI API Key or Anthropic API Key
- Instagram Account
- Redis (included in Docker setup, or install locally)

**Note**: PostgreSQL is optional - project uses SQLite3 by default for simplicity.

## 🛠️ Installation

### 1. Clone and Setup

```bash
cd auto_bot
cp .env.example .env
```

### 2. Configure Environment Variables

Edit `.env` with your credentials:

```env
# Django
SECRET_KEY=your-secret-key-here
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1

# Database (SQLite3 by default)
# No configuration needed - uses db.sqlite3 file

# Telegram Bot
TELEGRAM_BOT_TOKEN=your-telegram-bot-token

# OpenAI (for Whisper and GPT)
OPENAI_API_KEY=your-openai-api-key
OPENAI_MODEL=gpt-4-turbo-preview

# Anthropic (alternative to OpenAI)
ANTHROPIC_API_KEY=your-anthropic-api-key
ANTHROPIC_MODEL=claude-3-sonnet-20240229

# Instagram
INSTAGRAM_USERNAME=your-instagram-username
INSTAGRAM_PASSWORD=your-instagram-password
INSTAGRAM_USE_GRAPH_API=False

# Redis (for Docker)
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/0
```

### 3. Docker Deployment (Recommended)

```bash
# Build and start all services
docker-compose up -d

# Check logs
docker-compose logs -f

# Create Django superuser
docker-compose exec web python manage.py createsuperuser

# Access admin panel
# http://localhost:8000/admin
```

### 4. Manual Setup (Without Docker)

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Setup database
python manage.py migrate

# Create superuser
python manage.py createsuperuser

# Run development server
python manage.py runserver

# In separate terminals:
# Run Telegram bot
python manage.py run_telegram_bot

# Run Celery worker
celery -A config worker --loglevel=info

# Run Celery beat (scheduler)
celery -A config beat --loglevel=info --scheduler django_celery_beat.schedulers:DatabaseScheduler
```

## 📱 Usage

### 1. Start Conversation

Open Telegram and send `/start` to your bot.

### 2. Send Voice Commands (Slovak)

Examples:
- "Naplánuj mi príspevok na Instagram zajtra o 10:00"
- "Vytvor popisok pre túto fotku"
- "Pridaj hashtagy o cestovaní"

### 3. Upload Photos

Send photos to the bot after requesting a post.

### 4. Confirm Actions

The bot will ask for confirmation before posting.

## 🏗️ Architecture

```
auto_bot/
├── apps/
│   ├── bot/              # Telegram bot integration
│   │   ├── models.py     # Conversation & Message models
│   │   ├── services.py   # Bot logic
│   │   └── views.py      # Webhook endpoints
│   ├── speech/           # Speech-to-text service
│   │   └── services.py   # Multiple STT providers
│   ├── ai_agent/         # AI conversation handler
│   │   ├── services.py   # LLM integration
│   │   └── prompts.py    # System prompts
│   └── instagram/        # Instagram integration
│       ├── models.py     # ScheduledPost model
│       ├── services.py   # Instagram API
│       └── tasks.py      # Celery tasks
├── config/               # Django settings
├── docker-compose.yml    # Docker orchestration
├── Dockerfile           # Container definition
└── requirements.txt     # Python dependencies
```

## 🔧 Configuration

### Speech-to-Text Providers

Choose your preferred STT provider in `apps/bot/services.py`:

```python
self.speech_service = SpeechToTextService(provider='openai')  # or 'google', 'azure'
```

### AI Model Selection

Set your preferred AI model in `.env`:

```env
# For OpenAI
OPENAI_MODEL=gpt-4-turbo-preview

# For Anthropic
ANTHROPIC_MODEL=claude-3-sonnet-20240229
```

### Instagram API Options

**Option 1: Personal Account (instagrapi)**
- Set `INSTAGRAM_USE_GRAPH_API=False`
- Use username/password authentication
- Supports all features

**Option 2: Business Account (Graph API) - Recommended**
- Set `INSTAGRAM_USE_GRAPH_API=True`
- Requires Facebook Business Account
- More stable and reliable
- **Automatic token refresh** - never expires! ✅

#### Setting up Graph API (One-Time Setup)

1. **Run the setup script:**
   ```bash
   # For Windows (PowerShell)
   .\setup_instagram.ps1
   
   # For Linux/Mac
   ./setup_instagram.sh
   ```

2. The script will ask for:
   - Short-lived token (from [Facebook Graph API Explorer](https://developers.facebook.com/tools/explorer/))
   - Facebook App ID
   - Facebook App Secret

3. **Done!** Token will auto-refresh every day forever.

📖 **Detailed instructions:** See [docs/INSTAGRAM_TOKEN_SETUP.md](docs/INSTAGRAM_TOKEN_SETUP.md)

## 📊 Admin Panel

Access Django admin at `http://localhost:8000/admin`

Monitor:
- Conversations and messages
- Scheduled posts
- Pending actions
- Celery periodic tasks

## 🧪 Testing

```bash
# Run tests
docker-compose exec web python manage.py test

# Or without Docker
python manage.py test
```

## 📝 Celery Tasks

### Schedule Periodic Task for Post Execution

1. Go to Django Admin: `http://localhost:8000/admin`
2. Navigate to "Periodic Tasks"
3. Add new periodic task:
   - Name: "Execute Scheduled Posts"
   - Task: `apps.instagram.tasks.execute_scheduled_posts`
   - Interval: Every 1 minute

## 🔐 Security Notes

- Never commit `.env` file
- Use strong `SECRET_KEY` in production
- Enable HTTPS for webhook
- Rotate API keys regularly
- Use Instagram Business API in production

## 🐛 Troubleshooting

### Bot Not Responding
```bash
# Check bot logs
docker-compose logs bot

# Restart bot
docker-compose restart bot
```

### Speech Recognition Fails
- Check API key validity
- Verify audio format (OGG/OPUS from Telegram)
- Check language code: `sk-SK` or `sk`

### Instagram Login Issues
- Check username/password
- Clear Instagram session
- Consider using 2FA app password

### Celery Tasks Not Running
```bash
# Check Celery worker
docker-compose logs celery

# Check Redis connection
docker-compose logs redis
```

## 📈 Roadmap

- [ ] Multi-language support
- [ ] Facebook Page posting
- [ ] Analytics dashboard (Angular frontend)
- [ ] Content calendar view
- [ ] AI-generated images (DALL-E integration)
- [ ] Hashtag analytics
- [ ] Story templates

## 🤝 Contributing

Contributions are welcome! Please:

1. Fork the repository
2. Create feature branch
3. Commit changes
4. Push to branch
5. Open pull request

## 📄 License

This project is for educational purposes. Ensure compliance with:
- Instagram Terms of Service
- Telegram Bot API Terms
- OpenAI/Anthropic API Terms

## 🆘 Support

For issues and questions:
1. Check documentation
2. Review logs: `docker-compose logs -f`
3. Open GitHub issue

## 👨‍💻 Tech Stack

- **Backend**: Django 5.0, Django REST Framework
- **Task Queue**: Celery with Redis
- **Database**: PostgreSQL
- **Bot**: python-telegram-bot
- **AI**: OpenAI GPT-4 / Anthropic Claude
- **Speech**: OpenAI Whisper / Google Speech / Azure Speech
- **Instagram**: instagrapi / Instagram Graph API
- **Deployment**: Docker, Docker Compose

---

**Made with ❤️ for automated social media management**
