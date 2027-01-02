/* Cài đặt > Kết nối: Google Drive chứa ảnh, video khách. File khoá chỉ gửi lên, không bao giờ trả ra. */
import { useCallback, useEffect, useRef, useState } from 'react'
import toast from 'react-hot-toast'
import { useNavigate } from 'react-router-dom'
import { actDriveKhach, getDriveKhach } from '../../api/anh'
import { Menu, Tag } from '../../components/khung'
import { nang } from '../anh/chung'
import { copy } from './nhansu/chung'
import { Dialog, Field, LoadError, Loading, errText, showErr } from './ui'

const ST = { on: ['Đang chép tự động', 'ok'], paused: ['Tạm dừng', 'wa'], lost: ['Mất kết nối', 'rd'] }, so = n => n.toLocaleString('vi-VN')
export default function DriveKhach({ onDoi }) {
  const nav = useNavigate(), [d, setD] = useState(null), [form, setForm] = useState(false), [off, setOff] = useState(false), [ban, setBan] = useState(false), cho = useRef(0), tai = useCallback(() => getDriveKhach().then(r => setD(r.data)).catch(() => setD(o => o || false)), [])
  useEffect(() => { tai() }, [tai])
  const chay = d && (d.running || cho.current > Date.now())
  useEffect(() => { if (!chay) return; const h = setInterval(tai, 3000); return () => clearInterval(h) }, [chay, tai, d])
  useEffect(() => { if (d?.on && !d.running) onDoi?.() }, [d?.on, d?.running, d?.done, onDoi])
  const lam = async (a, msg) => { setBan(true); try { const r = await actDriveKhach(a); if (r.data.started) cho.current = Date.now() + 9000; setD(r.data); if (msg) toast.success(msg); return true } catch (e) { showErr(e) } finally { setBan(false) } }
  if (!d) return d === false ? <LoadError onRetry={tai} /> : <Loading />
  const day = d.tb && d.size >= d.tb * .8e12
  return <section className="cd-card" style={{ marginTop: 12 }}>
    <div className="cd-ct">Google Drive, ảnh và video khách<span style={{ marginLeft: 'auto', display: 'flex', gap: 8, alignItems: 'center' }}>{d.on ? <><Tag tone={ST[d.status][1]}>{d.running ? 'Đang chép…' : ST[d.status][0]}</Tag><span className="kh"><Menu label="Thao tác Google Drive" items={[d.status !== 'paused' && !d.running && ['Chép ngay', () => lam('run')], [d.status === 'lost' ? 'Dán khoá mới' : 'Sửa', () => setForm(true)], d.status === 'paused' ? ['Chạy lại', () => lam('resume', 'Đã chạy lại')] : ['Tạm dừng', () => lam('pause', 'Đã tạm dừng. Ảnh vẫn nằm đủ trong phần mềm')], ['Ngắt kết nối', () => setOff(true)]]} /></span></> : <button type="button" className="cd-btn p" onClick={() => setForm(true)}>Thiết lập</button>}</span></div>
    {!d.on ? <div className="cd-mut">Mỗi khách một thư mục, phần mềm tự tạo và tự bỏ ảnh, video gốc vào. Chưa nối thì bản gốc nằm trong phần mềm, nối rồi tự chép hết sang. {d.ready > 0 && `Đang có ${so(d.ready)} khách đã mua liệu trình.`}</div> : <>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(170px,1fr))', gap: 10 }}>{[['Nơi lưu', <a key="l" className="kh-lnk" href={d.link} target="_blank" rel="noreferrer">{d.name}</a>], ['Thư mục khách', so(d.folders)], ['Đã chép', `${so(d.done)} file`], ['Đang chờ', so(d.wait)], ['Dung lượng', `${nang(d.size)}${d.tb ? ` trên ${String(d.tb).replace('.', ',')} TB` : ''}`]].map(([l, v]) => <div key={l}><div className="cd-mut cd-sm">{l}</div><b>{v}</b></div>)}</div>
      {day && <div className="cd-note" style={{ background: '#fdf0dd', color: '#78350f', margin: '10px 0 0' }}>Đã dùng hơn 80% dung lượng. Mua thêm rồi sửa lại số TB ở đây.</div>}
      {d.error && <div style={{ color: '#b91c1c', marginTop: 8 }}>{d.error}</div>}
      {d.bad.length > 0 && <div style={{ marginTop: 8 }}>{d.bad.map(x => <div key={x.id} className="cd-sm"><button type="button" className="kh-lnk" onClick={() => nav(`/customers/${x.customer}?tab=anh`)}>{x.name}</button>: {x.error}</div>)}</div>}
      <div className="cd-mut cd-sm" style={{ marginTop: 8 }}>Muốn xoá ảnh thì xoá trong phần mềm, Drive tự xoá theo khi hết hạn thùng rác. Bỏ file thẳng vào thư mục của khách trên Drive thì ảnh cũng tự vào hồ sơ. Lúc nào tạo thư mục, giữ bản gốc bao lâu: đặt ở trang Ảnh khách.</div></>}
    {form && <Noi d={d} onClose={() => setForm(false)} onSaved={x => { cho.current = Date.now() + 9000; setForm(false); setD(x); toast.success('Đã nối, đang chép ảnh') }} />}
    {off && <Dialog title="Ngắt Google Drive?" danger submitText="Ngắt" busy={ban} onClose={() => setOff(false)} onSubmit={async () => { if (await lam('off', 'Đã ngắt, khoá đã xoá')) setOff(false) }}><div>Xoá khoá và ngừng chép. Ảnh đã có trên Drive và trong phần mềm đều còn nguyên.</div></Dialog>}
  </section>
}

