import { useEffect, useRef, useState } from 'react'
import { FUTURE, PAST, isDay, monthRange, quarterRange, yearRange } from '../../utils/timeRange'
import './time-filter.css'

/** Hộp chọn thả xuống: neo theo màn hình nên không bị khung cuộn cắt, bấm ra ngoài hoặc Esc thì đóng. */
function Popup({ label, button, disabledStep, onStep, wide, children }) {
  const [at, setAt] = useState(null)
  const box = useRef(null)
  const toggle = () => {
    if (at) return setAt(null)
    const r = box.current.getBoundingClientRect(), w = wide ? 492 : 300, h = wide ? 470 : 230
    setAt({ left: Math.max(8, Math.min(r.left, window.innerWidth - w - 8)), top: Math.max(8, Math.min(r.bottom + 6, window.innerHeight - h - 8)) })
  }
  useEffect(() => {
    if (!at) return
    const out = e => { if (!box.current?.contains(e.target)) setAt(null) }
    const esc = e => { if (e.key === 'Escape') setAt(null) }
    const close = () => setAt(null)
    document.addEventListener('mousedown', out); document.addEventListener('keydown', esc); window.addEventListener('resize', close)
    return () => { document.removeEventListener('mousedown', out); document.removeEventListener('keydown', esc); window.removeEventListener('resize', close) }
  }, [at])
  return (
    <div className="tf" ref={box}>
      <div className="tf-bar">
        <button type="button" aria-label="Kỳ trước" disabled={disabledStep?.[0]} onClick={() => onStep(-1)}>‹</button>
        <button type="button" className="tf-main" aria-expanded={!!at} aria-label={label} onClick={toggle}>{button}</button>
        <button type="button" aria-label="Kỳ sau" disabled={disabledStep?.[1]} onClick={() => onStep(1)}>›</button>
      </div>
      {at && <div className={wide ? 'tf-pop' : 'tf-pop s'} role="dialog" aria-label={label} style={at}>{children(() => setAt(null))}</div>}
    </div>
  )
}

const YearRow = ({ year, setYear, children }) => (
  <div className="tf-year">
    <button type="button" aria-label="Lùi một năm" onClick={() => setYear(year - 1)}>‹</button><b>Năm {year}</b>
    <button type="button" aria-label="Tới một năm" onClick={() => setYear(year + 1)}>›</button>{children}
  </div>
)

function Panel({ t, future, done }) {
  const [year, setYear] = useState(+(t.b || t.now).slice(0, 4))
  const [from, setFrom] = useState(t.a), [to, setTo] = useState(t.b)
  const on = r => (r.join() === t.range.join() ? 'on' : '')
  const pick = r => { t.setRange(r); done() }
  const quick = ([k, l]) => <button type="button" key={k} className={t.name === l ? 'on' : ''} onClick={() => { t.setPick(k); done() }}>{l}</button>
  const ready = isDay(from) && isDay(to), wrong = ready && from > to
  return <>
    <div className="tf-quick">{PAST.map(quick)}{future && <><i />{FUTURE.map(quick)}</>}</div>
    <div className="tf-side">
      <YearRow year={year} setYear={setYear}><button type="button" className={`tf-all ${on(yearRange(year))}`} onClick={() => pick(yearRange(year))}>Cả năm</button></YearRow>
      <div className="tf-grid">{Array.from({ length: 12 }, (_, i) => <button type="button" key={i} className={on(monthRange(year, i + 1))} onClick={() => pick(monthRange(year, i + 1))}>Tháng {i + 1}</button>)}</div>
      <div className="tf-grid">{[1, 2, 3, 4].map(q => <button type="button" key={q} className={on(quarterRange(year, q))} onClick={() => pick(quarterRange(year, q))}>Quý {q}</button>)}</div>
      <form className="tf-days" onSubmit={e => { e.preventDefault(); if (ready && !wrong) pick([from, to]) }}>
        <label>Từ ngày<input type="date" value={from} onChange={e => setFrom(e.target.value)} /></label>
        <label>Đến ngày<input type="date" value={to} onChange={e => setTo(e.target.value)} /></label>
        <button type="submit" disabled={!ready || wrong}>Xem</button>
      </form>
      {wrong && <small className="tf-bad">Từ ngày phải trước đến ngày.</small>}
    </div>
  </>
}

/**
 * Bộ lọc thời gian dùng chung cho mọi màn làm việc. t lấy từ useTimeRange.
 * future: có mục ngày mai, tuần sau. compare: có ô so với kỳ trước. todayButton: nút về hôm nay. searching: đang tìm theo tên nên bỏ qua khoảng.
 */
export default function TimeFilter({ t, future, compare, todayButton, searching }) {
  return (
    <div className="tf-wrap">
      <Popup wide label="Chọn thời gian" onStep={t.step} disabledStep={[t.all, t.all]} button={<><b>{t.name}</b><span>{t.text}</span></>}>
        {done => <Panel t={t} future={future} done={done} />}
      </Popup>
      {todayButton && t.range.join() !== [t.now, t.now].join() && <button type="button" className="tf-today" onClick={() => t.setPick('today')}>Hôm nay</button>}
      {t.bases.length > 1 && <label className="tf-opt">Tính theo<select value={t.base} onChange={e => t.setBase(e.target.value)}>{t.bases.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>}
      {compare && !t.all && <label className="tf-opt"><input type="checkbox" checked={t.cmp} onChange={e => t.setCmp(e.target.checked)} />So với kỳ trước</label>}
      {searching && !t.all && <span className="tf-note">Đang tìm trong mọi thời gian</span>}
    </div>
  )
}

/** Kỳ tháng, dùng cho màn chốt số theo tháng: KPI, lương, chấm công. */
export function MonthFilter({ year, month, onChange }) {
  const step = n => { const d = new Date(year, month - 1 + n, 1); onChange(d.getFullYear(), d.getMonth() + 1) }
  return (
    <Popup label="Chọn kỳ tháng" onStep={step} button={<b>Kỳ tháng {month}/{year}</b>}>
      {done => <MonthPanel year={year} month={month} pick={(y, m) => { onChange(y, m); done() }} />}
    </Popup>
  )
}
function MonthPanel({ year, month, pick }) {
  const [y, setY] = useState(year)
  return <div className="tf-side"><YearRow year={y} setYear={setY} />
    <div className="tf-grid">{Array.from({ length: 12 }, (_, i) => <button type="button" key={i} className={y === year && i + 1 === month ? 'on' : ''} onClick={() => pick(y, i + 1)}>Tháng {i + 1}</button>)}</div></div>
}

/** Việc đang chờ nằm ngoài khoảng: nhắc để bộ lọc không giấu mất. */
export function OutsideNote({ n, what, onShow }) {
  return n > 0 ? <div className="tf-out">Còn <b>{n} {what}</b> nằm ngoài khoảng này. <button type="button" onClick={onShow}>Xem</button></div> : null
}

/** Mức tăng giảm so với kỳ trước. */
export function Compare({ t, now, prev, fmt = n => Number(n).toLocaleString('vi-VN') }) {
  if (!t.prevText || prev == null) return null
  const pct = prev ? Math.round((now / prev - 1) * 100) : null
  return <div className="tf-cmp" title={`Kỳ trước: ${t.prevText}`} style={{ color: pct === null ? '#64748b' : pct >= 0 ? '#15803d' : '#b91c1c' }}>
    {pct === null ? 'Kỳ trước chưa có' : `${pct >= 0 ? '+' : '−'}${Math.abs(pct)}% so với ${fmt(prev)}`}</div>
}
