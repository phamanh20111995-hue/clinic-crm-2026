"""Khai báo các loại danh mục: có màu không, ô riêng, dữ liệu ban đầu, đếm chỗ đang dùng."""
import unicodedata
from dataclasses import dataclass

from django.apps import apps as django_apps


def _customers(**f):
    return django_apps.get_model('customers', 'Customer').objects.filter(is_deleted=False, **f).count()


def _appts(item):
    return django_apps.get_model('appointments', 'Appointment').objects.filter(end_reason=item).count()


def _rename_group(item, old):
    """Hồ sơ khách lưu thẳng tên nhóm nên đổi tên nhóm phải đổi theo."""
    django_apps.get_model('customers', 'Customer').objects.filter(customer_group=old).update(customer_group=item.name)


def _flag(d, key):
    if not isinstance(d.get(key, False), bool):
        raise ValueError('Lựa chọn không hợp lệ.')
    return d.get(key, False)


def _whole(d, key, lo, hi, what):
    v = d.get(key)
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise ValueError(f'{what} từ {lo} đến {hi}.')
    return v


def _visit_data(d, item):
    """minutes: độ dài trên lịch · treat: vào hàng chờ điều trị và trừ buổi khi cho về."""
    fixed = {'tu_van': False, 'dieu_tri': True}      # nút Chuyển điều trị, chia tua, chọn Sale dựa vào hai loại này
    treat = fixed.get(item.code) if item and item.code in fixed else _flag(d, 'treat')
    return {'minutes': _whole(d, 'minutes', 5, 480, 'Số phút'), 'treat': treat}


def _lead_data(d, item):
    """queue: khách còn nằm trong hàng chờ gọi của Tele."""
    return {'queue': True if item and item.code == 'chua_goi' else _flag(d, 'queue')}


CALL_KINDS = ('talk', 'miss', 'wrong', 'issue', 'return')
NEXT_KINDS = ('book', 'again', 'order', 'lost', 'none')
CALL_DEPTS = ('tele', 'sale', 'cskh')


def _call_data(kinds):
    """kind: phần mềm làm gì tiếp (mục có sẵn thì khoá) · depts: bộ phận nào thấy · status: Tele ghi thì đổi trạng thái data sang mã này."""
    def clean(d, item):
        kind = item.data['kind'] if item and item.is_system else d.get('kind')
        if kind not in kinds:
            raise ValueError('Chọn cách xử lý.')
        depts = d.get('depts')
        if not isinstance(depts, list) or not depts or any(x not in CALL_DEPTS for x in depts):
            raise ValueError('Chọn ít nhất một bộ phận.')
        status = d.get('status') or ''
        if status and not django_apps.get_model('cauhinh', 'CatalogItem').objects.filter(kind='lead_status', code=status).exists():
            raise ValueError('Trạng thái data không có trong danh mục.')
        return {'kind': kind, 'depts': [x for x in CALL_DEPTS if x in depts], 'status': status}
    return clean


def _calls(**f):
    return django_apps.get_model('customers', 'CallHistory').objects.filter(**f).count()


def _partner_data(d, item):
    """type: vay thì chờ giải ngân, thẻ thì tiền về ngay · days: số ngày làm việc · skip: thứ không chuyển tiền."""
    if d.get('type') not in ('vay_tieu_dung', 'the_tin_dung'):
        raise ValueError('Chọn cách tiền về.')
    skip = d.get('skip', [])
    if not isinstance(skip, list) or any(x not in range(7) or isinstance(x, bool) for x in skip) or len(set(skip)) > 6:
        raise ValueError('Chọn từ 0 đến 6 ngày không chuyển tiền.')
    return {'type': d['type'], 'days': _whole(d, 'days', 0, 60, 'Số ngày'), 'skip': sorted(set(skip))}


def _rename_partner(item, old):
    """Khoản trả góp và hợp đồng chờ duyệt lưu thẳng tên bên trả góp."""
    django_apps.get_model('contracts', 'Installment').objects.filter(provider=old).update(provider=item.name)
    for c in django_apps.get_model('contracts', 'Contract').objects.filter(installment_info__provider=old):
        c.installment_info['provider'] = item.name
        c.save(update_fields=['installment_info'])


def _wait_data(d, item):
    froms, levels = ('cho', 'phong', 'qua_gio'), ('cam', 'do', 'nhay')
    minutes = d.get('minutes')
    if isinstance(minutes, bool) or not isinstance(minutes, int) or not 1 <= minutes <= 240:
        raise ValueError('Số phút từ 1 đến 240.')
    if d.get('from') not in froms or d.get('level') not in levels:
        raise ValueError('Lựa chọn không hợp lệ.')
    clinic = d.get('clinic')
    if clinic is not None and not django_apps.get_model('accounts', 'Clinic').objects.filter(pk=clinic).exists():
        raise ValueError('Cơ sở không tồn tại.')
    return {'from': d['from'], 'minutes': minutes, 'level': d['level'], 'message': str(d.get('message') or '')[:120], 'clinic': clinic}


def _mkt(name, **f):
    return django_apps.get_model('marketing', name).objects.filter(**f).count()


def _mkt_types(test):
    """Số loại việc có bước thoả điều kiện, gồm cả loại đã ngưng."""
    from .models import CatalogItem
    return sum(any(test(x) for x in i.data.get('steps', [])) for i in CatalogItem.objects.filter(kind='mkt_type'))


def _mkt_channel_used(item):
    model = django_apps.get_model('marketing', 'ContentTask')
    return sum(item.code in (c or []) for c in model.objects.values_list('channels', flat=True))


def _dept_data(d, item):
    """members: ai thuộc bộ phận (trống thì lấy mọi người có vai trong roles) · default: người nhận việc mặc định."""
    from apps.accounts.models import ROLE_CHOICES
    members, default, roles = d.get('members', []), d.get('default'), d.get('roles', [])
    if not isinstance(members, list) or any(isinstance(x, bool) or not isinstance(x, int) for x in members):
        raise ValueError('Danh sách người không hợp lệ.')
    known = set(django_apps.get_model('accounts', 'User').objects.filter(pk__in=members).values_list('pk', flat=True))
    if set(members) - known:
        raise ValueError('Có người không còn trong hệ thống.')
    if not isinstance(roles, list) or any(r not in dict(ROLE_CHOICES) for r in roles):
        raise ValueError('Có vai không tồn tại.')
    if default is not None and (isinstance(default, bool) or not isinstance(default, int)
                                or not (default in members if members else
                                        django_apps.get_model('accounts', 'User').objects.filter(pk=default, role__in=roles).exists())):
        raise ValueError('Người nhận việc mặc định phải thuộc bộ phận.')
    return {'members': sorted(set(members)), 'default': default, 'roles': roles}


def _work_dept_data(d, item):
    """roles: vai thuộc bộ phận, gồm cả vai tự tạo · who: người nhận việc được nhờ, trống thì theo take · take: vai nhận việc · types: các loại việc."""
    from apps.accounts.models import ROLE_CHOICES
    from .models import CatalogItem
    CustomRole, old = django_apps.get_model('quyen', 'CustomRole'), item.data if item else {}
    names = {**dict(ROLE_CHOICES), **dict(CustomRole.objects.values_list('code', 'name'))}
    roles, who, types = d.get('roles', old.get('roles', [])), d.get('who', old.get('who')), d.get('types', old.get('types', []))
    if not isinstance(roles, list) or any(r not in names for r in roles):
        raise ValueError('Có vai không tồn tại.')
    for other in CatalogItem.objects.filter(kind='work_dept').exclude(pk=item.pk if item else None):
        both = [names[r] for r in roles if r in other.data.get('roles', [])]
        if both:
            raise ValueError(f'Vai {", ".join(both)} đang thuộc bộ phận {other.name}. Bỏ ở đó trước.')
    if who is not None and (isinstance(who, bool) or not isinstance(who, int) or not django_apps.get_model('accounts', 'User').objects.filter(pk=who, is_active=True).exists()):
        raise ValueError('Người nhận việc không còn trong hệ thống.')
    if who is not None and item and item.code == 'mkt':
        raise ValueError('Việc nhờ Marketing do người quản lý Marketing nhận.')
    if not isinstance(types, list) or len(types) > 30:
        raise ValueError('Mỗi bộ phận tối đa 30 loại việc.')
    clean = list(dict.fromkeys(t for t in (' '.join(str(x or '').split())[:80] for x in types) if t))
    return {'roles': list(dict.fromkeys(roles)), 'who': who, 'take': old.get('take', []), 'types': clean}


