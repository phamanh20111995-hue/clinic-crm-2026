"""Quy tắc tính lương: thuế, bảo hiểm, đi muộn, công. Con số nằm ở Cài đặt; ở đây chỉ có mức theo luật và cách tính.

Thuế và bảo hiểm có NGÀY HIỆU LỰC: tháng lương nào dùng mức có hiệu lực ở tháng đó.
Luật đổi thì thêm một dòng vào LAW_*, hoặc tự thêm ở Cài đặt > Nhân sự, lương mà không chờ sửa code.
Cài đặt chỉ giữ phần người dùng thêm/sửa; tháng nào không sửa thì theo LAW_*."""
from decimal import ROUND_HALF_UP, Decimal

TR = 1_000_000
LAW_TAX = [
    {'from': '2024-07', 'self': 11 * TR, 'dependent': 4_400_000,
     'brackets': [[5 * TR, 5], [10 * TR, 10], [18 * TR, 15], [32 * TR, 20], [52 * TR, 25], [80 * TR, 30], [None, 35]],
     'law': 'Luật Thuế TNCN 2007 (7 bậc), Nghị quyết 954/2020/UBTVQH14'},
    {'from': '2026-01', 'self': 15_500_000, 'dependent': 6_200_000,
     'brackets': [[10 * TR, 5], [30 * TR, 10], [60 * TR, 20], [100 * TR, 30], [None, 35]],
     'law': 'Luật 109/2025/QH15 (5 bậc), Nghị quyết 110/2025/UBTVQH15'},
]
# cap: lương đóng BHXH, BHYT tối đa (20 lần mức tham chiếu); cap_bhtn: 20 lần lương tối thiểu vùng I
LAW_INSURANCE = [
    {'from': '2024-07', 'bhxh': 8, 'bhyt': 1.5, 'bhtn': 1, 'cap': 46_800_000, 'cap_bhtn': 99_200_000,
     'law': 'Lương cơ sở 2.340.000đ; lương tối thiểu vùng I 4.960.000đ (Nghị định 74/2024/NĐ-CP)'},
    {'from': '2026-01', 'bhxh': 8, 'bhyt': 1.5, 'bhtn': 1, 'cap': 46_800_000, 'cap_bhtn': 106_200_000,
     'law': 'Lương tối thiểu vùng I 5.310.000đ (Nghị định 293/2025/NĐ-CP)'},
    {'from': '2026-07', 'bhxh': 8, 'bhyt': 1.5, 'bhtn': 1, 'cap': 50_600_000, 'cap_bhtn': 106_200_000,
     'law': 'Lương cơ sở 2.530.000đ (Nghị định 161/2026/NĐ-CP)'},
    {'from': '2027-01', 'bhxh': 8, 'bhyt': 1.5, 'bhtn': 1, 'cap': 50_600_000, 'cap_bhtn': 114_000_000,
     'law': 'Lương tối thiểu vùng I 5.700.000đ (Nghị định 399/2026/NĐ-CP)'},
]
LAW = {'salary.tax': LAW_TAX, 'salary.insurance': LAW_INSURANCE}


def periods(key):
    """Mọi mức theo thứ tự ngày hiệu lực. Mức tự nhập đè lên mức luật cùng tháng."""
    from apps.cauhinh.services import get_setting
    rows = {p['from']: {**p, 'custom': False} for p in LAW[key]}
    rows.update({p['from']: {**p, 'custom': True, 'over_law': p['from'] in rows} for p in get_setting(key)})
    return [rows[k] for k in sorted(rows)]


def in_effect(key, year, month):
    ym = f'{year:04d}-{month:02d}'
    rows = periods(key)
    return next((p for p in reversed(rows) if p['from'] <= ym), rows[0])


def timeline(salary=0, dependents=0):
    """Mọi mốc đổi mức; mỗi mốc kèm mức thuế, bảo hiểm có hiệu lực từ đó và kết quả thử tính."""
    months = sorted({p['from'] for key in LAW for p in periods(key)})
    out = []
    for ym in months:
        y, m = int(ym[:4]), int(ym[5:])
        ins = insurance(salary, y, m)
        out.append({'from': ym, 'tax': in_effect('salary.tax', y, m), 'insurance': in_effect('salary.insurance', y, m),
                    'trial': {'insurance': ins['total'], **{k: v for k, v in income_tax(salary - ins['total'], dependents, y, m).items()
                                                           if k in ('taxable', 'total')}}})
    return out


