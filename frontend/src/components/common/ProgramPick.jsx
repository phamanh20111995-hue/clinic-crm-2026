import { useEffect, useMemo, useState } from 'react'
import toast from 'react-hot-toast'
import { getProgramChoices, saveTouch } from '../../api/marketing2'

const NONE = { need: false, first: true, items: [] }

/** Chương trình chọn được theo nguồn khách. need: nguồn này bắt buộc chọn (Cài đặt > Khách và chương trình). */
export function useProgramChoices(source) {
  const [d, setD] = useState(NONE)
  useEffect(() => { let on = true; getProgramChoices().then(r => on && setD(r.data)).catch(() => {}); return () => { on = false } }, [])
  return useMemo(() => { const items = d.items.filter(p => p.sources.includes(source)); return { ...d, items, all: d.items, need: d.need && items.length > 0, origins: (d.origins ?? []).filter(o => o.sources.includes(source)) } }, [d, source])
}

/** Ô chọn + ưu đãi đang chạy để nói đúng với khách. Nguồn không có chương trình thì không hiện. */
export default function ProgramPick({ choices, value, name, onChange, disabled, className, style, labelClass, labelStyle }) {
  const p = choices.all?.find(x => x.id === Number(value)), listed = choices.items.some(x => x.id === Number(value))
  if (!choices.items.length && !value) return null
  return <div>
    <label className={labelClass} style={labelStyle}>Chương trình{choices.need && ' *'}</label>
    <select aria-label="Chương trình" className={className} style={style} disabled={disabled} value={value ?? ''} onChange={e => onChange(e.target.value ? Number(e.target.value) : '')}>
      <option value="">Chưa rõ</option>
      {value && !listed && <option value={value}>{p?.name ?? name ?? 'Chương trình đã ngưng'}</option>}
      {choices.items.map(x => <option key={x.id} value={x.id}>{x.name}{x.ended ? ' (đã kết thúc)' : ''}</option>)}
    </select>
    {p && (p.offer || p.advice) && <p style={{ fontSize: 12, color: '#475569', marginTop: 4, whiteSpace: 'pre-wrap' }}>{p.offer && <>Ưu đãi: <b>{p.offer}</b>{p.condition && `, ${p.condition}`}. </>}{p.advice}</p>}
  </div>
}

/** Khách đến từ mẫu quảng cáo hay bài đăng nào, không bắt buộc. Chọn mẫu thì biết luôn chương trình: onChange(khoá, id chương trình | null). */
export function OriginPick({ choices, program, value, name, onChange, disabled, className, style, labelClass, labelStyle }) {
  const fit = choices.origins?.filter(o => !program || !o.program || o.program === Number(program)) ?? [], ads = fit.filter(o => o.program), posts = fit.filter(o => !o.program)
  if (!fit.length && !value) return null
  const opt = o => <option key={o.key} value={o.key}>{o.name}</option>
  return <div>
    <label className={labelClass} style={labelStyle}>Đến từ bài, mẫu quảng cáo</label>
    <select aria-label="Đến từ bài, mẫu quảng cáo" className={className} style={style} disabled={disabled} value={value ?? ''} onChange={e => onChange(e.target.value, fit.find(o => o.key === e.target.value)?.program ?? null)}>
      <option value="">Chưa rõ</option>
      {value && !fit.some(o => o.key === value) && <option value={value}>{name || 'Bài, mẫu cũ'}</option>}
      {ads.length > 0 && <optgroup label="Mẫu quảng cáo">{ads.map(opt)}</optgroup>}{posts.length > 0 && <optgroup label="Bài đăng">{posts.map(opt)}</optgroup>}
    </select>
  </div>
}

/** Số đã có trong hệ thống: ghi thêm một lần nhắn lại thay vì tạo khách trùng. */
export function TouchAgain({ customer, program, source, choices, onDone }) {
  const [busy, setBusy] = useState(false), p = choices.all?.find(x => x.id === Number(program))
  const go = async () => {
    setBusy(true)
    try { const r = await saveTouch({ customer: customer.id, program: program || null, source }); toast.success(r.data.moved ? `Đã ghi, khách tính cho chương trình ${r.data.program}` : 'Đã ghi lần nhắn này vào hồ sơ khách'); onDone() } catch (e) { toast.error(e.response?.data?.detail ?? 'Chưa ghi được') } finally { setBusy(false) }
  }
  return <div className="col-span-2" style={{ background: '#fdefd9', color: '#78350f', borderRadius: 8, padding: '9px 12px', fontSize: 13 }}>
    Số này đã có: <b>{customer.full_name}</b>, tạo ngày {customer.created_at?.slice(0, 10).split('-').reverse().join('/')}{customer.program_name && `, chương trình ${customer.program_name}`}.{' '}
    {p && customer.program_name && (choices.first ? 'Khách vẫn tính cho chương trình đầu tiên, lần này chỉ ghi vào lịch sử.' : `Khách sẽ chuyển sang ${p.name}.`)}
    <div style={{ marginTop: 7 }}><button type="button" className="btn-primary" disabled={busy} onClick={go}>{busy ? 'Đang ghi…' : 'Ghi lần nhắn này'}</button></div>
  </div>
}
