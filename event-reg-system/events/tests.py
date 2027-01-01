from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Event, Registration

User = get_user_model()


class EventModelTests(TestCase):
    def setUp(self):
        self.organizer = User.objects.create_user(
            username='org_model',
            email='org_model@example.com',
            password='password123',
            is_staff=True,
        )
        self.now = timezone.now()

    def test_auto_unique_slug(self):
        ev1 = Event.objects.create(
            title='Tech Meetup',
            description='First meetup',
            location='Hall A',
            start_time=self.now + timedelta(days=2),
            end_time=self.now + timedelta(days=2, hours=2),
            capacity=20,
            organizer=self.organizer,
        )
        ev2 = Event.objects.create(
            title='Tech Meetup',
            description='Second meetup',
            location='Hall B',
            start_time=self.now + timedelta(days=3),
            end_time=self.now + timedelta(days=3, hours=2),
            capacity=20,
            organizer=self.organizer,
        )
        self.assertEqual(ev1.slug, 'tech-meetup')
        self.assertNotEqual(ev1.slug, ev2.slug)
        self.assertTrue(ev2.slug.startswith('tech-meetup-'))

    def test_end_time_must_be_after_start_time(self):
        with self.assertRaises(ValidationError):
            Event.objects.create(
                title='Invalid Time Event',
                description='Broken timing',
                location='Room 1',
                start_time=self.now + timedelta(days=2),
                end_time=self.now + timedelta(days=2),
                capacity=10,
                organizer=self.organizer,
            )

    def test_deadline_cannot_exceed_start_time(self):
        with self.assertRaises(ValidationError):
            Event.objects.create(
                title='Invalid Deadline Event',
                description='Deadline too late',
                location='Room 1',
                start_time=self.now + timedelta(days=2),
                end_time=self.now + timedelta(days=2, hours=3),
                registration_deadline=self.now + timedelta(days=3),
                capacity=10,
                organizer=self.organizer,
            )


