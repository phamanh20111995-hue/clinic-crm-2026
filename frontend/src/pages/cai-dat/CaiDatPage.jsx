import { useState, useMemo, useCallback, useRef, useEffect } from 'react'
import { useSearchParams } from 'react-router-dom'
import { IconChevronRight, IconInfoCircle, IconLayoutGrid, IconListCheck, IconSearch } from '@tabler/icons-react'
import AppLayout from '../../components/layout/AppLayout'
import { useCan, useCatalog } from '../../store/configStore'
import { GROUPS, ALL_PAGES, canOpen } from './trang'
import { Dialog, Head } from './ui'
import CoSoTab from './CoSoTab'
import PhanQuyenPage from './PhanQuyenPage'
import NhanVienPage from './nhansu/NhanVienPage'
import DanhMucPage from './DanhMucPage'
import QuyDinhPage from './QuyDinhPage'
import LyDoPage from './LyDoPage'
import DanhMaPage from './DanhMaPage'
import ChamSocPage from './ChamSocPage'
import LuongDuyetPage from './LuongDuyetPage'
import ThuePage from './ThuePage'
import CaLamPanel from './CaLamPanel'
import BacPhut from './BacPhut'
import BoPhanPage from './BoPhanPage'
import NhomBoPhan from './NhomBoPhan'
import ThongBaoPage from './ThongBaoPage'
import HanGoi from './HanGoi'
import NhomThue, { MucThue } from './NhomThue'
import TaiKhoanNhan from './TaiKhoanNhan'
import DichVuLich from './DichVuLich'
import CaiSoDo from './CaiSoDo'
import { BUOI_KHAM, DI_MUON, BAO_CAO, GOI_KHACH, KHIEU_NAI, KHO, KHACH_CT, HINH_THUC, HOA_HONG, HAN_GOI, HUY_HOAN, KE_TOAN, THUE_GTGT, LICH_HEN, CHAM, MARKETING, NGAY_NGHI, SEEDING, TINH_CONG, TRUC_PAGE } from './quyDinh'
import NhatKyPage from './NhatKyPage'
import AnhKhachPage from './AnhKhachPage'
import QuyTrinhPage from './QuyTrinhPage'
import BoMauPage from './BoMauPage'
import KetNoiPage from './KetNoiPage'
import NhieuDanhMuc from './NhieuDanhMuc'
import QuangCaoPage from './QuangCaoPage'
import './caidat.css'

const plain = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase()