const BUOC = ['Mua Google Workspace gói Business Standard trở lên. Mở Drive bằng mail đó, tạo một Bộ nhớ dùng chung, ví dụ tên "Ảnh khách".', 'Mở console.cloud.google.com bằng một Gmail thường, tạo dự án mới, tìm Google Drive API rồi bấm Bật.', 'Trong dự án đó, vào Tài khoản dịch vụ, tạo một tài khoản. Mở tài khoản vừa tạo, thẻ Khoá, Thêm khoá, chọn JSON. Máy tự tải về một file.', 'Chọn file đó ở dưới. Phần mềm hiện ra một địa chỉ, thêm địa chỉ này vào Bộ nhớ dùng chung với quyền Người quản lý nội dung.', 'Mở Bộ nhớ dùng chung, chép địa chỉ trên trình duyệt rồi dán vào ô Link.']
function Noi({ d, onClose, onSaved }) {
  const [f, setF] = useState({ key: '', ten: '', email: d.email || '', link: d.on ? d.link : '', tb: d.tb ? String(d.tb).replace('.', ',') : '2' }), [ok, setOk] = useState(null), [err, setErr] = useState(''), [ban, setBan] = useState(''), set = v => { setF(o => ({ ...o, ...v })); setErr('') }
  const doc = async e => { const x = e.target.files[0]; if (!x) return; const t = await x.text(); setOk(null); try { const j = JSON.parse(t); if (!j.client_email || !j.private_key) throw 0; set({ key: t, ten: x.name, email: j.client_email }) } catch { set({ key: '', ten: '', email: '' }); setErr('File này không phải file khoá. Chọn file JSON tải về ở bước 3.') } }
  const goi = async (a, fn) => { setBan(a); setErr(''); try { fn((await actDriveKhach(a, { key: f.key || undefined, link: f.link.trim(), ...(a === 'save' && { tb: +f.tb.replace(',', '.') || null }) })).data) } catch (e) { setErr(errText(e, 'Không kết nối được, thử lại.')) } finally { setBan('') } }
  return <Dialog title={d.on ? 'Sửa Google Drive ảnh khách' : 'Nối Google Drive ảnh khách'} width={640} keep error={err} busy={!!ban} disabled={!ok} submitText="Lưu và bắt đầu chép" onClose={onClose} onSubmit={() => goi('save', onSaved)}>
    <div className="cd-note" style={{ display: 'block', marginBottom: 0 }}><b>Các bước chuẩn bị, làm một lần</b><ol style={{ margin: '4px 0 0 18px', listStyle: 'decimal' }}>{BUOC.map(s => <li key={s}>{s}</li>)}</ol></div>
    <Field label={d.on ? 'File khoá mới' : 'File khoá'} help={d.on && !f.key ? 'Để trống thì giữ khoá đang dùng.' : 'Không gửi file này qua chat hay tin nhắn. Nối xong thì xoá file khỏi máy.'}><input type="file" accept=".json,application/json" aria-label="File khoá" onChange={doc} /></Field>
    {f.email && <div className="cd-note" style={{ margin: 0, flexWrap: 'wrap' }}><span>Thêm địa chỉ này vào Bộ nhớ dùng chung:<br /><b style={{ overflowWrap: 'anywhere' }}>{f.email}</b></span><button type="button" className="cd-btn" onClick={() => copy(f.email, 'Đã chép địa chỉ')}>Chép</button></div>}
    <Field label="Link Bộ nhớ dùng chung"><input className="cd-in" placeholder="https://drive.google.com/drive/folders/..." value={f.link} onChange={e => { set({ link: e.target.value }); setOk(null) }} /></Field>
    <Field label="Dung lượng đã mua, TB" help="Dùng tới 80% thì báo trước."><input className="cd-in" inputMode="decimal" style={{ width: 110 }} value={f.tb} onChange={e => set({ tb: e.target.value })} /></Field>
    <div><button type="button" className="cd-btn" disabled={!!ban || !f.link.trim() || (!d.on && !f.key)} onClick={() => goi('check', setOk)}>{ban === 'check' ? 'Đang kiểm tra…' : 'Kiểm tra kết nối'}</button></div>
    {ok && <div role="status" className="cd-note" style={{ background: '#e8f6ec', color: '#14532d', margin: 0 }}><span><b>Kết nối được.</b> Ảnh sẽ vào "{ok.name}".</span></div>}
  </Dialog>
}