def _dept_used(item):
    asks = django_apps.get_model('marketing', 'MktRequest').objects.filter(dept=item.code).count()
    return asks + sum(item.code in (x or []) for x in django_apps.get_model('attendance', 'Holiday').objects.filter(is_deleted=False).values_list('depts', flat=True))


DETAILS = ('', 'canh', 'anh')


def _time(x, name):
    v, unit = x.get('time'), x.get('unit')
    if unit not in ('gio', 'ngay') or isinstance(v, bool) or not isinstance(v, (int, float)) or not 0.25 <= v <= (60 if unit == 'ngay' else 400):
        raise ValueError(f'Bước "{name}": nhập thời gian làm, ít nhất 0,25.')
    return {'time': round(v, 2), 'unit': unit}


STEP_KINDS = ('lam', 'duyet', 'dang')


def _type_data(d, item):
    """detail: việc mô tả theo từng cảnh, từng ảnh hay không cần · brief: có các mục đề bài thêm · steps: quy trình của loại việc. key giữ nguyên khi đổi tên để kanban và thống kê không lẫn bước."""
    from .models import CatalogItem
    steps = d.get('steps')
    if not isinstance(steps, list) or not 1 <= len(steps) <= 15:
        raise ValueError('Quy trình cần từ 1 đến 15 bước.')
    depts = set(CatalogItem.objects.filter(kind='mkt_dept').values_list('code', flat=True))
    out, keys, names = [], set(), set()
    for n, x in enumerate(steps, 1):
        if not isinstance(x, dict):
            raise ValueError('Quy trình không hợp lệ.')
        name = ' '.join(str(x.get('name') or '').split())[:60]
        if not name:
            raise ValueError(f'Bước {n} chưa có tên.')
        if name.lower() in names:
            raise ValueError(f'Có hai bước cùng tên "{name}".')
        if x.get('dept') not in depts or x.get('kind') not in STEP_KINDS or x.get('cond', '') not in ('', 'med'):
            raise ValueError(f'Bước "{name}": chọn bộ phận và kiểu.')
        key = str(x.get('key') or '')[:20]
        if not key or key in keys:
            key = next(f's{i}' for i in range(1, 99) if f's{i}' not in keys and all(f's{i}' != y.get('key') for y in steps if isinstance(y, dict)))
        keys.add(key)
        names.add(name.lower())
        out.append({'key': key, 'name': name, 'dept': x['dept'], 'kind': x['kind'], 'cond': x.get('cond', ''),
                    **_time(x, name), 'src': n > 1 and x['kind'] == 'lam' and _flag(x, 'src'), 'strict': _flag(x, 'strict'), 'shoot': _flag(x, 'shoot')})
    if out[0]['kind'] != 'lam' or out[0]['cond']:
        raise ValueError('Bước đầu tiên phải là kiểu Làm và luôn có.')
    if any(x['kind'] == 'dang' for x in out[:-1]):
        raise ValueError('Kiểu Đăng chỉ dùng cho bước cuối.')
    if out[-1]['cond']:
        raise ValueError('Bước cuối phải luôn có.')
    kind = d.get('out', item.data.get('out', '') if item else '')
    if kind not in ('', 'video', 'anh', 'qc'):
        raise ValueError('Lựa chọn không hợp lệ.')
    old = item.data if item else {}
    detail = d.get('detail', old.get('detail', ''))
    if detail not in DETAILS:
        raise ValueError('Lựa chọn không hợp lệ.')
    return {'steps': out, 'out': kind, 'detail': detail, 'brief': _flag({'brief': d.get('brief', old.get('brief', False))}, 'brief')}


BOARDS = ('', 'tk', 'bd', 'tin', 'live')           # bảng riêng của kênh: từ khoá, bản đồ và đánh giá, tin gửi người quan tâm, livestream
CHANNEL_BOARD = {'fb': 'live', 'tt': 'live', 'zl': 'tin', 'web': 'tk', 'gg': 'bd'}
CHANNEL_KEEP = {'tt': 60}                         # TikTok Studio chỉ cho tải số mấy ngày gần nhất


def _channel_more(code):
    return {'board': CHANNEL_BOARD.get(code, ''), 'fans': code not in ('web', 'gg'), 'keep': CHANNEL_KEEP.get(code, 0)}


def _channel_data(d, item):
    owner = d.get('owner')
    if owner is not None and (isinstance(owner, bool) or not isinstance(owner, int)
                              or not django_apps.get_model('accounts', 'User').objects.filter(pk=owner).exists()):
        raise ValueError('Người phụ trách không còn trong hệ thống.')
    from .models import CatalogItem
    names, sources = set(CatalogItem.objects.filter(kind='source').values_list('code', flat=True)), d.get('sources', item.data.get('sources', []) if item else [])
    if not isinstance(sources, list) or any(s not in names for s in sources):
        raise ValueError('Nguồn khách không hợp lệ.')
    from .services import catalog_items
    sizes, known = {k: d.get(k, item.data.get(k, '') if item else '') or '' for k in ('size_anh', 'size_canh')}, {i.code for i in catalog_items('mkt_size')}
    if any(v and v not in known for v in sizes.values()):
        raise ValueError('Kích thước không còn trong danh mục.')
    old = item.data if item else {}
    board = d.get('board', old.get('board', '')) or ''
    if board not in BOARDS:
        raise ValueError('Bảng riêng không hợp lệ.')
    fans = d.get('fans', old.get('fans', False))
    if not isinstance(fans, bool):
        raise ValueError('Lựa chọn không hợp lệ.')
    keep = d.get('keep', old.get('keep', 0))
    if isinstance(keep, bool) or not isinstance(keep, int) or not 0 <= keep <= 730:
        raise ValueError('Số ngày lấy được số từ 0 đến 730.')
    return {**sizes, 'board': board, 'fans': fans, 'keep': keep, 'owner': owner, 'target': _whole(d, 'target', 0, 999, 'Chỉ tiêu bài mỗi tháng'), 'sources': sources}


# ---- chấm bài, bộ nội dung mẫu ----
STAGE_BY = {'biet': 'view', 'qt': 'care', 'qd': 'msg', 'ql': 'msg'}
def _in_list(field):
    return lambda i: sum(i.code in (v or []) for v in django_apps.get_model('marketing', 'ContentTask').objects.values_list(field, flat=True))


# kích thước gợi ý khi chọn kênh: (bài ảnh, video)
CHANNEL_SIZE = {'fb': ('4_5', '9_16'), 'tt': ('9_16', '9_16'), 'ig': ('4_5', '9_16'), 'yt': ('16_9', '9_16'), 'zl': ('16_9', '9_16'), 'web': ('16_9', '16_9'), 'gg': ('1_1', '9_16'),
                'threads': ('4_5', '9_16'), 'zalo_video': ('9_16', '9_16'), 'lemon8': ('4_5', '9_16'), 'x_twitter': ('16_9', '9_16'), 'linkedin': ('1_1', '9_16'),
                'pinterest': ('4_5', '9_16'), 'shopee_video': ('9_16', '9_16')}
