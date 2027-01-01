from rest_framework import serializers
from django.utils import timezone
from apps.cauhinh.services import catalog_items, catalog_name, check_catalog_code, get_setting
from apps.contracts import money
from .models import Customer, CustomerImage, CallHistory, ReturnRequest
from . import care
from apps.quyen.services import can, customer_in_scope, scope


class CustomerImageSerializer(serializers.ModelSerializer):
    uploaded_by_name = serializers.CharField(source='uploaded_by.display_name', read_only=True)
    class Meta:
        model = CustomerImage
        fields = ['id','image','image_type','uploaded_by_name','uploaded_at','notes']
        read_only_fields = ['id','uploaded_at','uploaded_by_name']


class CallHistorySerializer(serializers.ModelSerializer):
    tele_name = serializers.CharField(source='tele.display_name', read_only=True)
    result_display = serializers.CharField(source='get_result_display', read_only=True)
    class Meta:
        model = CallHistory
        fields = ['id','call_number','result','result_display','consult_result','notes',
                  'recording_file','called_at','tele_name']
        read_only_fields = ['id','called_at','tele_name']


class ReturnRequestSerializer(serializers.ModelSerializer):
    requested_by_name = serializers.CharField(source='requested_by.display_name', read_only=True)
    reviewed_by_name = serializers.CharField(source='reviewed_by.display_name', read_only=True)
    reason_type_display = serializers.CharField(source='get_reason_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    customer_name = serializers.CharField(source='customer.full_name', read_only=True)
    customer_phone = serializers.CharField(source='customer.phone', read_only=True)
    source_name = serializers.CharField(source='customer.get_source_display', read_only=True)
    data_type = serializers.CharField(source='customer.data_type', read_only=True)
    class Meta:
        model = ReturnRequest
        fields = ['id','customer','customer_name','customer_phone','reason','reason_type',
                  'reason_type_display','recording_file','status','status_display',
                  'requested_by_name','reviewed_by_name','reviewed_at','created_at','review_note','source_name','data_type']
        read_only_fields = ['id','customer','review_note','status','requested_by_name','reviewed_by_name','reviewed_at','created_at']


# Quyen nao mo truong tien nao (may chu xoa so truoc khi tra ve, khong chi an tren man hinh).
_MONEY_FIELDS = {
    'customers.view_round1': ('round1_value', 'round1_paid', 'round1_debt'),
    'customers.view_money': ('total_value', 'total_paid', 'upsale_value'),
    'customers.view_debt': ('total_debt',),
}


class HideMoneyMixin:
    """Khong co quyen xem tien cua khach nay -> tra None. Khong biet ai dang hoi (thieu request) -> cung an."""
    def to_representation(self, obj):
        data = super().to_representation(obj)
        user = getattr(self.context.get('request'), 'user', None)
        for code, fields in _MONEY_FIELDS.items():
            if any(f in data for f in fields) and not customer_in_scope(user, obj, scope(user, code)):
                data.update({f: None for f in fields if f in data})
        if 'calls' in data and not can(user, 'notes.consult'):
            data['calls'] = []
        return data


def _course_names(ids):
    if not ids:
        return []
    from apps.contracts.models import TreatmentCourse
    qs = TreatmentCourse.objects.filter(id__in=ids).select_related('service')
    by_id = {c.id: (c.service.name if c.service else '') for c in qs}
    return [by_id[i] for i in ids if by_id.get(i)]


def _last_done_appt(obj):
    return obj.appointments.filter(status='done').order_by('-scheduled_at').first()


class CustomerListSerializer(HideMoneyMixin, serializers.ModelSerializer):
    """Danh sách — ít field, hiệu năng cao."""
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    source_display = serializers.CharField(source='get_source_display', read_only=True)
    data_type_display = serializers.CharField(source='get_data_type_display', read_only=True)
    tele_name = serializers.CharField(source='tele.display_name', read_only=True)
    sale_name = serializers.CharField(source='sale.display_name', read_only=True)
    cskh_name = serializers.CharField(source='cskh.display_name', read_only=True)
    ads_name = serializers.CharField(source='ads.display_name', read_only=True)
    program_name = serializers.CharField(source='program.name', read_only=True, default=None)
    last_bs_name = serializers.SerializerMethodField()
    last_ktv_name = serializers.SerializerMethodField()
    services_interest_names = serializers.SerializerMethodField()
    round1_value = serializers.SerializerMethodField()
    round1_paid = serializers.SerializerMethodField()
    round1_debt = serializers.SerializerMethodField()
    total_value = serializers.SerializerMethodField()
    total_paid = serializers.SerializerMethodField()
    total_debt = serializers.SerializerMethodField()
    upsale_value = serializers.SerializerMethodField()
    hd_status = serializers.SerializerMethodField()
    so_buoi_total = serializers.SerializerMethodField()
    buoi_con_lai = serializers.SerializerMethodField()
    next_appt = serializers.SerializerMethodField()
    care_status_display = serializers.CharField(source='get_care_status_display', read_only=True)
    last_treat_date = serializers.SerializerMethodField()
    last_care_date = serializers.SerializerMethodField()
    services_bought_names = serializers.SerializerMethodField()
    can_lien_he = serializers.SerializerMethodField()
    hen_goi = serializers.SerializerMethodField()          # {bo phan: {at, note, auto}} cac hen goi lai dang mo
    step = serializers.CharField(read_only=True, default='')
    unsold_reason = serializers.SerializerMethodField()
    created_by_name = serializers.CharField(source='created_by.display_name', read_only=True)

    class Meta:
        model = Customer
        fields = ['id','hen_goi','step','unsold_reason','is_customer','full_name','phone','gender','source','source_display',
                  'data_type','data_type_display','status','status_display',
                  'call_count','customer_group','appointment_date','province',
                  'tele','tele_name','sale','sale_name','cskh','cskh_name','ads','ads_name','program','program_name',
                  'last_bs_name','last_ktv_name','services_interest','services_interest_names',
                  'round1_value','round1_paid','round1_debt',
                  'total_value','total_paid','total_debt','upsale_value',
                  'so_buoi_total','buoi_con_lai','next_appt','hd_status','created_by_name','created_at',
                  'care_status','care_status_display','last_treat_date','last_care_date',
                  'services_bought_names','can_lien_he']

    def get_next_appt(self, obj):
        from django.utils import timezone
        today = timezone.localdate()
        upcoming = (obj.appointments
                    .filter(scheduled_at__date__gte=today)
                    .exclude(status='cancelled')
                    .order_by('scheduled_at').first())
        past = (obj.appointments
                .filter(scheduled_at__date__lt=today)
                .exclude(status='cancelled')
                .order_by('-scheduled_at').first())
        appt = upcoming or past
        if not appt:
            return None
        local = timezone.localtime(appt.scheduled_at)
        return {'id': appt.id, 'date': local.strftime('%Y-%m-%d'), 'time': local.strftime('%H:%M'), 'is_past': appt.scheduled_at.date() < today, 'visit_type': appt.visit_type, 'treatment_course_ids': appt.treatment_course_ids or [], 'treatment_course_names': _course_names(appt.treatment_course_ids or [])}

    def get_hen_goi(self, obj):
        return {b.dept: {'at': b.due_at, 'note': b.note, 'auto': b.auto} for b in getattr(obj, 'open_calls', ())}

    def get_unsold_reason(self, obj):
        from .calling import unsold_reason
        return unsold_reason(obj) if getattr(obj, 'step', '') in ('cc', 'cho', 'don') else ''

    def get_last_bs_name(self, obj):
        appt = _last_done_appt(obj)
        return appt.doctor.display_name if appt and appt.doctor else None

    def get_last_ktv_name(self, obj):
        appt = _last_done_appt(obj)
        return appt.ktv.display_name if appt and appt.ktv else None

    def get_services_interest_names(self, obj):
        return [s.name for s in obj.services_interest.all()]

    # Tien: dinh nghia o apps/contracts/money.py (chi don da duyet, tinh theo phieu thu that)
    def _money(self, obj, sale_round=None):
        return money.totals([o for o in money.customer_orders(obj) if sale_round in (None, o.sale_round)])

    def get_round1_value(self, obj):
        return self._money(obj, 'sale')['value']

    def get_round1_paid(self, obj):
        return self._money(obj, 'sale')['paid']

    def get_round1_debt(self, obj):
        return self._money(obj, 'sale')['debt']

    def get_total_value(self, obj):
        return self._money(obj)['value']

    def get_total_paid(self, obj):
        return self._money(obj)['paid']

    def get_total_debt(self, obj):
        return self._money(obj)['debt']

    def get_upsale_value(self, obj):
        return self._money(obj, 'upsale')['value']

    def get_so_buoi_total(self, obj):
        return sum(int(c.so_buoi or 0) for c in obj.treatment_courses.filter(is_deleted=False))

    def get_buoi_con_lai(self, obj):
        return care.get_buoi_con_lai(obj)

    def get_last_treat_date(self, obj):
        s = care.last_session(obj)
        return s.date.strftime('%Y-%m-%d') if s and s.date else None

    def get_last_care_date(self, obj):
        n = obj.note_entries.filter(channel='cham_soc', is_deleted=False).order_by('-created_at').first()
        return timezone.localtime(n.created_at).strftime('%Y-%m-%d') if n else None

    def get_services_bought_names(self, obj):
        names = []
        for c in obj.treatment_courses.filter(is_deleted=False, contract__approval_status='approved').select_related('service'):
            if c.service and c.service.name not in names:
                names.append(c.service.name)
        return names

    def get_can_lien_he(self, obj):
        return care.compute_care_flag(obj)

    def get_hd_status(self, obj):
        contracts = [c for c in obj.contracts.all() if not c.is_deleted]
        if not contracts:
            return {'latest': None, 'pending_count': 0}
        latest = sorted(contracts, key=lambda c: c.created_at, reverse=True)[0]
        pending_count = sum(1 for c in contracts if c.approval_status in ('draft', 'pending_kt'))
        return {'latest': latest.approval_status, 'pending_count': pending_count}


class VisitCustomerSerializer(CustomerListSerializer):
    """Phần khách mà bảng lịch hẹn cần, bỏ các cột chăm sóc để xem được khoảng dài mà không chậm."""
    class Meta(CustomerListSerializer.Meta):
        fields = ['id', 'full_name', 'phone', 'source', 'source_display', 'data_type', 'data_type_display', 'customer_group', 'province',
                  'tele', 'tele_name', 'sale', 'sale_name', 'cskh', 'cskh_name', 'ads', 'ads_name',
                  'services_interest_names', 'total_debt', 'buoi_con_lai', 'hd_status']


class CustomerDetailSerializer(HideMoneyMixin, serializers.ModelSerializer):
    """Chi tiết — full 5 tab."""
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    source_display = serializers.CharField(source='get_source_display', read_only=True)
    data_type_display = serializers.CharField(source='get_data_type_display', read_only=True)
    created_by_name = serializers.CharField(source='created_by.display_name', read_only=True)
    tele_name = serializers.CharField(source='tele.display_name', read_only=True)
    sale_name = serializers.CharField(source='sale.display_name', read_only=True)
    cskh_name = serializers.CharField(source='cskh.display_name', read_only=True)
    ads_name = serializers.CharField(source='ads.display_name', read_only=True)
    program_name = serializers.CharField(source='program.name', read_only=True, default=None)
    last_bs_name = serializers.SerializerMethodField()
    last_ktv_name = serializers.SerializerMethodField()
    services_interest_names = serializers.SerializerMethodField()
    next_appt = serializers.SerializerMethodField()
    calls = CallHistorySerializer(many=True, read_only=True)
    images = CustomerImageSerializer(many=True, read_only=True)
    touches = serializers.SerializerMethodField()         # cac lan nhan lai
    origin = serializers.SerializerMethodField()          # den tu bai, mau quang cao nao
    # ── KPI tong hop cho ho so 360 (them 2026-11-26) ──
    total_paid = serializers.SerializerMethodField()      # Chi tieu tron doi (da thu)
    total_debt = serializers.SerializerMethodField()      # Cong no
    buoi_con_lai = serializers.SerializerMethodField()    # Buoi con lai
    luot_den = serializers.SerializerMethodField()        # {count, last_date} — Luot den
    last_care_date = serializers.SerializerMethodField()  # Lan lien he gan nhat (cham soc)

    class Meta:
        model = Customer
        fields = ['id','full_name','phone','dob','gender','address',
                  'source','source_display','data_type','data_type_display',
                  'status','status_display','call_count',
                  'customer_group','appointment_date','province','notes',
                  'email','quoc_tich','dan_toc','loai_giay_to','so_giay_to','nghe_nghiep','noi_lam_viec',
                  'phuong_xa','so_nha','duong',
                  'tele','tele_name','sale','sale_name','cskh','cskh_name','ads','ads_name','program','program_name',
                  'last_bs_name','last_ktv_name',
                  'services_interest','services_interest_names','next_appt',
                  'created_by_name','created_at','updated_at',
                  'total_paid','total_debt','buoi_con_lai','luot_den','last_care_date',
                  'calls','images','touches','origin']
        read_only_fields = ['id','call_count','created_by_name','created_at','updated_at']

    def get_origin(self, obj):
        from apps.marketing.quality import origin_of
        return origin_of(obj)

    def get_touches(self, obj):
        return [{'at': t.created_at, 'program': t.program.name if t.program else '', 'source': catalog_name('source', t.source), 'by': t.created_by.display_name if t.created_by else ''}
                for t in obj.touches.select_related('program', 'created_by')]

    def get_total_paid(self, obj):
        return money.totals(money.customer_orders(obj))['paid']

    def get_total_debt(self, obj):
        return money.totals(money.customer_orders(obj))['debt']

    def get_buoi_con_lai(self, obj):
        return care.get_buoi_con_lai(obj)

    def get_luot_den(self, obj):
        # Luot den = so lich khach DA toi (loai pending/cancelled) + lan cuoi
        arrived = obj.appointments.exclude(status__in=['pending', 'cancelled']).order_by('-scheduled_at')
        last = arrived.first()
        return {
            'count': arrived.count(),
            'last_date': timezone.localtime(last.scheduled_at).strftime('%Y-%m-%d') if last else None,
        }

    def get_last_care_date(self, obj):
        n = obj.note_entries.filter(channel='cham_soc', is_deleted=False).order_by('-created_at').first()
        return timezone.localtime(n.created_at).strftime('%Y-%m-%d') if n else None

    def get_last_bs_name(self, obj):
        appt = _last_done_appt(obj)
        return appt.doctor.display_name if appt and appt.doctor else None

    def get_last_ktv_name(self, obj):
        appt = _last_done_appt(obj)
        return appt.ktv.display_name if appt and appt.ktv else None

    def get_services_interest_names(self, obj):
        return [s.name for s in obj.services_interest.all()]

    def get_next_appt(self, obj):
        from django.utils import timezone
        today = timezone.localdate()
        upcoming = (obj.appointments
                    .filter(scheduled_at__date__gte=today)
                    .exclude(status='cancelled')
                    .order_by('scheduled_at').first())
        past = (obj.appointments
                .filter(scheduled_at__date__lt=today)
                .exclude(status='cancelled')
                .order_by('-scheduled_at').first())
        appt = upcoming or past
        if not appt:
            return None
        local = timezone.localtime(appt.scheduled_at)
        return {'id': appt.id, 'date': local.strftime('%Y-%m-%d'), 'time': local.strftime('%H:%M'), 'is_past': appt.scheduled_at.date() < today, 'visit_type': appt.visit_type, 'treatment_course_ids': appt.treatment_course_ids or [], 'treatment_course_names': _course_names(appt.treatment_course_ids or [])}


class CustomerCreateSerializer(serializers.ModelSerializer):
    appointment_time = serializers.CharField(required=False, allow_blank=True, write_only=True)
    origin = serializers.CharField(required=False, allow_blank=True, write_only=True)      # 'ad:5', 'post:12:fb': den tu mau, bai nao

    class Meta:
        model = Customer
        fields = ['id','full_name','phone','dob','gender','address','source','data_type','status','care_status','origin',
                  'customer_group','appointment_date','province','notes','tele','sale','cskh','ads','program',
                  'services_interest','appointment_time',
                  'email','quoc_tich','dan_toc','loai_giay_to','so_giay_to','nghe_nghiep','noi_lam_viec',
                  'phuong_xa','so_nha','duong']
        read_only_fields = ['id']

    def validate_phone(self, value):
        # Kiểm tra trùng SĐT (CLAUDE.md)
        qs = Customer.objects.filter(phone=value, is_deleted=False)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('Số điện thoại đã tồn tại trong hệ thống.')
        return value

    def validate(self, attrs):
        """Doi nguoi phu trach can quyen gan tuong ung. Tao moi thi duoc tu nhan ve minh."""
        user = self.context['request'].user
        for f, label in (('tele', 'Tele'), ('sale', 'Sale'), ('cskh', 'CSKH'), ('ads', 'Ads')):
            if f in attrs and attrs[f] != getattr(self.instance, f, None) and not can(user, f'assign.{f}') and not (
                    self.instance is None and attrs[f] == user):
                raise serializers.ValidationError({'detail': f'Bạn không có quyền gán {label} phụ trách.'})
        if 'origin' in attrs:
            from apps.marketing.quality import origin_of, parse_origin
            key = attrs.pop('origin')
            now = origin_of(self.instance)['key'] if self.instance else ''
            if key != now:
                if now and not (can(user, 'assign.ads') or can(user, 'mkt.manage')):
                    raise serializers.ValidationError({'detail': 'Khách đã ghi đến từ bài, mẫu khác. Nhờ Lead Marketing đổi.'})
                try:
                    attrs.update(parse_origin(key))
                except ValueError as e:
                    raise serializers.ValidationError({'detail': str(e)})
                ad, had = attrs['mkt_ad'], attrs.get('program', getattr(self.instance, 'program', None))
                if ad and had and had != ad.program:
                    raise serializers.ValidationError({'detail': f'Mẫu quảng cáo này thuộc chương trình {ad.program.name}.'})
                if ad and not had:
                    attrs['program'] = ad.program                      # biet mau thi biet chuong trinh
        self._check_program(attrs, user)
        return attrs

    def _check_program(self, attrs, user):
        from apps.marketing.results import choices
        old, new = getattr(self.instance, 'program', None), attrs.get('program')
        if 'program' in attrs and new != old:
            if old and not (can(user, 'assign.ads') or can(user, 'mkt.manage')):
                raise serializers.ValidationError({'detail': f'Khách đang tính cho chương trình {old.name}. Nhờ Lead Marketing đổi.'})
            if new and not new.is_active:
                raise serializers.ValidationError({'detail': 'Chương trình này đã ngưng.'})
        if self.instance is None and not new and get_setting('mkt.lead_need_program') and any(attrs.get('source') in x['sources'] for x in choices()):
            raise serializers.ValidationError({'detail': 'Chọn chương trình quảng cáo khách để lại số.'})

    def validate_care_status(self, value):
        old = self.instance and self.instance.care_status
        if value != old and value == 'khieu_nai':
            raise serializers.ValidationError('Khách có khiếu nại thì bấm Ghi khiếu nại, tình trạng tự đổi theo phiếu.')
        if value != old and old == 'khieu_nai' and self.instance.complaints.filter(kind='khieu_nai', deleted_at__isnull=True).exclude(status='xong').exists():
            raise serializers.ValidationError('Khách đang có phiếu khiếu nại chưa xong. Đóng phiếu thì tình trạng tự đổi.')
        return value

    def validate_source(self, value):
        return check_catalog_code('source', value, self.instance and self.instance.source)

    def validate_status(self, value):
        return check_catalog_code('lead_status', value, self.instance and self.instance.status)

    def validate_customer_group(self, value):
        if not value or (self.instance and value == self.instance.customer_group):
            return value
        if not any(g.name == value and g.is_active for g in catalog_items('group')):
            raise serializers.ValidationError('Nhóm khách này không có trong danh mục hoặc đã ngưng dùng.')
        return value

    def _sync_appointment(self, customer, appt_time_str):
        import datetime
        from apps.appointments.models import Appointment

        appt_date = customer.appointment_date
        if not appt_date:
            return

        # Parse giờ, mặc định 09:00 nếu rỗng/sai
        hour, minute = 9, 0
        if appt_time_str:
            try:
                parts = appt_time_str.strip().split(':')
                hour = int(parts[0])
                minute = int(parts[1]) if len(parts) > 1 else 0
            except (ValueError, IndexError):
                hour, minute = 9, 0

        # Tìm lịch của ĐÚNG ngày appointment_date (update, không để trùng); fallback lịch sắp tới gần nhất
        existing = (
            Appointment.objects
            .filter(customer=customer, scheduled_at__date=appt_date)
            .exclude(status='cancelled')
            .order_by('-scheduled_at')
            .first()
        )
        if not existing:
            existing = (
                Appointment.objects
                .filter(customer=customer, scheduled_at__date__gte=timezone.localdate())
                .exclude(status__in=['done', 'cancelled'])
                .order_by('scheduled_at')
                .first()
            )

        # Neu khong gui gio: giu gio cu cua lich hien co (khong ep 09:00)
        if not appt_time_str and existing:
            local_old = timezone.localtime(existing.scheduled_at)
            hour, minute = local_old.hour, local_old.minute

        # Dựng aware datetime theo timezone VN
        naive_dt = datetime.datetime.combine(appt_date, datetime.time(hour, minute))
        scheduled_at = timezone.make_aware(naive_dt, timezone.get_current_timezone())

        if existing:
            if existing.scheduled_at != scheduled_at:
                from apps.audit.services import log
                was = f'{timezone.localtime(existing.scheduled_at):%H:%M %d/%m/%Y}'
                existing.scheduled_at = scheduled_at
                existing.save(update_fields=['scheduled_at'])
                log(self.context['request'].user, 'appointment.edit', existing, summary='Đổi giờ hẹn từ hồ sơ khách', changes={'scheduled_at': [was, f'{naive_dt:%H:%M %d/%m/%Y}']})
        else:
            _vt = 'dieu_tri' if (self.context.get('request') and self.context['request'].query_params.get('from') == 'cskh') else 'tu_van'
            Appointment.objects.create(
                customer=customer,
                scheduled_at=scheduled_at,
                booked_by=self.context['request'].user,
                clinic=self.context['request'].user.home_clinic,  # Dot 2B: dong dau co so
                status='pending',
                visit_type=_vt,
            )

    def create(self, validated_data):
        appt_time = validated_data.pop('appointment_time', '')
        validated_data['created_by'] = self.context['request'].user
        if validated_data.get('program') and not validated_data.get('ads'):
            from apps.marketing.results import runner_of
            validated_data['ads'] = runner_of(validated_data['program'].pk, validated_data.get('source'))
        customer = super().create(validated_data)
        self._sync_appointment(customer, appt_time)
        return customer

    def update(self, instance, validated_data):
        appt_time = validated_data.pop('appointment_time', '')
        touch_appt = ('appointment_date' in self.initial_data) or ('appointment_time' in self.initial_data)
        move, program = 'program' in validated_data, validated_data.pop('program', None)
        customer = super().update(instance, validated_data)
        if move:
            from apps.marketing.lead_views import set_program
            set_program(customer, program, self.context['request'].user)
        if touch_appt:
            self._sync_appointment(customer, appt_time)
        return customer


class CustomerAssignSerializer(serializers.ModelSerializer):
    """Phân công Tele / Sale."""
    class Meta:
        model = Customer
        fields = ['tele','sale']


class CustomerCskhAssignSerializer(serializers.ModelSerializer):
    """Phân công CSKH."""
    class Meta:
        model = Customer
        fields = ['cskh']

class CustomerNoteSerializer(serializers.ModelSerializer):
    author_name     = serializers.CharField(source='author.display_name', read_only=True)
    channel_display = serializers.CharField(source='get_channel_display', read_only=True)
    appointment_label = serializers.SerializerMethodField()
    deleted_by_name = serializers.CharField(source='deleted_by.display_name', read_only=True, default='')

    class Meta:
        from .models import CustomerNote
        model = CustomerNote
        fields = ['id', 'customer', 'author', 'author_name', 'channel', 'channel_display', 'content', 'appointment', 'appointment_label', 'created_at', 'deleted_at', 'deleted_by_name']
        read_only_fields = ['id', 'author', 'author_name', 'channel_display', 'appointment_label', 'created_at', 'deleted_at']

    def get_appointment_label(self, obj):
        return f'LH-{obj.appointment_id}' if obj.appointment_id else None
