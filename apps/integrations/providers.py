"""Các nơi nối được. Thêm một nơi: viết hai hàm check, fetch rồi khai vào PROVIDERS; mọi phần còn lại dùng chung.

check(mã) -> {'accounts': [{'id', 'name'}]} · fetch(mã, tài khoản, từ ngày, đến ngày) -> dòng số theo khuôn của marketing.campaigns.ingest."""
import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, timedelta


class ConnectError(Exception):
    """lost: mã hỏng hoặc hết quyền, phải dán lại. Còn lại là trục trặc tạm thời, lần sau tự thử tiếp."""

    def __init__(self, text, lost=False):
        self.lost = lost
        super().__init__(text)


# ---- Facebook ----
GRAPH = 'https://graph.facebook.com/v25.0'
MSG = ('onsite_conversion.messaging_conversation_started_7d',)
PLAY = ('video_view',)                                  # Facebook tính là xem từ 3 giây
FIELDS = 'campaign_id,campaign_name,ad_id,ad_name,spend,impressions,inline_link_clicks,actions,account_currency'
BUSY = {1, 2, 4, 17, 32, 341, 613, 80000, 80003, 80004}


def _graph(token, path, **params):
    url = f'{GRAPH}/{path}?{urllib.parse.urlencode(params)}'
    req = urllib.request.Request(url, headers={'Authorization': f'Bearer {token}'})         # mã nằm ở đầu yêu cầu, không nằm trên địa chỉ
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read().decode()).get('error', {})
        except ValueError:
            err = {}
        code = err.get('code')
        if code == 190 or code == 102:
            raise ConnectError('Mã truy cập hết hạn hoặc đã bị thu hồi. Tạo mã mới rồi dán lại.', lost=True)
        if code in (10, 200, 294) or (isinstance(code, int) and 200 < code < 300):
            raise ConnectError('Mã này chưa có quyền xem quảng cáo (ads_read), hoặc chưa được gán tài khoản quảng cáo.', lost=True)
        if code in BUSY:
            raise ConnectError('Facebook đang giới hạn số lượt gọi hoặc bận. Lần lấy sau tự thử lại.')
        raise ConnectError(f'Facebook báo lỗi {code or e.code}: {str(err.get("message") or "không rõ")[:160]}')
    except (urllib.error.URLError, socket.timeout, TimeoutError, ValueError, ConnectionError):
        raise ConnectError('Không gọi được Facebook. Kiểm tra mạng của máy chạy phần mềm.')


def _pages(token, path, **params):
    after = None
    for _ in range(500):
        d = _graph(token, path, **params, **({'after': after} if after else {}))
        yield from d.get('data', [])
        after = (d.get('paging') or {}).get('cursors', {}).get('after') if (d.get('paging') or {}).get('next') else None
        if not after:
            return
    raise ConnectError('Quá nhiều dòng cho một lần lấy. Chọn lấy lại ít ngày hơn.')


def _num(v):
    try:
        return round(float(v))
    except (TypeError, ValueError):
        return 0


def meta_check(token):
    rows = [{'id': a['account_id'], 'name': a.get('name') or a['account_id'], 'currency': a.get('currency', '')}
            for a in _pages(token, 'me/adaccounts', fields='account_id,name,currency', limit=100)]
    if not rows:
        raise ConnectError('Mã đúng nhưng chưa được gán tài khoản quảng cáo nào.')
    return {'accounts': rows}


def meta_fetch(token, account, since, until):
    account = str(account)
    state = {c['id']: c.get('effective_status') == 'ACTIVE' for c in _pages(token, f'act_{account}/campaigns', fields='id,effective_status', limit=200)}
    out, start = [], since
    while start <= until:                                     # chia từng tuần để mỗi lần gọi không quá nặng
        end = min(start + timedelta(days=6), until)
        for r in _pages(token, f'act_{account}/insights', level='ad', time_increment=1, fields=FIELDS, limit=200,
                        time_range=json.dumps({'since': start.isoformat(), 'until': end.isoformat()})):
            if r.get('account_currency') not in (None, 'VND'):
                raise ConnectError(f'Tài khoản {account} tính bằng {r["account_currency"]}, phần mềm chỉ nhận tiền Việt.')
            acts = {a.get('action_type'): _num(a.get('value')) for a in r.get('actions') or []}
            out.append({'date': date.fromisoformat(r['date_start']), 'campaign': r.get('campaign_name', ''), 'campaign_id': r.get('campaign_id', ''), 'account': account,
                        'on': state.get(r.get('campaign_id')), 'ad': r.get('ad_name', ''), 'ad_id': r.get('ad_id', ''), 'cost': _num(r.get('spend')), 'view': _num(r.get('impressions')),
                        'click': _num(r.get('inline_link_clicks')), 'msg': sum(acts.get(k, 0) for k in MSG), 'plays': sum(acts.get(k, 0) for k in PLAY)})
        start = end + timedelta(days=1)
    return out


@dataclass(frozen=True)
class Provider:
    name: str
    gives: str
    without: str                       # chưa nối thì làm thế nào
    platform: str = ''                 # nền tảng quảng cáo nhận số
    steps: tuple = ()
    check: object = None               # None: chưa mở, gói sau làm
    fetch: object = None


PROVIDERS = {
    'fb_ads': Provider('Facebook Ads', 'Chiến dịch, chi phí, hiển thị, bấm, tin nhắn, số từng mẫu quảng cáo', 'Nhập tay hoặc từ file', 'fb', (
        'Tạo ứng dụng trong doanh nghiệp đang chứa tài khoản quảng cáo, chọn mục đích đo hiệu quả quảng cáo',
        'Tạo người dùng hệ thống, vai trò Nhân viên, gán ứng dụng và tài khoản quảng cáo với quyền xem hiệu quả',
        'Tạo mã truy cập, chọn quyền ads_read, chép rồi dán vào ô dưới'), meta_check, meta_fetch),
    'tt_ads': Provider('TikTok Ads', 'Chiến dịch, chi phí, hiển thị, bấm', 'Nhập tay hoặc từ file', 'tt'),
    'fb_page': Provider('Fanpage, Instagram', 'Tin nhắn, lượt xem, tương tác từng bài', 'Tạo khách tay, nhập tay ở Các kênh'),
    'zalo': Provider('Zalo OA', 'Tin nhắn', 'Tạo khách tay'),
    'tt_msg': Provider('TikTok, tin nhắn', 'Tin nhắn', 'Tạo khách tay'),
    'pancake': Provider('Pancake', 'Tin nhắn, số điện thoại, quảng cáo khách bấm vào', 'Tạo khách tay'),
}
