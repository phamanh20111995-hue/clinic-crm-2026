"""Chuyển dữ liệu cũ sang cách tính theo giờ. Chạy sau migrate, chạy lại bao nhiêu lần cũng được."""
from datetime import datetime

from django.utils import timezone


def upgrade(sender=None, using='default', **kwargs):
    from .clock import Clock
    from .models import ContentTask, TaskSource, TaskStep
    steps = list(TaskStep.objects.using(using).filter(end__isnull=True).select_related('task'))
    if steps:
        clock, now, tz = Clock(), timezone.now(), timezone.get_current_timezone()
        for s in steps:
            at = s.task.time if s.kind == TaskStep.PUBLISH else None
            s.end = datetime.combine(s.due, at, tz) if at else clock.close(s.due)      # hết giờ làm của ngày hạn cũ, để không việc nào bị trễ oan
            s.minutes = s.minutes or s.days * clock.day
            s.warned = 2 if s.end < now else 0                                          # việc trễ từ trước thì không báo dồn một loạt
        TaskStep.objects.using(using).bulk_update(steps, ['end', 'minutes', 'warned'], batch_size=300)
        for t in ContentTask.objects.using(using).filter(need='').only('need', 'brief'):
            if (t.brief or {}).get('msg'):
                t.need = t.brief['msg'][:3000]
                t.save(using=using, update_fields=['need'])
    have = set(TaskSource.objects.using(using).filter(asset__isnull=False).values_list('task', 'asset'))
    links = ContentTask.assets.through.objects.using(using).select_related('asset')
    TaskSource.objects.using(using).bulk_create([
        TaskSource(task_id=x.contenttask_id, asset_id=x.asset_id) for x in links
        if (x.contenttask_id, x.asset_id) not in have and x.asset.source_id != x.contenttask_id])      # bản đăng của chính việc đó không phải tư liệu gốc
