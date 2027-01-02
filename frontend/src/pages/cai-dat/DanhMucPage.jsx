import { useState, useEffect, useCallback, useMemo } from 'react'
import toast from 'react-hot-toast'
import { IconPencil, IconPlus, IconSearch, IconTrash } from '@tabler/icons-react'
import { getCatalog, createCatalogItem, updateCatalogItem, deleteCatalogItem } from '../../api/cauhinh'
import { getClinics } from '../../api/clinics'
import useConfigStore, { useCatalog } from '../../store/configStore'
import { getUsersLite } from '../../api/cauhinh'
import { getRoleLabel } from '../../utils/rolesV2'
import ChonNguoi from './ChonNguoi'
import { ALERT_COLOR } from '../../utils/waitAlert'
import Control, { DAYS } from './Control'
import { Dialog, Field, Head, Loading, LoadError, Switch, showErr } from './ui'

const COLORS = ['#0369a1', '#15803d', '#92400e', '#7c3aed', '#be185d', '#dc2626', '#0f766e', '#475569']
const FROM = { cho: 'Khách đã đến, đang chờ', phong: 'Đang tư vấn hoặc điều trị', qua_gio: 'Quá giờ hẹn mà chưa đến' }
const LEVEL = { cam: 'Chữ cam', do: 'Chữ đỏ', nhay: 'Đỏ nhấp nháy' }