TYPE_DETAIL = {'video': 'canh', 'live': 'canh', 'anh': 'anh', 'qc': 'anh'}
SRC_KEYS = ('dung', 'tk')
# số ngày của bộ mặc định cũ: bước nào chưa ai sửa thì chuyển sang thời gian theo giờ của bộ mới
OLD_DAYS = {'video': {'kb': 2, 'dkb': 1, 'quay': 2, 'dung': 2, 'bia': 1, 'bs': 1, 'lead': 1, 'dang': 1}, 'anh': {'viet': 1, 'tk': 1, 'bs': 1, 'lead': 1, 'dang': 1},
            'web': {'tukhoa': 1, 'viet': 3, 'bs': 1, 'anh': 1, 'lead': 1, 'dang': 1}, 'qc': {'de': 1, 'viet': 1, 'tk': 1, 'bs': 1, 'lead': 1, 'dang': 1},
            'live': {'kb': 2, 'lead': 1, 'may': 1, 'dang': 1}}
CHANNEL_SOURCES = {'fb': ['facebook'], 'tt': ['tiktok'], 'ig': ['instagram'], 'zl': ['zalo'], 'gg': ['google']}


def _stage_data(d, item):
    """by: bài ở giai đoạn này chấm theo lượt xem, mức quan tâm hay tin nhắn."""
    by = d.get('by', item.data.get('by', 'view') if item else 'view')
    if by not in ('view', 'care', 'msg'):
        raise ValueError('Lựa chọn không hợp lệ.')
    return {'by': by}


def _template_data(d, item):
    """items: các việc sinh ra. title có {dv} thì thay bằng tên dịch vụ · days: đăng sau ngày bắt đầu mấy ngày."""
    from .models import CatalogItem
    items = d.get('items')
    if not isinstance(items, list) or not 1 <= len(items) <= 40:
        raise ValueError('Bộ mẫu cần từ 1 đến 40 việc.')
    known = {k: set(CatalogItem.objects.filter(kind=f'mkt_{k}').values_list('code', flat=True)) for k in ('type', 'stage', 'pillar', 'channel')}
    out = []
    for n, x in enumerate(items, 1):
        if not isinstance(x, dict):
            raise ValueError('Bộ mẫu không hợp lệ.')
        title, channels = ' '.join(str(x.get('title') or '').split())[:150], x.get('channels')
        if not title:
            raise ValueError(f'Việc {n} chưa có tên.')
        if x.get('type') not in known['type'] or any(x.get(k) and x[k] not in known[k] for k in ('stage', 'pillar')):
            raise ValueError(f'Việc "{title}": chọn loại việc, giai đoạn, trụ cột có trong danh mục.')
        if not isinstance(channels, list) or not channels or any(c not in known['channel'] for c in channels):
            raise ValueError(f'Việc "{title}": chọn ít nhất một kênh.')
        out.append({'title': title, 'type': x['type'], 'stage': x.get('stage') or '', 'pillar': x.get('pillar') or '', 'channels': list(dict.fromkeys(channels)),
                    'days': _whole(x, 'days', 0, 365, f'Số ngày của việc "{title}"')})
    return {'items': out}


def _page_data(d, item):
    """source: khách nhắn vào trang này thì có nguồn nào."""
    from .models import CatalogItem
    if d.get('source') not in set(CatalogItem.objects.filter(kind='source').values_list('code', flat=True)):
        raise ValueError('Chọn nguồn khách.')
    if item and item.data.get('source') != d['source'] and _inbox(page=item.code):
        raise ValueError('Trang này đã có hội thoại nên không đổi nguồn được. Thêm trang mới rồi ngưng trang này.')
    return {'source': d['source']}


def _inbox(**f):
    return django_apps.get_model('inbox', 'Conversation').objects.filter(**f).count()


def _inbox_tag(item):
    return sum(item.code in (t or []) for t in django_apps.get_model('inbox', 'Conversation').objects.exclude(tags=[]).values_list('tags', flat=True))


def _in_template(key, code):
    from .models import CatalogItem
    return sum(any(code in x[key] if isinstance(x.get(key), list) else x.get(key) == code for x in i.data.get('items', [])) for i in CatalogItem.objects.filter(kind='mkt_template'))


def _asset_data(d, item):
    """text: nội dung là chữ để chép, phải duyệt · customer: thường có hình khách, thêm mới thì hỏi hạn dùng."""
    text = _flag(d, 'text')
    if item and text != item.data.get('text', False) and _mkt('Asset', kind=item.code):
        raise ValueError('Loại này đã có tư liệu nên không đổi giữa chữ và file được.')
    return {'text': text, 'customer': not text and _flag(d, 'customer')}


def _mix_data(d, item):
    mix = d.get('mix', 0)
    if isinstance(mix, bool) or not isinstance(mix, int) or not 0 <= mix <= 100:
        raise ValueError('Tỷ lệ từ 0 đến 100.')
    return {'mix': mix}


def _info_data(d, item):
    if not isinstance(d.get('need', False), bool):
        raise ValueError('Lựa chọn không hợp lệ.')
    return {'need': d.get('need', False)}


PLATFORM_SOURCES = {'fb': ['facebook', 'instagram'], 'tt': ['tiktok'], 'gg': ['google'], 'zl': ['zalo']}


def _platform_data(d, item):
    """cols: các ô phải nhập ngoài chi phí. Đã có số thì không bỏ cột."""
    cols = d.get('cols', [])
    if not isinstance(cols, list) or any(c not in ('msg', 'view', 'click') for c in cols):
        raise ValueError('Lựa chọn không hợp lệ.')
    cols = [c for c in ('msg', 'view', 'click') if c in cols]
    names = {'msg': 'Tin nhắn', 'view': 'Hiển thị', 'click': 'Bấm'}
    for c in (item.data.get('cols', []) if item else []):
        if c not in cols and django_apps.get_model('marketing', 'AdCost').objects.filter(platform=item.code, **{f'{c}__isnull': False}).exists():
            raise ValueError(f'Cột {names[c]} đã có số liệu nên không bỏ được.')
    from .models import CatalogItem
    names, sources = dict(CatalogItem.objects.filter(kind='source').values_list('code', 'name')), d.get('sources', item.data.get('sources', []) if item else [])
    if not isinstance(sources, list) or any(s not in names for s in sources):
        raise ValueError('Nguồn khách không hợp lệ.')
    for other in CatalogItem.objects.filter(kind='mkt_platform').exclude(pk=item.pk if item else None):
        both = [names[s] for s in sources if s in other.data.get('sources', [])]
        if both:
            raise ValueError(f'Nguồn {", ".join(both)} đang thuộc nền tảng {other.name}. Bỏ ở đó trước.')
    return {'cols': cols, 'sources': [s for s in names if s in sources]}


def _platform_busy(item):
    from apps.marketing.planning import first_of, running
    from django.utils import timezone
    names = sorted({i.program.name for i, x, _ in running(first_of(timezone.localdate())) if x.platform == item.code})
    return f'{item.name} đang chạy {", ".join(names)}. Bỏ khỏi kế hoạch tháng trước rồi mới ngưng.' if names else ''


@dataclass(frozen=True)
class Kind:
    label: str
    seeds: tuple                     # (code, name, color, is_system, data)
    used: object = None              # item -> số chỗ đang dùng
    has_color: bool = False
    clean_data: object = None        # (dict, mục đang sửa | None) -> dict, ValueError nếu sai
    on_rename: object = None
    busy: object = None              # item -> lý do chưa ngưng được, rỗng là ngưng được


def _s(code, name, color='', system=False, **data):
    return (code, name, color, system, data)


def _dept(code, name, roles, take, *types):
    return _s(code, name, system=code in ('mkt', 'cskh'), roles=roles, who=None, take=take, types=list(types))


PHOTO_GUIDES = ('mat', 'trai45', 'phai45', 'trai90', 'phai90', 'than', 'khong')


def _stock(model, **kw):
    return django_apps.get_model('inventory', model).objects.filter(**kw).count()


def _rename_unit(item, old):
    P = django_apps.get_model('inventory', 'Product').objects
    P.filter(unit=old).update(unit=item.name)
    P.filter(pack_unit=old).update(pack_unit=item.name)


