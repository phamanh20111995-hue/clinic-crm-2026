from django.utils import timezone
from rest_framework import serializers

from apps.audit.models import ActivityLog
from apps.cauhinh.services import catalog_items, check_catalog_code
from apps.quyen.services import can

from .flow import brief_count, brief_missing, can_act, late_of, step_of, tight
from .models import AdCreative, ContentTask, FixNote, MktRequest, Program, TaskComment, TaskVersion


def name_of(u):
    return u.display_name if u else ''


class TaskInput(serializers.Serializer):
    """Tạo và sửa việc. Sửa chỉ đụng ô có gửi lên."""
    title = serializers.CharField(max_length=200, error_messages={'blank': 'Nhập tên việc.', 'required': 'Nhập tên việc.'})
    type = serializers.CharField(max_length=60)
    channels = serializers.ListField(child=serializers.CharField(), allow_empty=False, error_messages={'empty': 'Chọn ít nhất một kênh.', 'required': 'Chọn ít nhất một kênh.'})
    program = serializers.PrimaryKeyRelatedField(queryset=Program.objects.all(), allow_null=True, required=False, error_messages={'does_not_exist': 'Chương trình này không còn.'})
    pillar = serializers.CharField(max_length=60, allow_blank=True, required=False)
    stage = serializers.CharField(max_length=60, allow_blank=True, required=False)
    brief = serializers.DictField(child=serializers.CharField(allow_blank=True, max_length=1000), required=False)
    need = serializers.CharField(max_length=3000, allow_blank=True, required=False)
    urgent = serializers.BooleanField(required=False)
    sizes = serializers.ListField(child=serializers.CharField(), required=False)
    pics = serializers.IntegerField(min_value=1, max_value=100, allow_null=True, required=False, error_messages={'min_value': 'Số ảnh từ 1 đến 100.', 'max_value': 'Số ảnh từ 1 đến 100.'})
    length = serializers.CharField(max_length=60, allow_blank=True, required=False)
    want = serializers.CharField(max_length=60, allow_blank=True, required=False)
    must = serializers.CharField(max_length=300, allow_blank=True, required=False, error_messages={'max_length': 'Bắt buộc có: tối đa 300 chữ.'})
    avoid = serializers.CharField(max_length=300, allow_blank=True, required=False, error_messages={'max_length': 'Không được có: tối đa 300 chữ.'})
    caption = serializers.CharField(max_length=5000, allow_blank=True, required=False)
    refs = serializers.ListField(child=serializers.DictField(), max_length=20, required=False)
    shots = serializers.ListField(child=serializers.DictField(), max_length=60, required=False)
    medical = serializers.BooleanField(required=False)
    has_customer = serializers.BooleanField(required=False)
    due = serializers.DateField(error_messages={'required': 'Chọn ngày đăng.', 'invalid': 'Ngày đăng không hợp lệ.'})
    time = serializers.TimeField(required=False, allow_null=True)
    ad_parent = serializers.PrimaryKeyRelatedField(queryset=AdCreative.objects.all(), allow_null=True, required=False, error_messages={'does_not_exist': 'Mẫu quảng cáo này không còn.'})

    def _code(self, kind, v, field):
        return check_catalog_code(kind, v, getattr(self.instance, field, None)) if v else v

    def validate_type(self, v):
        return self._code('mkt_type', v, 'type')

    def validate_pillar(self, v):
        return self._code('mkt_pillar', v, 'pillar')

    def validate_stage(self, v):
        return self._code('mkt_stage', v, 'stage')

    def validate_length(self, v):
        return self._code('mkt_length', v, 'length')

    def validate_want(self, v):
        return self._code('mkt_want', v, 'want')

    def validate_sizes(self, v):
        live = {i.code for i in catalog_items('mkt_size') if i.is_active} | set(self.instance.sizes if self.instance else [])
        if any(c not in live for c in v):
            raise serializers.ValidationError('Có kích thước đã ngưng dùng.')
        return list(dict.fromkeys(v))

    def validate_refs(self, v):
        from .assets import clean_url
        out = [{'url': clean_url(x.get('url'), 'Link tham khảo'), 'note': str(x.get('note') or '').strip()[:300]} for x in v]
        return [x for x in out if x['url']]

    def validate_shots(self, v):
        """src: lúc tạo là thứ tự trong danh sách tư liệu gửi kèm, lúc sửa là id tư liệu gốc. Nơi gọi đổi sang id."""
        out = []
        for n, x in enumerate(v, 1):
            sec, src = x.get('sec'), x.get('src')
            if sec in ('', None):
                sec = None
            elif isinstance(sec, bool) or not isinstance(sec, int) or not 0 <= sec <= 7200:
                raise serializers.ValidationError(f'Cảnh {n}: số giây không hợp lệ.')
            if src is not None and (isinstance(src, bool) or not isinstance(src, int)):
                raise serializers.ValidationError(f'Mục {n}: tư liệu không hợp lệ.')
            row = {'sec': sec, 'pic': str(x.get('pic') or '').strip()[:1000], 'text': str(x.get('text') or '').strip()[:2000], 'src': src}
            if row['pic'] or row['text'] or src is not None:
                out.append(row)
        return out

    def validate_program(self, v):
        if v and not v.is_active and not (self.instance and self.instance.program_id == v.pk):
            raise serializers.ValidationError('Chương trình này đã ngưng.')
        return v

    def validate_channels(self, v):
        have = set(self.instance.channels) if self.instance else set()
        live = {i.code for i in catalog_items('mkt_channel') if i.is_active} | have
        if any(c not in live for c in v):
            raise serializers.ValidationError('Có kênh đã ngưng dùng.')
        return list(dict.fromkeys(v))

    def validate_brief(self, v):
        known = {i.code for i in catalog_items('mkt_brief')}
        return {k: x.strip() for k, x in v.items() if k in known}


