"""
Management command to setup periodic execution of scheduled posts
"""
from django.core.management.base import BaseCommand
from django_celery_beat.models import PeriodicTask, IntervalSchedule


class Command(BaseCommand):
    help = 'Setup periodic task for executing scheduled Instagram posts'

    def handle(self, *args, **options):
        self.stdout.write("Setting up scheduled posts execution task...")
        
        # Create interval: every 1 minute
        schedule, created = IntervalSchedule.objects.get_or_create(
            every=1,
            period=IntervalSchedule.MINUTES,
        )
        
        if created:
            self.stdout.write(self.style.SUCCESS(f"  Created interval schedule: every 1 minute"))
        else:
            self.stdout.write(f"  Using existing interval schedule: every 1 minute")
        
        # Create periodic task
        task, created = PeriodicTask.objects.get_or_create(
            name='Execute Scheduled Instagram Posts',
            defaults={
                'task': 'apps.instagram.tasks.execute_scheduled_posts',
                'interval': schedule,
                'enabled': True,
            }
        )
        
        if created:
            self.stdout.write(self.style.SUCCESS(
                f"✅ Created periodic task: Execute Scheduled Instagram Posts"
            ))
            self.stdout.write(f"   Task: {task.task}")
            self.stdout.write(f"   Schedule: Every 1 minute")
            self.stdout.write(f"   Enabled: {task.enabled}")
        else:
            # Update existing task
            task.task = 'apps.instagram.tasks.execute_scheduled_posts'
            task.interval = schedule
            task.enabled = True
            task.save()
            
            self.stdout.write(self.style.WARNING(
                f"⚠️  Task already existed, updated configuration"
            ))
            self.stdout.write(f"   Task: {task.task}")
            self.stdout.write(f"   Schedule: Every 1 minute")
            self.stdout.write(f"   Enabled: {task.enabled}")
        
        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("=" * 60))
        self.stdout.write(self.style.SUCCESS("🎉 SETUP COMPLETE!"))
        self.stdout.write(self.style.SUCCESS("=" * 60))
        self.stdout.write("")
        self.stdout.write("Scheduled posts will now be executed automatically every minute.")
        self.stdout.write("Make sure celery-beat service is running:")
        self.stdout.write("  docker compose ps celery-beat")
        self.stdout.write("")
