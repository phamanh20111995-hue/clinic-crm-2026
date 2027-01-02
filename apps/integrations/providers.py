"""Các nơi nối được. Thêm một nơi: viết hai hàm check, fetch rồi khai vào PROVIDERS; mọi phần còn lại dùng chung.

check(mã) -> {'accounts': [{'id', 'name'}]} · fetch(mã, tài khoản, từ ngày, đến ngày) -> dòng số theo khuôn của marketing.campaigns.ingest."""
import json
import re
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
            raise ConnectError('Mã này chưa có đủ quyền, hoặc chưa được gán tài khoản quảng cáo, fanpage cần lấy.', lost=True)
        if code in BUSY:
            raise ConnectError('Facebook đang giới hạn số lượt gọi hoặc bận. Lần lấy sau tự thử lại.')
        raise ConnectError(f'Facebook báo lỗi {code or e.code}: {str(err.get("message") or "không rõ")[:160]}')
    except (urllib.error.URLError, socket.timeout, TimeoutError, ValueError, ConnectionError):
        raise ConnectError('Không gọi được Facebook. Kiểm tra mạng của máy chạy phần mềm.')


def _paged(token, path, **params):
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
            for a in _paged(token, 'me/adaccounts', fields='account_id,name,currency', limit=100)]
    if not rows:
        raise ConnectError('Mã đúng nhưng chưa được gán tài khoản quảng cáo nào.')
    return {'accounts': rows}


def meta_fetch(token, account, since, until):
    account = str(account)
    state = {c['id']: c.get('effective_status') == 'ACTIVE' for c in _paged(token, f'act_{account}/campaigns', fields='id,effective_status', limit=200)}
    out, start = [], since
    while start <= until:                                     # chia từng tuần để mỗi lần gọi không quá nặng
        end = min(start + timedelta(days=6), until)
        for r in _paged(token, f'act_{account}/insights', level='ad', time_increment=1, fields=FIELDS, limit=200,
                        time_range=json.dumps({'since': start.isoformat(), 'until': end.isoformat()})):
            if r.get('account_currency') not in (None, 'VND'):
                raise ConnectError(f'Tài khoản {account} tính bằng {r["account_currency"]}, phần mềm chỉ nhận tiền Việt.')
            acts = {a.get('action_type'): _num(a.get('value')) for a in r.get('actions') or []}
            out.append({'date': date.fromisoformat(r['date_start']), 'campaign': r.get('campaign_name', ''), 'campaign_id': r.get('campaign_id', ''), 'account': account,
                        'on': state.get(r.get('campaign_id')), 'ad': r.get('ad_name', ''), 'ad_id': r.get('ad_id', ''), 'cost': _num(r.get('spend')), 'view': _num(r.get('impressions')),
                        'click': _num(r.get('inline_link_clicks')), 'msg': sum(acts.get(k, 0) for k in MSG), 'plays': sum(acts.get(k, 0) for k in PLAY)})
        start = end + timedelta(days=1)
    return out


# ---- Fanpage, Instagram ----
POST_DAYS = 60                                          # số của bài còn tăng nên mỗi lần lấy lại các bài trong 60 ngày


def page_check(token):
    rows = [{'id': p['id'], 'name': p.get('name') or p['id'], 'more': f'kèm Instagram @{p["instagram_business_account"].get("username", "")}' if p.get('instagram_business_account') else ''}
            for p in _paged(token, 'me/accounts', fields='id,name,instagram_business_account{id,username}', limit=100)]
    if not rows:
        raise ConnectError('Mã đúng nhưng chưa được gán fanpage nào.')
    return {'accounts': rows}


def _count(x, key):
    return ((x.get(key) or {}).get('summary') or {}).get('total_count')


def _insight(x):
    return {m.get('name'): (m.get('values') or [{}])[-1].get('value') for m in (x.get('insights') or {}).get('data', [])}


def _local(stamp):
    from django.utils import timezone
    from django.utils.dateparse import parse_datetime
    d = parse_datetime(re.sub(r'([+-]\d\d)(\d\d)$', r'\1:\2', stamp or ''))
    return timezone.localtime(d).date() if d else None