def step_row(s):
    return {'id': s.pk, 'order': s.order, 'key': s.key, 'name': s.name, 'dept': s.dept, 'kind': s.kind, 'minutes': s.minutes, 'end': s.end, 'worked': s.worked, 'src': s.src, 'strict': s.strict, 'shoot': s.shoot,
            'assignee': s.assignee_id, 'assignee_name': name_of(s.assignee), 'due': s.due, 'done_at': s.done_at}


def task_row(t, user, team, my_depts):
    """Một dòng của bảng, một thẻ của kanban. mine: now = tới lượt mình, next = mình làm ở bước sau."""
    steps = list(t.steps.all())
    cur = step_of(t) if t.status in t.OPEN else None

    def is_mine(s):
        return s.assignee_id == user.pk or (s.assignee_id is None and s.dept in my_depts)
    mine = ''
    if cur and is_mine(cur):
        mine = 'now'
    elif cur and any(s.order > cur.order and is_mine(s) for s in steps):
        mine = 'next'
    clock, now, own = team.clock, timezone.now(), can(user, 'mkt.manage') or t.created_by_id == user.pk
    ahead = next((s for s in steps if s.order > cur.order and is_mine(s)), None) if mine == 'next' else None
    last = next(iter(t.versions.all()), None)
    return {
        'program': t.program_id, 'program_name': t.program.name if t.program else '', 'my_step': {'name': ahead.name, 'due': ahead.due, 'end': ahead.end} if ahead else None,
        'file': (last.file_name or last.link) if last else '', 'file_no': last.no if last else 0,
        'can_info': bool(cur) and own, 'can_rebuild': bool(cur) and t.current == 0 and own,
        'id': t.pk, 'code': t.code, 'title': t.title, 'type': t.type, 'channels': t.channels, 'pillar': t.pillar, 'stage': t.stage,
        'due': t.due, 'time': t.time.strftime('%H:%M') if t.time else '', 'times': t.times, 'status': t.status, 'current': t.current,
        'steps': [step_row(s) for s in steps], 'step_since': t.step_since, 'back_count': t.back_count,
        'late': late_of(cur, clock, now), 'left': clock.between(now, cur.end, cur.assignee_id) if cur else 0, 'urgent': t.urgent,      # phút làm việc
        'medical': t.medical, 'has_customer': t.has_customer, 'consent': t.consent, 'open_fixes': sum(not f.is_done for f in t.fixes.all()),
        'brief_missing': brief_missing(t) if t.status == t.WAIT else 0, 'mine': mine,
        'i_did': any(s.done_by_id == user.pk for s in steps), 'can_act': can_act(user, t, team, cur) if cur else False,
        'finished_at': t.finished_at, 'cancel_reason': t.cancel_reason, 'created_by_name': name_of(t.created_by), 'created_at': t.created_at,
    }


