from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from django.contrib.auth.password_validation import validate_password
from .models import User, Clinic, ROLE_CHOICES
from .scoping import sees_all_clinics


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """JWT login — nhúng thêm role + display_name vào token."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['email'] = user.email
        token['display_name'] = user.display_name
        token['role'] = user.role
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        data['user'] = {
            'id': self.user.id,
            'email': self.user.email,
            'display_name': self.user.display_name,
            'role': self.user.role,
            'custom_role': self.user.custom_role,
            'role_display': self.user.get_role_display(),
            'avatar': self.user.avatar.url if self.user.avatar else None,
        }
        return data


class UserListSerializer(serializers.ModelSerializer):
    role_display = serializers.CharField(source='get_role_display', read_only=True)
    role_key = serializers.CharField(read_only=True)
    display_name = serializers.CharField(read_only=True)
    home_clinic = serializers.PrimaryKeyRelatedField(read_only=True)
    assigned_clinics = serializers.SerializerMethodField()

    def get_assigned_clinics(self, obj):
        return [{'id': a.clinic_id, 'name': a.clinic.name}
                for a in obj.clinic_access.select_related('clinic').all()]

    class Meta:
        model = User
        fields = [
            'id', 'email', 'display_name', 'first_name', 'last_name',
            'phone', 'role', 'role_key', 'role_display', 'avatar', 'is_active', 'created_at',
            'home_clinic', 'assigned_clinics',
        ]


class UserDetailSerializer(serializers.ModelSerializer):
    role_display = serializers.CharField(source='get_role_display', read_only=True)
    role_key = serializers.CharField(read_only=True)
    display_name = serializers.CharField(read_only=True)
    my_clinics = serializers.SerializerMethodField()
    is_all_clinics = serializers.SerializerMethodField()

    def get_is_all_clinics(self, obj):
        return sees_all_clinics(obj)

    def get_my_clinics(self, obj):
        if sees_all_clinics(obj):
            qs = Clinic.objects.filter(is_active=True)
        else:
            qs = Clinic.objects.filter(user_access__user=obj, is_active=True).distinct()
        return [{'id': c.id, 'name': c.name, 'is_main': c.is_main, 'code': c.code}
                for c in qs.order_by('-is_main', 'name')]

    class Meta:
        model = User
        fields = [
            'id', 'email', 'display_name', 'first_name', 'last_name',
            'phone', 'role', 'role_key', 'role_display', 'avatar', 'is_active',
            'dob', 'address', 'bank_account', 'bank_name', 'emergency_contact',
            'home_clinic', 'my_clinics', 'is_all_clinics',
            'is_staff', 'date_joined', 'created_at',
        ]
        read_only_fields = ['id', 'date_joined', 'created_at']


class MeUpdateSerializer(serializers.ModelSerializer):
    """Nhan vien TU cap nhat ho so cua chinh minh (khong duoc doi role/is_active/email)."""
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'phone', 'avatar',
                  'dob', 'address', 'bank_account', 'bank_name', 'emergency_contact']


def _guard_owner(serializer, attrs):
    """Chi Chu DN moi tao, sua hoac phong ai do thanh Chu DN (chan tu nang quyen)."""
    me = getattr(serializer.context.get('request'), 'user', None)
    target = getattr(serializer.instance, 'role', None)
    if 'CHU_DN' in (attrs.get('role'), target) and getattr(me, 'role', None) != 'CHU_DN':
        raise serializers.ValidationError({'detail': 'Chỉ Chủ doanh nghiệp mới sửa được tài khoản Chủ doanh nghiệp.'})


class RoleKeyMixin:
    """Ô role nhận cả mã vai tự tạo: tách thành role (vai gốc) + custom_role."""
    def to_internal_value(self, data):
        from apps.quyen.services import clear_cache, custom_roles
        clear_cache()
        picked = custom_roles().get(data.get('role'))
        if picked:
            data = {**{k: data[k] for k in data}, 'role': picked.base}
        value = super().to_internal_value(data)
        if 'role' in value:
            value['custom_role'] = picked.code if picked else ''
        return value


class UserCreateSerializer(RoleKeyMixin, serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])
    password_confirm = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = [
            'email', 'username', 'first_name', 'last_name',
            'phone', 'role', 'password', 'password_confirm',
        ]

    def validate(self, attrs):
        if attrs['password'] != attrs.pop('password_confirm'):
            raise serializers.ValidationError({'password_confirm': 'Mật khẩu không khớp.'})
        _guard_owner(self, attrs)
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)


class UserUpdateSerializer(RoleKeyMixin, serializers.ModelSerializer):
    clinic_ids = serializers.ListField(child=serializers.IntegerField(), write_only=True, required=False)

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'phone', 'avatar', 'role', 'is_active',
                  'home_clinic', 'clinic_ids']

    def validate(self, attrs):
        clinic_ids = attrs.get('clinic_ids')
        home = attrs.get('home_clinic', getattr(self.instance, 'home_clinic', None))
        if clinic_ids is not None and home is not None and home.id not in clinic_ids:
            raise serializers.ValidationError({'home_clinic': 'Co so chinh phai nam trong cac co so da gan.'})
        _guard_owner(self, attrs)
        return attrs

    def update(self, instance, validated_data):
        clinic_ids = validated_data.pop('clinic_ids', None)
        user = super().update(instance, validated_data)
        if clinic_ids is not None:
            from .models import UserClinicAccess
            UserClinicAccess.objects.filter(user=user).exclude(clinic_id__in=clinic_ids).delete()
            for cid in clinic_ids:
                UserClinicAccess.objects.get_or_create(user=user, clinic_id=cid)
        return user


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, validators=[validate_password])
    new_password_confirm = serializers.CharField(write_only=True)

    def validate_old_password(self, value):
        if not self.context['request'].user.check_password(value):
            raise serializers.ValidationError('Mật khẩu cũ không đúng.')
        return value

    def validate(self, attrs):
        if attrs['new_password'] != attrs['new_password_confirm']:
            raise serializers.ValidationError({'new_password_confirm': 'Mật khẩu mới không khớp.'})
        return attrs


class ClinicSerializer(serializers.ModelSerializer):
    brand_name = serializers.CharField(source='brand.name', read_only=True, default=None)

    class Meta:
        model = Clinic
        fields = '__all__'


class ClinicWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Clinic
        fields = ['name', 'code', 'brand', 'phone', 'email', 'address',
                  'province', 'region', 'timezone', 'is_main', 'status',
                  'is_active', 'daily_seq_start']
        extra_kwargs = {
            'phone': {'required': False, 'allow_blank': True},
            'address': {'required': False, 'allow_blank': True},
            'email': {'required': False, 'allow_blank': True},
            'province': {'required': False, 'allow_blank': True},
            'region': {'required': False, 'allow_blank': True},
            'brand': {'required': False, 'allow_null': True},
        }

    def validate_code(self, value):
        if self.instance and self.instance.code and value and value != self.instance.code:
            raise serializers.ValidationError('Ma co so khong doi duoc sau khi tao.')
        return value
