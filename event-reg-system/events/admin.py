from django.contrib import admin
from django.db.models import Count, Q
from django.utils import timezone

from .models import Event, Registration

admin.site.site_header = 'Event Registration Admin'
admin.site.site_title = 'Event Registration'
admin.site.index_title = 'Event & Registration Management'


class RegistrationInline(admin.TabularInline):
    model = Registration
    extra = 0
    fields = ('user', 'full_name', 'email', 'phone', 'status', 'registered_at', 'cancelled_at')
    readonly_fields = ('registered_at', 'cancelled_at')
    show_change_link = True


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'category',
        'location',
        'start_time',
        'capacity',
        'confirmed_registrations',
        'spots_left',
        'is_published',
        'organizer',
    )
    list_filter = ('category', 'is_published', 'start_time', 'organizer')
    search_fields = ('title', 'description', 'location', 'organizer__username')
    prepopulated_fields = {'slug': ('title',)}
    date_hierarchy = 'start_time'
    readonly_fields = ('created_at', 'updated_at')
    inlines = [RegistrationInline]

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related('organizer')
            .annotate(
                annotated_confirmed_count=Count(
                    'registrations',
                    filter=Q(registrations__status=Registration.Status.CONFIRMED),
                )
            )
        )

    @admin.display(description='Confirmed', ordering='annotated_confirmed_count')
    def confirmed_registrations(self, obj: Event) -> int:
        return obj.confirmed_count

    @admin.display(description='Spots left')
    def spots_left(self, obj: Event) -> int:
        return obj.available_spots

    def save_model(self, request, obj, form, change):
        if not change and not obj.organizer_id:
            obj.organizer = request.user
        super().save_model(request, obj, form, change)


@admin.register(Registration)
class RegistrationAdmin(admin.ModelAdmin):
    list_display = (
        'full_name',
        'email',
        'user',
        'event',
        'status',
        'registered_at',
        'cancelled_at',
    )
    list_filter = ('status', 'event', 'registered_at')
    search_fields = ('full_name', 'email', 'user__username', 'event__title', 'phone')
    readonly_fields = ('registered_at', 'cancelled_at')
    list_select_related = ('user', 'event')
    actions = ('mark_cancelled', 'mark_confirmed')

    @admin.action(description='Cancel selected registrations')
    def mark_cancelled(self, request, queryset):
        updated = queryset.exclude(status=Registration.Status.CANCELLED).update(
            status=Registration.Status.CANCELLED,
            cancelled_at=timezone.now(),
        )
        self.message_user(request, f'{updated} registration(s) cancelled.')

    @admin.action(description='Confirm selected registrations')
    def mark_confirmed(self, request, queryset):
        updated = queryset.exclude(status=Registration.Status.CONFIRMED).update(
            status=Registration.Status.CONFIRMED,
            cancelled_at=None,
        )
        self.message_user(request, f'{updated} registration(s) confirmed.')