def task_full(t, user, team, my_depts, request=None):
    ask = MktRequest.objects.filter(task=t).select_related('created_by').first()
    manage = can(user, 'mkt.manage')
    row = task_row(t, user, team, my_depts)
    is_open = t.status in t.OPEN
    from .assets import asset_brief
    from .hire_views import hire_row
    from .sources import source_row
    return {
        **row, 'ads': [{'id': a.pk, 'name': str(a)} for a in t.ads.all()], 'ad_parent_name': str(t.ad_parent) if t.ad_parent else '', 'assets': [asset_brief(a) for a in t.assets.all()],
        'hires': [hire_row(h, user) for h in t.hires.exclude(status='huy').select_related('freelancer', 'expense', 'task')],
        **{k: getattr(t, k) for k in ('need', 'sizes', 'pics', 'length', 'want', 'must', 'avoid', 'refs', 'shots', 'caption')},
        'program_avoid': t.program.info.get('tranh', '') if t.program else '', 'sources': [source_row(s, request) for s in t.sources.select_related('asset', 'created_by')],
        'tight': manage and is_open and tight(t, team),
        'brief': t.brief, 'brief_have': brief_count(t)[0], 'links': t.links, 'captions': t.captions, 'results': t.results, 'can_result': can(user, 'mkt.create'), 'shoots': [{'id': s.pk, 'start': s.start, 'place': s.room.name if s.room else s.place} for s in t.shoots.filter(cancelled=False).select_related('room')], 'checks': t.checks,
        'can_edit': is_open and (manage or t.created_by_id == user.pk or row['can_act']),
        'request': {'id': ask.pk, 'code': ask.code, 'title': ask.title, 'why': ask.why, 'by': name_of(ask.created_by)} if ask else None,
        'versions': [{'id': v.pk, 'no': v.no, 'name': v.file_name or v.link, 'note': v.note, 'by': name_of(v.created_by), 'at': v.created_at,
                      'url': (request.build_absolute_uri(v.file.url) if request else v.file.url) if v.file else v.link}
                     for v in TaskVersion.objects.filter(task=t).select_related('created_by')],
        'fixes': [{'id': f.pk, 'error': f.error, 'at': f.at, 'text': f.text, 'from_step': f.from_step, 'is_done': f.is_done, 'by': name_of(f.created_by)}
                  for f in FixNote.objects.filter(task=t).select_related('created_by')],
        'comments': [{'id': c.pk, 'text': c.text, 'by': name_of(c.author), 'at': c.created_at}
                     for c in TaskComment.objects.filter(task=t).select_related('author')],
        'log': [{'id': x.pk, 'by': x.actor_name, 'text': x.summary, 'reason': x.reason, 'at': x.created_at}
                for x in ActivityLog.objects.filter(target_type='marketing.contenttask', target_id=t.pk)],
    }


class RequestInput(serializers.ModelSerializer):
    impact = serializers.IntegerField(min_value=1, max_value=5, required=False)
    urgent = serializers.IntegerField(min_value=1, max_value=5, required=False)

    class Meta:
        model = MktRequest
        fields = ['title', 'why', 'need_by', 'impact', 'urgent']
        extra_kwargs = {
            'title': {'error_messages': {'blank': 'Nhập việc cần làm.', 'required': 'Nhập việc cần làm.'}},
            'why': {'error_messages': {'blank': 'Ghi vì sao cần.', 'required': 'Ghi vì sao cần.'}},
            'need_by': {'error_messages': {'required': 'Chọn ngày cần.', 'invalid': 'Ngày cần không hợp lệ.'}},
        }


def request_row(r, user):
    from apps.cauhinh.services import get_setting

    from .asks import doc_links
    t = r.task
    done = r.status == r.ACCEPTED and t is not None and t.status == ContentTask.DONE
    score = None
    if r.effort:
        score = round((r.impact * get_setting('mkt.w_impact') + r.urgent * get_setting('mkt.w_urgent')) / (r.effort + 1), 1)
    return {'id': r.pk, 'code': r.code, 'title': r.title, 'why': r.why, 'need_by': r.need_by, 'impact': r.impact, 'urgent': r.urgent, 'effort': r.effort,
            'score': score, 'status': 'xong' if done else r.status, 'answer': r.answer, 'created_at': r.created_at,
            'kind': r.kind, 'clinic_id': r.clinic_id, 'clinic': r.clinic.name if r.clinic_id else '', 'docs': doc_links(r),
            'by': name_of(r.created_by), 'by_role': r.created_by.get_role_display() if r.created_by else '', 'mine': r.created_by_id == user.pk,
            'task': {'id': t.pk, 'code': t.code, 'status': t.status, 'step': (step_of(t).name if t.status in t.OPEN and step_of(t) else t.get_status_display())} if t else None}
