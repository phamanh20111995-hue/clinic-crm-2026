"""Khai báo mọi quyền. CHỈ khai quyền mà máy chủ thật sự kiểm tra; quyền chưa có tác dụng thì không để ở đây.

P(mã, tên, mặc định, scoped): scoped = có phạm vi 'mine' (của mình) / 'team' (bộ phận mình) / 'all'.
Mặc định lấy từ bảng quyền đã chốt; việc không có trong bảng thì giữ như trước khi có màn Phân quyền.
Chủ DN luôn đủ quyền nên không khai."""
from dataclasses import dataclass

QL, KT, LT, LS, S, LTE, T, LC, C, LM, M, LTP, TP, BS, KTV = (
    'QUAN_LY', 'KE_TOAN', 'LE_TAN', 'LEAD_SALE', 'SALE', 'LEAD_TELE', 'TELE', 'LEAD_CSKH', 'CSKH',
    'LEAD_MKT', 'MKT', 'LEAD_TRUC_PAGE', 'TRUC_PAGE', 'BS', 'KTV')
LSD, SD = 'LEAD_SEEDING', 'SEEDING'
TN = 'THU_NGAN'
TILL_ROLES = (TN,)          # gắn với quầy của cơ sở được gán: chỉ thấy tiền của cơ sở đó
OWNER = 'CHU_DN'
SCOPES = ('mine', 'team', 'all')


@dataclass(frozen=True)
class P:
    code: str
    label: str
    default: dict
    scoped: bool = False
    help: str = ''


def _on(*roles):
    return {r: True for r in roles}


def _sc(all=(), team=(), mine=()):
    return {**dict.fromkeys(mine, 'mine'), **dict.fromkeys(team, 'team'), **dict.fromkeys(all, 'all')}


_FRONT = (QL, KT, LT, LS, S, LTE, T, LC, C, LTP, TP)          # các vai làm việc trực tiếp với hồ sơ khách
_STAFF = (QL, KT, TN, LT, LS, S, LTE, T, LC, C, LM, M, LTP, TP, LSD, SD, BS, KTV)
_DESK = (QL, KT, LS, S, LTE, T, LC, C, TP)
_CARE = (QL, LC, C)
_MONEY = _sc(all=(QL, KT), team=(LS, LTE, LC), mine=(S, C))   # xem tiền: quản lý/kế toán, lead xem bộ phận, nhân viên xem khách mình