const KINDS = {
  source: { title: 'Nguồn khách', add: 'Thêm nguồn', ph: 'Ví dụ: Threads', used: 'Số khách' },
  group: { title: 'Nhóm khách', add: 'Thêm nhóm', ph: 'Ví dụ: Khách quen', used: 'Số khách', color: true },
  end_huy: { title: 'Lý do huỷ lịch', add: 'Thêm lý do', ph: 'Ví dụ: Khách bận', used: 'Số lượt' },
  end_khong_den: { title: 'Lý do không đến', add: 'Thêm lý do', ph: 'Ví dụ: Quên lịch', used: 'Số lượt' },
  end_chua_chot: { title: 'Lý do chưa chốt', add: 'Thêm lý do', ph: 'Ví dụ: Giá cao', used: 'Số lượt' },
  wait_rule: { title: 'Cảnh báo khách chờ', add: 'Thêm quy tắc', ph: 'Ví dụ: Khách đến trễ', rule: true },
  visit_type: { title: 'Loại lượt hẹn', add: 'Thêm loại lượt', ph: 'Ví dụ: Chăm sóc da', used: 'Số lượt', color: true, fields: [
    { key: 'minutes', label: 'Độ dài trên lịch (phút)', kind: { min: 5, max: 480 }, init: 30 },
    { key: 'treat', label: 'Là lượt điều trị', help: 'Khách vào hàng chờ điều trị, cho về thì trừ buổi.', init: false, lock: ['tu_van', 'dieu_tri'] },
  ] },
  lead_status: { title: 'Trạng thái data', add: 'Thêm trạng thái', ph: 'Ví dụ: Hẹn cuối tháng', used: 'Số khách', color: true, fields: [
    { key: 'queue', label: 'Còn phải gọi', help: 'Khách ở trạng thái này nằm trong hàng chờ gọi của Tele.', init: false, lock: ['chua_goi'] },
  ] },
  expense: { title: 'Loại chi', add: 'Thêm loại chi', ph: 'Ví dụ: Điện nước', used: 'Số phiếu' },
  cash_in: { title: 'Loại thu khác', add: 'Thêm loại thu', ph: 'Ví dụ: Bán thanh lý', used: 'Số phiếu' },
  tax_group: { title: 'Nhóm thuế', add: 'Thêm nhóm', ph: 'Ví dụ: Dịch vụ thuê ngoài', used: 'Dịch vụ, hàng' },
  instal_partner: { title: 'Bên trả góp', add: 'Thêm bên trả góp', ph: 'Ví dụ: Home Credit', used: 'Số khoản', fields: [
    { key: 'type', label: 'Tiền về', kind: [['vay_tieu_dung', 'Chờ giải ngân'], ['the_tin_dung', 'Về ngay']], init: 'vay_tieu_dung' },
    { key: 'days', label: 'Số ngày chờ', kind: { min: 0, max: 60 }, init: 1, when: d => d.type === 'vay_tieu_dung', help: 'Đếm từ hôm sau, bỏ qua các ngày không chuyển tiền.' },
    { key: 'skip', label: 'Ngày không chuyển tiền', kind: 'weekdays', init: [4, 5, 6], when: d => d.type === 'vay_tieu_dung' },
  ] },
}
Object.assign(KINDS, {
  photo_set: { title: 'Bộ góc chụp', add: 'Thêm bộ góc', ph: 'Ví dụ: Vùng bụng', used: 'Số dịch vụ', fields: [
    { key: 'angles', label: 'Các góc phải chụp', kind: 'angles', init: [], help: 'Máy chụp trên điện thoại đi lần lượt qua các góc này. Dịch vụ nào dùng bộ nào thì chọn ở trang Ảnh khách.' },
  ] },
  photo_angle: { title: 'Góc chụp', add: 'Thêm góc', ph: 'Ví dụ: Từ trên xuống', used: 'Đang dùng', fields: [
    { key: 'guide', label: 'Khung ngắm trên điện thoại', kind: [['mat', 'Mặt, nhìn thẳng'], ['trai45', 'Mặt, nghiêng trái 45 độ'], ['phai45', 'Mặt, nghiêng phải 45 độ'], ['trai90', 'Mặt, nghiêng trái 90 độ'], ['phai90', 'Mặt, nghiêng phải 90 độ'], ['than', 'Thân người'], ['khong', 'Không có khung']], init: 'khong', help: 'Góc có khung mặt thì ảnh đưa sang Marketing phải che mắt nếu khách yêu cầu.' },
  ] },
})
const BO_PHAN = { many: [['tele', 'Tele'], ['sale', 'Sale'], ['cskh', 'CSKH']] }, DOI_TT = { key: 'status', label: 'Tele ghi thì đổi trạng thái data sang', kind: 'lead', init: '', help: 'Sale, CSKH ghi thì trạng thái data giữ nguyên.' }
Object.assign(KINDS, {
  call_result: { title: 'Kết quả gọi', add: 'Thêm kết quả', ph: 'Ví dụ: Máy bận', used: 'Số cuộc gọi', fields: [
    { key: 'kind', label: 'Phần mềm làm gì', kind: [['talk', 'Nói chuyện được, hỏi bước tiếp theo'], ['miss', 'Gọi hụt, tự hẹn gọi lại'], ['wrong', 'Kết thúc, không gọi nữa'], ['issue', 'Khách có vấn đề, chọn cách xử lý'], ['return', 'Mở form xin hoàn số']], init: 'miss', sys: true },
    { key: 'depts', label: 'Bộ phận dùng', kind: BO_PHAN, init: ['tele', 'sale', 'cskh'] }, DOI_TT ] },
  call_next: { title: 'Bước tiếp theo sau khi gọi', add: 'Thêm bước', ph: 'Ví dụ: Gửi báo giá', used: 'Số cuộc gọi', fields: [
    { key: 'kind', label: 'Phần mềm làm gì', kind: [['again', 'Hỏi giờ gọi lại'], ['book', 'Mở form đặt lịch'], ['order', 'Mở form tạo hoá đơn'], ['lost', 'Hỏi lý do, dừng gọi'], ['none', 'Lưu, không làm gì thêm']], init: 'again', sys: true },
    { key: 'depts', label: 'Bộ phận dùng', kind: BO_PHAN, init: ['tele', 'sale', 'cskh'] }, DOI_TT ] },
  lost_reason: { title: 'Lý do không mua', add: 'Thêm lý do', ph: 'Ví dụ: Sợ đau', used: 'Số cuộc gọi' },
  health_q: { title: 'Câu hỏi tiền sử', add: 'Thêm câu hỏi', ph: 'Ví dụ: Đang điều trị ung thư', fields: [
    { key: 'alert', label: 'Trả lời Có thì cảnh báo đỏ', help: 'Hiện ở đầu Buổi khám, Hồ sơ khách và trên thẻ lịch hẹn. Câu mới hiện là Chưa hỏi ở khách cũ và có luôn trong phiếu QR.', init: true },
  ] },
  mkt_dept: { title: 'Bộ phận Marketing', add: 'Thêm bộ phận', ph: 'Ví dụ: Chạy quảng cáo', used: 'Đang dùng', color: true, fields: [
    { key: 'members', label: 'Người trong bộ phận', kind: 'users', init: [], help: 'Bác sĩ, cộng tác viên cũng chọn được. Bỏ trống thì lấy mọi người có vai tương ứng.' },
    { key: 'default', label: 'Giao mặc định cho', kind: 'user', from: 'members', init: null, help: 'Việc mới tự giao cho người này. Bộ phận chỉ có một người thì khỏi chọn.' },
  ] },
  mkt_platform: { title: 'Nền tảng quảng cáo', add: 'Thêm nền tảng', ph: 'Ví dụ: Instagram', used: 'Đang dùng', color: true, fields: [
    { key: 'cols', label: 'Cột phải nhập', kind: { many: [['msg', 'Tin nhắn'], ['view', 'Hiển thị'], ['click', 'Bấm']] }, init: ['msg', 'view', 'click'], help: 'Chi phí luôn có. Thêm xong thì vào Kế hoạch tháng chọn chương trình chạy trên nền tảng này.' },
    { key: 'sources', label: 'Nguồn khách', kind: 'sources', init: [], help: 'Khách có nguồn này thì tính SĐT cho nền tảng. Mỗi nguồn chỉ thuộc một nền tảng.' },
  ] },
  mkt_program_info: { title: 'Mục thông tin chương trình', add: 'Thêm mục', ph: 'Ví dụ: Giá đang công bố', used: 'Số chương trình', fields: [
    { key: 'need', label: 'Bắt buộc điền', help: 'Bật thì thêm hoặc sửa chương trình phải điền mục này mới lưu được.', init: false },
  ] },
  mkt_other_cost: { title: 'Chi phí ngoài quảng cáo', add: 'Thêm khoản', ph: 'Ví dụ: Thuê studio' },
  mkt_channel: { title: 'Kênh', add: 'Thêm kênh', ph: 'Ví dụ: Threads', used: 'Số việc', color: true, fields: [
    { key: 'owner', label: 'Phụ trách', kind: 'user', init: null },
    { key: 'target', label: 'Chỉ tiêu bài mỗi tháng', kind: { min: 0, max: 999 }, init: 0 },
    { key: 'sources', label: 'Nguồn khách', kind: 'sources', init: [], help: 'Tạo khách có nguồn này thì chọn được khách đến từ bài nào của kênh.' },
    { key: 'size_anh', label: 'Kích thước ảnh gợi ý', kind: 'size', init: '', help: 'Chọn kênh này lúc tạo việc thì kích thước tự chọn theo.' },
    { key: 'size_canh', label: 'Kích thước video gợi ý', kind: 'size', init: '' },
    { key: 'fans', label: 'Có người theo dõi', help: 'Bật thì mỗi tháng nhập số người theo dõi, thấy tăng giảm so với tháng trước.', init: true },
    { key: 'board', label: 'Bảng riêng', kind: [['', 'Không có'], ['tk', 'Từ khoá tìm kiếm'], ['bd', 'Bản đồ, đánh giá'], ['tin', 'Tin gửi người quan tâm'], ['live', 'Livestream']], init: '', help: 'Hiện khi mở kênh ở Marketing, Các kênh. Đổi bảng thì số cũ vẫn giữ, chọn lại là hiện ra.' },
    { key: 'keep', label: 'Chỉ tải được số của mấy ngày gần nhất', kind: { min: 0, max: 730, unit: 'ngày' }, init: 0, help: 'Để nhắc lấy số trước khi mất. TikTok là 60. Để 0 nếu không giới hạn.' },
  ] },
  mkt_size: { title: 'Kích thước', add: 'Thêm kích thước', ph: 'Ví dụ: Ngang 1,91:1', used: 'Số việc' },
  mkt_length: { title: 'Thời lượng video', add: 'Thêm thời lượng', ph: 'Ví dụ: 3 phút', used: 'Số việc' },
  mkt_want: { title: 'Muốn khách làm gì', add: 'Thêm mục', ph: 'Ví dụ: Tải ứng dụng', used: 'Số việc' },
  mkt_brief: { title: 'Mục đề bài', add: 'Thêm mục', ph: 'Ví dụ: Từ khoá chính', used: 'Số việc' },
  mkt_asset: { title: 'Loại tư liệu', add: 'Thêm loại', ph: 'Ví dụ: Âm thanh', used: 'Số tư liệu', fields: [
    { key: 'text', label: 'Là câu chữ để chép', help: 'Bật thì tư liệu là chữ, phải duyệt rồi Tele, Sale, Trực page mới chép được. Tắt thì là file hoặc link.', init: false },
    { key: 'customer', label: 'Thường có hình khách', help: 'Thêm mới thì tích sẵn ô có hình khách và hỏi hạn khách cho dùng.', init: false, when: d => !d.text },
  ] },
  stock_group: { title: 'Nhóm hàng', add: 'Thêm nhóm', ph: 'Ví dụ: Dụng cụ', used: 'Số hàng' },
  stock_unit: { title: 'Đơn vị tính', add: 'Thêm đơn vị', ph: 'Ví dụ: Can', used: 'Số hàng' },
  stock_use: { title: 'Lý do xuất dùng', add: 'Thêm lý do', ph: 'Ví dụ: Mẫu thử cho khách', used: 'Số phiếu' },
  stock_scrap: { title: 'Lý do huỷ, trả hàng', add: 'Thêm lý do', ph: 'Ví dụ: Bảo quản sai', used: 'Số phiếu' },
  complaint_type: { title: 'Loại khiếu nại', add: 'Thêm loại', ph: 'Ví dụ: Giao hàng sai', used: 'Số phiếu', fields: [
    { key: 'doctor', label: 'Phải có ý kiến bác sĩ', help: 'Bật thì phiếu tự xin ý kiến bác sĩ điều trị.', init: false },
    { key: 'severe', label: 'Tự lên Nghiêm trọng', help: 'Chọn loại này lúc ghi thì mức độ tự chuyển, vẫn sửa lại được.', init: false },
  ] },
  complaint_cause: { title: 'Nguyên nhân', add: 'Thêm nguyên nhân', ph: 'Ví dụ: Máy hỏng giữa buổi', used: 'Số phiếu' },
  complaint_channel: { title: 'Kênh tiếp nhận', add: 'Thêm kênh', ph: 'Ví dụ: Zalo', used: 'Số phiếu' },
  mkt_seed_place: { title: 'Nơi đăng seeding', add: 'Thêm nơi đăng', ph: 'Ví dụ: Nhóm Threads', used: 'Số nhóm' },
  mkt_seed_drop: { title: 'Lý do không tiềm năng', add: 'Thêm lý do', ph: 'Ví dụ: Đã làm nơi khác', used: 'Số khách' },
  inbox_page: { title: 'Trang nhận tin', add: 'Thêm trang', ph: 'Ví dụ: Fanpage RIO Hà Nội', used: 'Số hội thoại', color: true, fields: [
    { key: 'source', label: 'Nguồn khách', kind: 'source', init: 'facebook', help: 'Khách nhắn vào trang này thì hồ sơ ghi nguồn đó. Có mấy fanpage thì thêm mấy trang.' },
  ] },
  inbox_tag: { title: 'Nhãn hội thoại', add: 'Thêm nhãn', ph: 'Ví dụ: Cần bác sĩ xem', used: 'Số hội thoại', color: true },
  inbox_drop: { title: 'Lý do không tiềm năng', add: 'Thêm lý do', ph: 'Ví dụ: Đã làm nơi khác', used: 'Số hội thoại' },
  mkt_error: { title: 'Loại lỗi khi trả lại', add: 'Thêm loại lỗi', ph: 'Ví dụ: Âm thanh nhỏ', used: 'Số lần' },
  mkt_check: { title: 'Kiểm tra trước khi đăng', add: 'Thêm mục', ph: 'Ví dụ: Đã tắt bình luận xấu' },
  mkt_pillar: { title: 'Trụ cột nội dung', add: 'Thêm trụ cột', ph: 'Ví dụ: Hỏi đáp', used: 'Số việc', fields: [
    { key: 'mix', label: 'Muốn chiếm (%)', kind: { min: 0, max: 100 }, init: 0, help: 'Trên tổng số bài của tháng. Màn Mục tiêu tháng so với số bài thật. Để 0 thì không so.' },
  ] },
  mkt_stage: { title: 'Giai đoạn khách', add: 'Thêm giai đoạn', ph: 'Ví dụ: So sánh', used: 'Số việc', fields: [
    { key: 'by', label: 'Chấm bài theo', kind: [['view', 'Lượt xem'], ['care', 'Lưu, chia sẻ, bình luận'], ['msg', 'Tin nhắn']], init: 'view', help: 'Bài ở giai đoạn này tốt hay kém thì nhìn vào số đó.' },
  ] },
})
const NEW_RULE = { from: 'cho', minutes: 15, level: 'do', message: '', clinic: null }

