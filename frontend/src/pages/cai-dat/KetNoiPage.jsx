import { useCallback, useEffect, useRef, useState } from 'react'
import toast from 'react-hot-toast'
import { IconInfoCircle } from '@tabler/icons-react'
import { actConnection, getConnections } from '../../api/ketnoi'
import { Menu, Tag } from '../../components/khung'
import DriveKhach from './DriveKhach'
import DriveKho from './DriveKho'
import { Dialog, Field, Head, LoadError, Loading, errText, showErr } from './ui'

const dateText = v => v.split('-').reverse().join('/')
const ST = { on: ['Đang nối', 'ok'], paused: ['Tạm dừng', 'wa'], lost: ['Mất kết nối', 'rd'] }, at = v => (v ? new Date(v).toLocaleString('vi-VN', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' }) : '—')

export default function KetNoiPage() {
  const [d, setD] = useState(null), [failed, setFailed] = useState(false), [form, setForm] = useState(null), [off, setOff] = useState(null), [busy, setBusy] = useState(false), wait = useRef(false)
  const load = useCallback(() => getConnections().then(r => { setD(r.data); setFailed(false); return r.data }).catch(() => setFailed(true)), [])
  useEffect(() => { load() }, [load])
  const running = d?.rows.some(r => r.running)
  // đang lấy số thì hỏi lại mỗi 3 giây tới khi xong
  useEffect(() => {
    if (!running) { if (wait.current && d) { wait.current = false; const x = d.logs[0]; if (x) (x.ok ? toast.success : toast.error)(x.ok ? `Lấy xong: ${x.text}` : x.text) } return undefined }
    wait.current = true
    const t = setInterval(load, 3000)
    return () => clearInterval(t)
  }, [running, d, load])
  const act = async (r, action, msg) => { setBusy(true); try { const x = await actConnection(r.kind, action); setD(x.data); if (x.data.started) { wait.current = true; setTimeout(load, 600) } if (msg) toast.success(msg); return true } catch (e) { showErr(e); load() } finally { setBusy(false) } }
  if (!d) return <><Head title="Quảng cáo, fanpage, Google Drive" />{failed ? <LoadError onRetry={load} /> : <Loading />}</>
  return <>
    <Head title="Quảng cáo, fanpage, Google Drive" />
    <div className="cd-note"><IconInfoCircle size={17} style={{ flex: 'none', marginTop: 2 }} /><span>Chưa nối nơi nào thì phần mềm vẫn chạy đủ bằng cách nhập tay hoặc nhập từ file. Nối rồi thì số tự về đúng các màn đó.</span></div>
    <div className="cd-tw kh" style={{ flex: 'none', height: 'auto', display: 'block' }}><table><thead><tr><th>Nơi</th><th>Lấy về</th><th>Lấy lần cuối</th><th>Trạng thái</th><th aria-label="Thao tác" /></tr></thead><tbody>{d.rows.map(r => <tr key={r.kind}>
      <td><b>{r.name}</b>{r.accounts?.length > 0 && <div className="cd-mut cd-sm">{r.accounts.map(a => a.name).join(', ')}</div>}</td><td style={{ whiteSpace: 'normal' }}>{r.gives}{!r.status && <div className="cd-mut cd-sm">Chưa nối thì: {r.without[0].toLowerCase() + r.without.slice(1)}</div>}</td><td style={{ whiteSpace: 'nowrap' }}>{r.running ? 'Đang lấy…' : at(r.last_ok)}</td>
      <td style={{ whiteSpace: 'normal' }}>{r.status ? <Tag tone={ST[r.status][1]}>{ST[r.status][0]}</Tag> : <Tag plain>{r.open ? 'Chưa nối' : 'Chưa mở'}</Tag>}{r.error && <div className="cd-sm" style={{ color: '#b91c1c' }}>{r.error}</div>}{r.expires_on && <div className="cd-mut cd-sm">Mã hết hạn {dateText(r.expires_on)}</div>}</td>
      <td className="n" style={{ whiteSpace: 'nowrap' }}>{!r.open ? <span className="cd-mut cd-sm">Làm ở gói sau</span> : !r.status ? <button className="cd-btn p" onClick={() => setForm(r)}>Thiết lập</button> : <Menu label={`Thao tác ${r.name}`} items={[r.status !== 'paused' && !r.running && ['Lấy số ngay', () => act(r, 'run')], [r.status === 'lost' ? 'Dán mã mới' : 'Sửa', () => setForm(r)], r.status === 'paused' ? ['Chạy lại', () => act(r, 'resume', 'Đã chạy lại')] : ['Tạm dừng', () => act(r, 'pause', 'Đã tạm dừng, số cũ vẫn còn')], ['Ngắt kết nối', () => setOff(r)]]} />}</td></tr>)}</tbody></table></div>
    <div className="cd-mut" style={{ margin: '10px 4px' }}>Mã truy cập lưu dạng mã hoá, lưu xong không ai xem lại được. Mất kết nối thì báo Lead Marketing và Chủ doanh nghiệp. Máy chạy phần mềm tắt thì ngừng lấy số, bật lại sẽ lấy bù.</div>
    <DriveKhach onDoi={load} />
    <DriveKho onDoi={load} />
    <h2 style={{ fontWeight: 600, margin: '14px 4px 8px' }}>Nhật ký</h2>
    <div className="cd-tw kh" style={{ flex: 'none', height: 'auto', display: 'block' }}><table><thead><tr><th>Lúc</th><th>Nơi</th><th>Kết quả</th><th>Ai bấm</th></tr></thead><tbody>{d.logs.map(x => <tr key={x.id}><td style={{ whiteSpace: 'nowrap' }}>{at(x.at)}</td><td>{x.name}</td><td style={{ whiteSpace: 'normal' }}><Tag tone={x.ok ? 'ok' : 'rd'}>{x.ok ? 'Xong' : 'Hỏng'}</Tag> {x.text}</td><td>{x.by || <span className="cd-mut">Tự chạy</span>}</td></tr>)}</tbody></table>{!d.logs.length && <div className="cd-em">Chưa lấy lần nào.</div>}</div>
    {form && <NoiForm r={form} onClose={() => setForm(null)} onSaved={x => { setForm(null); wait.current = true; setD(x); setTimeout(load, 600); toast.success('Đã lưu, đang lấy số lần đầu') }} />}
    {off && <Dialog title={`Ngắt ${off.name}?`} danger submitText="Ngắt" busy={busy} onClose={() => setOff(null)} onSubmit={async () => { if (await act(off, 'off', 'Đã ngắt, mã đã xoá')) setOff(null) }}><div>Xoá mã truy cập và ngừng lấy số. Số đã lấy vẫn còn nguyên. Muốn nối lại thì dán mã mới.</div></Dialog>}
  </>
}

const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
function NoiForm({ r, onClose, onSaved }) {
  const old = !!r.status, [f, setF] = useState({ token: '', ids: r.accounts?.map(a => a.id).join('\n') ?? '', accounts: r.accounts?.map(a => a.id) ?? [], times: r.times ?? 4, back: r.back ?? 3, since: r.since ?? (old ? '' : iso(new Date(new Date().getFullYear(), new Date().getMonth(), 1))), expires_on: r.expires_on ?? '' }), set = v => setF(o => ({ ...o, ...v }))
  const [list, setList] = useState(null), [err, setErr] = useState(''), [busy, setBusy] = useState(''), today = iso(new Date())
  const go = async (what, fn) => { setBusy(what); setErr(''); try { await fn() } catch (e) { setErr(errText(e, 'Không kết nối được, thử lại.')) } finally { setBusy('') } }
  const check = () => go('check', async () => { const x = (await actConnection(r.kind, 'check', { token: f.token, ids: f.ids.split(/[\s,]+/).filter(Boolean) })).data.accounts; setList(x); const ok = x.filter(a => !a.currency || a.currency === 'VND').map(a => a.id); set({ accounts: f.accounts.filter(a => ok.includes(a)).length ? f.accounts.filter(a => ok.includes(a)) : ok.length === 1 ? ok : [] }) })
  const save = () => go('save', async () => { const x = await actConnection(r.kind, 'save', { ...f, since: f.since || null, expires_on: f.expires_on || null }); onSaved(x.data) })
  const pick = (k, l) => <select className="cd-in" value={f[k]} onChange={e => set({ [k]: +e.target.value })}>{l.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select>
  return <Dialog title={`${old ? 'Sửa kết nối' : 'Nối'} ${r.name}`} width={620} keep error={err} busy={!!busy} disabled={!list || !f.accounts.length} submitText="Lưu và bắt đầu lấy" onClose={onClose} onSubmit={save}>
    <div className="cd-note" style={{ display: 'block', marginBottom: 0 }}><b>Các bước chuẩn bị</b><ol style={{ margin: '4px 0 0 18px', listStyle: 'decimal' }}>{r.steps.map(s => <li key={s}>{s}</li>)}</ol></div>
    <Field label={old ? 'Mã truy cập mới' : 'Mã truy cập'} help="Không gửi mã này qua chat hay tin nhắn."><input autoFocus type="password" autoComplete="off" className="cd-in" placeholder={old ? 'Để trống thì giữ mã đang dùng' : 'Dán mã vào đây'} value={f.token} onChange={e => { set({ token: e.target.value }); setList(null) }} /></Field>
    {r.ids && <Field label="Mã tài khoản quảng cáo" help="Xem ở góc trên trình quản lý quảng cáo TikTok. Mỗi dòng một mã."><textarea rows={2} className="cd-in" style={{ height: 'auto' }} value={f.ids} onChange={e => { set({ ids: e.target.value }); setList(null) }} /></Field>}
    <div><button type="button" className="cd-btn" disabled={!!busy || (r.ids && !f.ids.trim()) || (!old && f.token.trim().length < 10)} onClick={check}>{busy === 'check' ? 'Đang kiểm tra…' : 'Kiểm tra kết nối'}</button></div>
    {list && <><div role="status" className="cd-note" style={{ background: '#e8f6ec', color: '#14532d', marginBottom: 0 }}><b>Kết nối được.</b> Chọn {r.what} cần lấy số:</div>
      <div style={{ display: 'grid', gap: 7, maxHeight: 190, overflow: 'auto' }}>{list.map(a => { const bad = a.currency && a.currency !== 'VND'; return <label key={a.id} style={{ display: 'flex', gap: 9, alignItems: 'center', opacity: bad ? .55 : 1 }}><input type="checkbox" disabled={bad} checked={f.accounts.includes(a.id)} onChange={e => set({ accounts: e.target.checked ? [...f.accounts, a.id] : f.accounts.filter(x => x !== a.id) })} /><span>{a.name} <span className="cd-mut cd-sm">{a.id}{a.more && `, ${a.more}`}{bad && `, tính bằng ${a.currency} nên chưa lấy được`}</span></span></label> })}</div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', gap: 14, alignItems: 'start' }}><Field label="Lấy số mỗi ngày">{pick('times', [[1, '1 lần'], [2, '2 lần, cách 12 tiếng'], [4, '4 lần, cách 6 tiếng'], [8, '8 lần, cách 3 tiếng']])}</Field><Field label="Mỗi lần lấy lại số của" help="Nền tảng còn chỉnh số vài ngày trước. Tháng đã chốt thì không đổi.">{pick('back', [[3, '3 ngày gần nhất'], [7, '7 ngày gần nhất'], [28, '28 ngày gần nhất']])}</Field>
        <Field label="Lần đầu lấy từ ngày" help="Lấy nhiều tháng thì lần đầu lâu hơn."><input type="date" className="cd-in" max={today} value={f.since} onChange={e => set({ since: e.target.value })} /></Field><Field label="Mã hết hạn ngày" help="Để trống nếu không hết hạn. Báo trước 7 ngày."><input type="date" className="cd-in" min={today} value={f.expires_on} onChange={e => set({ expires_on: e.target.value })} /></Field></div></>}
  </Dialog>
}