GROUPS = [
    ('Màn làm việc', 'screen', [
        P('screen.data', 'Data', _on(QL, LTE, T, TP)),
        P('screen.tele', 'Tele', _on(QL, LTE, T)),
        P('screen.truc', 'Trực page', _on(QL, LTE, LM, LTP, TP)),
        P('screen.marketing', 'Marketing', _on(QL, LM, M, BS), help='Bác sĩ vào để duyệt nội dung chuyên môn.'),
        P('screen.seeding', 'Seeding', _on(QL, LM, LSD, SD)),
        P('screen.cskh', 'CSKH', _on(QL, LC, C)),
        P('screen.sale', 'Sale', _on(QL, LS, S)),
        P('screen.letan', 'Lễ tân', _on(QL, LT)),
        P('screen.bskt', 'Bác sĩ / KTV', _on(QL, BS, KTV)),
        P('screen.ketoan', 'Kế toán, kho', _on(QL, KT, TN), help='Mỗi mục bên trong theo quyền riêng. Người chỉ giữ kho thì bật quyền này và các quyền ở nhóm Kho.'),
        P('screen.hcns', 'HCNS', _on(QL)),
        P('screen.quanly', 'Quản lý', _on(QL)),
        P('screen.customers', 'Khách hàng tổng hợp', _on(QL, KT)),
        P('screen.new', 'Các màn đang xây', _on(QL), help='Rewards, R&D, AI Hub, Báo cáo, Kết nối kênh, Dữ liệu.'),
    ]),
    ('Lịch hẹn', 'appointments', [
        P('appointments.read', 'Xem', _sc(all=(QL, KT, TN, LT, LS, LTE, T, LC, C), mine=(S, TP, BS, KTV)), True),
        P('appointments.create', 'Tạo', _on(*_FRONT)),
        P('appointments.update', 'Sửa, đổi trạng thái', _on(*_FRONT, BS, KTV), help='Chỉ các lịch trong phạm vi được xem.'),
        P('appointments.reschedule', 'Đổi giờ lịch do bộ phận khác đặt', _on(*(r for r in _FRONT if r != LT)),
          help='Tắt thì chỉ đổi giờ được lịch khách vãng lai, nếu Quy định lịch hẹn đang bật luật này.'),
        P('appointments.reception', 'Đón khách: báo đến, phân phòng, khách vãng lai', _on(QL, LT)),
        P('appointments.to_treatment', 'Chuyển khách sang điều trị', _on(QL, LT, LS, S)),
        P('appointments.checkout', 'Cho khách về, trừ buổi', _on(QL, LT)),
        P('appointments.record', 'Ghi đã làm dịch vụ, thông số máy', _on(QL, BS, KTV), help='Chỉ các buổi trong phạm vi được xem.'),
        P('appointments.reopen', 'Mở lại lượt đã về, hoàn buổi', _on(QL)),
        P('appointments.force', 'Lưu lịch khi đang trùng', _on(QL), help='Chỉ dùng khi Quy định lịch hẹn đặt là Quản lý mới lưu được.'),
    ]),
    ('Khách hàng', 'customers', [
        P('customers.read', 'Xem hồ sơ', _sc(all=(QL, KT, TN, LT, LS, LTE, LC, C, TP), mine=(S, T, BS, KTV)), True,
          'Của mình: khách mình phụ trách hoặc có lịch với mình.'),
        P('customers.create', 'Tạo', _on(*_FRONT)),
        P('customers.update', 'Sửa', _on(*_FRONT)),
        P('customers.health', 'Hỏi và sửa tiền sử', _on(QL, LT, BS, KTV), help='Chỉ với khách mình được xem.'),
        P('customers.photos', 'Tải ảnh lên hồ sơ', _on(QL, LT, LS, S, LTE, T, LC, C, TP, BS, KTV), help='Chỉ với khách mình được xem.'),
        P('photos.delete', 'Xoá, khôi phục ảnh khách', _on(QL), help='Phải ghi lý do. Ảnh nằm thùng rác một thời gian rồi mới mất hẳn.'),
        P('photos.all', 'Xem, tải kho ảnh của mọi khách đã mua liệu trình', _on(QL, LS, S, BS, KTV, LM, M), help='Chỉ xem và tải bản gốc, không sửa. Không kèm số điện thoại, tiền. Mỗi lần mở, tải đều ghi nhật ký.'),
        P('photos.names', 'Thấy tên khách trong kho ảnh', _on(QL, LS, S, BS, KTV), help='Tắt thì chỉ thấy mã khách. Khách mình phụ trách thì luôn thấy tên.'),
        P('photos.library', 'Đưa ảnh khách vào Kho tư liệu để đăng', _on(QL, LM, M), help='Chỉ ảnh của khách đã ký cho dùng quảng cáo.'),
        P('photos.approve', 'Duyệt cho Marketing dùng ảnh khách', _on(QL, LM)),
        P('customers.merge', 'Gộp khách trùng', _on(QL)),
        P('customers.view_money', 'Xem tiền của khách', _MONEY, True, 'Tổng giá trị, đã thu, upsale. Còn nợ là quyền riêng ở dưới.'),
        P('customers.view_debt', 'Xem còn nợ', {**_MONEY, LT: 'all', TN: 'all'}, True),
        P('customers.view_round1', 'Xem tiền vòng 1', _sc(all=(QL,), team=(LTE,), mine=(T,)), True),
    ]),
    # Chỉ ẩn, hiện cột trên màn hình. Cột tiền do quyền xem tiền ở nhóm Khách hàng quyết định.
    ('Cột trong bảng khách', 'columns', [
        P('col.phone', 'Số điện thoại', _on(*_STAFF)),
        P('col.source', 'Nguồn', _on(*_STAFF)),
        P('col.program_name', 'Chương trình', _on(*_DESK, LM, M)),
        P('col.customer_group', 'Nhóm khách', _on(*_STAFF)),
        P('col.province', 'Tỉnh, thành', _on(*_STAFF)),
        P('col.gender', 'Giới tính', _on(*_STAFF)),
        P('col.services_interest_names', 'Dịch vụ quan tâm', _on(*_DESK)),
        P('col.services_bought_names', 'Dịch vụ đã mua', _on(*_CARE)),
        P('col.data_type', 'Loại data', _on(*_DESK)),
        P('col.status', 'Trạng thái data', _on(*_STAFF)),
        P('col.care_status', 'Trạng thái chăm sóc', _on(*_CARE)),
        P('col.buoi_con_lai', 'Buổi còn lại', _on(*_CARE)),
        P('col.can_lien_he', 'Cần liên hệ', _on(*_CARE)),
        P('col.last_treat_date', 'Điều trị gần nhất', _on(*_CARE)),
        P('col.last_care_date', 'Chăm sóc gần nhất', _on(*_CARE)),
        P('col.next_course', 'Dịch vụ buổi tới', _on(*_CARE)),
        P('col.hen_goi', 'Hẹn gọi lại', _on(*_DESK)),
        P('col.call_count', 'Số lần Tele đã gọi', _on(QL, LTE, T, TP, LS, S)),
        P('col.step', 'Bước bán hàng', _on(QL, KT, LS, S)),
        P('col.unsold_reason', 'Lý do chưa chốt', _on(QL, KT, LS, S, LTE, T)),
        P('col.created_at', 'Ngày tạo', _on(*_STAFF)),
        P('col.appointment_date', 'Ngày hẹn', _on(*_DESK)),
        P('col.appointment_time', 'Giờ hẹn', _on(*_DESK)),
        P('col.tele_name', 'Tele phụ trách', _on(QL, KT, LTE, T, TP)),
        P('col.sale_name', 'Sale phụ trách', _on(QL, KT, LS, S, LC, C, TP)),
        P('col.cskh_name', 'CSKH phụ trách', _on(QL, KT, LC, C, TP)),
        P('col.ads_name', 'Ads phụ trách', _on(QL, KT, LM, M, TP)),
        P('col.last_bs_name', 'Bác sĩ gần nhất', _on(QL, KT, LT, LC, C, TP, BS, KTV)),
        P('col.last_ktv_name', 'KTV gần nhất', _on(QL, KT, LT, LC, C, TP, BS, KTV)),
        P('col.hd_status', 'Tình trạng hợp đồng', _on(QL, KT, LS, S, LTE, T, LC, C)),
        P('col.created_by_name', 'Người tạo', _on(QL, KT)),
    ]),
    ('Gán người phụ trách', 'assign', [
        P('assign.tele', 'Gán Tele', _on(QL, LTE, TP)),
        P('assign.sale', 'Gán Sale', _on(QL, LS, LT)),
        P('assign.cskh', 'Gán CSKH', _on(QL, LC)),
        P('assign.ads', 'Gán Ads', _on(QL, LM, TP)),
    ]),
    ('Data, cuộc gọi', 'leads', [
        P('leads.call', 'Tele gọi và ghi kết quả', _sc(all=(QL, LTE), mine=(T,)), True),
        P('leads.return', 'Duyệt hoàn số', _on(QL, LTE)),
        P('sale.call', 'Sale gọi và ghi kết quả', _sc(all=(QL,), team=(LS,), mine=(S,)), True, 'Bộ phận mình gồm cả khách chưa giao Sale.'),
        P('care.call', 'CSKH gọi và ghi kết quả', _sc(all=(QL,), team=(LC,), mine=(C,)), True, 'Bộ phận mình gồm cả khách chưa giao CSKH.'),
        P('complaints.read', 'Xem khiếu nại', _sc(all=(QL, LC, C), mine=(LT, LS, S, LTP, TP, BS, KTV)), True, 'Của mình: phiếu mình ghi, được giao hoặc được hỏi ý kiến.'),
        P('complaints.create', 'Ghi khiếu nại, góp ý', _on(QL, LT, LS, S, LC, C, LTP, TP, BS, KTV)),
        P('complaints.assign', 'Giao người, xử lý mọi khiếu nại', _on(QL, LC), help='Người được giao thì tự xử lý được phiếu của mình.'),
        P('complaints.opinion', 'Cho ý kiến chuyên môn về khiếu nại', _on(BS)),
        P('complaints.stats', 'Xem thống kê khiếu nại', _on(QL, LC), help='Có tên bác sĩ, KTV và số khiếu nại của từng người.'),
        P('complaints.delete', 'Xoá khiếu nại', _on(QL)),
    ]),
    ('Marketing', 'marketing', [
        P('mkt.read', 'Xem việc nội dung', _sc(all=(QL, LM, M), mine=(BS,)), True, 'Của mình: việc mình có một bước phải làm hoặc do mình tạo.'),
        P('mkt.create', 'Tạo việc', _on(QL, LM, M)),
        P('mkt.manage', 'Giao người, đổi hạn, huỷ, làm thay bước, xét yêu cầu', _on(QL, LM),
          help='Bước đánh dấu "chỉ bộ phận này" trong Quy trình thì không làm thay được.'),
        P('mkt.plan', 'Xem kế hoạch tháng', _on(QL, LM), help='Lập và sửa cần quyền quản lý ở trên. Ai duyệt thì đặt ở Luồng duyệt.'),
        P('mkt.cost', 'Nhập chi phí quảng cáo', _sc(all=(QL, LM), mine=(M,)), True, 'Của mình: chương trình mình là người chạy.'),
        P('mkt.import', 'Nhập số quảng cáo từ file, gom chiến dịch vào chương trình', _on(QL, LM, M)),
        P('mkt.money', 'Xem tổng tiền thu của quảng cáo', _sc(all=(QL, LM), mine=(M,)), True, 'Của mình: chương trình mình là người chạy. Tiền của từng khách không hiện ở màn Marketing.'),
        P('mkt.close', 'Chốt tháng, mở lại tháng đã chốt', _on(QL, LM)),
        P('mkt.settings', 'Sửa Cài đặt phần Marketing', _on(QL, LM)),
        P('mkt.shoot', 'Xếp lịch quay', _on(QL, LM, M)),
        P('mkt.hire', 'Cộng tác viên: xem đơn giá, giao việc, nghiệm thu', _on(QL, LM)),
        P('mkt.reply', 'Xem, chép câu trả lời mẫu', _on(QL, LT, LS, S, LTE, T, LC, C, LM, M, LTP, TP, LSD, SD, BS), help='Nút Câu trả lời mẫu trên thanh đầu trang, màn nào cũng mở được.'),
        P('mkt.request', 'Nhờ bộ phận khác làm việc', _on(*_STAFF)),
    ]),
    ('Seeding', 'seeding', [
        P('seed.read', 'Xem khách nhắn, khách đã có số, báo cáo', _sc(all=(QL, LM, LSD), mine=(SD,)), True, 'Của mình: khách mình đang nói chuyện hoặc đã xin số.'),
        P('seed.work', 'Trả lời khách, tạo khách, soạn bài seeding', _on(QL, LM, LSD, SD)),
        P('seed.manage', 'Duyệt bài, sửa nick, giao khách cho người khác', _on(QL, LM, LSD)),
        P('seed.money', 'Xem tổng tiền thu từ seeding', _sc(all=(QL, LM, LSD)), True, 'Của mình: tổng từ khách mình xin số. Tiền của từng khách không hiện ở màn Seeding.'),
        P('seed.settings', 'Sửa Cài đặt phần Seeding', _on(QL, LM, LSD)),
        P('seed.answer', 'Trả lời câu hỏi chuyên môn Seeding gửi', _on(BS)),
    ]),
    ('Trực page', 'inbox', [
        P('inbox.read', 'Xem hội thoại', _sc(all=(QL, LTE, LM, LTP, TP)), True, 'Của mình: hội thoại mình phụ trách và hội thoại chưa ai nhận.'),
        P('inbox.work', 'Trả lời khách, tạo khách, giao Tele', _on(QL, LTE, LM, LTP, TP)),
        P('inbox.manage', 'Xem báo cáo của mọi người, xoá hội thoại', _on(QL, LM, LTP)),
        P('inbox.settings', 'Sửa Cài đặt phần Trực page', _on(QL, LM, LTP)),
    ]),
    ('Hợp đồng', 'contracts', [
        P('contracts.read', 'Xem', {**_MONEY, TN: 'all'}, True, 'Thu ngân: chỉ đơn của cơ sở được gán.'),
        P('contracts.create', 'Tạo, sửa nháp, gửi duyệt', _on(QL, KT, LS, S, LC, C)),
        P('contracts.approve', 'Duyệt, từ chối', _on(QL, KT)),
        P('contracts.cancel', 'Huỷ đơn đã duyệt', _on(QL, KT)),
        P('sessions.adjust', 'Đề nghị điều chỉnh buổi, gia hạn gói', _on(QL, KT, LT, LS, S, LC, C), help='Ai duyệt thì đặt ở Luồng duyệt.'),
        P('contracts.manage', 'Giao hàng của hợp đồng người khác', _on(QL)),
    ]),
    ('Thu tiền, đặt cọc', 'payments', [
        P('payments.create', 'Ghi thu', _on(QL, KT, TN, S)),
        P('payments.verify', 'Xác nhận thu, tiền trả góp về', _on(QL, KT, TN)),
        P('refunds.create', 'Lập phiếu hoàn tiền', _on(QL, KT, LS, S, LC, C), help='Ai duyệt thì đặt ở Luồng duyệt.'),
        P('refunds.pay', 'Ghi đã chi tiền hoàn', _on(QL, KT)),
        P('payments.void', 'Huỷ phiếu thu ghi nhầm', _on(QL, KT)),
        P('deposits.read', 'Xem phiếu cọc', {**_MONEY, TN: 'all'}, True),
        P('deposits.create', 'Tạo phiếu cọc', _on(QL, KT, TN, LS, S, LTE, LC, C)),
        P('deposits.confirm', 'Xác nhận, trừ vào đơn, ghi mất cọc', _on(QL, KT, TN)),
        P('deposits.manage', 'Xoá phiếu cọc của người khác', _on(QL)),
    ]),
    ('Sổ quỹ, đề xuất chi', 'cashbook', [
        P('cashbook.manage', 'Sổ quỹ, đối soát két, tiền về ngân hàng', _on(QL, KT, TN)),
        P('cashbook.reopen', 'Mở lại ngày đã chốt két', _on(QL)),
        P('expense.read_all', 'Xem đề xuất chi của mọi người', _on(QL, KT), help='Ai cũng xem được đề xuất của mình và đề xuất chờ mình duyệt.'),
        P('expense.pay', 'Ghi chi', _on(QL, KT)),
        P('expense.manage', 'Sửa, xoá đề xuất của người khác', _on(QL)),
    ]),
    ('Tua, lương, công', 'hr', [
        P('tua.manage', 'Xem và sửa tua của mọi người', _on(QL, KT, LT)),
        P('tua.confirm_any', 'Xác nhận tua thay người khác', _on(QL)),
        P('tua.view_money', 'Xem số tiền tua', _on(QL, KT)),
        P('salary.manage', 'Tính lương, đặt mức, xem lương mọi người', _on(QL, KT)),
        P('attendance.manage', 'Quản lý ca, chấm công', _on(QL, KT)),
        P('attendance.read_all', 'Xem ca và đơn nghỉ mọi bộ phận', _on(QL)),
        P('holiday.manage', 'Thêm, sửa ngày nghỉ chung', _sc(mine=(QL,)), True, 'Của mình hoặc bộ phận mình: chỉ cơ sở được gán. Tất cả: mọi cơ sở, mọi bộ phận.'),
    ]),
    ('Ghi chú, sơ đồ', 'clinical', [
        P('notes.consult', 'Xem và ghi kênh Khai thác, lịch sử gọi', _on(*_FRONT, LM, M)),
        P('notes.manage', 'Xoá ghi chú của người khác', _on(QL)),
        P('charts.read', 'Xem sơ đồ điều trị', _on(QL, KT, LT, LS, S, LTE, T, LC, C, BS, KTV)),
        P('charts.update', 'Đánh dấu sơ đồ', _on(QL, LS, S, BS)),
        P('charts.manage', 'Sửa danh mục, xoá sơ đồ của người khác', _on(QL)),
    ]),
    ('Kho', 'inventory', [
        P('inventory.read', 'Xem tồn, phiếu, sổ kho', _on(QL, KT, TN), help='Chỉ kho của cơ sở được gán.'),
        P('inventory.stock', 'Nhập, xuất, chuyển, huỷ, trả hàng, kiểm kho', _on(QL, KT, TN), help='Huỷ, trả hàng, lệch kiểm kho ai duyệt thì đặt ở Luồng duyệt.'),
        P('inventory.cost', 'Xem giá vốn, giá trị kho', _on(QL, KT, TN)),
        P('inventory.manage', 'Sửa hàng hoá, nhà cung cấp, định mức dịch vụ', _on(QL, KT)),
    ]),
    ('Báo cáo', 'reports', [
        P('reports.read', 'Xem Tổng quan, Báo cáo', _sc(all=(QL, KT), team=(LS, LTE, LC, LM, LTP, LSD), mine=(S, T, C, LT, M, TP, SD, BS, KTV)), True,
          help='Của mình: Tổng quan và kết quả của mình. Bộ phận: thêm báo cáo nhóm mình. Tất cả: mọi bộ phận của các cơ sở được gán.'),
        P('reports.goals', 'Đặt chỉ tiêu, mục tiêu tháng', {}, help='Mặc định chỉ Chủ doanh nghiệp.'),
        P('reports.profit', 'Xem lãi gộp ước tính', _on(KT), help='Gồm tiền tua, vật tư, phần còn lại của từng dịch vụ.'),
        P('reports.revenue', 'Xem doanh thu chi tiết', _on(QL, KT)),
        P('tax.manage', 'Sổ doanh thu, hoá đơn, nhóm thuế', _on(QL, KT)),
    ]),
    ('Quản trị', 'admin', [
        P('users.manage', 'Tạo, sửa tài khoản', _on(QL)),
        P('branches.manage', 'Sửa cơ sở, tầng, phòng, máy', _on(QL)),
        P('branches.all', 'Thấy mọi cơ sở', {}, help='Bật thì không cần gán từng cơ sở.'),
        P('settings.update', 'Sửa Cài đặt', _on(QL)),
        P('connect.manage', 'Nối quảng cáo, fanpage, dán mã truy cập', {}, help='Mặc định chỉ Chủ doanh nghiệp.'),
        P('roles.update', 'Sửa Phân quyền', _on(QL)),
        P('audit.read', 'Xem nhật ký thao tác', _on(QL)),
        P('chat.manage', 'Quản lý nhóm chat của người khác', _on(QL)),
        P('support.manage', 'Xử lý báo cáo sự cố', _on(QL)),
        P('zalo.logs', 'Xem nhật ký tin Zalo', _on(QL, KT, LC, C)),
    ]),
]
PERMS = {p.code: p for _, _, items in GROUPS for p in items}


def default_perms(role):
    return {code: p.default.get(role, False) for code, p in PERMS.items()}


def clean_value(code, value):
    """ValueError nếu giá trị không hợp với loại quyền."""
    p = PERMS.get(code)
    if p is None:
        raise ValueError(f'Không có quyền "{code}".')
    if value is False or (p.scoped and value in SCOPES) or (not p.scoped and value is True):
        return value
    raise ValueError(f'Giá trị của quyền "{p.label}" không hợp lệ.')