const cell = (f, d, users) => {
  const who = id => users.find(u => u.id === id)?.display_name ?? 'Tài khoản đã khoá'
  if (f.kind === 'users') return d[f.key]?.length ? d[f.key].map(who).join(', ') : <span className="cd-mut">{d.roles?.length ? `Mọi người vai ${d.roles.map(getRoleLabel).join(', ')}` : 'Chưa có ai'}</span>
  if (f.kind === 'user') return d[f.key] ? who(d[f.key]) : '—'
  if (f.when && !f.when(d)) return '—'
  const v = d[f.key]
  if (Array.isArray(f.kind)) return f.kind.find(([x]) => x === v)?.[1]
  if (f.key === 'cols') return ['Chi phí', ...f.kind.many.filter(([x]) => v?.includes(x)).map(([, l]) => l)].join(', ')
  if (f.kind?.many) return f.kind.many.filter(([x]) => v?.includes(x)).map(([, l]) => l).join(', ') || '—'
  if (f.kind === 'weekdays') return v.length ? v.map(i => DAYS[i]).join(', ') : 'Không có'
  return f.kind ? v : v ? 'Có' : 'Không'
}

export default function DanhMucPage({ kind, embedded }) {
  const sources = useCatalog('source'), sizes = useCatalog('mkt_size'), leads = useCatalog('lead_status'), angles = useCatalog('photo_angle')
  const k = useMemo(() => {
    const x = KINDS[kind], l = sources.map(s => [s.code, s.name]), made = { lead: [['', 'Không đổi'], ...leads.map(s => [s.code, s.name])], sources: { many: l }, source: l, size: [['', 'Không gợi ý'], ...sizes.map(s => [s.code, s.name])], angles: { many: angles.map(s => [s.code, s.name]) } }
    return x.fields?.some(f => f.kind in made) ? { ...x, fields: x.fields.map(f => (f.kind in made ? { ...f, kind: made[f.kind] } : f)) } : x
  }, [kind, sources, sizes, leads, angles])
  const [rows, setRows] = useState(null)
  const [failed, setFailed] = useState(false)
  const [clinics, setClinics] = useState([])
  const [users, setUsers] = useState([])
  const needUsers = k.fields?.some(f => f.kind === 'users' || f.kind === 'user')
  const [q, setQ] = useState('')
  const [state, setState] = useState('')
  const [form, setForm] = useState(null)
  const [del, setDel] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  const load = useCallback(() => {
    setFailed(false)
    return getCatalog(kind).then(r => setRows(r.data)).catch(() => setFailed(true))
  }, [kind])
  useEffect(() => { setRows(null); setQ(''); setState(''); load() }, [load])
  useEffect(() => { if (k.rule) getClinics().then(r => setClinics(r.data.results ?? r.data)) }, [k.rule])

  useEffect(() => { if (needUsers) getUsersLite().then(r => setUsers(r.data)).catch(() => {}) }, [needUsers])

  // Sửa xong: tải lại bảng + cấu hình chung để các màn khác thấy ngay
  const run = async (fn, msg) => {
    setBusy(true)
    try {
      await fn()
      toast.success(msg)
      setForm(null); setDel(null)
      await load()
      useConfigStore.getState().reload().catch(() => {})
    } catch (e) { showErr(e) } finally { setBusy(false) }
  }

  const openForm = (r) => {
    setErr('')
    const init = k.rule ? NEW_RULE : Object.fromEntries((k.fields ?? []).map(f => [f.key, f.init]))
    setForm(r ? { id: r.id, sys: r.is_system, code: r.code, name: r.name, color: r.color || COLORS[0], order: r.order, data: { ...init, ...r.data } }
      : { name: '', color: COLORS[0], order: rows.length ? Math.max(...rows.map(x => x.order)) + 1 : 0, data: init })
  }
  const submit = () => {
    if (!form.name.trim()) { setErr('Nhập tên.'); return }
    if (k.rule && !(form.data.minutes >= 1 && form.data.minutes <= 240)) { setErr('Số phút từ 1 đến 240.'); return }
    const body = { name: form.name.trim(), order: Number(form.order) || 0, ...(k.color && { color: form.color }), ...((k.rule || k.fields) && { data: form.data }) }
    run(() => (form.id ? updateCatalogItem(kind, form.id, body) : createCatalogItem(kind, body)), form.id ? 'Đã lưu' : `Đã thêm "${body.name}"`)
  }
  const setData = (patch) => setForm(f => ({ ...f, data: { ...f.data, ...patch } }))

  const add = <button className="cd-btn p" disabled={!rows} onClick={() => openForm()}><IconPlus size={16} />{k.add}</button>
  const shown = (rows ?? []).filter(r => (!q || r.name.toLowerCase().includes(q.trim().toLowerCase())) && (!state || r.is_active === (state === 'on')))
  const clinicName = (id) => (id == null ? 'Mọi cơ sở' : clinics.find(c => c.id === id)?.name ?? `Cơ sở #${id}`)

  return (
    <>
      {!embedded && <Head title={k.title}>{add}</Head>}
      <div className="cd-bar">
        <div className="cd-find"><IconSearch size={16} /><input value={q} onChange={e => setQ(e.target.value)} placeholder="Tìm kiếm" aria-label="Tìm trong danh mục" /></div>
        <select className="cd-in" value={state} onChange={e => setState(e.target.value)} aria-label="Lọc trạng thái">
          <option value="">Trạng thái: Tất cả</option><option value="on">Đang dùng</option><option value="off">Đã ngưng</option>
        </select>
        {embedded && <div className="cd-r">{add}</div>}
      </div>

      {failed ? <LoadError onRetry={load} /> : !rows ? <Loading /> : (
        <div className="cd-tw">
          <table>
            <thead><tr>
              <th>Tên</th>
              {k.rule && <><th>Tính khi</th><th className="n">Quá (phút)</th><th>Mức</th><th>Cơ sở</th></>}
              {k.fields?.map(f => <th key={f.key} className={f.kind?.max ? 'n' : ''}>{f.label}</th>)}
              {k.used && <th className="n">{k.used}</th>}
              <th className="n">Thứ tự</th><th>Dùng</th><th aria-label="Thao tác" />
            </tr></thead>
            <tbody>
              {shown.map(r => (
                <tr key={r.id} className={r.is_active ? '' : 'off'}>
                  <td>{k.color && <span className="cd-dot" style={{ background: r.color }} />}{r.name} {r.is_system && <span className="cd-tag">Hệ thống</span>}
                    {k.rule && r.data.message && <div className="cd-mut cd-sm">{r.data.message}</div>}</td>
                  {k.rule && <><td>{FROM[r.data.from]}</td><td className="n">{r.data.minutes}</td>
                    <td style={{ color: ALERT_COLOR[r.data.level], fontWeight: 600 }}>{LEVEL[r.data.level]}</td><td>{clinicName(r.data.clinic)}</td></>}
                  {k.fields?.map(f => <td key={f.key} className={f.kind?.max ? 'n' : ''}>{cell(f, r.data, users)}</td>)}
                  {k.used && <td className="n">{r.used}</td>}
                  <td className="n">{r.order}</td>
                  <td className="keep"><Switch checked={r.is_active} disabled={busy || r.is_system} label={`Dùng ${r.name}`}
                    onChange={v => run(() => updateCatalogItem(kind, r.id, { is_active: v }), v ? `Đã dùng lại "${r.name}"` : `Đã ngưng "${r.name}"`)} /></td>
                  <td className="n keep" style={{ whiteSpace: 'nowrap' }}>
                    <button className="cd-ib" aria-label={`Sửa ${r.name}`} title="Sửa" onClick={() => openForm(r)}><IconPencil size={16} /></button>
                    <button className="cd-ib" aria-label={`Xoá ${r.name}`} title={r.is_system ? 'Mục hệ thống, không xoá được' : r.used ? 'Đang dùng, chỉ ngưng được' : 'Xoá'}
                      disabled={r.is_system || !!r.used} style={{ opacity: r.is_system || r.used ? .3 : 1 }} onClick={() => setDel(r)}><IconTrash size={16} /></button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!shown.length && <div className="cd-em">{rows.length ? 'Không có mục nào khớp.' : 'Chưa có mục nào.'}</div>}
        </div>
      )}

      {form && (
        <Dialog title={form.id ? `Sửa ${k.title.toLowerCase()}` : k.add} busy={busy} onClose={() => setForm(null)} onSubmit={submit}>
          <Field label="Tên" help={form.id && kind === 'group' ? 'Đổi tên thì hồ sơ các khách trong nhóm đổi theo.' : undefined}>
            <input autoFocus className={`cd-in${err === 'Nhập tên.' ? ' er' : ''}`} value={form.name} maxLength={100} placeholder={k.ph} onChange={e => { setErr(''); setForm({ ...form, name: e.target.value }) }} />
          </Field>
          {k.color && (
            <div className="cd-f"><span>Màu</span><div className="cd-cols">
              {COLORS.map(c => <button type="button" key={c} aria-label={`Màu ${c}`} className={form.color === c ? 'on' : ''} style={{ background: c }} onClick={() => setForm({ ...form, color: c })} />)}
              <input type="color" aria-label="Màu khác" value={form.color} onChange={e => setForm({ ...form, color: e.target.value })} />
            </div></div>
          )}
          {k.rule && <>
            <Field label="Tính khi">
              <select className="cd-in" value={form.data.from} onChange={e => setData({ from: e.target.value })}>{Object.entries(FROM).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
            </Field>
            <Field label="Quá số phút"><input type="number" className="cd-in num" min={1} max={240} value={form.data.minutes} onChange={e => { setErr(''); setData({ minutes: parseInt(e.target.value, 10) || '' }) }} /></Field>
            <Field label="Mức cảnh báo">
              <select className="cd-in" value={form.data.level} onChange={e => setData({ level: e.target.value })}>{Object.entries(LEVEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
            </Field>
            <Field label="Lời nhắc cho lễ tân" help="Hiện khi rê chuột vào đồng hồ của lượt."><input className="cd-in" maxLength={120} value={form.data.message} placeholder="Ví dụ: Ra chào khách, báo thời gian chờ" onChange={e => setData({ message: e.target.value })} /></Field>
            <Field label="Cơ sở">
              <select className="cd-in" value={form.data.clinic ?? ''} onChange={e => setData({ clinic: e.target.value ? Number(e.target.value) : null })}>
                <option value="">Mọi cơ sở</option>{clinics.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </Field>
          </>}
          {k.fields?.filter(f => !f.when || f.when(form.data)).map(f => (
            <div key={f.key} className="cd-f"><span>{f.label}</span>
              <div>{f.kind === 'users' || f.kind === 'user' ? <ChonNguoi f={f} users={users} data={form.data} setData={v => { setErr(''); setData(v) }} /> : <Control kind={f.kind} label={f.label} value={form.data[f.key]} disabled={f.lock?.includes(form.code) || (f.sys && form.sys)} onChange={v => { setErr(''); setData({ [f.key]: v }) }} />}</div>
              {f.help && <small>{f.help}{f.lock?.includes(form.code) && ' Mục này hệ thống cần nên không đổi được.'}</small>}</div>
          ))}
          <Field label="Thứ tự" help="Số nhỏ hiện trước."><input type="number" min={0} className="cd-in num" value={form.order} onChange={e => setForm({ ...form, order: e.target.value })} /></Field>
          {err && <div role="alert" style={{ color: '#b91c1c' }}>{err}</div>}
        </Dialog>
      )}

      {del && (
        <Dialog title={`Xoá "${del.name}"?`} danger submitText="Xoá" busy={busy} onClose={() => setDel(null)} onSubmit={() => run(() => deleteCatalogItem(kind, del.id), `Đã xoá "${del.name}"`)}>
          <div>Xoá hẳn khỏi danh mục, không lấy lại được. Chỉ muốn tạm ẩn thì tắt công tắc "Dùng".</div>
        </Dialog>
      )}
    </>
  )
}
