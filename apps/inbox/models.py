"""Hộp tin của Trực page: mỗi khách nhắn vào một trang là một hội thoại. Tin ghi tay hay lấy qua kết nối đều nằm chung ở đây."""
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.db import models
from django.utils import timezone

USER = settings.AUTH_USER_MODEL


def image_path(obj, name):
    """Tên ngẫu nhiên: ảnh da của khách không đoán được đường dẫn."""
    return f'inbox/{timezone.now():%Y/%m}/{uuid4().hex}{Path(name).suffix.lower()[:6]}'


class Conversation(models.Model):
    NEW, TALK, HOLD, DONE = 'moi', 'dang', 'giu', 'xong'
    STATUS = [(NEW, 'Mới'), (TALK, 'Đang xử lý'), (HOLD, 'Tạm giữ'), (DONE, 'Hoàn tất')]
    OPEN = (NEW, TALK, HOLD)

    page = models.CharField(max_length=60, help_text='Mã trang nhận tin (danh mục inbox_page)')
    external_id = models.CharField(max_length=120, blank=True, help_text='Mã hội thoại ở nơi nhắn; trống là ghi tay')
    name = models.CharField(max_length=150)
    link = models.URLField(max_length=500, blank=True)
    status = models.CharField(max_length=4, choices=STATUS, default=NEW)
    user = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='inbox_conversations', help_text='Người phụ trách')
    reason = models.CharField(max_length=60, blank=True, help_text='Mã lý do không tiềm năng (inbox_drop)')
    remind_at = models.DateTimeField(null=True, blank=True, help_text='Hẹn nhắn lại')
    tags = models.JSONField(default=list, blank=True, help_text='Mã nhãn (inbox_tag)')
    note = models.TextField(blank=True, max_length=2000)
    # khách đến từ đâu
    program = models.ForeignKey('marketing.Program', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    mkt_ad = models.ForeignKey('marketing.AdCreative', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    mkt_post = models.ForeignKey('marketing.ContentTask', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    mkt_channel = models.CharField(max_length=60, blank=True)
    # đã xin được gì
    phone = models.CharField(max_length=15, blank=True, help_text='Số nhận ra trong tin của khách')
    photo_at = models.DateTimeField(null=True, blank=True, help_text='Lúc khách gửi ảnh đầu tiên')
    customer = models.ForeignKey('customers.Customer', null=True, blank=True, on_delete=models.SET_NULL, related_name='inbox_conversations')
    lead_at = models.DateTimeField(null=True, blank=True, help_text='Lúc xin được số và tạo khách mới từ hội thoại này; gắn khách cũ thì trống')
    lead_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='inbox_leads')
    # đồng hồ
    wait_since = models.DateTimeField(null=True, blank=True, help_text='Khách nhắn từ lúc này mà chưa ai trả lời')
    warned_at = models.DateTimeField(null=True, blank=True, help_text='Đã báo Lead cho lần chờ này')
    replied_at = models.DateTimeField(null=True, blank=True, help_text='Lần đầu trả lời khách')
    unread = models.PositiveIntegerField(default=0)
    last_at = models.DateTimeField()
    last_in_at = models.DateTimeField(null=True, blank=True, help_text='Tin cuối của khách')
    last_text = models.CharField(max_length=200, blank=True)
    last_side = models.CharField(max_length=1, blank=True)
    created_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField()

    class Meta:
        verbose_name = 'Hội thoại'
        ordering = ['-last_at', '-id']
        constraints = [models.UniqueConstraint(fields=['page', 'external_id'], condition=~models.Q(external_id=''), name='inbox_conv_ext_uniq')]
        indexes = [models.Index(fields=['status', 'last_at'], name='inbox_conv_status_idx'), models.Index(fields=['created_at'], name='inbox_conv_created_idx')]

    def __str__(self):
        return self.name


class Message(models.Model):
    IN, OUT = 'k', 'n'
    SIDE = [(IN, 'Khách'), (OUT, 'Phòng khám')]

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='messages')
    external_id = models.CharField(max_length=200, blank=True)
    side = models.CharField(max_length=1, choices=SIDE)
    text = models.TextField(blank=True, max_length=5000)
    image = models.ImageField(upload_to=image_path, blank=True)
    in_file = models.BooleanField(default=False, help_text='Ảnh đã đưa vào hồ sơ khách')
    user = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='+', help_text='Nhân viên trả lời')
    wait_from = models.DateTimeField(null=True, blank=True, help_text='Tin này trả lời cho lần khách nhắn từ lúc nào')
    wait_sec = models.PositiveIntegerField(null=True, blank=True, help_text='Khách chờ bao lâu, chỉ tính giờ trực')
    is_first = models.BooleanField(default=False, help_text='Lần trả lời đầu tiên của hội thoại')
    at = models.DateTimeField()

    class Meta:
        verbose_name = 'Tin nhắn'
        ordering = ['at', 'id']
        constraints = [models.UniqueConstraint(fields=['conversation', 'external_id'], condition=~models.Q(external_id=''), name='inbox_msg_ext_uniq')]
        indexes = [models.Index(fields=['at'], name='inbox_msg_at_idx')]