def _complaint_data(d, item):
    """doctor: phải có ý kiến bác sĩ. severe: chọn loại này thì mức độ tự lên Nghiêm trọng."""
    return {k: bool(d.get(k, item.data.get(k, False) if item else False)) for k in ('doctor', 'severe')}


def _complaints(**kw):
    return django_apps.get_model('customers', 'Complaint').objects.filter(**kw).count()


def _angle_data(d, item):
    guide = d.get('guide', item.data.get('guide', 'khong') if item else 'khong')
    if guide not in PHOTO_GUIDES:
        raise ValueError('Khung ngắm không hợp lệ.')
    return {'guide': guide}


def _set_data(d, item):
    """angles: các góc phải chụp, theo thứ tự."""
    from .models import CatalogItem
    angles, have = d.get('angles', item.data.get('angles') if item else None), set(CatalogItem.objects.filter(kind='photo_angle').values_list('code', flat=True))
    if not isinstance(angles, list) or not angles or len(angles) > 12 or len(set(angles)) != len(angles) or not all(a in have for a in angles):
        raise ValueError('Chọn từ 1 đến 12 góc chụp, không trùng nhau.')
    return {'angles': angles}


def _set_busy(item):
    from .services import get_setting
    return 'Đang là bộ góc mặc định. Đổi bộ mặc định trước.' if get_setting('photo.default_set') == item.code else ''


def _in_sets(code):
    from .models import CatalogItem
    return sum(code in i.data.get('angles', []) for i in CatalogItem.objects.filter(kind='photo_set'))


def _photos(**kw):
    return django_apps.get_model('customers', 'CustomerImage').all_objects.filter(**kw).count()


def _st(key, name, dept, hours, kind='lam', cond='', strict=False, shoot=False, src=False):
    """hours: số giờ làm; None là 1 ngày."""
    return {'key': key, 'name': name, 'dept': dept, 'time': hours or 1, 'unit': 'gio' if hours else 'ngay', 'src': src, 'kind': kind, 'cond': cond, 'strict': strict, 'shoot': shoot}


def _it(title, type, stage, pillar, days, *channels):
    return {'title': title, 'type': type, 'stage': stage, 'pillar': pillar, 'days': days, 'channels': list(channels or ('fb',))}


_BS, _LEAD = _st('bs', 'Bác sĩ duyệt', 'bs', 4, 'duyet', 'med', True), _st('lead', 'Lead duyệt', 'lead', 2, 'duyet')