def vnd(x):
    return int(Decimal(str(x)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def insurance(base, year, month):
    """Phần nhân viên đóng, từng loại, có trần."""
    p = in_effect('salary.insurance', year, month)
    part = lambda rate, cap: vnd(Decimal(min(int(base), p[cap])) * Decimal(str(p[rate])) / 100)
    out = {'base': int(base), 'bhxh': part('bhxh', 'cap'), 'bhyt': part('bhyt', 'cap'), 'bhtn': part('bhtn', 'cap_bhtn'),
           'rates': [p['bhxh'], p['bhyt'], p['bhtn']], 'from': p['from']}
    out['total'] = out['bhxh'] + out['bhyt'] + out['bhtn']
    return out


def income_tax(income, dependents, year, month):
    """income: thu nhập chịu thuế đã trừ bảo hiểm."""
    p = in_effect('salary.tax', year, month)
    taxable = max(int(income) - p['self'] - p['dependent'] * int(dependents or 0), 0)
    tax, low = Decimal(0), 0
    for top, rate in p['brackets']:
        if taxable <= low:
            break
        tax += Decimal((taxable if top is None else min(taxable, top)) - low) * Decimal(str(rate)) / 100
        low = top
    return {'taxable': taxable, 'total': vnd(tax), 'self': p['self'], 'dependents': int(dependents or 0),
            'dependent': p['dependent'], 'from': p['from']}


def late_fine(minutes_by_day, own_rate, clinic_id=None):
    """Mức riêng từng người (đ/phút) được ưu tiên. Mức chung tính theo bậc phút, từng ngày một."""
    from apps.cauhinh.services import get_setting
    mode = get_setting('salary.late_mode', clinic_id)
    own_rate = int(own_rate or 0)
    if mode == 'off':
        return 0
    if own_rate:
        return own_rate * sum(minutes_by_day)
    if mode == 'personal':
        return 0
    total = 0
    for minutes in minutes_by_day:
        low = 0
        for top, price in get_setting('salary.late_tiers', clinic_id):
            if minutes <= low:
                break
            total += ((minutes if top is None else min(minutes, top)) - low) * price
            low = top
    return total


# ---- kiểm tra giá trị nhập ở Cài đặt (ValueError nếu sai) ----
def _num(v, lo, hi, what):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
        raise ValueError(f'{what} không hợp lệ.')
    return v


def _int(v, lo, hi, what):
    if _num(v, lo, hi, what) != int(v):
        raise ValueError(f'{what} phải là số nguyên.')
    return int(v)


def clean_steps(rows, what, value):
    """[[đến mức, giá trị], ..., [None, giá trị]]: mốc tăng dần, dòng cuối không có trần."""
    if not isinstance(rows, list) or not 1 <= len(rows) <= 12 or any(not isinstance(r, list) or len(r) != 2 for r in rows):
        raise ValueError(f'{what} cần từ 1 đến 12 dòng.')
    out, low = [], 0
    for i, (top, v) in enumerate(rows):
        last = i == len(rows) - 1
        if last != (top is None):
            raise ValueError(f'{what}: chỉ dòng cuối để trống mốc trên.')
        if not last:
            top = _int(top, 1, 10 ** 12, f'{what}: mốc dòng {i + 1}')
            if top <= low:
                raise ValueError(f'{what}: mốc sau phải lớn hơn mốc trước.')
            low = top
        out.append([top, value(v)])
    return out


def _periods(clean):
    def check(rows):
        if not isinstance(rows, list) or len(rows) > 50:
            raise ValueError('Dữ liệu không hợp lệ.')
        out = {}
        for r in rows:
            ym = r.get('from') if isinstance(r, dict) else None
            if not isinstance(ym, str) or len(ym) != 7 or ym[4] != '-' or not (ym[:4] + ym[5:]).isdigit() \
                    or not '2015-01' <= ym <= '2100-12' or not '01' <= ym[5:] <= '12':
                raise ValueError('Tháng bắt đầu áp dụng không hợp lệ.')
            if ym in out:
                raise ValueError(f'Tháng {ym[5:]}/{ym[:4]} đang có hai mức.')
            out[ym] = {'from': ym, **clean(r), 'law': str(r.get('law') or '').strip()[:200]}
        return [out[k] for k in sorted(out)]
    return check


def _tax(r):
    return {'self': _int(r.get('self'), 0, 10 ** 9, 'Giảm trừ bản thân'),
            'dependent': _int(r.get('dependent'), 0, 10 ** 9, 'Giảm trừ người phụ thuộc'),
            'brackets': clean_steps(r.get('brackets'), 'Biểu thuế', lambda v: _num(v, 0, 100, 'Thuế suất'))}


def _insurance(r):
    return {**{k: _num(r.get(k), 0, 100, 'Tỷ lệ đóng') for k in ('bhxh', 'bhyt', 'bhtn')},
            **{k: _int(r.get(k), 1, 10 ** 12, 'Mức trần') for k in ('cap', 'cap_bhtn')}}


check_tax, check_insurance = _periods(_tax), _periods(_insurance)


def check_late_tiers(rows):
    return clean_steps(rows, 'Bậc đi muộn', lambda v: _int(v, 0, 10 ** 7, 'Mức trừ'))
