"""
Helper to create a Notification record and push it via WebSocket.
Usage from any view/signal:
    from apps.chat.notifications import send_notification
    send_notification(user, 'kh_checkin', 'KH vừa check-in', body='...', data={...})
"""
import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.utils import timezone

logger = logging.getLogger(__name__)


def send_notification(recipient, notif_type, title, body='', data=None):
    from .models import Notification
    notif = Notification.objects.create(
        recipient=recipient,
        notif_type=notif_type,
        title=title,
        body=body,
        data=data or {},
    )
    channel_layer = get_channel_layer()
    if channel_layer is not None:
        group_name = f'notifications_{recipient.id}'
        async_to_sync(channel_layer.group_send)(group_name, {
            'type': 'notification_message',
            'notif_type': notif_type,
            'title': title,
            'body': body,
            'data': data or {},
            'notification_id': notif.id,
            'created_at': notif.created_at.isoformat(),
        })
    return notif


def notify_event(code, title, body='', data=None, people=(), role_title=None, role_body=None):
    """Báo một việc theo Cài đặt > Thông báo. people: người liên quan trực tiếp. Mỗi người nhận một tin.
    Báo hỏng thì ghi log, không làm hỏng việc chính. Đang trong transaction thì bọc on_commit ở nơi gọi."""
    from django.contrib.auth import get_user_model
    from .events import EVENTS, rule
    try:
        r, sent = rule(code), set()
        for user in people if r['person'] else ():
            if user is not None and user.pk not in sent:
                sent.add(user.pk)
                send_notification(user, EVENTS[code].type, title, body=body, data=data)
        for user in get_user_model().objects.filter(role__in=r['roles'], is_active=True).exclude(pk__in=sent):
            send_notification(user, EVENTS[code].type, role_title or title, body=body if role_body is None else role_body, data=data)
    except Exception:
        logger.exception('Gui thong bao %s that bai', code)