KINDS = {
    'source': Kind('Nguồn khách', (
        _s('facebook', 'Facebook'), _s('tiktok', 'TikTok'), _s('zalo', 'Zalo'), _s('google', 'Google/Maps'),
        _s('instagram', 'Instagram'), _s('gioi_thieu', 'Giới thiệu'),
        _s('walkin', 'Walk-in', system=True), _s('khac', 'Không xác định', system=True),
    ), used=lambda i: _customers(source=i.code)),
    'group': Kind('Nhóm khách', (
        _s('khach_moi', 'Khách mới', '#0369a1'), _s('khach_thuong', 'Khách thường', '#475569'),
        _s('khach_than_thiet', 'Khách thân thiết', '#15803d'), _s('vip', 'VIP', '#92400e'),
        _s('vvip', 'VVIP', '#7c3aed'), _s('khach_gioi_thieu', 'Khách giới thiệu', '#0f766e'),
        _s('khach_noi_bo', 'Khách nội bộ', '#334155'),
    ), used=lambda i: _customers(customer_group=i.name), has_color=True, on_rename=_rename_group),
    'end_huy': Kind('Lý do huỷ lịch', (
        _s('khach_ban', 'Khách bận'), _s('noi_khac', 'Đổi sang nơi khác'), _s('khong_lien_lac', 'Không liên lạc được'),
    ), used=_appts),
    'end_khong_den': Kind('Lý do không đến', (
        _s('quen_lich', 'Quên lịch'), _s('khong_nghe_may', 'Gọi không nghe máy'),
    ), used=_appts),
    'end_chua_chot': Kind('Lý do chưa chốt', (
        _s('gia_cao', 'Giá cao'), _s('hoi_gia_dinh', 'Cần hỏi gia đình'),
        _s('tham_khao', 'Muốn tham khảo thêm'), _s('o_xa', 'Ở xa'),
    ), used=_appts),
    'wait_rule': Kind('Cảnh báo khách chờ', (
        _s('cho_lau', 'Khách chờ lâu', **{'from': 'cho', 'minutes': 15, 'level': 'do', 'message': '', 'clinic': None}),
        _s('phong_lau', 'Ở trong phòng lâu', **{'from': 'phong', 'minutes': 45, 'level': 'do', 'message': '', 'clinic': None}),
    ), clean_data=_wait_data),
    'visit_type': Kind('Loại lượt hẹn', (
        _s('tu_van', 'Tư vấn', '#1d4ed8', True, minutes=30, treat=False), _s('dieu_tri', 'Điều trị', '#15803d', True, minutes=60, treat=True),
        _s('tai_kham', 'Tái khám', '#6d28d9', minutes=30, treat=False), _s('khieu_nai', 'Khiếu nại', '#991b1b', minutes=30, treat=False),
    ), used=lambda i: django_apps.get_model('appointments', 'Appointment').objects.filter(visit_type=i.code).count(),
        has_color=True, clean_data=_visit_data),
    'health_q': Kind('Câu hỏi tiền sử', (
        _s('ts_benh_da', 'Bệnh da', alert=False), _s('ts_tim_mach', 'Tăng huyết áp, bệnh tim mạch', alert=True), _s('ts_may_tao_nhip', 'Máy tạo nhịp tim, stent', alert=True),
        _s('ts_pttm', 'Phẫu thuật thẩm mỹ', alert=False), _s('ts_dai_thao_duong', 'Đái tháo đường', alert=True), _s('ts_di_ung_te', 'Dị ứng thuốc tê', alert=True), _s('ts_mang_thai', 'Đang mang thai', alert=True),
        _s('ts_cho_con_bu', 'Đang cho con bú', alert=True), _s('ts_isotretinoin', 'Đang dùng thuốc trị mụn (isotretinoin)', alert=True), _s('ts_seo_loi', 'Cơ địa sẹo lồi', alert=True),
    ), clean_data=lambda d, item: {'alert': _flag(d, 'alert')}),
    'lead_status': Kind('Trạng thái data', (
        _s('chua_goi', 'Chưa gọi', '#6b7280', True, queue=True), _s('da_goi', 'Đã gọi', '#1d4ed8', True, queue=True),
        _s('khong_nghe', 'Không nghe máy', '#c2410c', queue=True), _s('thue_bao', 'Thuê bao', '#c2410c', queue=False),
        _s('sai_so', 'Sai số', '#b91c1c', True, queue=False), _s('tu_choi', 'Từ chối', '#b91c1c', queue=False),
        _s('hoan_so', 'Hoàn số', '#c2410c', True, queue=False), _s('dat_lich', 'Đặt lịch', '#15803d', True, queue=False),
        _s('hen_goi', 'Hẹn gọi lại', '#a16207', queue=True), _s('can_tv', 'Cần tư vấn thêm', '#a16207', queue=True),
        _s('khong_qt', 'Không quan tâm', '#6b7280', queue=False), _s('khong_ll', 'Không liên lạc được', '#6b7280', True, queue=False),
        _s('cho_phan_cskh', 'Chờ phân CSKH', '#7c3aed', True, queue=False), _s('dang_cham_soc', 'Đang chăm sóc', '#7c3aed', True, queue=False),
    ), used=lambda i: _customers(status=i.code), has_color=True, clean_data=_lead_data),
    'call_result': Kind('Kết quả gọi', (
        _s('nghe', 'Đã nghe máy', '', True, kind='talk', depts=['tele', 'sale'], status=''), _s('on', 'Khách ổn', '', True, kind='talk', depts=['cskh'], status=''),
        _s('van_de', 'Có vấn đề', '', True, kind='issue', depts=['cskh'], status=''), _s('khong_nghe', 'Không nghe', '', True, kind='miss', depts=['tele', 'sale', 'cskh'], status='khong_nghe'),
        _s('thue_bao', 'Thuê bao', kind='miss', depts=['tele', 'sale', 'cskh'], status='thue_bao'), _s('sai_so', 'Sai số', kind='wrong', depts=['tele'], status='sai_so'),
        _s('hoan_so', 'Xin hoàn số', '', True, kind='return', depts=['tele'], status='hoan_so'),
    ), used=lambda i: _calls(result=i.code), clean_data=_call_data(CALL_KINDS)),
    'call_next': Kind('Bước tiếp theo sau khi gọi', (
        _s('dat_lich', 'Đặt lịch', '', True, kind='book', depts=['tele', 'sale', 'cskh'], status='dat_lich'), _s('hen_goi', 'Hẹn gọi lại', '', True, kind='again', depts=['tele', 'sale', 'cskh'], status='hen_goi'),
        _s('can_tv', 'Cần tư vấn thêm', kind='again', depts=['tele'], status='can_tv'), _s('len_don', 'Lên đơn', '', True, kind='order', depts=['sale', 'cskh'], status=''),
        _s('khong_qt', 'Không quan tâm', kind='lost', depts=['tele'], status='khong_qt'), _s('khong_mua', 'Không mua nữa', kind='lost', depts=['sale'], status=''),
        _s('xong', 'Không cần làm gì thêm', kind='none', depts=['cskh'], status=''),
    ), used=lambda i: _calls(consult_result=i.code), clean_data=_call_data(NEXT_KINDS)),
    'lost_reason': Kind('Lý do không mua', (
        _s('gia_cao', 'Giá cao'), _s('o_xa', 'Ở xa'), _s('noi_khac', 'Đã làm nơi khác'), _s('het_nhu_cau', 'Hết nhu cầu'),
    ), used=lambda i: _calls(reason=i.code)),
    'expense': Kind('Loại chi', (
        _s('co_so', 'Chi phí cơ sở / chi nhánh'), _s('vat_tu', 'Vật tư / thuốc'), _s('van_phong_pham', 'Văn phòng phẩm'),
        _s('tele', 'Tele / Data'), _s('mkt', 'Marketing'), _s('cskh', 'CSKH'), _s('sale', 'Sale'),
        _s('nap_ads', 'Nạp tài khoản quảng cáo', system=True), _s('hoa_don_vat', 'Lấy hóa đơn VAT về công ty'), _s('luong_ung', 'Tạm ứng / lương', system=True), _s('khac', 'Khác', system=True),
    ), used=lambda i: django_apps.get_model('contracts', 'ExpenseRequest').objects.filter(category=i.code, is_deleted=False).count()),
    'photo_angle': Kind('Góc chụp', (
        _s('chinh_dien', 'Chính diện', guide='mat'), _s('trai_45', 'Nghiêng trái 45 độ', guide='trai45'), _s('phai_45', 'Nghiêng phải 45 độ', guide='phai45'),
        _s('trai_90', 'Nghiêng trái 90 độ', guide='trai90'), _s('phai_90', 'Nghiêng phải 90 độ', guide='phai90'),
        _s('than_truoc', 'Thân trước', guide='than'), _s('than_sau', 'Thân sau', guide='than'), _s('can_canh', 'Cận cảnh vùng', guide='khong'),
    ), used=lambda i: _photos(angle=i.code) + _in_sets(i.code), clean_data=_angle_data),
    'photo_set': Kind('Bộ góc chụp', (
        _s('mat', 'Mặt cơ bản', angles=['chinh_dien', 'trai_45', 'phai_45']), _s('seo', 'Mặt đủ 5 góc', angles=['chinh_dien', 'trai_45', 'phai_45', 'trai_90', 'phai_90']),
        _s('co_the', 'Cơ thể', angles=['than_truoc', 'than_sau']), _s('vung', 'Một vùng nhỏ', angles=['can_canh']),
    ), used=lambda i: django_apps.get_model('services', 'Service').objects.filter(photo_set=i.code).count(), clean_data=_set_data, busy=_set_busy),
    'cash_in': Kind('Loại thu khác', (
        _s('dau_quy', 'Bỏ tiền đầu quỹ'), _s('hoan_ung', 'Nhân viên hoàn tạm ứng'), _s('rut_nh', 'Rút tiền ngân hàng về két'), _s('khac', 'Khác', system=True),
    ), used=lambda i: django_apps.get_model('contracts', 'CashEntry').objects.filter(kind=i.code).count()),
    'tax_group': Kind('Nhóm thuế', (
        _s('chua_benh', 'Chữa bệnh', system=True), _s('tham_my', 'Thẩm mỹ', system=True), _s('ban_hang', 'Bán hàng', system=True),
    ), used=lambda i: django_apps.get_model('services', 'Service').objects.filter(tax_group=i.code).count() + django_apps.get_model('inventory', 'Product').objects.filter(tax_group=i.code).count()),
    'instal_partner': Kind('Bên trả góp', tuple(
        _s(code, name, type='vay_tieu_dung', days=1, skip=[4, 5, 6]) for code, name in (
            ('home_credit', 'Home Credit'), ('fe_credit', 'FE Credit'), ('hd_saison', 'HD Saison'), ('mcredit', 'Mcredit'),
            ('shinhan_finance', 'Shinhan Finance'))
    ) + (_s('vnpay', 'VNPAY', type='the_tin_dung', days=0, skip=[]),),
        used=lambda i: django_apps.get_model('contracts', 'Installment').objects.filter(provider=i.name).count(),
        clean_data=_partner_data, on_rename=_rename_partner),
    # ---- Bộ phận của cả công ty: ngày nghỉ chung, nhờ bộ phận khác, lịch bộ phận ----
    'work_dept': Kind('Bộ phận', (
        _dept('mkt', 'Marketing', ['LEAD_MKT', 'MKT'], ['LEAD_MKT'], 'Thiết kế, in ấn', 'Chụp ảnh, quay video', 'Bài đăng, chương trình'),
        _dept('seeding', 'Seeding', ['LEAD_SEEDING', 'SEEDING'], ['LEAD_SEEDING'], 'Trả lời khách trong nhóm'),
        _dept('truc', 'Trực page', ['LEAD_TRUC_PAGE', 'TRUC_PAGE'], ['LEAD_TRUC_PAGE'], 'Kiểm tra tin nhắn khách', 'Cập nhật câu trả lời'),
        _dept('tele', 'Tele', ['LEAD_TELE', 'TELE'], ['LEAD_TELE'], 'Gọi lại khách', 'Kiểm tra data'),
        _dept('cskh', 'CSKH', ['LEAD_CSKH', 'CSKH'], ['LEAD_CSKH'], 'Gọi khách phản hồi', 'Đổi lịch khách'),
        _dept('ke_toan', 'Kế toán', ['KE_TOAN'], ['KE_TOAN'], 'Xuất hoá đơn, chứng từ', 'Kiểm tra khoản thu, công nợ'),
        _dept('hcns', 'HCNS', [], [], 'Tuyển người', 'Giấy tờ, xác nhận', 'Mua sắm, sửa chữa'),
        _dept('sale', 'Sale', ['LEAD_SALE', 'SALE'], ['LEAD_SALE'], 'Tư vấn lại khách', 'Kiểm tra hợp đồng'),
        _dept('le_tan', 'Lễ tân', ['LE_TAN'], ['LE_TAN'], 'Đổi lịch, đổi phòng', 'Kiểm tra hồ sơ khách'),
        _dept('thu_ngan', 'Thu ngân', ['THU_NGAN'], ['THU_NGAN'], 'Kiểm tra tiền tại quầy', 'Cấp vật tư, kiểm kho'),
        _dept('bs', 'Bác sĩ', ['BS'], [], 'Hỏi chuyên môn', 'Duyệt nội dung chuyên môn'),
        _dept('ktv', 'Kỹ thuật viên', ['KTV'], [], 'Kiểm tra máy, vật tư'),
        _dept('quan_ly', 'Quản lý', ['QUAN_LY'], ['QUAN_LY'], 'Việc tại cơ sở', 'Khiếu nại nội bộ'),
        _dept('bql', 'Ban giám đốc', ['CHU_DN'], ['CHU_DN'], 'Góp ý, cải tiến', 'Xin chủ trương'),
    ), used=_dept_used, clean_data=_work_dept_data),
    # ---- Marketing ----
    'mkt_dept': Kind('Bộ phận Marketing', (
        _s('lead', 'Lead', '#a16207', True, members=[], default=None, roles=['LEAD_MKT']),
        _s('content', 'Content', '#1d4ed8', members=[], default=None, roles=['MKT']),
        _s('design', 'Thiết kế', '#7e22ce', members=[], default=None, roles=['MKT']),
        _s('video', 'Quay dựng', '#c2410c', members=[], default=None, roles=['MKT']),
        _s('social', 'Kênh, đăng bài', '#0e7490', members=[], default=None, roles=['MKT']),
        _s('ads', 'Ads', '#4338ca', members=[], default=None, roles=['MKT']),
        _s('seo', 'Website, SEO', '#0f766e', members=[], default=None, roles=['MKT']),
        _s('bs', 'Bác sĩ', '#9d174d', members=[], default=None, roles=['BS']),
        _s('ctv', 'Cộng tác viên', '#15803d', members=[], default=None, roles=['KHAC']),
    ), used=lambda i: _mkt('TaskStep', dept=i.code) + _mkt_types(lambda x: x['dept'] == i.code), has_color=True, clean_data=_dept_data),
    'mkt_channel': Kind('Kênh', tuple(_s(c, n, k, owner=None, target=t, sources=CHANNEL_SOURCES.get(c, []), size_anh=CHANNEL_SIZE[c][0], size_canh=CHANNEL_SIZE[c][1], **_channel_more(c)) for c, n, k, t in (
        ('fb', 'Facebook', '#1d4ed8', 20), ('tt', 'TikTok', '#5b21b6', 16), ('ig', 'Instagram', '#be185d', 12), ('yt', 'YouTube', '#b91c1c', 4),
        ('zl', 'Zalo OA', '#15803d', 8), ('web', 'Website', '#0f766e', 8), ('gg', 'Google', '#a16207', 4),
        ('threads', 'Threads', '#334155', 0), ('zalo_video', 'Zalo Video', '#0284c7', 0), ('lemon8', 'Lemon8', '#ca8a04', 0), ('x_twitter', 'X (Twitter)', '#111827', 0),
        ('linkedin', 'LinkedIn', '#0369a1', 0), ('pinterest', 'Pinterest', '#9f1239', 0), ('shopee_video', 'Shopee Video', '#c2410c', 0))),
        used=lambda i: _mkt_channel_used(i) + _in_template('channels', i.code), has_color=True, clean_data=_channel_data),
    'mkt_platform': Kind('Nền tảng quảng cáo', (
        _s('fb', 'Facebook', '#2563eb', cols=['msg', 'view', 'click'], sources=PLATFORM_SOURCES['fb']), _s('tt', 'TikTok', '#111827', cols=['msg', 'view', 'click'], sources=PLATFORM_SOURCES['tt']),
        _s('gg', 'Google', '#ea8600', cols=['view', 'click'], sources=PLATFORM_SOURCES['gg']), _s('zl', 'Zalo', '#0ea5e9', cols=['msg', 'view', 'click'], sources=PLATFORM_SOURCES['zl']),
    ), used=lambda i: _mkt('AdCost', platform=i.code) + _mkt('PlanLine', platform=i.code), has_color=True, clean_data=_platform_data, busy=_platform_busy),
    'mkt_program_info': Kind('Mục thông tin chương trình', (
        _s('khach', 'Khách phù hợp', need=False), _s('manh', 'Điểm mạnh, khác nơi khác', need=False), _s('tu_van', 'Câu tư vấn cho Tele, Sale', need=False),
        _s('tranh', 'Điều không được nói', need=False), _s('link', 'Trang đích, link bài', need=False), _s('ghi_chu', 'Ghi chú', need=False),
    ), used=lambda i: sum(bool((b or {}).get(i.code)) for b in django_apps.get_model('marketing', 'Program').objects.values_list('info', flat=True)), clean_data=_info_data),
    'mkt_other_cost': Kind('Chi phí ngoài quảng cáo', (
        _s('quay', 'Quay dựng, chụp ảnh'), _s('ctv', 'Cộng tác viên'), _s('nhom', 'Phí nhóm, seeding'), _s('kol', 'Người nổi tiếng, khách đồng hành'),
        _s('cong_cu', 'Phần mềm, công cụ'),
    )),
    'mkt_type': Kind('Loại việc', (
        _s('video', 'Video ngắn', out='video', detail='canh', brief=False, steps=[_st('kb', 'Kịch bản', 'content', None), _st('dkb', 'Duyệt kịch bản', 'lead', 2, 'duyet'), _st('quay', 'Quay', 'video', None, shoot=True),
                                         _st('dung', 'Dựng', 'video', 12, src=True), _st('bia', 'Ảnh bìa, chữ', 'design', 3), _BS, _LEAD, _st('dang', 'Đăng', 'social', 1, 'dang')]),
        _s('anh', 'Bài ảnh', out='anh', detail='anh', brief=False, steps=[_st('viet', 'Viết bài', 'content', 4), _st('tk', 'Thiết kế', 'design', 4, src=True), _BS, _LEAD, _st('dang', 'Đăng', 'social', 1, 'dang')]),
        _s('web', 'Bài website', out='', detail='', brief=False, steps=[_st('tukhoa', 'Chọn từ khoá', 'seo', 2), _st('viet', 'Viết bài', 'content', 12), _BS, _st('anh', 'Ảnh minh hoạ', 'design', 3),
                                        _LEAD, _st('dang', 'Đăng web', 'seo', 1, 'dang')]),
        _s('qc', 'Mẫu quảng cáo', out='qc', detail='anh', brief=True, steps=[_st('de', 'Đề bài', 'ads', 2), _st('viet', 'Viết', 'content', 4), _st('tk', 'Thiết kế', 'design', 4, src=True), _BS, _LEAD,
                                         _st('dang', 'Đưa vào quảng cáo', 'ads', 1, 'dang')]),
        _s('live', 'Livestream', out='', detail='canh', brief=False, steps=[_st('kb', 'Kịch bản', 'content', None), _LEAD, _st('may', 'Chuẩn bị máy, phòng', 'video', 2, shoot=True),
                                        _st('dang', 'Phát trực tiếp', 'social', 1, 'dang')]),
    ), used=lambda i: _mkt('ContentTask', type=i.code) + _in_template('type', i.code), clean_data=_type_data),
    'mkt_size': Kind('Kích thước', (_s('9_16', 'Dọc 9:16'), _s('4_5', 'Dọc 4:5'), _s('1_1', 'Vuông 1:1'), _s('16_9', 'Ngang 16:9')), used=_in_list('sizes')),
    'mkt_length': Kind('Thời lượng video', (
        _s('15', '15 giây'), _s('30', '30 giây'), _s('45', '45 giây'), _s('60', '60 giây'), _s('90', '90 giây'), _s('dai', 'Trên 90 giây'),
    ), used=lambda i: _mkt('ContentTask', length=i.code)),
    'mkt_want': Kind('Muốn khách làm gì', (
        _s('nhan', 'Nhắn tin'), _s('so', 'Để lại số'), _s('goi', 'Gọi hotline'), _s('dat', 'Đặt lịch'), _s('xem', 'Chỉ xem'),
    ), used=lambda i: _mkt('ContentTask', want=i.code)),
    'mkt_brief': Kind('Mục đề bài', (
        _s('aud', 'Đối tượng'), _s('pain', 'Điều khách lo'), _s('msg', 'Thông điệp chính'), _s('proof', 'Bằng chứng'), _s('cta', 'Lời mời'),
    ), used=lambda i: sum(bool((b or {}).get(i.code)) for b in django_apps.get_model('marketing', 'ContentTask').objects.values_list('brief', flat=True))),
    'mkt_error': Kind('Loại lỗi khi trả lại', (
        _s('thong_diep', 'Sai thông điệp'), _s('chuyen_mon', 'Sai chuyên môn'), _s('hinh_anh', 'Hình ảnh chưa đạt'), _s('chinh_ta', 'Chữ, chính tả'),
        _s('thieu', 'Thiếu thông tin bắt buộc'), _s('loi_moi', 'Lời mời chưa rõ'),
    ), used=lambda i: _mkt('FixNote', error=i.code)),
    'mkt_check': Kind('Kiểm tra trước khi đăng', (
        _s('ten', 'Có tên, địa chỉ, số giấy phép và thời gian hoạt động của cơ sở'), _s('pham_vi', 'Chỉ nói dịch vụ trong phạm vi chuyên môn được duyệt'),
        _s('cam_ket', 'Không cam kết khỏi hẳn, không so sánh nơi khác'),
    )),
    'mkt_pillar': Kind('Trụ cột nội dung', (
        _s('kt', 'Kiến thức', mix=35), _s('ca', 'Ca thực tế', mix=25), _s('bs', 'Bác sĩ, máy móc', mix=20), _s('ud', 'Ưu đãi', mix=10), _s('ht', 'Hậu trường', mix=10),
    ), used=lambda i: _mkt('ContentTask', pillar=i.code) + _in_template('pillar', i.code), clean_data=_mix_data),
    'mkt_asset': Kind('Loại tư liệu', (
        _s('anh', 'Ảnh', '', True, text=False, customer=True), _s('video', 'Video', '', True, text=False, customer=False), _s('tl', 'Câu trả lời mẫu', text=True, customer=False),
        _s('th', 'Bộ nhận diện', text=False, customer=False),
    ), used=lambda i: _mkt('Asset', kind=i.code), clean_data=_asset_data),
    'mkt_seed_place': Kind('Nơi đăng seeding', (
        _s('fb', 'Nhóm Facebook'), _s('zl', 'Nhóm Zalo'), _s('tt', 'Bình luận TikTok'), _s('fr', 'Diễn đàn'), _s('tg', 'Nhóm Telegram'),
    ), used=lambda i: _mkt('SeedGroup', platform=i.code)),
    'mkt_seed_drop': Kind('Lý do không tiềm năng', (
        _s('hoi', 'Chỉ hỏi cho biết'), _s('xa', 'Ở xa'), _s('gia', 'Chê giá'), _s('im', 'Không trả lời nữa'), _s('spam', 'Quấy rối, quảng cáo'),
    ), used=lambda i: _mkt('SeedChat', reason=i.code)),
    # ---- Kho ----
    'stock_group': Kind('Nhóm hàng', (
        _s('my_pham', 'Mỹ phẩm'), _s('thuoc_ke_don', 'Thuốc kê đơn'), _s('thuoc_khong_ke_don', 'Thuốc không kê đơn'), _s('vat_tu', 'Vật tư tiêu hao'),
    ), used=lambda i: _stock('Product', category=i.code, is_deleted=False)),
    'stock_unit': Kind('Đơn vị tính', (
        _s('cai', 'Cái'), _s('hop', 'Hộp'), _s('lo', 'Lọ'), _s('ong', 'Ống'), _s('tuyp', 'Tuýp'), _s('chai', 'Chai'), _s('goi', 'Gói'), _s('mieng', 'Miếng'), _s('vien', 'Viên'), _s('doi', 'Đôi'), _s('bo', 'Bộ'),
    ), used=lambda i: _stock('Product', unit=i.name, is_deleted=False), on_rename=_rename_unit),
    'stock_use': Kind('Lý do xuất dùng', (
        _s('phong_lam', 'Dùng tại phòng làm'), _s('dao_tao', 'Đào tạo, làm mẫu'), _s('noi_bo', 'Nhân viên dùng'), _s('khac', 'Khác'),
    ), used=lambda i: _stock('StockEntry', kind='xuat', reason=i.code)),
    'stock_scrap': Kind('Lý do huỷ, trả hàng', (
        _s('het_han', 'Hết hạn'), _s('hong', 'Hỏng, vỡ'), _s('loi', 'Hàng lỗi'), _s('sai', 'Giao sai hàng'), _s('khac', 'Khác'),
    ), used=lambda i: _stock('StockEntry', kind__in=('huy', 'tra'), reason=i.code)),
    # ---- Khiếu nại ----
    'complaint_type': Kind('Loại khiếu nại', (
        _s('ket_qua', 'Kết quả điều trị', doctor=True, severe=False), _s('tac_dung_phu', 'Tác dụng phụ', doctor=True, severe=True), _s('ky_thuat', 'Bác sĩ, kỹ thuật', doctor=True, severe=False),
        _s('tu_van', 'Tư vấn, giải thích', doctor=False, severe=False), _s('thai_do', 'Thái độ nhân viên', doctor=False, severe=False), _s('gia', 'Giá, thanh toán', doctor=False, severe=False),
        _s('cho_lau', 'Chờ lâu, lịch hẹn', doctor=False, severe=False), _s('co_so', 'Cơ sở vật chất', doctor=False, severe=False), _s('khac', 'Khác', doctor=False, severe=False),
    ), used=lambda i: sum(i.code in t for t in django_apps.get_model('customers', 'Complaint').objects.values_list('types', flat=True)), clean_data=_complaint_data),
    'complaint_cause': Kind('Nguyên nhân khiếu nại', (
        _s('tu_van', 'Tư vấn nói chưa rõ'), _s('dan_do', 'Dặn dò sau làm chưa kỹ'), _s('ky_thuat', 'Kỹ thuật, thông số máy'), _s('xep_lich', 'Xếp lịch quá dày'), _s('thai_do', 'Thái độ nhân viên'),
        _s('ky_vong', 'Khách kỳ vọng quá cao'), _s('khac', 'Khác'),
    ), used=lambda i: _complaints(cause=i.code)),
    'complaint_channel': Kind('Kênh tiếp nhận khiếu nại', (
        _s('goi', 'CSKH gọi hỏi thăm', system=True), _s('quay', 'Tại quầy'), _s('dien_thoai', 'Điện thoại'), _s('page', 'Trực page', system=True), _s('danh_gia', 'Đánh giá trên mạng'), _s('khac', 'Khác'),
    ), used=lambda i: _complaints(channel=i.code)),
    # ---- Trực page ----
    'inbox_page': Kind('Trang nhận tin', (
        _s('fb', 'Fanpage Facebook', '#1d4ed8', source='facebook'), _s('ig', 'Instagram', '#be185d', source='instagram'), _s('zl', 'Zalo OA', '#0284c7', source='zalo'), _s('tt', 'TikTok', '#111827', source='tiktok'),
    ), used=lambda i: _inbox(page=i.code), has_color=True, clean_data=_page_data),
    'inbox_tag': Kind('Nhãn hội thoại', (
        _s('hoi_gia', 'Hỏi giá', '#92400e'), _s('so_dau', 'Sợ đau', '#be185d'), _s('o_tinh', 'Ở tỉnh', '#0369a1'), _s('khach_kho', 'Khách khó', '#dc2626'),
    ), used=_inbox_tag, has_color=True),
    'inbox_drop': Kind('Lý do không tiềm năng', (
        _s('hoi', 'Chỉ hỏi cho biết'), _s('xa', 'Ở xa'), _s('gia', 'Chê giá'), _s('im', 'Không trả lời nữa'), _s('nham', 'Nhắn nhầm, quảng cáo'),
    ), used=lambda i: _inbox(reason=i.code)),
    'mkt_stage': Kind('Giai đoạn khách', (
        _s('biet', 'Biết đến', by='view'), _s('qt', 'Quan tâm', by='care'), _s('qd', 'Quyết định', by='msg'), _s('ql', 'Quay lại', by='msg'),
    ), used=lambda i: _mkt('ContentTask', stage=i.code) + _in_template('stage', i.code), clean_data=_stage_data),
    'mkt_template': Kind('Bộ nội dung mẫu', (
        _s('moi', 'Ra khách mới cho một dịch vụ', items=[
            _it('Hiểu đúng về {dv}', 'video', 'biet', 'kt', 14, 'tt', 'fb'), _it('Bác sĩ giải thích {dv}', 'video', 'qt', 'bs', 20, 'tt', 'fb'),
            _it('Câu hỏi hay gặp về {dv}', 'anh', 'qt', 'kt', 17), _it('Ca thực tế: {dv}', 'anh', 'qd', 'ca', 22),
            _it('Mẫu quảng cáo {dv}, góc nỗi lo', 'qc', 'qd', 'kt', 15), _it('Mẫu quảng cáo {dv}, góc bác sĩ', 'qc', 'qd', 'bs', 16)]),
        _s('mua', 'Ưu đãi theo mùa', items=[
            _it('Công bố ưu đãi {dv}', 'anh', 'qd', 'ud', 13), _it('Vì sao nên làm {dv} lúc này', 'video', 'qt', 'kt', 17, 'tt', 'fb'),
            _it('Mẫu quảng cáo ưu đãi {dv}', 'qc', 'qd', 'ud', 14), _it('Livestream tư vấn {dv}', 'live', 'qd', 'bs', 22, 'tt', 'fb')]),
        _s('cu', 'Kéo khách cũ quay lại', items=[_it('Nhắc kiểm tra da sau {dv}', 'anh', 'ql', 'kt', 13), _it('Chăm sóc tại nhà sau {dv}', 'anh', 'ql', 'kt', 18)]),
    ), clean_data=_template_data),
}


