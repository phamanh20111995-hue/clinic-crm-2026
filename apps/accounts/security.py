"""Bảo mật tài khoản, một chỗ duy nhất: phiên đăng nhập, chặn dò mật khẩu, quy tắc mật khẩu, link mời, mã xác thực.

Con số (hạn link, số lần sai...) nằm ở Cài đặt > Nhân viên, tài khoản, khoá auth.*"""
import logging
import secrets
import threading
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.password_validation import CommonPasswordValidator
from django.core.exceptions import ValidationError as DjangoError
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from rest_framework.exceptions import APIException, AuthenticationFailed, ValidationError
from rest_framework_simplejwt.authentication import JWTAuthentication

from .models import AccountToken, User

logger = logging.getLogger(__name__)
BLOCK_MINUTES, CODE_TRIES, CODES_PER_HOUR = 15, 5, 5


def fail(text):
    raise ValidationError({'detail': text})


def setting(key):
    from apps.cauhinh.services import get_setting
    return get_setting(f'auth.{key}')


# ---- phiên đăng nhập ----
def session_ok(user, token):
    """Mã cũ chưa có 'sn' coi như 0 để nâng cấp xong không ai bị thoát."""
    return user.is_active and token.get('sn', 0) == user.session_no


class SessionJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if not session_ok(user, validated_token):
            raise AuthenticationFailed('Phiên đăng nhập đã hết hiệu lực. Đăng nhập lại.', code='session_ended')
        return user


def kick(user):
    """Ngắt chat, chuông đang mở. Gọi sau khi đã khoá hoặc tăng session_no."""
    from asgiref.sync import async_to_sync
    from channels.layers import get_channel_layer

    def send():
        try:
            layer = get_channel_layer()
            if layer is not None:
                async_to_sync(layer.group_send)(f'account_{user.pk}', {'type': 'account.closed'})
        except Exception:
            logger.exception('Ngat ket noi tai khoan %s that bai', user.pk)
    transaction.on_commit(send)


def end_sessions(user):
    User.objects.filter(pk=user.pk).update(session_no=F('session_no') + 1)
    user.refresh_from_db(fields=['session_no'])
    kick(user)


