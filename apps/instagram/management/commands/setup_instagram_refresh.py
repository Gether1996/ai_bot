"""
Management command to setup automatic Instagram token refresh

Usage:
    python manage.py setup_instagram_refresh
"""
from django.core.management.base import BaseCommand
from django_celery_beat.models import PeriodicTask, IntervalSchedule
import json


class Command(BaseCommand):
    help = 'Setup automatic Instagram token refresh (runs daily)'

    def handle(self, *args, **options):
        self.stdout.write('Setting up Instagram token refresh task...')
        
        # Create interval schedule (1 day)
        schedule, created = IntervalSchedule.objects.get_or_create(
            every=1,
            period=IntervalSchedule.DAYS,
        )
        
        # Create or update periodic task
        task, created = PeriodicTask.objects.get_or_create(
            name='Instagram Token Refresh',
            defaults={
                'task': 'apps.instagram.tasks.refresh_instagram_tokens',
                'interval': schedule,
                'enabled': True,
            }
        )
        
        if not created:
            # Update existing task
            task.task = 'apps.instagram.tasks.refresh_instagram_tokens'
            task.interval = schedule
            task.enabled = True
            task.save()
            self.stdout.write(self.style.SUCCESS('✅ Updated existing refresh task'))
        else:
            self.stdout.write(self.style.SUCCESS('✅ Created new refresh task'))
        
        self.stdout.write(self.style.SUCCESS(
            f'\n'
            f'Instagram token will automatically refresh daily.\n'
            f'Task: {task.name}\n'
            f'Interval: Every {schedule.every} {schedule.period}\n'
            f'Enabled: {task.enabled}\n'
        ))
