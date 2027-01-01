from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from events.models import Event, Registration


class Command(BaseCommand):
    help = 'Seed the database with sample users, events, and registrations.'

    def handle(self, *args, **options):
        User = get_user_model()

        organizer, org_created = User.objects.get_or_create(
            username='organizer',
            defaults={
                'email': 'organizer@example.com',
                'first_name': 'Alex',
                'last_name': 'Morgan',
                'is_staff': True,
                'is_superuser': True,
            },
        )
        if org_created:
            organizer.set_password('organizer123!')
            organizer.save()
            self.stdout.write(self.style.SUCCESS('Created admin/organizer user: organizer'))
        else:
            self.stdout.write('Admin/organizer user already exists: organizer')

        attendee, att_created = User.objects.get_or_create(
            username='attendee',
            defaults={
                'email': 'attendee@example.com',
                'first_name': 'Jordan',
                'last_name': 'Lee',
            },
        )
        if att_created:
            attendee.set_password('attendee123!')
            attendee.save()
            self.stdout.write(self.style.SUCCESS('Created attendee user: attendee'))
        else:
            self.stdout.write('Attendee user already exists: attendee')

        now = timezone.now().replace(minute=0, second=0, microsecond=0)

        sample_events = [
            {
                'slug': 'django-backend-workshop',
                'title': 'Django Backend Workshop',
                'description': (
                    'A hands-on workshop covering Django ORM, REST API design with DRF, '
                    'authentication, testing, and PostgreSQL deployment patterns.'
                ),
                'category': Event.Category.WORKSHOP,
                'location': 'Tech Hub Room 302, Bengaluru',
                'start_time': now + timedelta(days=7, hours=10),
                'end_time': now + timedelta(days=7, hours=14),
                'capacity': 30,
                'registration_deadline': now + timedelta(days=6, hours=23),
            },
            {
                'slug': 'cloud-native-summit-2027',
                'title': 'Cloud Native Summit 2027',
                'description': (
                    'Full-day conference featuring talks on Kubernetes, observability, '
                    'microservices resilience, and platform engineering best practices.'
                ),
                'category': Event.Category.CONFERENCE,
                'location': 'Grand Convention Center, Hall B',
                'start_time': now + timedelta(days=21, hours=9),
                'end_time': now + timedelta(days=21, hours=18),
                'capacity': 150,
                'registration_deadline': now + timedelta(days=19, hours=23),
            },
            {
                'slug': 'python-developers-meetup',
                'title': 'Python Developers Meetup',
                'description': (
                    'Monthly evening meetup with lightning talks, networking, and an open '
                    'Q&A session for Python enthusiasts of all experience levels.'
                ),
                'category': Event.Category.MEETUP,
                'location': 'Startup Commons Loft, 4th Floor',
                'start_time': now + timedelta(days=12, hours=18),
                'end_time': now + timedelta(days=12, hours=21),
                'capacity': 50,
                'registration_deadline': None,
            },
            {
                'slug': 'api-security-webinar',
                'title': 'API Security Essentials Webinar',
                'description': (
                    'Live online session walking through authentication flows, authorization '
                    'pitfalls, rate limiting, and input validation for modern REST APIs.'
                ),
                'category': Event.Category.WEBINAR,
                'location': 'Online (link emailed after registration)',
                'start_time': now + timedelta(days=5, hours=15),
                'end_time': now + timedelta(days=5, hours=16, minutes=30),
                'capacity': 100,
                'registration_deadline': now + timedelta(days=5, hours=14),
            },
            {
                'slug': 'weekend-civic-hackathon',
                'title': 'Weekend Civic Hackathon',
                'description': (
                    'Build practical tools for local communities over 24 hours. Teams of up to '
                    '4 welcome; mentors and meals provided.'
                ),
                'category': Event.Category.HACKATHON,
                'location': 'Innovation Garage, Building C',
                'start_time': now + timedelta(days=30, hours=9),
                'end_time': now + timedelta(days=31, hours=12),
                'capacity': 2,
                'registration_deadline': now + timedelta(days=28, hours=23),
            },
        ]

        created_events = 0
        for data in sample_events:
            slug = data['slug']
            _, created = Event.objects.get_or_create(
                slug=slug,
                defaults={**data, 'organizer': organizer, 'is_published': True},
            )
            if created:
                created_events += 1

        workshop = Event.objects.filter(slug='django-backend-workshop').first()
        if workshop:
            _, reg_created = Registration.objects.get_or_create(
                user=attendee,
                event=workshop,
                defaults={
                    'full_name': 'Jordan Lee',
                    'email': attendee.email,
                    'phone': '+91 98765 43210',
                    'notes': 'Looking forward to the DRF section.',
                    'status': Registration.Status.CONFIRMED,
                },
            )
            if reg_created:
                self.stdout.write(
                    self.style.SUCCESS('Created sample registration for attendee -> workshop')
                )

        self.stdout.write(
            self.style.SUCCESS(
                f'Seed complete. Added {created_events} new event(s) (total: {Event.objects.count()}).'
            )
        )