function CaiKho(p) {
  const chi = useCatalog('expense')
  return <QuyDinhPage key="kho" title="Kho" blocks={KHO(chi)} {...p}>{() => [['stock_group', 'Nhóm hàng'], ['stock_unit', 'Đơn vị tính'], ['stock_use', 'Lý do xuất dùng'], ['stock_scrap', 'Lý do huỷ, trả hàng']].map(([k, l]) => <section key={k} className="cd-card"><div className="cd-ct"><span className="cd-ci"><IconListCheck size={17} /></span>{l}</div><DanhMucPage kind={k} embedded /></section>)}</QuyDinhPage>
}
const VIEWS = {
  'co-so': () => <div className="cd-card"><CoSoTab /></div>,
  'luong-duyet': (p) => <LuongDuyetPage {...p} />,
  'nhan-vien': (p) => <NhanVienPage {...p} />,
  'phan-quyen': (p) => <PhanQuyenPage {...p} />,
  'bo-phan': () => <BoPhanPage />,
  'ngay-nghi': (p) => <QuyDinhPage key="nghi" title="Ngày nghỉ, nghỉ phép" blocks={NGAY_NGHI} extraKeys={['work.groups']} {...p}>{(f, clinic) => <NhomBoPhan value={f.value('work.groups')} disabled={f.busy || clinic != null} onChange={v => f.set('work.groups', v)} />}</QuyDinhPage>,
  'danh-ma': () => <DanhMaPage />,
  'quy-dinh-lich': (p) => <QuyDinhPage key="lich" title="Quy định lịch hẹn" blocks={LICH_HEN} {...p}>{() => <DichVuLich />}</QuyDinhPage>,
  'buoi-kham': (p) => <QuyDinhPage key="kham" title="Buổi khám, tiền sử, sơ đồ" blocks={BUOI_KHAM} {...p}>{() => <><DichVuLich kham /><section className="cd-card"><div className="cd-ct"><span className="cd-ci"><IconListCheck size={17} /></span>Câu hỏi tiền sử</div><DanhMucPage kind="health_q" embedded /></section><CaiSoDo /></>}</QuyDinhPage>,
  'ca-cong': (p) => <QuyDinhPage key="cong" title="Ca làm, tính công" blocks={TINH_CONG} {...p}>{() => <CaLamPanel />}</QuyDinhPage>,
  'di-muon': (p) => <QuyDinhPage key="muon" title="Đi muộn" blocks={DI_MUON} extraKeys={['salary.late_tiers']} {...p}>
    {f => <>
      {f.value('salary.late_mode') === 'all' && <BacPhut rows={f.value('salary.late_tiers')} onChange={v => f.set('salary.late_tiers', v)}
        onReset={f.info['salary.late_tiers'].overridden && !f.dirty && !f.busy ? () => f.reset('salary.late_tiers') : undefined} />}
      {f.value('salary.late_mode') !== 'off' && <div className="cd-note"><IconInfoCircle size={17} style={{ flex: 'none', marginTop: 2 }} />Điều 127 Bộ luật Lao động cấm phạt tiền, cắt lương thay cho kỷ luật lao động. Cách an toàn hơn là không trừ, đưa đi muộn vào điểm xét thưởng.</div>}
    </>}
  </QuyDinhPage>,
  'thue-bao-hiem': () => <ThuePage />,
  'hoa-hong': (p) => <QuyDinhPage key="hh" title="Hoa hồng, tua" blocks={HOA_HONG} {...p} />,
  'cho-doi': () => <DanhMucPage kind="wait_rule" />,
  'ly-do': (p) => <LyDoPage {...p} />,
  'loai-luot': () => <DanhMucPage kind="visit_type" />,
  'trang-thai-data': () => <DanhMucPage kind="lead_status" />,
  'loai-chi': () => <DanhMucPage kind="expense" />,
  'thong-bao': (p) => <ThongBaoPage {...p} />,
  'hinh-thuc': (p) => <QuyDinhPage key="httt" title="Hình thức thanh toán" blocks={HINH_THUC} extraKeys={['pay.bank']} {...p}>
    {f => <TaiKhoanNhan value={f.value('pay.bank')} onChange={v => f.set('pay.bank', v)}
      onReset={f.info['pay.bank'].overridden && !f.dirty && !f.busy ? () => f.reset('pay.bank') : undefined} />}
  </QuyDinhPage>,
  'huy-hoan': (p) => <QuyDinhPage key="huy" title="Hạn dùng gói, huỷ đơn, hoàn tiền" blocks={[{ ...HAN_GOI, them: clinic => <HanGoi khoa={clinic != null} /> }, ...HUY_HOAN]} {...p} />,
  'ke-toan': (p) => <QuyDinhPage key="kt" title="Công nợ, két tiền mặt" blocks={KE_TOAN} {...p}>{() => <><div className="cd-note"><IconInfoCircle size={17} style={{ flex: 'none', marginTop: 2 }} />Khoá phiếu khi chốt két và tách người duyệt, người trả lương nằm ở Luồng duyệt, tab Xác nhận thu, cọc, vì chỉ Chủ doanh nghiệp đổi được.</div><section className="cd-card"><div className="cd-ct"><span className="cd-ci"><IconListCheck size={17} /></span>Loại thu khác, tiền mặt vào két ngoài đơn</div><DanhMucPage kind="cash_in" embedded /></section></>}</QuyDinhPage>,
  'thue-gtgt': (p) => <QuyDinhPage key="gtgt" title="Thuế GTGT, nhóm thuế" blocks={THUE_GTGT} extraKeys={['tax.rates', 'tax.default']} {...p}>{(f, clinic) => <><MucThue f={f} clinic={clinic} /><section className="cd-card"><div className="cd-ct"><span className="cd-ci"><IconListCheck size={17} /></span>Danh sách nhóm thuế</div><DanhMucPage kind="tax_group" embedded /></section><NhomThue /></>}</QuyDinhPage>,
  'tra-gop': () => <DanhMucPage kind="instal_partner" />,
  nguon: () => <DanhMucPage kind="source" />,
  nhom: () => <DanhMucPage kind="group" />,
  'anh-khach': (p) => <AnhKhachPage {...p} />,
  'goc-chup': () => <NhieuDanhMuc key="goc" title="Bộ góc chụp, góc chụp" tabs={[['photo_set', 'Bộ góc'], ['photo_angle', 'Góc chụp']]} />,
  'cham-soc': (p) => <ChamSocPage {...p} />,
  kho: (p) => <CaiKho {...p} />,
  'khieu-nai': (p) => <QuyDinhPage key="kn" title="Khiếu nại, góp ý" blocks={KHIEU_NAI} {...p}>{() => [['complaint_type', 'Loại khiếu nại'], ['complaint_cause', 'Nguyên nhân'], ['complaint_channel', 'Kênh tiếp nhận']].map(([k, l]) => <section key={k} className="cd-card"><div className="cd-ct"><span className="cd-ci"><IconListCheck size={17} /></span>{l}</div><DanhMucPage kind={k} embedded /></section>)}</QuyDinhPage>,
  'goi-khach': (p) => <QuyDinhPage key="goi" title="Gọi khách, hẹn gọi lại" blocks={GOI_KHACH} {...p}>{() => [['call_result', 'Kết quả gọi'], ['call_next', 'Bước tiếp theo sau khi gọi'], ['lost_reason', 'Lý do không mua']].map(([k, l]) => <section key={k} className="cd-card"><div className="cd-ct"><span className="cd-ci"><IconListCheck size={17} /></span>{l}</div><DanhMucPage kind={k} embedded /></section>)}</QuyDinhPage>,
  'khach-chuong-trinh': (p) => <KhachChuongTrinh {...p} />,
  'mkt-quang-cao': (p) => <QuangCaoPage {...p} />,
  'mkt-quy-trinh': (p) => <QuyTrinhPage {...p} />,
  'mkt-bo-phan': () => <NhieuDanhMuc key="bp" title="Bộ phận, kênh" tabs={[['mkt_dept', 'Bộ phận'], ['mkt_channel', 'Kênh']]} />,
  'mkt-noi-dung': () => <NhieuDanhMuc key="nd" title="Yêu cầu, lỗi, kiểm tra" tabs={[['mkt_size', 'Kích thước'], ['mkt_length', 'Thời lượng video'], ['mkt_want', 'Muốn khách làm gì'], ['mkt_brief', 'Mục đề bài'], ['mkt_error', 'Loại lỗi khi trả lại'], ['mkt_check', 'Kiểm tra trước khi đăng'], ['mkt_pillar', 'Trụ cột nội dung'], ['mkt_stage', 'Giai đoạn khách']]} />,
  'mkt-mau': (p) => <BoMauPage {...p} />,
  'mkt-cham': (p) => <QuyDinhPage key="cham" title="Chấm mẫu, bài, video" blocks={CHAM} {...p} />,
  'mkt-kho': () => <DanhMucPage kind="mkt_asset" />,
  'seed-quy-dinh': (p) => <QuyDinhPage key="seed" title="Quy định Seeding" blocks={SEEDING} {...p} />,
  'truc-quy-dinh': (p) => <QuyDinhPage key="truc" title="Quy định Trực page" blocks={TRUC_PAGE} {...p} />,
  'truc-danh-muc': () => <NhieuDanhMuc key="tdm" title="Trang, nhãn, lý do" tabs={[['inbox_page', 'Trang nhận tin'], ['inbox_tag', 'Nhãn hội thoại'], ['inbox_drop', 'Lý do không tiềm năng']]} />,
  'seed-danh-muc': () => <NhieuDanhMuc key="sdm" title="Nơi đăng, lý do" tabs={[['mkt_seed_place', 'Nơi đăng seeding'], ['mkt_seed_drop', 'Lý do không tiềm năng']]} />,
  'mkt-quy-dinh': (p) => <QuyDinhPage key="mkt" title="Quy định Marketing" blocks={MARKETING} {...p} />,
  'ket-noi': () => <KetNoiPage />,
  'bao-cao': (p) => <QuyDinhPage key="bc" title="Cách tính, mức nhắc, tóm tắt" blocks={BAO_CAO} {...p} />,
  'nhat-ky': () => <NhatKyPage />,
}