def make_code(name, taken):
    """'Khách bận' -> 'khach_ban'; trùng thì thêm số."""
    s = unicodedata.normalize('NFD', name.replace('đ', 'd').replace('Đ', 'D'))
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn').lower()
    base = '_'.join(''.join(c if c.isascii() and c.isalnum() else ' ' for c in s).split())[:16].strip('_') or 'muc'
    code, n = base, 2
    while code in taken:
        code, n = f'{base}_{n}', n + 1
    return code


SHOOT_KEYS = ('quay', 'may')
TYPE_OUT = {'video': 'video', 'anh': 'anh', 'qc': 'qc'}


def seed_catalogs(sender=None, using='default', **kwargs):
    """Chạy sau migrate: loại danh mục nào còn trống thì nạp dữ liệu ban đầu. Đã có dữ liệu thì không đụng vào."""
    from .models import CatalogItem
    for i in CatalogItem.objects.using(using).filter(kind='mkt_platform'):              # bản cũ chưa có nguồn khách
        if 'sources' not in i.data:
            i.data = {**i.data, 'sources': PLATFORM_SOURCES.get(i.code, [])}
            i.save(using=using, update_fields=['data'])
    for i in CatalogItem.objects.using(using).filter(kind='mkt_type'):                  # bản cũ chưa có dấu cần xếp lịch quay
        if any('shoot' not in x for x in i.data.get('steps', [])):
            i.data = {**i.data, 'steps': [{**x, 'shoot': x.get('shoot', x['key'] in SHOOT_KEYS)} for x in i.data['steps']]}
            i.save(using=using, update_fields=['data'])
            keys = [x['key'] for x in i.data['steps'] if x['shoot']]
            django_apps.get_model('marketing', 'TaskStep').objects.using(using).filter(task__type=i.code, key__in=keys).update(shoot=True)
    for i in CatalogItem.objects.using(using).filter(kind='mkt_pillar'):                # bản cũ chưa có tỷ lệ muốn chiếm
        if 'mix' not in i.data:
            i.data = {**i.data, 'mix': next((d['mix'] for c, _, _, _, d in KINDS['mkt_pillar'].seeds if c == i.code), 0)}
            i.save(using=using, update_fields=['data'])
    for kind, key, of in (('mkt_type', 'out', TYPE_OUT), ('mkt_stage', 'by', STAGE_BY), ('mkt_channel', 'sources', CHANNEL_SOURCES)):     # bản cũ chưa có ô này
        for i in CatalogItem.objects.using(using).filter(kind=kind):
            if key not in i.data:
                i.data = {**i.data, key: of.get(i.code, {'out': '', 'by': 'view', 'sources': []}[key])}
                i.save(using=using, update_fields=['data'])
    for i in CatalogItem.objects.using(using).filter(kind='mkt_type'):                  # bản cũ tính theo ngày, chưa có nội dung chi tiết, tư liệu gốc
        if 'detail' in i.data and all('time' in x for x in i.data.get('steps', [])):
            continue
        new = {x['key']: x for x in next((d['steps'] for c, _, _, _, d in KINDS['mkt_type'].seeds if c == i.code), [])}
        old, steps = OLD_DAYS.get(i.code, {}), []
        for n, x in enumerate(i.data.get('steps', [])):
            x, days = dict(x), x.get('days', 1)
            x.pop('days', None)
            if 'time' not in x:
                same = new.get(x['key']) if old.get(x['key']) == days else None
                x.update({'time': same['time'], 'unit': same['unit']} if same else {'time': days, 'unit': 'ngay'})
            steps.append({'src': n > 0 and x['kind'] == 'lam' and x['key'] in SRC_KEYS, **x})
        i.data = {'detail': TYPE_DETAIL.get(i.code, ''), 'brief': i.code == 'qc', **i.data, 'steps': steps}
        i.save(using=using, update_fields=['data'])
    for i in CatalogItem.objects.using(using).filter(kind='mkt_channel'):
        if 'size_anh' not in i.data:
            a, b = CHANNEL_SIZE.get(i.code, ('', ''))
            i.data = {**i.data, 'size_anh': a, 'size_canh': b}
            i.save(using=using, update_fields=['data'])
        if 'board' not in i.data:
            i.data = {**i.data, **_channel_more(i.code)}
            i.save(using=using, update_fields=['data'])
    if CatalogItem.objects.using(using).filter(kind='expense').exists() and not CatalogItem.objects.using(using).filter(kind='expense', code='nap_ads').exists():
        CatalogItem.objects.using(using).create(kind='expense', code='nap_ads', name='Nạp tài khoản quảng cáo', is_system=True, order=50, data={})
    leads = CatalogItem.objects.using(using).filter(kind='lead_status')
    if leads.exists() and not leads.filter(code='khong_ll').exists():                    # bản cũ chưa có trạng thái này
        CatalogItem.objects.using(using).create(kind='lead_status', code='khong_ll', name='Không liên lạc được', color='#6b7280', is_system=True, order=50, data={'queue': False})
    depts = CatalogItem.objects.using(using).filter(kind='work_dept')
    if depts.exists() and not any('THU_NGAN' in i.data.get('roles', []) for i in depts) and not depts.filter(code='thu_ngan').exists():      # vai Thu ngân có sau
        _, name, color, system, data = next(x for x in KINDS['work_dept'].seeds if x[0] == 'thu_ngan')
        CatalogItem.objects.using(using).create(kind='work_dept', code='thu_ngan', name=name, color=color, is_system=system, order=50, data=data)
    for kind, k in KINDS.items():
        if CatalogItem.objects.using(using).filter(kind=kind).exists():
            continue
        CatalogItem.objects.using(using).bulk_create([
            CatalogItem(kind=kind, code=c, name=n, color=color, is_system=system, order=i, data=data)
            for i, (c, n, color, system, data) in enumerate(k.seeds)])
