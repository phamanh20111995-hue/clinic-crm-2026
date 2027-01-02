"""Khai báo các loại phiếu có luồng duyệt. CHỈ khai loại đã chạy thật.
Mặc định lấy từ quy định đã chốt (bo-cai-dat-cua-minh.md mục Luồng duyệt)."""
from dataclasses import dataclass

OWNER = 'CHU_DN'
LEAD = 'LEAD'          # trưởng bộ phận của người đề xuất
WHO = {LEAD: 'Trưởng bộ phận', 'QUAN_LY': 'Quản lý cơ sở', 'KE_TOAN': 'Kế toán', OWNER: 'Chủ doanh nghiệp'}
LEAD_OF = {r: lead for lead, roles in {
    'LEAD_SALE': ('SALE', 'LEAD_SALE'), 'LEAD_TELE': ('TELE', 'LEAD_TELE'), 'LEAD_CSKH': ('CSKH', 'LEAD_CSKH'),
    'LEAD_MKT': ('MKT', 'LEAD_MKT'), 'LEAD_TRUC_PAGE': ('TRUC_PAGE', 'LEAD_TRUC_PAGE'),
    'LEAD_SEEDING': ('SEEDING', 'LEAD_SEEDING')}.items() for r in roles}
MAX_STEPS, MAX_AMOUNT = 6, 100_000_000_000


@dataclass(frozen=True)
class Group:
    code: str
    label: str
    roles: tuple
    steps: tuple        # ((who, từ số tiền), ...)


@dataclass(frozen=True)
class Flow:
    code: str
    label: str
    groups: tuple       # mỗi vai nằm đúng một nhóm
    has_amount: bool = False
    manager_override: bool = False


