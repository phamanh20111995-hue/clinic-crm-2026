"""Tư liệu gốc của việc: link, file tải lên, tư liệu lấy từ kho. Và phần mô tả từng cảnh, từng ảnh trỏ vào tư liệu đó."""
from pathlib import Path

from django.db import transaction

from apps.audit.services import log

from .flow import fail
from .models import Asset, TaskSource

MAX = 30
FILE_MAX = 50 * 1024 * 1024
FILE_TYPES = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.heic', '.mp4', '.mov', '.webm', '.mp3', '.wav', '.pdf', '.doc', '.docx',
              '.xls', '.xlsx', '.ppt', '.pptx', '.txt', '.srt', '.psd', '.ai', '.zip'}


def check_file(f):
    if Path(f.name).suffix.lower() not in FILE_TYPES or f.size > FILE_MAX:
        fail('Chỉ nhận ảnh, video, âm thanh, tài liệu, file nén, tối đa 50 MB. File lớn hơn thì dán link.')


def source_name(s):
    return s.asset.name if s.asset else s.file_name or s.link


def source_row(s, request=None):
    from .assets import asset_brief
    from .assets import _drive_url, _url
    url = s.link
    if s.asset:
        url = _drive_url(s.asset, request) if s.asset.drive_id else _url(s.asset.versions.first(), request)
    if s.file:
        url = request.build_absolute_uri(s.file.url) if request else s.file.url
    return {'id': s.pk, 'kind': 'kho' if s.asset_id else 'file' if s.file else 'link', 'name': source_name(s), 'url': url, 'link': s.link, 'note': s.note,
            'asset': asset_brief(s.asset) if s.asset else None, 'by': s.created_by.display_name if s.created_by else '', 'at': s.created_at}


def save_sources(task, items, files, user, drop=()):
    """items: [{id?, link | asset | file: thứ tự trong files, note}]. Chỉ bỏ đúng những cái có trong drop để không xoá nhầm cái người khác vừa thêm.
    Trả danh sách id theo đúng thứ tự items."""
    from .assets import clean_url
    if not isinstance(items, list) or not isinstance(drop, (list, tuple)):
        fail('Tư liệu gốc không hợp lệ.')
    have = {s.pk: s for s in task.sources.select_related('asset')}
    out, added, gone = [], [], [have[i] for i in drop if isinstance(i, int) and i in have]
    for s in gone:
        if s.asset_id:
            task.assets.remove(s.asset_id)
        if s.file:
            name, storage = s.file.name, s.file.storage
            transaction.on_commit(lambda name=name, storage=storage: storage.delete(name))
        have.pop(s.pk)
        s.delete()
    for x in items:
        if not isinstance(x, dict):
            fail('Tư liệu gốc không hợp lệ.')
        note = str(x.get('note') or '').strip()[:300]
        if x.get('id') is not None:
            s = have.get(x['id'])
            if s is None:
                fail('Một tư liệu gốc vừa bị người khác bỏ. Tải lại để xem.')
            link = s.link if s.file or s.asset_id else clean_url(x.get('link', s.link), 'Link tư liệu') or fail('Link tư liệu đang để trống.')
            if (note, link) != (s.note, s.link):
                s.note, s.link = note, link
                s.save(update_fields=['note', 'link'])
            out.append(s.pk)
            continue
        s = TaskSource(task=task, note=note, created_by=user)
        if x.get('asset') is not None:
            s.asset = Asset.objects.filter(pk=x['asset'], is_active=True).first() if isinstance(x['asset'], int) else None
            if s.asset is None:
                fail('Tư liệu này không còn dùng.')
            from .assets import blocked
            if blocked(s.asset):
                fail(f'"{s.asset.name}": {blocked(s.asset).lower()}.')
            if any(o.asset_id == s.asset_id for o in have.values()):
                fail(f'"{s.asset.name}" đã có trong việc này.')
            task.assets.add(s.asset)
        elif x.get('file') is not None:
            f = files.get(f'f{x["file"]}')
            if f is None:
                fail('Thiếu file tải lên.')
            check_file(f)
            s.file, s.file_name = f, f.name[:200]
        else:
            s.link = clean_url(x.get('link'), 'Link tư liệu') or fail('Link tư liệu đang để trống.')
        s.save()
        have[s.pk] = s
        added.append(s)
        out.append(s.pk)
    if len(have) > MAX:
        fail(f'Mỗi việc tối đa {MAX} tư liệu gốc.')
    if gone and any(c.get('src') and c['src'] not in have for c in task.shots):
        task.shots = [{**c, 'src': c['src'] if c.get('src') in have else None} for c in task.shots]
        task.save(update_fields=['shots'])
    words = [f'thêm {len(added)}' if added else '', f'bỏ {len(gone)}' if gone else '']
    if any(words):
        log(user, 'mkt.edit', task, summary=f'Tư liệu gốc: {", ".join(w for w in words if w)}',
            changes={'Tư liệu gốc': [', '.join(source_name(s) for s in gone) or None, ', '.join(source_name(s) for s in added) or None]})
    return out
