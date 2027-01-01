from django.contrib.auth import logout as django_logout
from django.db import transaction
from django.db.models import Count, F, Q
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response

from .models import Event, Registration
from .permissions import IsOrganizerOrStaffOrReadOnly, IsRegistrationOwnerOrStaff
from .serializers import (
    EventDetailSerializer,
    EventListSerializer,
    EventWriteSerializer,
    LoginSerializer,
    RegisterUserSerializer,
    RegistrationCreateSerializer,
    RegistrationSerializer,
    UserSerializer,
)


def portal_view(request):
    return render(
        request,
        'events/index.html',
        {'categories': Event.Category.choices},
    )


@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def api_root(request):
    def abs_url(name):
        return request.build_absolute_uri(reverse(name))

    return Response(
        {
            'name': 'Event Registration System API',
            'endpoints': {
                'events': abs_url('event-list'),
                'registrations': abs_url('registration-list'),
                'auth_register': abs_url('auth-register'),
                'auth_login': abs_url('auth-login'),
                'auth_logout': abs_url('auth-logout'),
                'auth_me': abs_url('auth-me'),
                'admin_panel': request.build_absolute_uri('/admin/'),
            },
        }
    )


@api_view(['POST'])
@permission_classes([permissions.AllowAny])
def register_user(request):
    serializer = RegisterUserSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = serializer.save()
    token, _ = Token.objects.get_or_create(user=user)
    return Response(
        {
            'token': token.key,
            'user': UserSerializer(user).data,
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(['POST'])
@permission_classes([permissions.AllowAny])
def login_user(request):
    serializer = LoginSerializer(data=request.data, context={'request': request})
    serializer.is_valid(raise_exception=True)
    user = serializer.validated_data['user']
    token, _ = Token.objects.get_or_create(user=user)
    return Response(
        {
            'token': token.key,
            'user': UserSerializer(user).data,
        }
    )


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def logout_user(request):
    Token.objects.filter(user=request.user).delete()
    if request.user.is_authenticated:
        django_logout(request)
    return Response({'detail': 'Logged out successfully.'})


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def current_user(request):
    return Response(UserSerializer(request.user).data)


class EventViewSet(viewsets.ModelViewSet):
    permission_classes = [IsOrganizerOrStaffOrReadOnly]

    def get_queryset(self):
        user = self.request.user
        qs = (
            Event.objects.select_related('organizer')
            .annotate(
                annotated_confirmed_count=Count(
                    'registrations',
                    filter=Q(registrations__status=Registration.Status.CONFIRMED),
                )
            )
            .order_by('start_time', 'id')
        )

        include_unpublished = self.request.query_params.get('include_unpublished', '').lower() in (
            '1',
            'true',
            'yes',
        )
        if not (user.is_authenticated and user.is_staff and (include_unpublished or self.action != 'list')):
            qs = qs.filter(is_published=True)

        category = self.request.query_params.get('category')
        if category:
            qs = qs.filter(category=category)

        search = self.request.query_params.get('search')
        if search:
            qs = qs.filter(
                Q(title__icontains=search)
                | Q(description__icontains=search)
                | Q(location__icontains=search)
            )

        upcoming = self.request.query_params.get('upcoming', '').lower() in ('1', 'true', 'yes')
        if upcoming:
            qs = qs.filter(start_time__gte=timezone.now())

        available = self.request.query_params.get('available', '').lower() in ('1', 'true', 'yes')
        if available:
            qs = qs.filter(annotated_confirmed_count__lt=F('capacity'))

        return qs

    def get_serializer_class(self):
        if self.action == 'list':
            return EventListSerializer
        if self.action in ('create', 'update', 'partial_update'):
            return EventWriteSerializer
        return EventDetailSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        user = self.request.user
        if user.is_authenticated and self.action == 'list':
            regs = Registration.objects.filter(user=user)
            context['user_registrations'] = {reg.event_id: reg for reg in regs}
        return context

    def perform_create(self, serializer):
        serializer.save(organizer=self.request.user)

    @action(
        detail=True,
        methods=['post'],
        permission_classes=[permissions.IsAuthenticated],
        url_path='register',
    )
    def register(self, request, pk=None):
        input_serializer = RegistrationCreateSerializer(
            data=request.data,
            context={'request': request},
        )
        input_serializer.is_valid(raise_exception=True)
        form_data = input_serializer.validated_data

        with transaction.atomic():
            event_qs = Event.objects.select_for_update()
            if not request.user.is_staff:
                event_qs = event_qs.filter(is_published=True)
            event = event_qs.filter(pk=pk).first()
            if not event:
                return Response(
                    {'detail': 'Event not found.'},
                    status=status.HTTP_404_NOT_FOUND,
                )

            if not event.is_published:
                return Response(
                    {'detail': 'This event is not open for registration.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            now = timezone.now()
            cutoff = event.registration_deadline or event.start_time
            if now >= cutoff:
                return Response(
                    {'detail': 'The registration deadline for this event has passed.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            existing = Registration.objects.filter(user=request.user, event=event).first()
            if existing and existing.status == Registration.Status.CONFIRMED:
                return Response(
                    {'detail': 'You are already registered for this event.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            confirmed_count = event.registrations.filter(
                status=Registration.Status.CONFIRMED
            ).count()
            if confirmed_count >= event.capacity:
                return Response(
                    {'detail': 'This event is full.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if existing:
                existing.full_name = form_data['full_name']
                existing.email = form_data['email']
                existing.phone = form_data.get('phone', '')
                existing.notes = form_data.get('notes', '')
                existing.status = Registration.Status.CONFIRMED
                existing.registered_at = now
                existing.cancelled_at = None
                existing.save()
                registration = existing
                http_status = status.HTTP_200_OK
            else:
                registration = Registration.objects.create(
                    user=request.user,
                    event=event,
                    full_name=form_data['full_name'],
                    email=form_data['email'],
                    phone=form_data.get('phone', ''),
                    notes=form_data.get('notes', ''),
                    status=Registration.Status.CONFIRMED,
                )
                http_status = status.HTTP_201_CREATED

        return Response(
            RegistrationSerializer(registration, context={'request': request}).data,
            status=http_status,
        )

    @action(
        detail=True,
        methods=['get'],
        permission_classes=[permissions.IsAuthenticated],
        url_path='registrations',
    )
    def event_registrations(self, request, pk=None):
        event = self.get_object()
        if not (request.user.is_superuser or event.organizer_id == request.user.id):
            return Response(
                {'detail': 'Only the event organizer or an admin can view attendee lists.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        qs = event.registrations.select_related('user', 'event')
        status_filter = request.query_params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter)
        page = self.paginate_queryset(qs)
        if page is not None:
            serializer = RegistrationSerializer(page, many=True, context={'request': request})
            return self.get_paginated_response(serializer.data)
        serializer = RegistrationSerializer(qs, many=True, context={'request': request})
        return Response(serializer.data)


class RegistrationViewSet(
    viewsets.mixins.ListModelMixin,
    viewsets.mixins.RetrieveModelMixin,
    viewsets.mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = RegistrationSerializer
    permission_classes = [permissions.IsAuthenticated, IsRegistrationOwnerOrStaff]

    def get_queryset(self):
        user = self.request.user
        qs = Registration.objects.select_related('user', 'event')
        if not (user.is_staff and self.request.query_params.get('all', '').lower() in ('1', 'true', 'yes')):
            qs = qs.filter(user=user)
        status_filter = self.request.query_params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter)
        return qs

    def get_object(self):
        user = self.request.user
        qs = Registration.objects.select_related('user', 'event')
        if not user.is_staff:
            qs = qs.filter(user=user)
        obj = qs.filter(pk=self.kwargs['pk']).first()
        if obj is None:
            from rest_framework.exceptions import NotFound

            raise NotFound('Registration not found.')
        self.check_object_permissions(self.request, obj)
        return obj

    def destroy(self, request, *args, **kwargs):
        registration = self.get_object()
        if registration.status == Registration.Status.CANCELLED:
            return Response(
                {'detail': 'This registration is already cancelled.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        registration.cancel()
        return Response(
            RegistrationSerializer(registration, context={'request': request}).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=['post'], url_path='cancel')
    def cancel(self, request, pk=None):
        registration = self.get_object()
        if registration.status == Registration.Status.CANCELLED:
            return Response(
                {'detail': 'This registration is already cancelled.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        registration.cancel()
        return Response(
            RegistrationSerializer(registration, context={'request': request}).data,
            status=status.HTTP_200_OK,
        )