FLOWS = {f.code: f for f in (
    Flow('expense', 'Đề xuất chi', (
        Group('online', 'Marketing, Tele, CSKH, Trực page, Seeding',
              ('MKT', 'LEAD_MKT', 'TELE', 'LEAD_TELE', 'CSKH', 'LEAD_CSKH', 'TRUC_PAGE', 'LEAD_TRUC_PAGE', 'SEEDING', 'LEAD_SEEDING'),
              ((LEAD, 0), ('KE_TOAN', 0), (OWNER, 1_000_000))),
        Group('clinic', 'Lễ tân, Thu ngân, Sale, KTV, Bác sĩ, vai khác', ('LE_TAN', 'THU_NGAN', 'SALE', 'LEAD_SALE', 'KTV', 'BS', 'KHAC'),
              ((LEAD, 0), ('QUAN_LY', 0), ('KE_TOAN', 0), (OWNER, 1_000_000))),
        Group('other', 'Kế toán, Quản lý, Chủ doanh nghiệp', ('KE_TOAN', 'QUAN_LY', OWNER),
              (('QUAN_LY', 0), ('KE_TOAN', 0), (OWNER, 1_000_000))),
    ), has_amount=True),
    Flow('leave', 'Nghỉ phép, đăng ký ca', (
        Group('staff', 'Tele, Sale, CSKH, Marketing, Trực page, Seeding', ('TELE', 'SALE', 'CSKH', 'MKT', 'TRUC_PAGE', 'SEEDING'), ((LEAD, 0),)),
        Group('direct', 'Lễ tân, Kế toán, Thu ngân, Bác sĩ, KTV, vai khác và các Lead',
              ('LE_TAN', 'KE_TOAN', 'THU_NGAN', 'BS', 'KTV', 'KHAC', 'LEAD_SALE', 'LEAD_TELE', 'LEAD_CSKH', 'LEAD_MKT', 'LEAD_TRUC_PAGE', 'LEAD_SEEDING'),
              (('QUAN_LY', 0),)),
        Group('manager', 'Quản lý, Chủ doanh nghiệp', ('QUAN_LY', OWNER), ((OWNER, 0),)),
    ), manager_override=True),
    Flow('refund', 'Hoàn tiền', (
        Group('staff', 'Nhân viên và các Lead', ('LE_TAN', 'KE_TOAN', 'THU_NGAN', 'SALE', 'LEAD_SALE', 'CSKH', 'LEAD_CSKH', 'TELE', 'LEAD_TELE', 'MKT',
                                                 'LEAD_MKT', 'TRUC_PAGE', 'LEAD_TRUC_PAGE', 'SEEDING', 'LEAD_SEEDING', 'BS', 'KTV', 'KHAC'), (('QUAN_LY', 0), (OWNER, 5_000_000))),
        Group('manager', 'Quản lý, Chủ doanh nghiệp', ('QUAN_LY', OWNER), ((OWNER, 0),)),
    ), has_amount=True),
    Flow('session', 'Điều chỉnh buổi, gia hạn gói', (
        Group('staff', 'Nhân viên và các Lead', ('LE_TAN', 'KE_TOAN', 'THU_NGAN', 'SALE', 'LEAD_SALE', 'CSKH', 'LEAD_CSKH', 'TELE', 'LEAD_TELE', 'MKT',
                                                 'LEAD_MKT', 'TRUC_PAGE', 'LEAD_TRUC_PAGE', 'SEEDING', 'LEAD_SEEDING', 'BS', 'KTV', 'KHAC'), (('QUAN_LY', 0),)),
        Group('manager', 'Quản lý, Chủ doanh nghiệp', ('QUAN_LY', OWNER), ((OWNER, 0),)),
    )),
    Flow('complaint', 'Giảm giá đền bù khiếu nại', (
        Group('staff', 'Nhân viên và các Lead', ('LE_TAN', 'KE_TOAN', 'THU_NGAN', 'SALE', 'LEAD_SALE', 'CSKH', 'LEAD_CSKH', 'TELE', 'LEAD_TELE', 'MKT',
                                                 'LEAD_MKT', 'TRUC_PAGE', 'LEAD_TRUC_PAGE', 'SEEDING', 'LEAD_SEEDING', 'BS', 'KTV', 'KHAC'), (('QUAN_LY', 0),)),
        Group('manager', 'Quản lý, Chủ doanh nghiệp', ('QUAN_LY', OWNER), ((OWNER, 0),)),
    ), has_amount=True),
    Flow('stock', 'Huỷ hàng, trả nhà cung cấp, lệch kiểm kho', (
        Group('staff', 'Nhân viên và các Lead', ('LE_TAN', 'KE_TOAN', 'THU_NGAN', 'SALE', 'LEAD_SALE', 'CSKH', 'LEAD_CSKH', 'TELE', 'LEAD_TELE', 'MKT',
                                                 'LEAD_MKT', 'TRUC_PAGE', 'LEAD_TRUC_PAGE', 'SEEDING', 'LEAD_SEEDING', 'BS', 'KTV', 'KHAC'), (('QUAN_LY', 0),)),
        Group('manager', 'Quản lý, Chủ doanh nghiệp', ('QUAN_LY', OWNER), ((OWNER, 0),)),
    ), has_amount=True),
    Flow('mkt_plan', 'Kế hoạch marketing tháng', (
        Group('all', 'Mọi người lập kế hoạch', ('LEAD_MKT', 'MKT', 'QUAN_LY', OWNER, 'LE_TAN', 'KE_TOAN', 'THU_NGAN', 'SALE', 'LEAD_SALE', 'CSKH', 'LEAD_CSKH', 'TELE', 'LEAD_TELE',
                                                'TRUC_PAGE', 'LEAD_TRUC_PAGE', 'SEEDING', 'LEAD_SEEDING', 'BS', 'KTV', 'KHAC'), ((OWNER, 0),)),
    )),
)}


def money(n):
    return f'{n:,}'.replace(',', '.') + 'đ'


def describe(steps):
    """Một dòng chữ cho nhật ký."""
    return ' → '.join(WHO[s['who']] + (f' (từ {money(s["min"])})' if s['min'] else '') for s in steps) or 'không cần duyệt'


def clean_steps(flow, steps):
    """ValueError nếu các bước không hợp lệ."""
    if not isinstance(steps, list) or len(steps) > MAX_STEPS:
        raise ValueError(f'Mỗi nhóm tối đa {MAX_STEPS} bước.')
    out = []
    for s in steps:
        who, low = (s.get('who'), s.get('min') or 0) if isinstance(s, dict) else (None, 0)
        if who not in WHO:
            raise ValueError('Người duyệt không hợp lệ.')
        if isinstance(low, bool) or not isinstance(low, int) or not 0 <= low <= MAX_AMOUNT or (low and not flow.has_amount):
            raise ValueError('Số tiền không hợp lệ.')
        if any(x['who'] == who for x in out):
            raise ValueError(f'{WHO[who]} đang có ở hai bước, bỏ bớt một.')
        out.append({'who': who, 'min': low})
    return out
