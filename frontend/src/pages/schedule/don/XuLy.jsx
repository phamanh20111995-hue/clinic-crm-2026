import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { actAsk, answer, askWorkers, getDone, getTodo } from '../../../api/don'
import { payExpense, uploadExpenseDoc } from '../../../api/expenses'
import { Body, Btn, Empty, Failed, Field, Loading, Modal, Seg, Tag, dm, showErr, useUrlState } from '../../../components/khung'
import TimeFilter from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import useAuthStore from '../../../store/authStore'
import { ChiTiet, Hoi, LOAI, Steps, day, iso } from './chung'
import './don.css'

export function GhiChi({ r, onClose, onDone }) {
  const [f, setF] = useState({ paid_method: r.form?.payment_method === 'cash' || r.info.some(([a, b]) => a === 'Hình thức' && b === 'Tiền mặt') ? 'cash' : 'transfer', paid_at: iso(new Date()), note: '' }), [files, setFiles] = useState([]), set = v => setF({ ...f, ...v })
  const save = async () => {
    const urls = []
    for (const x of files) { const d = new FormData(); d.append('file', x); urls.push((await uploadExpenseDoc(d)).data.url) }
    await payExpense(r.id, { ...f, chung_tu: urls }); toast.success('Đã ghi chi'); onDone()
  }
  return <Modal title={`Ghi chi ${r.code}`} submitText="Xác nhận đã chi" ready={!!f.paid_at} onClose={onClose} onSubmit={save}>
    <div>{r.title}, <b>{r.qty}</b></div>
    <div className="d-g2"><Field label="Hình thức chi thực tế"><select className="kh-in" value={f.paid_method} onChange={e => set({ paid_method: e.target.value })}><option value="cash">Tiền mặt</option><option value="transfer">Chuyển khoản</option></select></Field>
      <Field label="Ngày chi"><input type="date" className="kh-in" value={f.paid_at} onChange={e => set({ paid_at: e.target.value })} /></Field></div>
    <div className="kh-f"><span>Chứng từ chi</span><div className="kh-fx"><label className="kh-btn">Tải ảnh, tệp<input type="file" multiple hidden aria-label="Tải chứng từ" onChange={e => { setFiles([...files, ...e.target.files]); e.target.value = '' }} /></label>{files.map((x, i) => <span className="kh-tag" key={i}>{x.name}<button type="button" className="d-bo" aria-label={`Bỏ ${x.name}`} onClick={() => setFiles(files.filter(y => y !== x))}>✕</button></span>)}</div></div>
    <Field label="Ghi chú"><input className="kh-in" value={f.note} onChange={e => set({ note: e.target.value })} /></Field>
    <div className="kh-note">Ghi xong phiếu sang Đã chi, vào sổ quỹ nếu là tiền mặt và báo người đề xuất.</div>
  </Modal>
}

function Nhan({ r, onClose, onDone }) {
  const me = useAuthStore(s => s.user?.id), [people, setPeople] = useState(null), [who, setWho] = useState(r.worker_id ?? me), [promise, setPromise] = useState(r.need_by)
  useEffect(() => { askWorkers(r.id).then(x => { setPeople(x.data); setWho(w => (x.data.some(u => u.id === w) ? w : x.data[0]?.id)) }).catch(e => { showErr(e); onClose() }) }, [r.id]) // eslint-disable-line react-hooks/exhaustive-deps
  return <Modal title={`${r.state === 'moi' ? 'Nhận việc' : 'Đổi người làm'} ${r.code}`} submitText={r.state === 'moi' ? 'Nhận' : 'Lưu'} ready={!!(people && who && promise)} onClose={onClose} onSubmit={async () => { await actAsk(r.id, { action: 'take', worker: who, promise }); toast.success(r.state === 'moi' ? 'Đã nhận, báo người nhờ' : 'Đã đổi người làm'); onDone() }}>
    <div><b>{r.title}</b><div className="kh-mu">{r.by} nhờ, cần trước {dm(r.need_by)}</div><div style={{ whiteSpace: 'pre-wrap', marginTop: 6 }}>{r.info.find(x => x[0] === 'Mô tả')?.[1]}</div></div>
    <div className="d-g2"><Field label="Giao cho"><select className="kh-in" value={who ?? ''} onChange={e => setWho(Number(e.target.value))}>{(people ?? []).map(u => <option key={u.id} value={u.id}>{u.name}{u.id === me ? ' (tôi)' : ''}</option>)}</select></Field>
      <Field label="Hẹn xong ngày"><input type="date" className="kh-in" value={promise} onChange={e => setPromise(e.target.value)} /></Field></div>
  </Modal>
}