def page_fetch(token, account, since, until):
    """{'posts': {kênh: [dòng]}, 'fans': {kênh: số}} của một fanpage và Instagram gắn với nó."""
    p = _graph(token, str(account), fields='access_token,followers_count,instagram_business_account{id,followers_count}')
    own, since = p.get('access_token') or token, min(since, until - timedelta(days=POST_DAYS))         # số của bài phải hỏi bằng mã riêng của trang
    fb, ig, fans, insta = [], [], {'fb': p.get('followers_count')}, p.get('instagram_business_account')
    for x in _paged(own, f'{account}/published_posts', since=since.isoformat(), limit=50,
                    fields='id,created_time,message,permalink_url,shares,comments.summary(true).limit(0),reactions.summary(true).limit(0),insights.metric(post_media_view)'):
        day = _local(x.get('created_time'))
        if day:
            fb.append({'id': x['id'], 'date': day, 'title': ' '.join((x.get('message') or '').split())[:300], 'link': x.get('permalink_url', ''), 'view': _insight(x).get('post_media_view'),
                       'like': _count(x, 'reactions'), 'comment': _count(x, 'comments'), 'share': (x.get('shares') or {}).get('count', 0)})
    if insta:
        fans['ig'] = insta.get('followers_count')
        for x in _paged(own, f'{insta["id"]}/media', limit=50, fields='id,timestamp,caption,permalink,like_count,comments_count,insights.metric(views,saved,shares)'):
            day = _local(x.get('timestamp'))
            if day is None:
                continue
            if day < since:
                break
            n = _insight(x)
            ig.append({'id': x['id'], 'date': day, 'title': ' '.join((x.get('caption') or '').split())[:300], 'link': x.get('permalink', ''), 'view': n.get('views'), 'like': x.get('like_count'), 'comment': x.get('comments_count'),
                       'share': n.get('shares'), 'save': n.get('saved')})
    return {'posts': {'fb': fb, 'ig': ig}, 'fans': fans}


# ---- TikTok Ads ----
TIKTOK = 'https://business-api.tiktok.com/open_api/v1.3'


def _tiktok(token, path, **params):
    url = f'{TIKTOK}/{path}/?{urllib.parse.urlencode({k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in params.items()})}'
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'Access-Token': token}), timeout=40) as r:
            d = json.loads(r.read().decode())
    except (urllib.error.URLError, socket.timeout, TimeoutError, ValueError, ConnectionError):
        raise ConnectError('Không gọi được TikTok. Kiểm tra mạng của máy chạy phần mềm.')
    code = d.get('code')
    if code == 0:
        return d.get('data') or {}
    if code in (40102, 40103, 40104, 40105):
        raise ConnectError('Mã truy cập TikTok hết hạn hoặc đã bị thu hồi. Tạo mã mới rồi dán lại.', lost=True)
    if code == 40001:
        raise ConnectError('Mã này chưa được xem tài khoản quảng cáo đó. Kiểm tra mã tài khoản và quyền đọc báo cáo.', lost=True)
    if code in (40100, 40016, 50000, 50002, 51010):
        raise ConnectError('TikTok đang giới hạn số lượt gọi hoặc bận. Lần lấy sau tự thử lại.')
    raise ConnectError(f'TikTok báo lỗi {code}: {str(d.get("message") or "không rõ")[:160]}')


def tiktok_check(token, ids=()):
    if not ids:
        raise ConnectError('Nhập mã tài khoản quảng cáo, mỗi dòng một mã.')
    rows = [{'id': str(a['advertiser_id']), 'name': a.get('name') or str(a['advertiser_id']), 'currency': a.get('currency', '')}
            for a in _tiktok(token, 'advertiser/info', advertiser_ids=list(ids), fields=['advertiser_id', 'name', 'currency']).get('list', [])]
    if not rows:
        raise ConnectError('Không thấy tài khoản quảng cáo nào theo các mã này.')
    return {'accounts': rows}


