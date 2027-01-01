from django.contrib.auth import authenticate, get_user_model
from rest_framework import serializers

from .models import Event, Registration

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'username', 'email', 'first_name', 'last_name', 'is_staff')
        read_only_fields = ('id', 'is_staff')


class RegisterUserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    email = serializers.EmailField(required=True)

    class Meta:
        model = User
        fields = ('id', 'username', 'email', 'password', 'first_name', 'last_name')

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError('A user with this email already exists.')
        return normalized

    def create(self, validated_data):
        password = validated_data.pop('password')
        return User.objects.create_user(password=password, **validated_data)


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        user = authenticate(
            request=self.context.get('request'),
            username=attrs['username'],
            password=attrs['password'],
        )
        if not user:
            raise serializers.ValidationError('Invalid username or password.')
        if not user.is_active:
            raise serializers.ValidationError('This account is disabled.')
        attrs['user'] = user
        return attrs


class EventSummarySerializer(serializers.ModelSerializer):
    category_display = serializers.CharField(source='get_category_display', read_only=True)

    class Meta:
        model = Event
        fields = (
            'id',
            'title',
            'slug',
            'category',
            'category_display',
            'location',
            'start_time',
            'end_time',
        )


class RegistrationSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    event = EventSummarySerializer(read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = Registration
        fields = (
            'id',
            'user',
            'event',
            'full_name',
            'email',
            'phone',
            'notes',
            'status',
            'status_display',
            'registered_at',
            'cancelled_at',
        )
        read_only_fields = ('id', 'user', 'event', 'status', 'registered_at', 'cancelled_at')


class RegistrationCreateSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)

    class Meta:
        model = Registration
        fields = ('full_name', 'email', 'phone', 'notes')

    def validate(self, attrs):
        user = self.context['request'].user
        full_name = (attrs.get('full_name') or '').strip()
        if not full_name:
            full_name = f'{user.first_name} {user.last_name}'.strip() or user.username
        email = (attrs.get('email') or '').strip() or user.email
        if not email:
            raise serializers.ValidationError({'email': 'Email is required for registration.'})
        attrs['full_name'] = full_name
        attrs['email'] = email
        return attrs


class EventListSerializer(serializers.ModelSerializer):
    category_display = serializers.CharField(source='get_category_display', read_only=True)
    organizer_name = serializers.SerializerMethodField()
    confirmed_count = serializers.IntegerField(read_only=True)
    available_spots = serializers.IntegerField(read_only=True)
    is_full = serializers.BooleanField(read_only=True)
    is_registration_open = serializers.BooleanField(read_only=True)
    user_registration_status = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = (
            'id',
            'title',
            'slug',
            'category',
            'category_display',
            'location',
            'start_time',
            'end_time',
            'capacity',
            'registration_deadline',
            'is_published',
            'organizer_name',
            'confirmed_count',
            'available_spots',
            'is_full',
            'is_registration_open',
            'user_registration_status',
        )

    def get_organizer_name(self, obj: Event) -> str:
        full = f'{obj.organizer.first_name} {obj.organizer.last_name}'.strip()
        return full or obj.organizer.username

    def get_user_registration_status(self, obj: Event):
        user_regs = self.context.get('user_registrations')
        if user_regs is None:
            return None
        reg = user_regs.get(obj.id)
        return reg.status if reg else None


class EventDetailSerializer(EventListSerializer):
    organizer = UserSerializer(read_only=True)
    user_registration = serializers.SerializerMethodField()

    class Meta(EventListSerializer.Meta):
        fields = EventListSerializer.Meta.fields + (
            'description',
            'organizer',
            'user_registration',
            'created_at',
            'updated_at',
        )

    def get_user_registration(self, obj: Event):
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return None
        reg = Registration.objects.filter(user=request.user, event=obj).first()
        if not reg:
            return None
        return {
            'id': reg.id,
            'status': reg.status,
            'full_name': reg.full_name,
            'email': reg.email,
            'phone': reg.phone,
            'notes': reg.notes,
            'registered_at': reg.registered_at,
            'cancelled_at': reg.cancelled_at,
        }


class EventWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Event
        fields = (
            'id',
            'title',
            'slug',
            'description',
            'category',
            'location',
            'start_time',
            'end_time',
            'capacity',
            'registration_deadline',
            'is_published',
        )
        read_only_fields = ('id',)

    def validate_capacity(self, value: int) -> int:
        if value < 1:
            raise serializers.ValidationError('Capacity must be at least 1.')
        if self.instance is not None:
            confirmed = self.instance.confirmed_count
            if value < confirmed:
                raise serializers.ValidationError(
                    f'Capacity cannot be lower than current confirmed registrations ({confirmed}).'
                )
        return value

    def validate(self, attrs):
        start_time = attrs.get('start_time', getattr(self.instance, 'start_time', None))
        end_time = attrs.get('end_time', getattr(self.instance, 'end_time', None))
        deadline = attrs.get(
            'registration_deadline',
            getattr(self.instance, 'registration_deadline', None),
        )

        if start_time and end_time and end_time <= start_time:
            raise serializers.ValidationError({'end_time': 'End time must be after start time.'})
        if deadline and start_time and deadline > start_time:
            raise serializers.ValidationError(
                {
                    'registration_deadline': (
                        'Registration deadline cannot be after the event start time.'
                    )
                }
            )
        return attrs
