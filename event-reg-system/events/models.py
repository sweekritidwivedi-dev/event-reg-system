from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.text import slugify


class Event(models.Model):
    class Category(models.TextChoices):
        CONFERENCE = 'conference', 'Conference'
        WORKSHOP = 'workshop', 'Workshop'
        MEETUP = 'meetup', 'Meetup'
        WEBINAR = 'webinar', 'Webinar'
        HACKATHON = 'hackathon', 'Hackathon'
        OTHER = 'other', 'Other'

    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    description = models.TextField()
    category = models.CharField(
        max_length=32,
        choices=Category.choices,
        default=Category.MEETUP,
    )
    location = models.CharField(max_length=255)
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    capacity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    registration_deadline = models.DateTimeField(null=True, blank=True)
    is_published = models.BooleanField(default=True)
    organizer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='organized_events',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['start_time', 'id']
        indexes = [
            models.Index(fields=['start_time']),
            models.Index(fields=['category']),
            models.Index(fields=['is_published']),
        ]

    def __str__(self) -> str:
        return f'{self.title} ({self.start_time:%Y-%m-%d})'

    def clean(self) -> None:
        errors = {}
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            errors['end_time'] = 'End time must be after start time.'
        if (
            self.registration_deadline
            and self.start_time
            and self.registration_deadline > self.start_time
        ):
            errors['registration_deadline'] = (
                'Registration deadline cannot be after the event start time.'
            )
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            base_slug = slugify(self.title)[:200] or 'event'
            slug = base_slug
            counter = 1
            while Event.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                counter += 1
                slug = f'{base_slug[:200 - len(str(counter)) - 1]}-{counter}'
            self.slug = slug
        self.full_clean()
        super().save(*args, **kwargs)

    @property
    def confirmed_count(self) -> int:
        annotated = getattr(self, 'annotated_confirmed_count', None)
        if annotated is not None:
            return annotated
        return self.registrations.filter(status=Registration.Status.CONFIRMED).count()

    @property
    def available_spots(self) -> int:
        return max(self.capacity - self.confirmed_count, 0)

    @property
    def is_full(self) -> bool:
        return self.confirmed_count >= self.capacity

    @property
    def is_registration_open(self) -> bool:
        if not self.is_published:
            return False
        now = timezone.now()
        cutoff = self.registration_deadline or self.start_time
        return now < cutoff and not self.is_full


class Registration(models.Model):
    class Status(models.TextChoices):
        CONFIRMED = 'confirmed', 'Confirmed'
        CANCELLED = 'cancelled', 'Cancelled'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='registrations',
    )
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name='registrations',
    )
    full_name = models.CharField(max_length=150)
    email = models.EmailField()
    phone = models.CharField(max_length=32, blank=True)
    notes = models.TextField(blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.CONFIRMED,
    )
    registered_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-registered_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'event'],
                name='unique_user_event_registration',
            )
        ]
        indexes = [
            models.Index(fields=['user', 'status']),
            models.Index(fields=['event', 'status']),
        ]

    def __str__(self) -> str:
        return f'{self.user.username} -> {self.event.title} [{self.status}]'

    def cancel(self) -> None:
        if self.status != self.Status.CANCELLED:
            self.status = self.Status.CANCELLED
            self.cancelled_at = timezone.now()
            self.save(update_fields=['status', 'cancelled_at'])