/** Đơn cần duyệt, khoản cần chi, việc bộ phận khác nhờ, và những gì mình đã xử lý. */
export default function XuLy({ stamp, onChanged }) {
  const [f, set] = useUrlState({ dv: '', don: '' }), t = useTimeRange('don-xong', { def: 'mo' }), { from, to } = t.params, navigate = useNavigate()
  const [d, setD] = useState(null), [done, setDone] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null), [on, setOn] = useState(() => new Set()), [busy, setBusy] = useState(false)
  const opts = d ? [d.can_approve && ['can', `Cần duyệt ${d.approve.length}`], d.can_pay && ['chi', `Cần chi ${d.pay.length}`], d.can_take && ['nho', `Việc được nhờ ${d.asks.length}`], ['roi', 'Đã xử lý']].filter(Boolean) : []
  const view = opts.some(o => o[0] === f.dv) ? f.dv : opts[0]?.[0] ?? '', loadTodo = useCallback(() => getTodo().then(r => { setD(r.data); setFailed(false) }).catch(() => setFailed(true)), [])
  const loadDone = useCallback(() => getDone({ from, to }).then(r => setDone(r.data)).catch(showErr), [from, to])
  useEffect(() => { loadTodo() }, [loadTodo, stamp]); useEffect(() => { if (view === 'roi') loadDone() }, [view, loadDone, stamp])
  const refresh = msg => { if (msg) toast.success(msg); setOn(new Set()); loadTodo(); if (view === 'roi') loadDone(); onChanged?.() }
  const ok = async r => { if (busy) return; setBusy(true); try { await answer(r, 'approve'); refresh('Đã duyệt') } catch (e) { showErr(e); loadTodo() } finally { setBusy(false) } }
  const no = r => setAsk({ title: `Từ chối ${r.code}`, text: `${r.by}: ${r.title}`, label: 'Lý do', submitText: 'Từ chối', danger: true, onSubmit: v => answer(r, 'reject', v).then(() => refresh('Đã từ chối, báo người gửi')) })
  const fin = r => setAsk({ title: `Làm xong ${r.code}`, text: r.title, label: 'Kết quả, ghi chú', need: false, submitText: 'Xong', onSubmit: v => actAsk(r.id, { action: 'done', result: v }).then(() => refresh('Đã xong, báo người nhờ')) })
  const many = async () => {
    setBusy(true); let n = 0
    for (const r of rows.filter(x => on.has(x.key))) { try { await answer(r, 'approve'); n += 1 } catch (e) { showErr(e) } }
    setBusy(false); refresh(n ? `Đã duyệt ${n} đơn` : '')
  }
  const rows = !d ? [] : view === 'can' ? d.approve : view === 'chi' ? d.pay : view === 'nho' ? d.asks : done ?? [], open = rows.find(r => r.key === f.don), flip = k => setOn(s => { const n = new Set(s); if (!n.delete(k)) n.add(k); return n })
  const go = r => navigate(r.link)
  const acts = r => [r.link && [r.type === 'ask' ? 'Nhận, tạo việc' : r.type === 'expense' ? 'Mở Kế toán' : 'Mở để duyệt', () => go(r), 'p'], r.acts.includes('approve') && ['Duyệt', () => ok(r), 'p'], r.acts.includes('take') && ['Nhận việc', () => setAsk({ take: r }), 'p'], r.acts.includes('pay') && ['Ghi chi', () => setAsk({ pay: r }), 'p'],
    r.acts.includes('done') && ['Làm xong', () => fin(r), 'p'], r.acts.includes('give') && ['Đổi người', () => setAsk({ take: r })], r.acts.includes('reject') && ['Từ chối', () => no(r)]].filter(Boolean)
  if (failed && !d) return <Body><Failed onRetry={loadTodo} /></Body>
  if (!d) return <Body><Loading /></Body>
  return <Body>
    <div className="kh-fx"><Seg label="Xem" value={view} onChange={dv => { setOn(new Set()); set({ dv }) }} options={opts} />{view === 'roi' && <TimeFilter t={t} />}{on.size > 0 && <span className="kh-r"><Btn p disabled={busy} onClick={many}>Duyệt {on.size} đơn đã chọn</Btn></span>}</div>
    {view === 'roi' && !done ? <Loading /> : <div className="kh-lst kh-fill"><div className="kh-tw"><table className="d-the">
      <thead><tr>{view === 'can' && <th aria-label="Chọn" />}<th>Mã</th><th>Người gửi</th><th>Loại</th><th>Nội dung</th><th className="n">{view === 'nho' ? 'Hạn' : 'Số lượng, số tiền'}</th><th>{view === 'can' || view === 'chi' ? 'Cần lưu ý' : view === 'nho' ? 'Người làm' : 'Người duyệt, người làm'}</th><th className="act" aria-label="Thao tác" /></tr></thead>
      <tbody>{rows.map(r => <tr key={r.key}>{view === 'can' && <td>{r.bulk && <input type="checkbox" aria-label={`Chọn ${r.code}`} checked={on.has(r.key)} onChange={() => flip(r.key)} />}</td>}
        <td><button type="button" className="kh-lnk" style={{ whiteSpace: 'nowrap' }} onClick={() => set({ don: r.key })}>{r.code}</button><div className="kh-mu kh-sm">{dm(day(r.at))}</div></td><td><b>{r.by}</b><div className="kh-mu kh-sm">{[r.by_dept, r.clinic].filter(Boolean).join(', ')}</div></td>
        <td><b>{LOAI[r.type]}</b>{r.sub && <div className="kh-mu kh-sm">{r.sub}</div>}</td><td style={{ minWidth: 180 }}>{r.title} {r.urgent && <Tag tone="rd">Gấp</Tag>}</td><td className="n">{r.qty}</td>
        <td style={{ maxWidth: 300 }}>{view === 'roi' ? <Steps r={r} /> : view === 'nho' ? <Steps r={r} /> : <>{!r.turn && view === 'can' && <div className="kh-mu kh-sm">Đang chờ {r.waiting}, bạn duyệt thay được</div>}{r.notes?.map(n => <div key={n} className={`kh-sm ${n.startsWith('Trong ngân sách') ? 'kh-mu' : 'kh-warn'}`}>{n}</div>)}{r.turn && !r.notes?.length && <span className="kh-mu kc">Không có</span>}</>}</td>
        <td className="act">{view === 'roi' ? <Tag tone={r.status[1]}>{r.status[0]}</Tag> : acts(r).map(([l, fn, k]) => <Btn key={l} s p={k === 'p'} disabled={busy} style={{ marginLeft: 4 }} onClick={fn}>{l}</Btn>)}</td></tr>)}</tbody></table>
      {!rows.length && <Empty title={view === 'roi' ? 'Chưa xử lý đơn nào trong khoảng này' : view === 'nho' ? 'Không có việc nào đang được nhờ' : 'Không còn đơn nào chờ bạn'} />}</div>
      {view === 'can' && rows.some(r => r.bulk) && <div className="kh-pag kh-mu kh-sm">Chọn nhiều đơn để duyệt một lần chỉ dùng cho nghỉ phép và ca. Khoản tiền phải duyệt từng phiếu.</div>}</div>}
    {open && <ChiTiet r={open} onClose={() => set({ don: '' })} buttons={view === 'roi' ? [] : acts(open).map(([l, fn, k]) => [l, () => { if (!open.link || l === 'Từ chối') set({ don: '' }); fn() }, l === 'Từ chối' ? 'd' : k])} />}
    {ask?.take ? <Nhan r={ask.take} onClose={() => setAsk(null)} onDone={() => refresh()} /> : ask?.pay ? <GhiChi r={ask.pay} onClose={() => setAsk(null)} onDone={() => refresh()} /> : ask && <Hoi {...ask} onClose={() => setAsk(null)} />}
  </Body>
}
