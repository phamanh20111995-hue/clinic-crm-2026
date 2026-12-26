import re
from django.contrib.auth.hashers import make_password, check_password
from rest_framework import generics, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError

from .models import User, Clinic, Organization, ROLE_CHOICES
from .serializers import (
    CustomTokenObtainPairSerializer,
    UserListSerializer, UserDetailSerializer,
    UserCreateSerializer, UserUpdateSerializer,
    ChangePasswordSerializer, ClinicSerializer, ClinicWriteSerializer, MeUpdateSerializer,
)
from apps.quyen.views import needs


class LoginView(TokenObtainPairView):
    """POST /api/auth/login/"""
    serializer_class = CustomTokenObtainPairSerializer
    permission_classes = [AllowAny]


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def logout_view(request):
    """POST /api/auth/logout/ — blacklist refresh token."""
    refresh_token = request.data.get('refresh')
    if not refresh_token:
        return Response(
            {'detail': 'Refresh token là bắt buộc.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        RefreshToken(refresh_token).blacklist()
    except TokenError:
        return Response({'detail': 'Token không hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)
    return Response({'detail': 'Đăng xuất thành công.'})


@api_view(['GET', 'PATCH'])
@permission_classes([IsAuthenticated])
def me_view(request):
    """GET: thông tin user đang đăng nhập. PATCH: user TỰ cập nhật hồ sơ cá nhân của mình."""
    if request.method == 'PATCH':
        ser = MeUpdateSerializer(request.user, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
    return Response(UserDetailSerializer(request.user).data)


@api_view(['GET', 'PATCH'])
@permission_classes([IsAuthenticated])
def ui_prefs_view(request):
    """GET: tra ve tuy chon UI theo tai khoan. PATCH: merge (gop) key cap 1 roi luu.
    Vd body PATCH: {"letan_board": {"cols": {"huy": true, "chua_chot": true}, "refresh_sec": 10}}
    """
    user = request.user
    prefs = user.ui_prefs if isinstance(user.ui_prefs, dict) else {}
    if request.method == 'PATCH':
        data = request.data if isinstance(request.data, dict) else {}
        for k, v in data.items():
            if isinstance(v, dict) and isinstance(prefs.get(k), dict):
                prefs[k] = {**prefs[k], **v}   # gop sau 1 cap cho goi tien (vd letan_board.cols)
                # gop them 1 cap long nhau (cols) neu ca hai la dict
                for sk, sv in v.items():
                    if isinstance(sv, dict) and isinstance(prefs[k].get(sk), dict):
                        prefs[k][sk] = {**prefs[k][sk], **sv}
            else:
                prefs[k] = v
        user.ui_prefs = prefs
        user.save(update_fields=['ui_prefs'])
    return Response(prefs)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def roles_view(request):
    """GET /api/auth/roles/ — danh sách roles."""
    from apps.quyen.services import custom_roles
    return Response([{'value': v, 'label': l} for v, l in ROLE_CHOICES]
                    + [{'value': c, 'label': x.name, 'base': x.base} for c, x in custom_roles().items()])


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def users_lite(request):
    """GET /api/auth/users-lite/ - danh sach user gon cho dropdown, moi role."""
    from apps.chat.serializers import MemberSerializer
    qs = User.objects.filter(is_active=True)
    role = request.query_params.get('role')
    if role:
        qs = qs.filter(role=role)
    qs = qs.order_by('first_name', 'email')
    return Response(MemberSerializer(qs, many=True).data)


class UserListCreateView(generics.ListCreateAPIView):
    """GET/POST /api/auth/users/ — Chỉ Management."""
    permission_classes = [IsAuthenticated, needs('users.manage')]

    def get_queryset(self):
        qs = User.objects.all()
        role = self.request.query_params.get('role')
        if role:
            qs = qs.filter(role=role)
        is_active = self.request.query_params.get('is_active')
        if is_active is not None:
            qs = qs.filter(is_active=is_active.lower() == 'true')
        return qs

    def get_serializer_class(self):
        return UserCreateSerializer if self.request.method == 'POST' else UserListSerializer


class UserDetailView(generics.RetrieveUpdateDestroyAPIView):
    """GET/PUT/PATCH/DELETE /api/auth/users/{id}/"""
    queryset = User.objects.all()
    permission_classes = [IsAuthenticated, needs('users.manage')]

    def get_serializer_class(self):
        if self.request.method in ('PUT', 'PATCH'):
            return UserUpdateSerializer
        return UserDetailSerializer

    def destroy(self, request, *args, **kwargs):
        user = self.get_object()
        if user.role == 'CHU_DN' and request.user.role != 'CHU_DN':
            return Response({'detail': 'Chỉ Chủ doanh nghiệp mới khoá được tài khoản Chủ doanh nghiệp.'}, status=403)
        if user == request.user:
            return Response(
                {'detail': 'Không thể vô hiệu hoá chính mình.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # Soft delete — chỉ vô hiệu hoá, không xóa cứng
        user.is_active = False
        user.save()
        return Response({'detail': 'Đã vô hiệu hoá tài khoản.'})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def change_password_view(request):
    """POST /api/auth/change-password/"""
    serializer = ChangePasswordSerializer(data=request.data, context={'request': request})
    serializer.is_valid(raise_exception=True)
    request.user.set_password(serializer.validated_data['new_password'])
    request.user.save()
    return Response({'detail': 'Đổi mật khẩu thành công.'})


PIN_RE = re.compile(r'^\d{4,6}$')


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def lock_pin_view(request):
    """GET  /api/auth/lock-pin/  → trạng thái {has_pin}.
    POST /api/auth/lock-pin/  → đặt / đổi mã khóa màn hình (PIN 4–6 số).

    Body POST: {pin, current_pin?, account_password?}
      - Lần đầu (chưa có PIN): chỉ cần pin.
      - Đã có PIN: phải kèm current_pin ĐÚNG, HOẶC account_password ĐÚNG (mở khẩn khi quên).
    KHÔNG đụng tới mật khẩu đăng nhập của tài khoản.
    """
    user = request.user
    if request.method == 'GET':
        return Response({'has_pin': bool(user.lock_pin_hash)})

    pin = str(request.data.get('pin', '')).strip()
    if not PIN_RE.match(pin):
        return Response({'detail': 'Mã khóa phải là 4–6 chữ số.'}, status=status.HTTP_400_BAD_REQUEST)

    # Nếu đã có PIN → cần xác thực mới cho đổi
    if user.lock_pin_hash:
        current_pin = str(request.data.get('current_pin', '')).strip()
        account_password = request.data.get('account_password', '')
        ok = (current_pin and check_password(current_pin, user.lock_pin_hash)) \
            or (account_password and user.check_password(account_password))
        if not ok:
            return Response(
                {'detail': 'Cần nhập đúng mã khóa hiện tại hoặc mật khẩu tài khoản.'},
                status=status.HTTP_403_FORBIDDEN,
            )

    user.lock_pin_hash = make_password(pin)
    user.save(update_fields=['lock_pin_hash'])
    return Response({'detail': 'Đã lưu mã khóa màn hình.', 'has_pin': True})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def lock_pin_verify_view(request):
    """POST /api/auth/lock-pin/verify/ — kiểm tra PIN để mở khóa. Body {pin}."""
    user = request.user
    pin = str(request.data.get('pin', '')).strip()
    if not user.lock_pin_hash:
        return Response({'detail': 'Chưa đặt mã khóa.'}, status=status.HTTP_400_BAD_REQUEST)
    if check_password(pin, user.lock_pin_hash):
        return Response({'ok': True})
    return Response({'ok': False, 'detail': 'Mã khóa không đúng.'}, status=status.HTTP_400_BAD_REQUEST)


class ClinicListCreateView(generics.ListCreateAPIView):
    """GET /api/auth/clinics/ — danh sach co so. POST — tao co so (quan ly)."""
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        from .scoping import sees_all_clinics
        qs = Clinic.objects.all().order_by('-is_main', 'name')
        if not sees_all_clinics(self.request.user):
            qs = qs.filter(is_active=True)
        return qs

    def get_serializer_class(self):
        return ClinicWriteSerializer if self.request.method == 'POST' else ClinicSerializer

    def get_permissions(self):
        if self.request.method == 'POST':
            return [IsAuthenticated(), needs('branches.manage')()]
        return [IsAuthenticated()]

    def perform_create(self, serializer):
        serializer.save(organization=Organization.objects.first())


class ClinicDetailView(generics.RetrieveUpdateAPIView):
    """GET / PATCH /api/auth/clinics/{id}/ — sua co so (quan ly)."""
    queryset = Clinic.objects.all()
    permission_classes = [IsAuthenticated, needs('branches.manage')]

    def get_serializer_class(self):
        return ClinicWriteSerializer if self.request.method in ('PUT', 'PATCH') else ClinicSerializer