def tiktok_fetch(token, account, since, until):
    out, start = [], since
    while start <= until:                                     # TikTok cho tối đa 30 ngày mỗi lần khi chia theo ngày
        end, page = min(start + timedelta(days=29), until), 1
        while True:
            d = _tiktok(token, 'report/integrated/get', advertiser_id=str(account), report_type='BASIC', data_level='AUCTION_AD', dimensions=['ad_id', 'stat_time_day'],
                        metrics=['campaign_id', 'campaign_name', 'ad_name', 'spend', 'impressions', 'clicks'], start_date=start.isoformat(), end_date=end.isoformat(), page=page, page_size=1000)
            for r in d.get('list', []):
                m, k = r.get('metrics') or {}, r.get('dimensions') or {}
                out.append({'date': date.fromisoformat(k['stat_time_day'][:10]), 'campaign': m.get('campaign_name') or '', 'campaign_id': str(m.get('campaign_id') or ''), 'account': str(account), 'on': None,
                            'ad': m.get('ad_name') or '', 'ad_id': str(k.get('ad_id') or ''), 'cost': _num(m.get('spend')), 'view': _num(m.get('impressions')), 'click': _num(m.get('clicks')), 'msg': 0, 'plays': None})
            if page >= (d.get('page_info') or {}).get('total_page', 1):
                break
            page += 1
        start = end + timedelta(days=1)
    return [r for r in out if r['campaign'] and (r['cost'] or r['view'])]


@dataclass(frozen=True)
class Provider:
    name: str
    gives: str
    without: str                       # chưa nối thì làm thế nào
    platform: str = ''                 # nền tảng quảng cáo nhận số
    steps: tuple = ()
    check: object = None               # None: chưa mở, gói sau làm
    fetch: object = None
    into: str = 'ads'                  # ads: số quảng cáo · posts: số bài đăng, người theo dõi
    ids: bool = False                  # phải tự nhập mã tài khoản quảng cáo


PROVIDERS = {
    'fb_ads': Provider('Facebook Ads', 'Chiến dịch, chi phí, hiển thị, bấm, tin nhắn, số từng mẫu quảng cáo', 'Nhập tay hoặc từ file', 'fb', (
        'Tạo ứng dụng trong doanh nghiệp đang chứa tài khoản quảng cáo, chọn mục đích đo hiệu quả quảng cáo',
        'Tạo người dùng hệ thống, vai trò Nhân viên, gán ứng dụng và tài khoản quảng cáo với quyền xem hiệu quả',
        'Tạo mã truy cập, chọn quyền ads_read, chép rồi dán vào ô dưới'), meta_check, meta_fetch),
    'tt_ads': Provider('TikTok Ads', 'Chiến dịch, chi phí, hiển thị, bấm', 'Nhập tay hoặc từ file', 'tt', (
        'Đăng ký nhà phát triển ở TikTok API for Business, chờ TikTok duyệt',
        'Tạo ứng dụng, chọn quyền đọc báo cáo và thông tin tài khoản quảng cáo, chờ duyệt lần hai',
        'Cho ứng dụng xem tài khoản quảng cáo, lấy mã truy cập rồi dán vào ô dưới'), tiktok_check, tiktok_fetch, ids=True),
    'fb_page': Provider('Fanpage, Instagram', 'Số từng bài, người theo dõi. Tin nhắn làm sau, khi có mã thật', 'Nhập tay hoặc từ file ở Các kênh', '', (
        'Dùng chung ứng dụng và người dùng hệ thống đã tạo cho Facebook Ads, gán thêm fanpage với quyền xem hiệu quả',
        'Tạo mã truy cập, chọn quyền pages_show_list, pages_read_engagement, read_insights. Có Instagram thì thêm instagram_basic, instagram_manage_insights',
        'Chép mã rồi dán vào ô dưới'), page_check, page_fetch, into='posts'),
    'zalo': Provider('Zalo OA', 'Tin nhắn', 'Tạo khách tay'),
    'tt_msg': Provider('TikTok, tin nhắn', 'Tin nhắn', 'Tạo khách tay'),
    'pancake': Provider('Pancake', 'Tin nhắn, số điện thoại, quảng cáo khách bấm vào', 'Tạo khách tay'),
}
