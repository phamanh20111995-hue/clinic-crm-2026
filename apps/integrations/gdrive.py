"""Google Drive bằng tài khoản dịch vụ: lấy mã phiên, tạo thư mục, đưa file lên, đọc, chuyển chỗ, bỏ thùng rác. Không cần thư viện của Google.

Tài khoản dịch vụ không có dung lượng riêng nên chỉ ghi được vào Bộ nhớ dùng chung (Google Workspace); thư mục Gmail thường thì chỉ đọc."""
import base64
import json
import re
import socket
import time
import urllib.error
import urllib.parse
from urllib.request import Request, urlopen

from .providers import ConnectError

API, UPLOAD, TOKEN = 'https://www.googleapis.com/drive/v3', 'https://www.googleapis.com/upload/drive/v3/files', 'https://oauth2.googleapis.com/token'
FOLDER = 'application/vnd.google-apps.folder'
META = 'id,name,mimeType,size,md5Checksum,parents,trashed,driveId,createdTime,appProperties'
_tokens = {}


class Missing(ConnectError):
    """File hoặc thư mục không còn trên Drive, hoặc phần mềm không được xem."""


def read_key(raw):
    """File khoá JSON tải từ Google Cloud -> dict. Chỉ giữ hai dòng cần dùng."""
    try:
        d = json.loads(raw)
        key = {k: d[k] for k in ('client_email', 'private_key')}
    except (TypeError, ValueError, KeyError):
        raise ConnectError('File khoá không đúng. Dùng file JSON tải về lúc tạo khoá cho tài khoản dịch vụ.')
    if 'PRIVATE KEY' not in str(key['private_key']) or '@' not in str(key['client_email']):
        raise ConnectError('File khoá không đúng. Dùng file JSON tải về lúc tạo khoá cho tài khoản dịch vụ.')
    return key


def link_id(link):
    """Link Bộ nhớ dùng chung hoặc thư mục -> mã."""
    m = re.search(r'(?:folders/|[?&]id=)([\w-]{10,})', str(link or '')) or re.fullmatch(r'\s*([\w-]{10,})\s*', str(link or ''))
    if not m:
        raise ConnectError('Link Drive không đúng. Mở Bộ nhớ dùng chung trên Drive rồi chép địa chỉ trên trình duyệt.')
    return m.group(1)


def _b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode()


def _sign(text, pem):
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    try:
        return serialization.load_pem_private_key(pem.encode(), None).sign(text.encode(), padding.PKCS1v15(), hashes.SHA256())
    except (ValueError, TypeError):
        raise ConnectError('File khoá bị hỏng. Tải lại file khoá từ Google Cloud.', lost=True)


def _error(e):
    try:
        d = json.loads(e.read().decode()).get('error')
    except ValueError:
        d = None
    reason = (d.get('errors') or [{}])[0].get('reason', '') if isinstance(d, dict) else str(d or '')
    if e.code == 404:
        return Missing('Không thấy file hoặc thư mục này trên Drive.')
    if reason == 'storageQuotaExceeded':
        return ConnectError('Drive hết chỗ, hoặc thư mục này không nằm trong Bộ nhớ dùng chung.')
    if reason in ('teamDriveFileLimitExceeded', 'numChildrenInNonRootLimitExceeded'):
        return ConnectError('Bộ nhớ dùng chung đã đầy số lượng file. Tạo bộ nhớ dùng chung mới.')
    if e.code == 429 or e.code >= 500 or 'ateLimitExceeded' in reason:
        return ConnectError('Google đang bận hoặc giới hạn số lượt gọi. Lát nữa tự thử lại.')
    if reason == 'accessNotConfigured':
        return ConnectError('Chưa bật Google Drive API trong dự án Google Cloud.', lost=True)
    if e.code in (400, 401) and reason.startswith('invalid_grant'):
        return ConnectError('Google không nhận khoá này nữa, hoặc giờ trên máy chạy phần mềm bị sai.', lost=True)
    if e.code in (401, 403):
        return ConnectError('Phần mềm không có quyền làm việc này trên Drive. Kiểm tra lại quyền đã chia sẻ.', lost=e.code == 401)
    return ConnectError(f'Google Drive báo lỗi {e.code} {reason}'.strip())


def _open(req, timeout=60):
    try:
        return urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        raise _error(e)
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError):
        raise ConnectError('Không gọi được Google Drive. Kiểm tra mạng của máy chạy phần mềm.')


def quote(text):
    return "'" + str(text).replace('\\', '\\\\').replace("'", "\\'") + "'"


