import { useEffect, useState } from 'react'
import { Btn, Field, Modal, Tag } from '../../../components/khung'

export const LOAI = { leave: 'Nghỉ phép', cancel: 'Xin huỷ nghỉ', shift: 'Đăng ký ca', expense: 'Đề xuất chi', ask: 'Nhờ bộ phận khác', refund: 'Hoàn tiền', session: 'Điều chỉnh buổi', complaint: 'Giảm giá đền bù', plan: 'Kế hoạch Marketing', stock: 'Phiếu kho', count: 'Kiểm kho' }
export const vnd = n => `${Number(n || 0).toLocaleString('vi-VN')}đ`
export const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
export const addDay = (s, n) => { const d = new Date(`${s}T00:00:00`); d.setDate(d.getDate() + n); return iso(d) }
export const monday = s => { const d = new Date(`${s}T00:00:00`); return addDay(s, -((d.getDay() + 6) % 7)) }
export const THU = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7']
export const thu = s => THU[new Date(`${s}T00:00:00`).getDay()]
export const dmy = s => (s ? `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}` : '')
export const day = at => iso(new Date(at))
export const num = n => String(n ?? '').replace('.', ',')

/** Gọi máy chủ sau khi người dùng ngừng gõ. */
export function useLate(fn, deps, ms = 300) {
  const [out, setOut] = useState(null)
  useEffect(() => { let on = true; const t = setTimeout(() => { const p = fn(); if (!p) return setOut(null); p.then(r => on && setOut(r.data)).catch(() => on && setOut(null)) }, ms); return () => { on = false; clearTimeout(t) } }, deps) // eslint-disable-line react-hooks/exhaustive-deps
  return out
}

export const Chain = ({ chain }) => <div className="kh-note"><b>Người duyệt:</b> {!chain ? 'đang xem…' : chain.length ? chain.map(s => s.label).join(' › ') : 'không cần ai duyệt, thông qua luôn'}</div>

/** Các bước duyệt của một đơn; việc nhờ bộ phận khác thì hiện người làm. */
export function Steps({ r }) {
  if (r.type === 'ask') return <span className="kh-mu">{r.worker || (['moi', 'sau'].includes(r.state) ? 'Chưa ai nhận' : '')}</span>
  if (!r.steps?.length) return <span className="kh-mu kc">Không qua duyệt</span>
  const cur = r.steps.some(s => s.state === 'tu_choi') ? -1 : r.steps.findIndex(s => s.state === 'cho')
  return <span className="d-st">{r.steps.map((s, i) => <span key={i} title={s.by || undefined} className={`kh-tag xs ${s.state === 'duyet' ? 'ok' : s.state === 'tu_choi' ? 'rd' : i === cur ? 'wa' : ''}`}>{s.label.replace(/^Trưởng bộ phận \((.*)\)$/, '$1')}</span>)}</span>
}

export const Notes = ({ list }) => list?.length > 0 && <div className="kh-note wa">{list.map(n => <div key={n}>{n}</div>)}</div>

/** Hỏi lại trước khi làm; label có thì bắt nhập lý do. */
export function Hoi({ title, text, label, need = true, submitText, danger, onSubmit, onClose }) {
  const [why, setWhy] = useState('')
  return <Modal title={title} submitText={submitText} danger={danger} ready={!label || !need || !!why.trim()} onClose={onClose} onSubmit={() => onSubmit(why.trim())}>
    {text && <div>{text}</div>}{label && <Field label={label} need={need}><textarea autoFocus rows={3} maxLength={300} className="kh-in" value={why} onChange={e => setWhy(e.target.value)} /></Field>}
  </Modal>
}

export function ChiTiet({ r, buttons, onClose }) {
  const [text, tone] = r.status
  return <Modal title={`${r.code}, ${LOAI[r.type].toLowerCase()}`} onClose={onClose} extra={<span className="kh-fx" style={{ marginRight: 'auto' }}>{buttons.map(([l, fn, k]) => <Btn key={l} p={k === 'p'} d={k === 'd'} onClick={fn}>{l}</Btn>)}</span>}>
    <div className="kh-fx"><Tag tone={tone}>{text}</Tag>{r.urgent && <Tag tone="rd">Gấp</Tag>}</div>
    <div className="d-kv">{[['Người gửi', [r.by, r.by_dept, `gửi ${dmy(day(r.at))}`].filter(Boolean).join(', ')], ['Nội dung', r.title], r.qty && r.type !== 'ask' && [r.type === 'expense' || r.type === 'refund' || r.type === 'complaint' ? 'Số tiền' : 'Số lượng', r.qty], r.clinic && ['Cơ sở', r.clinic], ...(r.info ?? [])]
      .filter(Boolean).flatMap(([a, b]) => [<span key={`${a}a`}>{a}</span>, <span key={`${a}b`}>{b}</span>])}</div>
    {r.docs?.length > 0 && <div className="kh-fx"><span className="kh-mu">Đính kèm</span>{r.docs.map(d => <a key={d.url} className="kh-tag vi" href={d.url} target="_blank" rel="noreferrer">{d.name}</a>)}</div>}
    {r.reject && <div className="kh-note wa"><b>Lý do từ chối:</b> {r.reject}</div>}
    <Notes list={r.notes} />
    {r.steps?.length > 0 && <div className="kh-stk"><b>Các bước duyệt</b>{r.steps.map((s, i) => <div className="kh-fx" key={i}><Tag plain tone={s.state === 'duyet' ? 'ok' : s.state === 'tu_choi' ? 'rd' : 'wa'}>{s.state === 'duyet' ? 'Đã duyệt' : s.state === 'tu_choi' ? 'Từ chối' : 'Chờ'}</Tag>{s.label}{s.by && `, ${s.by}`}<span className="kh-mu">{s.at ? dmy(day(s.at)) : ''}{s.note ? `, ${s.note}` : ''}</span></div>)}</div>}
  </Modal>
}
