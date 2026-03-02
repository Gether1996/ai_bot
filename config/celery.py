"""
Celery configuration for auto_bot project.
"""
import os
from celery import Celery

# Set the default Django settings module for the 'celery' program.
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

app = Celery('auto_bot')

# Using a string here means the worker doesn't have to serialize
# the configuration object to child processes.
app.config_from_object('django.conf:settings', namespace='CELERY')

from celery.schedules import crontab

# Celery Beat schedule - periodické tasky
app.conf.beat_schedule = {
    # Instagram scheduled posts - každú minútu
    'execute-scheduled-posts': {
        'task': 'apps.instagram.tasks.execute_scheduled_posts',
        'schedule': crontab(minute='*'),
    },
    
    # 🆕 Calendar reminders - každú minútu
    'send-calendar-reminders': {
        'task': 'calendar.send_reminders',
        'schedule': crontab(minute='*'),
    },
    
    # 🆕 Sync calendars - každých 30 minút
    'sync-calendars': {
        'task': 'calendar.sync_calendars',
        'schedule': crontab(minute='*/30'),
    },
    
    # 🆕 Daily summaries - každú hodinu
    'send-daily-summaries': {
        'task': 'calendar.send_daily_summary',
        'schedule': crontab(minute=0),
    },
}

# Timezone pre beat schedule
app.conf.timezone = 'Europe/Bratislava'

# Load task modules from all registered Django apps.
app.autodiscover_tasks()


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    print(f'Request: {self.request!r}')
