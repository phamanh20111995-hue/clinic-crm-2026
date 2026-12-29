"""File tải lên: chỉ mở được bằng link phần mềm vừa cấp. Mọi `file.url` đều tự kèm chữ ký có hạn, nên nơi trả link ra (đã kiểm quyền) không phải làm gì thêm.

Link chép ra ngoài thì sau 6 đến 12 giờ là hỏng. Trong cùng một khoảng 6 giờ link giữ nguyên để trình duyệt không tải lại ảnh mỗi lần làm mới màn."""
import time
from mimetypes import guess_type
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit

from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation
from django.core.files.storage import FileSystemStorage
from django.core.signing import Signer
from django.http import FileResponse, Http404, HttpResponse
from django.utils.crypto import constant_time_compare
from django.views.decorators.http import require_safe

BLOCK = 6 * 3600
PUBLIC = ('avatars/',)                       # ảnh đại diện nhân viên: máy khách lưu lại lâu dài, không có gì riêng tư
INLINE = ('image/', 'video/', 'audio/', 'application/pdf')


def _sign(name, until):
    return Signer(salt='media').signature(f'{name}|{until}')


class SignedStorage(FileSystemStorage):
    def url(self, name):
        name = str(name).replace('\\', '/')
        link = super().url(name)
        if name.startswith(PUBLIC):
            return link
        until = (int(time.time()) // BLOCK + 2) * BLOCK
        return f'{link}?e={until}&k={_sign(name, until)}'


def media_name(url):
    """Link của phần mềm (cũ hay mới, có chữ ký hay không) -> đường dẫn trong kho; link ngoài thì trả ''."""
    path = unquote(urlsplit(str(url or '')).path)
    return path[len(settings.MEDIA_URL):] if path.startswith(settings.MEDIA_URL) else ''


@require_safe
def media_view(request, path):
    path = path.replace('\\', '/')
    if '..' in path.split('/'):                      # không cho lách từ thư mục công khai sang thư mục khác
        raise Http404('Không tìm thấy file.')
    if not path.startswith(PUBLIC):
        until, key = request.GET.get('e', ''), request.GET.get('k', '')
        if not until.isdigit() or not constant_time_compare(key, _sign(path, until)):
            return HttpResponse('Cần đăng nhập phần mềm để xem file này.', status=403, content_type='text/plain; charset=utf-8')
        if int(until) < time.time():
            return HttpResponse('Link đã hết hạn. Mở lại từ phần mềm.', status=403, content_type='text/plain; charset=utf-8')
    store = FileSystemStorage()
    try:
        f = store.open(path)
    except (FileNotFoundError, IsADirectoryError, PermissionError, SuspiciousFileOperation, ValueError):
        raise Http404('Không tìm thấy file.')
    kind = guess_type(path)[0] or 'application/octet-stream'
    r = FileResponse(f, content_type=kind, as_attachment=not kind.startswith(INLINE) or 'svg' in kind, filename=PurePosixPath(path).name)
    r['X-Content-Type-Options'] = 'nosniff'
    r['Cache-Control'] = f'private, max-age={BLOCK}'
    r['Referrer-Policy'] = 'no-referrer'
    return r
