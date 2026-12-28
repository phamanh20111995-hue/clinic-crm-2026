from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from django.contrib.auth.models import update_last_login
from rest_framework.exceptions import AuthenticationFailed
from . import security
from .models import User, Clinic
from .scoping import sees_all_clinics


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """JWT login — nhúng thêm role + display_name vào token."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['email'] = user.email
        token['display_name'] = user.display_name
        token['role'] = user.role
        token['sn'] = user.session_no
        return token

    @classmethod
    def session_for(cls, user):
        """Phiên đăng nhập mới. Dùng cho đăng nhập, đặt mật khẩu qua link, đổi mật khẩu."""
        refresh = cls.get_token(user)
        update_last_login(None, user)
        return {'refresh': str(refresh), 'access': str(refresh.access_token), 'user': {
            'id': user.id,
            'email': user.email,
            'display_name': user.display_name,
            'role': user.role,
            'custom_role': user.custom_role,
            'role_display': user.get_role_display(),
            'avatar': user.avatar.url if user.avatar else None,
        }}

    def validate(self, attrs):
        """Ô email nhận email, số điện thoại hoặc tên đăng nhập."""
        user, raw = security.find_login(attrs['email']), attrs['password']
        if user is None:
            User().set_password(raw)        # tốn thời gian như khi có tài khoản, để không dò được ai có tài khoản
            ok = False
        else:
            ok = security.guarded_check(user, 'login', lambda: user.check_password(raw))
        if not ok:
            raise AuthenticationFailed('Tài khoản hoặc mật khẩu không đúng.')
        if not user.is_active:
            raise AuthenticationFailed('Tài khoản đã bị khoá. Liên hệ quản lý.')
        return self.session_for(user)


class SessionRefreshSerializer(TokenRefreshSerializer):
    def validate(self, attrs):
        token = self.token_class(attrs['refresh'])
        user = User.objects.filter(pk=token.get('user_id')).first()
        if user is None or not security.session_ok(user, token):
            raise AuthenticationFailed('Phiên đăng nhập đã hết hiệu lực. Đăng nhập lại.')
        return super().validate(attrs)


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

    def validate(self, attrs):
        """Số điện thoại, email dùng để đăng nhập và lấy lại mật khẩu: đổi thì phải nhập mật khẩu."""
        me = self.instance
        if 'phone' in attrs:
            attrs['phone'] = security.clean_phone(attrs['phone'], me, required=bool(me.phone)) if security.digits(attrs['phone']) != security.digits(me.phone) else me.phone
            if attrs['phone'] != me.phone:
                security.need_password(me, self.initial_data.get('password'))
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