function KhachChuongTrinh(p) { return <QuyDinhPage title="Khách và chương trình" blocks={KHACH_CT(useCatalog('lead_status'))} {...p} /> }

export default function CaiDatPage() {
  const can = useCan()
  const pages = useMemo(() => ALL_PAGES.filter(canOpen(can)), [can])
  const groups = GROUPS.map(g => ({ ...g, pages: g.pages.filter(canOpen(can)) })).filter(g => g.pages.length)
  const [params, setParams] = useSearchParams()
  const page = pages.find(p => p.key === params.get('trang'))
  const key = page?.key ?? null
  useEffect(() => { if (params.get('tab') === 'nguoi-dung') setParams({ trang: 'nhan-vien' }, { replace: true }) }, [params, setParams])     // địa chỉ cũ
  const [open, setOpen] = useState(() => new Set())
  const [q, setQ] = useState('')
  const [askLeave, setAskLeave] = useState(null)       // trang định sang khi còn thay đổi chưa lưu
  const dirty = useRef(false)
  const onDirty = useCallback((v) => { dirty.current = v }, [])

  const found = useMemo(() => {
    const words = plain(q.trim()).split(/\s+/).filter(Boolean)
    return words.length ? pages.filter(p => words.every(w => plain(`${p.label} ${p.find}`).includes(w))) : null
  }, [q, pages])

  const go = (k, force) => {
    if (k === key) return
    if (dirty.current && !force) { setAskLeave({ k }); return }
    dirty.current = false
    setAskLeave(null)
    setParams(k ? { trang: k } : {})
  }
  const toggle = (label) => setOpen(prev => { const n = new Set(prev); if (!n.delete(label)) n.add(label); return n })

  const item = (p) => (
    <button key={p.key} className={`cd-p${p.key === key ? ' on' : ''}`} aria-current={p.key === key ? 'page' : undefined} onClick={() => go(p.key)}>
      <p.Icon size={16} /> {p.label}
    </button>
  )

  return (
    <AppLayout title="Cài đặt" meta={page?.label} noPadding>
      <div className="cd">
        <nav className="cd-nav" aria-label="Các trang cài đặt">
          <h2>Cài đặt</h2>
          <div className="cd-find"><IconSearch size={16} /><input value={q} onChange={e => setQ(e.target.value)} placeholder="Tìm cài đặt" aria-label="Tìm cài đặt" /></div>
          <div className="cd-list">
            {found ? (found.length ? found.map(item) : <div className="cd-mut" style={{ padding: 10 }}>Không có cài đặt nào khớp.</div>) : <>
              <button className={`cd-g${key ? '' : ' on'}`} onClick={() => go(null)}><IconLayoutGrid size={16} /> Tổng quan</button>
              {groups.map(g => {
                const isOpen = open.has(g.label) || g.pages.some(p => p.key === key)
                return (
                  <div key={g.label}>
                    <button className={`cd-g${isOpen ? ' open' : ''}`} aria-expanded={isOpen} onClick={() => toggle(g.label)}>
                      <g.Icon size={16} /> {g.label}<IconChevronRight size={15} className="ch" />
                    </button>
                    {isOpen && <div className="cd-sub">{g.pages.map(item)}</div>}
                  </div>
                )
              })}
            </>}
          </div>
        </nav>

        <main className="cd-main">
          {key ? VIEWS[key]({ onDirty }) : <>
            <Head title="Cài đặt" />
            <div className="cd-card">
              {groups.map(g => (
                <div key={g.label} className="cd-og">
                  <div className="cd-ct" style={{ margin: 0 }}><span className="cd-ci"><g.Icon size={17} /></span>{g.label}</div>
                  <div className="cd-chips">{g.pages.map(p => <button key={p.key} className="cd-chip" onClick={() => go(p.key)}><p.Icon size={15} />{p.label}</button>)}</div>
                </div>
              ))}
            </div>
          </>}
        </main>

        {askLeave && (
          <Dialog title="Bỏ thay đổi chưa lưu?" submitText="Bỏ thay đổi" danger onClose={() => setAskLeave(null)} onSubmit={() => go(askLeave.k, true)}>
            <div>Trang này có thay đổi chưa lưu. Sang trang khác thì các thay đổi đó mất.</div>
          </Dialog>
        )}
      </div>
    </AppLayout>
  )
}