# ---- chặn dò mật khẩu, mã PIN ----
class Blocked(APIException):
    status_code = 429

    def __init__(self, until):
        minutes = max(1, -(-int((until - timezone.now()).total_seconds()) // 60))
        super().__init__(f'Nhập sai quá nhiều lần. Thử lại sau {minutes} phút.')


def guarded_check(user, kind, check):
    """kind: 'login' | 'pin'. Trả True/False; đang bị chặn thì ném Blocked, nhập đúng cũng không cho qua."""
    fails, until = f'{kind}_fails', f'{kind}_until'
    state = User.objects.values(fails, until).get(pk=user.pk)
    now = timezone.now()
    if state[until] and state[until] > now:
        raise Blocked(state[until])
    if check():
        if state[fails] or state[until]:
            User.objects.filter(pk=user.pk).update(**{fails: 0, until: None})
        return True
    User.objects.filter(pk=user.pk).update(**{fails: F(fails) + 1, until: None})
    if User.objects.values_list(fails, flat=True).get(pk=user.pk) >= setting('tries'):
        end = now + timedelta(minutes=BLOCK_MINUTES)
        User.objects.filter(pk=user.pk).update(**{fails: 0, until: end})
        from apps.audit.services import log
        log(None, 'user.blocked', user, summary=f'{user.display_name}: nhập sai {"mã khoá màn hình" if kind == "pin" else "mật khẩu"} quá nhiều lần')
        raise Blocked(end)
    return False


def need_password(user, raw):
    """Việc nhạy cảm: người đang thao tác phải nhập lại mật khẩu của chính mình."""
    if not raw:
        fail('Nhập mật khẩu của bạn để đổi thông tin đăng nhập.')
    if not guarded_check(user, 'login', lambda: user.check_password(str(raw))):
        fail('Mật khẩu của bạn không đúng.')


# ---- tên đăng nhập, mật khẩu ----
def digits(v):
    d = ''.join(c for c in str(v or '') if c.isdigit())
    return '0' + d[2:] if d.startswith('84') and len(d) == 11 else d


def find_login(ident):
    """Email, số điện thoại hoặc tên đăng nhập. Số trùng ở hai người thì không đoán, phải dùng email."""
    ident = str(ident or '').strip()
    if not ident:
        return None
    if '@' in ident:
        user = User.objects.filter(email__iexact=ident).first()
    else:
        d = digits(ident)
        user = None
        if len(d) >= 9 and not any(c.isalpha() for c in ident):
            same = [u for u in User.objects.exclude(phone='') if digits(u.phone) == d]
            active = [u for u in same if u.is_active]
            user = active[0] if len(active) == 1 else same[0] if len(same) == 1 else None
    return user or User.objects.filter(username__iexact=ident).first()


def clean_phone(value, me=None, required=True):
    d = digits(value)
    if not d and not required:
        return ''
    if len(d) != 10 or d[0] != '0':
        fail('Số điện thoại phải đủ 10 số, bắt đầu bằng 0.')
    other = next((u for u in User.objects.exclude(pk=me.pk if me else None).exclude(phone='') if digits(u.phone) == d), None)
    if other:
        fail(f'Số điện thoại này là của {other.display_name}{_locked(other)}.')
    return d


def clean_email(value, me=None):
    from django.core.validators import validate_email
    e = str(value or '').strip().lower()
    if not e:
        return None
    try:
        validate_email(e)
    except DjangoError:
        fail('Email chưa đúng.')
    other = User.objects.filter(email__iexact=e).exclude(pk=me.pk if me else None).first()
    if other:
        fail(f'Email này là của {other.display_name}{_locked(other)}.')
    return e


def _locked(u):
    return '' if u.is_active else ', đang bị khoá. Người cũ quay lại làm thì mở lại tài khoản đó'


def check_password_rule(raw, user):
    raw, low = str(raw or ''), str(raw or '').lower()
    n = setting('min_password')
    if len(raw) < n:
        fail(f'Mật khẩu cần ít nhất {n} ký tự.')
    if raw.isdigit():
        fail('Mật khẩu không được toàn số.')
    own = [x for x in (digits(user.phone), (user.email or '').split('@')[0].lower(), user.username.lower()) if len(x) >= 5]
    if any(x in low for x in own):
        fail('Mật khẩu không được chứa số điện thoại, email hay tên đăng nhập.')
    try:
        CommonPasswordValidator().validate(raw)
    except DjangoError:
        fail('Mật khẩu này quá dễ đoán, chọn mật khẩu khác.')
    return raw


# ---- link mời, link đặt lại ----
def _sign(t):
    return salted_hmac('accounts.link', f'{t.pk}:{t.kind}:{t.user_id}:{t.secret}', algorithm='sha256').hexdigest()


def link_token(t):
    return f'{t.pk}-{_sign(t)}'


def open_link(user):
    """Link còn dùng được gần nhất của người này."""
    return user.account_tokens.filter(used_at__isnull=True, expires_at__gt=timezone.now()).exclude(kind=AccountToken.CODE).first()


def make_link(user, kind, by=None, minutes=None):
    """Link mới làm mọi link và mã cũ hết dùng được."""
    now = timezone.now()
    user.account_tokens.filter(used_at__isnull=True).update(used_at=now)
    end = now + (timedelta(minutes=minutes) if minutes else timedelta(days=setting('invite_days')))
    return AccountToken.objects.create(user=user, kind=kind, secret=secrets.token_hex(24), expires_at=end, created_by=by)


def read_link(token):
    """Link hợp lệ hoặc báo lỗi. Dùng một lần."""
    pk, _, sig = str(token or '').partition('-')
    t = AccountToken.objects.select_related('user').filter(pk=int(pk)).exclude(kind=AccountToken.CODE).first() if pk.isdigit() and len(pk) < 15 else None
    if t is None or not constant_time_compare(sig, _sign(t)) or not t.user.is_active:
        fail('Link không đúng. Xin quản lý link mới.')
    if t.used_at:
        fail('Link này đã dùng rồi hoặc đã được thay bằng link mới.')
    if t.expires_at <= timezone.now():
        fail('Link đã hết hạn. Xin quản lý link mới.')
    return t


# ---- mã quên mật khẩu qua email ----
def email_ready():
    return bool(settings.EMAIL_HOST_USER) or settings.EMAIL_BACKEND.endswith('locmem.EmailBackend')


def deliver(subject, body, to):
    """Gửi ở luồng riêng: không bắt người dùng chờ và không lộ ra tài khoản nào có thật qua thời gian trả lời."""
    def run():
        try:
            send_mail(subject, body, None, [to])
        except Exception:
            logger.exception('Gui email that bai')
    if settings.EMAIL_BACKEND.endswith('locmem.EmailBackend'):
        run()
    else:
        threading.Thread(target=run, daemon=True).start()


def _code_hash(user, code):
    return salted_hmac('accounts.code', f'{user.pk}:{code}', algorithm='sha256').hexdigest()


def send_code(ident):
    """Không báo ra tài khoản có tồn tại hay không."""
    user = find_login(ident)
    if user is None or not user.is_active or user.is_slot or not user.email or not user.has_usable_password():
        return
    now = timezone.now()
    recent = list(user.account_tokens.filter(kind=AccountToken.CODE, created_at__gt=now - timedelta(hours=1)).values_list('created_at', flat=True))
    if len(recent) >= CODES_PER_HOUR or any(c > now - timedelta(seconds=60) for c in recent):
        return
    minutes, code = setting('code_minutes'), f'{secrets.randbelow(10 ** 6):06d}'
    user.account_tokens.filter(kind=AccountToken.CODE, used_at__isnull=True).update(used_at=now)
    AccountToken.objects.create(user=user, kind=AccountToken.CODE, secret=_code_hash(user, code), expires_at=now + timedelta(minutes=minutes))
    deliver('Mã đặt lại mật khẩu RIO CRM', f'Chào {user.display_name},\n\nMã đặt lại mật khẩu của bạn là: {code}\nMã dùng được trong {minutes} phút.\n\n'
            'Không gửi mã này cho ai, kể cả quản lý. Nếu bạn không yêu cầu thì bỏ qua thư này, mật khẩu vẫn như cũ.', user.email)


def check_code(ident, code):
    """Đúng mã thì trả link đặt lại mật khẩu dùng ngay."""
    user, wrong = find_login(ident), 'Mã không đúng hoặc đã hết hạn.'
    t = user and user.is_active and user.account_tokens.filter(kind=AccountToken.CODE, used_at__isnull=True, expires_at__gt=timezone.now()).first()
    if not t:
        fail(wrong)
    # tăng số lần thử trước khi so, có điều kiện, để bấm dồn cùng lúc không vượt được giới hạn
    if not AccountToken.objects.filter(pk=t.pk, tries__lt=CODE_TRIES, used_at__isnull=True).update(tries=F('tries') + 1):
        fail('Nhập sai quá nhiều lần. Xin mã mới.')
    if not constant_time_compare(t.secret, _code_hash(user, str(code or '').strip())):
        fail(wrong)
    return make_link(user, AccountToken.RESET, minutes=setting('code_minutes'))


def set_password(user, raw, by_link=None):
    """Đặt mật khẩu mới: thoát mọi máy, gỡ tạm chặn, link và mã cũ hết dùng được."""
    check_password_rule(raw, user)
    user.set_password(raw)
    user.login_fails, user.login_until = 0, None
    user.save()
    user.account_tokens.filter(used_at__isnull=True).update(used_at=timezone.now())
    kick(user)