class Drive:
    def __init__(self, key, write=True):
        self.key, self.scope = key, 'https://www.googleapis.com/auth/drive' + ('' if write else '.readonly')

    @property
    def email(self):
        return self.key['client_email']

    def token(self):
        at = (self.email, self.scope)
        have = _tokens.get(at)
        if have and have[1] > time.time() + 60:
            return have[0]
        now = int(time.time())
        head = _b64(b'{"alg":"RS256","typ":"JWT"}') + '.' + _b64(json.dumps({'iss': self.email, 'scope': self.scope, 'aud': TOKEN, 'iat': now, 'exp': now + 3600}).encode())
        body = urllib.parse.urlencode({'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer', 'assertion': f'{head}.{_b64(_sign(head, self.key["private_key"]))}'}).encode()
        with _open(Request(TOKEN, data=body)) as r:
            d = json.loads(r.read().decode())
        _tokens[at] = (d['access_token'], time.time() + int(d.get('expires_in', 3600)))
        return d['access_token']

    def call(self, method, path, body=None, headers=None, raw=False, timeout=60, **params):
        url = path if path.startswith('http') else f'{API}/{path}'
        if params:
            url += f'?{urllib.parse.urlencode(params)}'
        h = {'Authorization': f'Bearer {self.token()}', **(headers or {})}
        if isinstance(body, dict):
            body, h['Content-Type'] = json.dumps(body).encode(), 'application/json; charset=UTF-8'
        r = _open(Request(url, data=body, headers=h, method=method), timeout)
        if raw:
            return r
        with r:
            text = r.read().decode()
        return json.loads(text) if text else {}

    def get(self, pk, fields=META):
        return self.call('GET', f'files/{pk}', supportsAllDrives='true', fields=fields)

    def root(self, link):
        """Nơi sẽ ghi: {id, drive, name}. Phải nằm trong Bộ nhớ dùng chung và phần mềm được thêm file."""
        pk = link_id(link)
        try:
            d = self.get(pk, 'id,name,mimeType,driveId,capabilities(canAddChildren,canTrashChildren)')
        except Missing:
            raise ConnectError(f'Chưa thấy thư mục này. Thêm {self.email} vào Bộ nhớ dùng chung với quyền Người quản lý nội dung rồi kiểm tra lại.')
        if d.get('mimeType') != FOLDER:
            raise ConnectError('Link này là một file, không phải thư mục.')
        if not d.get('driveId'):
            raise ConnectError('Thư mục này thuộc Gmail cá nhân nên phần mềm không ghi vào được. Cần Bộ nhớ dùng chung của Google Workspace.')
        if not d.get('capabilities', {}).get('canAddChildren'):
            raise ConnectError(f'{self.email} mới chỉ được xem. Đổi thành Người quản lý nội dung.')
        name = self.call('GET', f'drives/{d["driveId"]}', fields='id,name').get('name') if d['driveId'] == d['id'] else d['name']
        return {'id': d['id'], 'drive': d['driveId'], 'name': name or d['name']}

    def find(self, q, drive=None, size=200, fields=META, order=''):
        page = None
        while True:
            d = self.call('GET', 'files', q=q, pageSize=size, fields=f'nextPageToken,files({fields})', supportsAllDrives='true', includeItemsFromAllDrives='true',
                          **({'corpora': 'drive', 'driveId': drive} if drive else {}), **({'orderBy': order} if order else {}), **({'pageToken': page} if page else {}))
            yield from d.get('files', [])
            page = d.get('nextPageToken')
            if not page:
                return

    def folder(self, name, parent, drive):
        """Thư mục con tên này, chưa có thì tạo. Tìm trước để lần trước đứt giữa chừng không thành hai thư mục."""
        have = next(self.find(f'name = {quote(name)} and {quote(parent)} in parents and mimeType = {quote(FOLDER)} and trashed = false', drive, 2), None)
        return have['id'] if have else self.call('POST', 'files', {'name': name, 'mimeType': FOLDER, 'parents': [parent]}, supportsAllDrives='true', fields='id')['id']

    def upload(self, f, size, name, parent, mime, tag):
        """Đưa nguyên file lên. tag: mã ảnh trong phần mềm, để nhận ra file đã lên từ trước."""
        r = self.call('POST', UPLOAD, {'name': name, 'parents': [parent], 'appProperties': {'crm': str(tag)}}, {'X-Upload-Content-Type': mime, 'X-Upload-Content-Length': str(size)}, raw=True,
                      uploadType='resumable', supportsAllDrives='true', fields=META)
        where = r.headers.get('Location')
        r.close()
        return self.call('PUT', where, f, {'Content-Type': mime, 'Content-Length': str(size)}, timeout=900)

    def patch(self, pk, body=None, **params):
        return self.call('PATCH', f'files/{pk}', body or {}, supportsAllDrives='true', fields=META, **params)

    def trash(self, pk):
        try:
            self.patch(pk, {'trashed': True})
        except Missing:
            pass

    def read(self, pk, part=''):
        """Luồng đọc file. part: 'bytes=0-1023' khi chỉ cần một đoạn."""
        return self.call('GET', f'files/{pk}', headers={'Range': part} if part else None, raw=True, timeout=300, alt='media', supportsAllDrives='true')

    def picture(self, link):
        """Ảnh xem nhanh Google tạo sẵn. Chỉ gửi mã phiên cho máy chủ của Google."""
        host = urllib.parse.urlsplit(link).hostname or ''
        if not link.startswith('https://') or not host.endswith(('.googleusercontent.com', '.google.com')):
            raise ConnectError('Link ảnh xem nhanh không đúng.')
        return self.call('GET', re.sub(r'=s\d+$', '=s800', link), raw=True)

    def start_token(self, drive):
        return self.call('GET', 'changes/startPageToken', driveId=drive, supportsAllDrives='true')['startPageToken']

    def changes(self, token, drive):
        """([thay đổi], mã cho lần sau)"""
        out = []
        while True:
            d = self.call('GET', 'changes', pageToken=token, driveId=drive, pageSize=500, supportsAllDrives='true', includeItemsFromAllDrives='true', includeRemoved='true',
                          fields=f'nextPageToken,newStartPageToken,changes(fileId,removed,changeType,file({META}))')
            out += d.get('changes', [])
            token = d.get('nextPageToken') or d.get('newStartPageToken') or token
            if not d.get('nextPageToken'):
                return out, token