class EventRegistrationAPITests(APITestCase):
    def setUp(self):
        self.organizer = User.objects.create_user(
            username='organizer',
            email='organizer@example.com',
            password='password123',
            first_name='Alex',
            last_name='Morgan',
            is_staff=True,
            is_superuser=True,
        )
        self.other_staff = User.objects.create_user(
            username='other_staff',
            email='other_staff@example.com',
            password='password123',
            is_staff=True,
        )
        self.user1 = User.objects.create_user(
            username='alice',
            email='alice@example.com',
            password='password123',
            first_name='Alice',
            last_name='Smith',
        )
        self.user2 = User.objects.create_user(
            username='bob',
            email='bob@example.com',
            password='password123',
            first_name='Bob',
            last_name='Jones',
        )

        self.now = timezone.now()
        self.event = Event.objects.create(
            title='API Design Workshop',
            description='Deep dive into REST APIs.',
            category=Event.Category.WORKSHOP,
            location='Room 101',
            start_time=self.now + timedelta(days=5),
            end_time=self.now + timedelta(days=5, hours=3),
            capacity=1,
            registration_deadline=self.now + timedelta(days=4),
            organizer=self.organizer,
            is_published=True,
        )
        self.second_event = Event.objects.create(
            title='Python Conference',
            description='Annual Python conference.',
            category=Event.Category.CONFERENCE,
            location='Main Hall',
            start_time=self.now + timedelta(days=10),
            end_time=self.now + timedelta(days=10, hours=6),
            capacity=50,
            organizer=self.organizer,
            is_published=True,
        )
        self.draft_event = Event.objects.create(
            title='Hidden Draft Event',
            description='Not published yet.',
            category=Event.Category.MEETUP,
            location='Secret Room',
            start_time=self.now + timedelta(days=7),
            end_time=self.now + timedelta(days=7, hours=2),
            capacity=10,
            organizer=self.organizer,
            is_published=False,
        )
        self.closed_event = Event.objects.create(
            title='Closed Workshop',
            description='Deadline has passed.',
            category=Event.Category.WORKSHOP,
            location='Online',
            start_time=self.now + timedelta(days=1),
            end_time=self.now + timedelta(days=1, hours=2),
            registration_deadline=self.now - timedelta(hours=1),
            capacity=10,
            organizer=self.organizer,
            is_published=True,
        )

    def _auth_token(self, username, password='password123'):
        res = self.client.post(
            reverse('auth-login'),
            {'username': username, 'password': password},
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        return res.data['token']

    def test_portal_api_root_and_admin(self):
        self.assertEqual(self.client.get('/').status_code, status.HTTP_200_OK)
        root_res = self.client.get(reverse('api-root'))
        self.assertEqual(root_res.status_code, status.HTTP_200_OK)
        self.assertIn('events', root_res.data['endpoints'])

        self.client.force_login(self.organizer)
        self.assertEqual(self.client.get('/admin/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/admin/events/event/').status_code, status.HTTP_200_OK)
        self.assertEqual(
            self.client.get('/admin/events/registration/').status_code, status.HTTP_200_OK
        )

    def test_auth_register_me_and_logout(self):
        reg_res = self.client.post(
            reverse('auth-register'),
            {
                'username': 'charlie',
                'email': 'charlie@example.com',
                'password': 'strongpassword123',
                'first_name': 'Charlie',
                'last_name': 'Brown',
            },
            format='json',
        )
        self.assertEqual(reg_res.status_code, status.HTTP_201_CREATED)
        token = reg_res.data['token']

        # Duplicate email rejected
        dup_res = self.client.post(
            reverse('auth-register'),
            {
                'username': 'charlie2',
                'email': 'CHARLIE@example.com',
                'password': 'strongpassword123',
            },
            format='json',
        )
        self.assertEqual(dup_res.status_code, status.HTTP_400_BAD_REQUEST)

        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token}')
        me_res = self.client.get(reverse('auth-me'))
        self.assertEqual(me_res.status_code, status.HTTP_200_OK)
        self.assertEqual(me_res.data['username'], 'charlie')

        logout_res = self.client.post(reverse('auth-logout'))
        self.assertEqual(logout_res.status_code, status.HTTP_200_OK)

        me_after = self.client.get(reverse('auth-me'))
        self.assertEqual(me_after.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_event_list_filters_and_visibility(self):
        res = self.client.get(reverse('event-list'))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        titles = [item['title'] for item in res.data['results']]
        self.assertIn('API Design Workshop', titles)
        self.assertIn('Python Conference', titles)
        self.assertNotIn('Hidden Draft Event', titles)

        cat_res = self.client.get(reverse('event-list'), {'category': 'conference'})
        self.assertEqual([e['title'] for e in cat_res.data['results']], ['Python Conference'])

        search_res = self.client.get(reverse('event-list'), {'search': 'REST APIs'})
        self.assertEqual([e['title'] for e in search_res.data['results']], ['API Design Workshop'])

    def test_event_write_permissions(self):
        payload = {
            'title': 'New Meetup',
            'description': 'Community event.',
            'category': 'meetup',
            'location': 'Cafe',
            'start_time': (self.now + timedelta(days=14)).isoformat(),
            'end_time': (self.now + timedelta(days=14, hours=2)).isoformat(),
            'capacity': 25,
        }
        # Regular attendee forbidden
        self.client.force_authenticate(user=self.user1)
        res = self.client.post(reverse('event-list'), payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        # Staff user can create
        self.client.force_authenticate(user=self.other_staff)
        create_res = self.client.post(reverse('event-list'), payload, format='json')
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)

        # Other staff cannot modify organizer's event
        patch_res = self.client.patch(
            reverse('event-detail', args=[self.event.id]),
            {'title': 'Hijacked'},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_403_FORBIDDEN)

        # Organizer can modify own event
        self.client.force_authenticate(user=self.organizer)
        ok_patch = self.client.patch(
            reverse('event-detail', args=[self.event.id]),
            {'title': 'API Design Workshop v2'},
            format='json',
        )
        self.assertEqual(ok_patch.status_code, status.HTTP_200_OK)
        self.assertEqual(ok_patch.data['title'], 'API Design Workshop v2')

    def test_registration_lifecycle_capacity_and_privacy(self):
        register_url = reverse('event-register', args=[self.event.id])

        # Unauthenticated rejected
        self.assertEqual(
            self.client.post(register_url, {}, format='json').status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        # Alice registers for the 1-seat event
        alice_token = self._auth_token('alice')
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {alice_token}')
        res = self.client.post(
            register_url,
            {'phone': '+1 555-0100', 'notes': 'Front row please'},
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        reg_id = res.data['id']
        self.assertEqual(res.data['full_name'], 'Alice Smith')
        self.assertEqual(res.data['email'], 'alice@example.com')
        self.assertEqual(res.data['status'], 'confirmed')

        # Duplicate registration rejected
        dup_res = self.client.post(register_url, {}, format='json')
        self.assertEqual(dup_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Event detail reflects full capacity and Alice's registration
        detail = self.client.get(reverse('event-detail', args=[self.event.id]))
        self.assertTrue(detail.data['is_full'])
        self.assertEqual(detail.data['available_spots'], 0)
        self.assertEqual(detail.data['user_registration']['status'], 'confirmed')

        # Available filter hides full event
        avail = self.client.get(reverse('event-list'), {'available': 'true'})
        self.assertNotIn(self.event.id, [e['id'] for e in avail.data['results']])

        # Bob cannot register while event is full
        bob_token = self._auth_token('bob')
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {bob_token}')
        full_res = self.client.post(register_url, {}, format='json')
        self.assertEqual(full_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('full', full_res.data['detail'].lower())

        # Bob cannot view or cancel Alice's registration
        self.assertEqual(
            self.client.get(reverse('registration-detail', args=[reg_id])).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.post(reverse('registration-cancel', args=[reg_id])).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # Alice cancels her registration
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {alice_token}')
        cancel_res = self.client.post(reverse('registration-cancel', args=[reg_id]))
        self.assertEqual(cancel_res.status_code, status.HTTP_200_OK)
        self.assertEqual(cancel_res.data['status'], 'cancelled')
        self.assertIsNotNone(cancel_res.data['cancelled_at'])

        # Double cancel rejected
        self.assertEqual(
            self.client.post(reverse('registration-cancel', args=[reg_id])).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        # Bob can now take the freed spot
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {bob_token}')
        bob_reg = self.client.post(register_url, {}, format='json')
        self.assertEqual(bob_reg.status_code, status.HTTP_201_CREATED)

        # Bob cancels via DELETE endpoint
        del_res = self.client.delete(reverse('registration-detail', args=[bob_reg.data['id']]))
        self.assertEqual(del_res.status_code, status.HTTP_200_OK)
        self.assertEqual(del_res.data['status'], 'cancelled')

        # Alice can re-register and reactivate her cancelled record
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {alice_token}')
        rereg = self.client.post(register_url, {'notes': 'Back again'}, format='json')
        self.assertEqual(rereg.status_code, status.HTTP_200_OK)
        self.assertEqual(rereg.data['id'], reg_id)
        self.assertEqual(rereg.data['status'], 'confirmed')
        self.assertIsNone(rereg.data['cancelled_at'])

    def test_closed_event_rejects_registration(self):
        self.client.force_authenticate(user=self.user1)
        res = self.client.post(reverse('event-register', args=[self.closed_event.id]), {}, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('deadline', res.data['detail'].lower())

    def test_organizer_can_view_event_attendees(self):
        Registration.objects.create(
            user=self.user1,
            event=self.event,
            full_name='Alice Smith',
            email='alice@example.com',
        )
        url = reverse('event-event-registrations', args=[self.event.id])

        # Attendee forbidden
        self.client.force_authenticate(user=self.user1)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_403_FORBIDDEN)

        # Other non-owner staff forbidden
        self.client.force_authenticate(user=self.other_staff)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_403_FORBIDDEN)

        # Organizer allowed
        self.client.force_authenticate(user=self.organizer)
        res = self.client.get(url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data['results']), 1)
        self.assertEqual(res.data['results'][0]['email'], 'alice@example.com')
