/* Các khối hiển thị của Tổng quan và Báo cáo. Máy chủ trả sẵn khối (bảng, thanh, đường, bảng màu...), ở đây chỉ vẽ. */
import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Btn, Card, Kpis, Tag } from '../../components/khung'
import OrderNo from '../../components/orders/OrderNo'
import { toExcel } from '../../utils/toExcel'
import './baocao.css'

/** {rows(mã): mở dòng gốc, nguoi(bp, id): mở một người, bp(mã): mở bộ phận, sang(mục)} */
export const Mo = createContext({})
const p2 = n => String(n).padStart(2, '0'), so = n => Number(n).toLocaleString('vi-VN', { maximumFractionDigits: 1 })
const gio = d => `${p2(d.getHours())}:${p2(d.getMinutes())}`, ngay = d => `${p2(d.getDate())}/${p2(d.getMonth() + 1)}`
export const phut = n => (n >= 120 ? `${so(Math.round(n / 6) / 10)} giờ` : `${so(n)} phút`)
/** Chữ của một giá trị theo kiểu. Trống thì gạch ngang. */
export function chu(v, fmt) {
  if (v === null || v === undefined || v === '') return '—'
  if (fmt === 't') return String(v)
  if (fmt === 'D') { const d = new Date(`${String(v).slice(0, 10)}T00:00:00`); return `${ngay(d)}/${d.getFullYear()}` }
  if (fmt === 'T') { if (String(v).length === 10) return chu(v, 'D'); const d = new Date(v); return `${gio(d)} ${ngay(d)}` }
  if (fmt === 'H') return gio(new Date(v))
  if (typeof v !== 'number') return String(v)
  return fmt === 'd' || fmt === 'g' ? `${so(Math.round(v))}đ` : fmt === 'p' ? `${so(v)}%` : fmt === 'm' ? phut(v) : fmt === 'c' ? `${v > 0 ? '+' : ''}${so(v)}%` : so(v)
}
const gon = (v, fmt) => (fmt !== 'd' && fmt !== 'g' ? chu(v, fmt) : Math.abs(v) >= 1e9 ? `${so(v / 1e9)} tỷ` : Math.abs(v) >= 1e6 ? `${so(v / 1e6)} tr` : Math.abs(v) >= 1e3 ? `${so(v / 1e3)}k` : so(v))

/* ---- ô số ---- */
export function Tang({ now, prev, low, fmt, ten = 'kỳ trước' }) {
  if (prev == null || now == null) return null
  if (fmt === 'p') { const d = Math.round((now - prev) * 10) / 10; return <span className={!d ? '' : (d > 0) !== !!low ? 'bc-up' : 'bc-dn'} title={`${ten}: ${chu(prev, fmt)}`}>{d > 0 ? '▲' : d < 0 ? '▼' : '='} {so(Math.abs(d))} điểm</span> }
  if (!prev) return now ? <span>{ten} chưa có</span> : null
  const p = Math.round((now - prev) / Math.abs(prev) * 100)
  return <span title={`${ten}: ${chu(prev, fmt)}`}><span className={!p ? '' : (p > 0) !== !!low ? 'bc-up' : 'bc-dn'}>{p > 0 ? '▲' : p < 0 ? '▼' : '='} {Math.abs(p)}%</span> so {ten}</span>
}
export function OSo({ items, ten }) {
  const mo = useContext(Mo)
  return items.length ? <div className={`bc-o n${{ 7: 4, 8: 4, 9: 5, 10: 5, 11: 6, 12: 6 }[items.length] ?? 0}`}><Kpis items={items.map(x => ({ label: x.label, value: chu(x.value, x.fmt), tone: x.tone === 'rd' || x.tone === 'wa' || x.tone === 'ok' || x.tone === 'bl' ? x.tone : '', onClick: x.more && mo.rows ? () => mo.rows(x.key) : undefined,
    sub: <>{x.key === 'nay' ? <Tang now={x.value} prev={x.prev} ten="hôm qua cùng giờ" fmt={x.fmt} /> : x.prev != null && <Tang now={x.value} prev={x.prev} low={x.low} fmt={x.fmt} ten={ten} />}{x.goal ? <span className="bc-sub">mục tiêu {chu(x.goal, x.fmt)}</span> : x.sub && x.key !== 'nay' && <span className="bc-sub">{x.sub}</span>}</> }))} /></div> : null
}

/* ---- biểu đồ ---- */
function useRong() {
  const ref = useRef(null), [w, setW] = useState(0)
  useEffect(() => { const o = new ResizeObserver(([e]) => setW(Math.round(e.contentRect.width))); o.observe(ref.current); return () => o.disconnect() }, [])
  return [ref, w]
}
const MAU = { '': '#6d28d9', cu: '#8b96aa', 2: '#0d9488', 3: '#d97706' }
function buoc(max, nguyen) { const p = 10 ** Math.floor(Math.log10(max / 4)), q = max / 4 / p, s = (q > 5 ? 10 : q > 2.5 ? 5 : q > 2 ? 2.5 : q > 1 ? 2 : 1) * p; return nguyen ? Math.max(1, Math.ceil(s)) : s }
function Duong({ c }) {
  const [ref, w] = useRong(), [at, setAt] = useState(null), H = 220, L = 52, R = 12, T = 10, B = 26, n = c.xs.length
  const max = Math.max(...c.series.flatMap(s => s.values.map(v => v ?? 0)), c.fmt === 'p' ? 1 : 1), st = buoc(max, c.fmt === 'n'), top = Math.max(st, Math.ceil(max / st) * st), low = Math.min(0, ...c.series.flatMap(s => s.values.map(v => v ?? 0)))
  const day = low < 0 ? -Math.ceil(-low / st) * st : 0, X = i => L + (w - L - R) * (n < 2 ? .5 : i / (n - 1)), Y = v => T + (H - T - B) * (1 - (v - day) / (top - day)), vach = [], nhan = Math.max(1, Math.ceil(n / Math.max(2, Math.floor((w - L) / 62))))
  for (let v = day; v <= top + st / 1e6; v += st) vach.push(v)
  const doan = vs => { const out = []; let cur = []; vs.forEach((v, i) => { if (v == null) { if (cur.length) out.push(cur); cur = [] } else cur.push(i) }); if (cur.length) out.push(cur); return out }
  const di = e => { const r = e.currentTarget.getBoundingClientRect(), x = e.clientX - r.left; setAt(Math.max(0, Math.min(n - 1, Math.round((x - L) / ((w - L - R) / Math.max(1, n - 1)))))) }
  const phim = e => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (d) { e.preventDefault(); setAt(i => Math.max(0, Math.min(n - 1, (i ?? (d > 0 ? -1 : n)) + d))) } }
  return <>
    {c.series.length > 1 && <div className="bc-lg">{c.series.map(s => <span key={s.name}><i style={{ background: MAU[s.kind] }} className={s.kind === 'cu' ? 'cu' : ''} />{s.name}</span>)}</div>}
    <div ref={ref} className="bc-ch" onPointerMove={di} onPointerLeave={() => setAt(null)} onKeyDown={phim} onBlur={() => setAt(null)} tabIndex={0} role="group" aria-label={`Biểu đồ ${c.title}. Dùng phím mũi tên để xem từng điểm.`}>
      {w > 0 && <svg width={w} height={H} aria-hidden="true">
        {vach.map(v => <g key={v}><line x1={L} x2={w - R} y1={Y(v)} y2={Y(v)} stroke={v === 0 ? '#cfd6e4' : '#e9ecf3'} /><text x={L - 8} y={Y(v) + 4} textAnchor="end">{v ? gon(v, c.fmt) : '0'}</text></g>)}
        {c.xs.map((x, i) => i % nhan === 0 && <text key={i} x={X(i)} y={H - 6} textAnchor={i === n - 1 ? 'end' : 'middle'}>{x}</text>)}
        {at != null && <line x1={X(at)} x2={X(at)} y1={T} y2={H - B} stroke="#94a0b8" />}
        {[...c.series].reverse().map(s => doan(s.values).map((d, k) => (d.length === 1 ? <circle key={s.name + k} cx={X(d[0])} cy={Y(s.values[d[0]])} r={3} fill={MAU[s.kind]} /> : <polyline key={s.name + k} fill="none" stroke={MAU[s.kind]} strokeWidth="2" strokeLinejoin="round" strokeDasharray={s.kind === 'cu' ? '5 4' : undefined} points={d.map(i => `${X(i)},${Y(s.values[i])}`).join(' ')} />)))}
        {at != null && c.series.map(s => s.values[at] != null && <circle key={s.name} cx={X(at)} cy={Y(s.values[at])} r={4} fill={MAU[s.kind]} stroke="#fff" strokeWidth="2" />)}
      </svg>}
      {at != null && <div className="bc-tp" role="status" style={X(at) > w / 2 ? { right: w - X(at) + 12 } : { left: X(at) + 12 }}><b>{c.xs[at]}</b>{c.series.map(s => <div key={s.name}>{s.name}: <b>{chu(s.values[at], c.fmt)}</b></div>)}</div>}
    </div></>
}
function Thanh({ c }) {
  const max = Math.max(...c.rows.map(r => Math.abs(r.value ?? 0)), 1)
  return <div className="bc-br">{c.rows.map(r => <div key={r.label} title={`${r.label}: ${chu(r.value, c.fmt)}`}><span className={r.label === c.me ? 'me' : ''}>{r.label}</span><span className="b">{r.value != null && <i style={{ width: `${Math.max(0, r.value) / max * 100}%` }} />}</span><b>{chu(r.value, c.fmt)}{r.sub && <small>{r.sub}</small>}</b></div>)}
    {c.goal ? <p className="kh-mu">Mục tiêu: {chu(c.goal, c.fmt)}</p> : null}</div>
}
function Nhiet({ c }) {
  const so_ = c.rows.flatMap(r => r.values.slice(c.plain ? 1 : 0).filter(x => x != null)), max = Math.max(...so_, 1)
  return <div className="bc-cuon"><table className="bc-ht"><thead><tr><th />{c.cols.map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{c.rows.map(r => <tr key={r.label}><th>{r.label}</th>{r.values.map((v, i) => {
    if (c.plain && !i) return <td key={i}>{chu(v, 'n')}</td>
    const p = v == null ? 0 : Math.max(0, v) / max
    return <td key={i} title={`${r.label}, ${c.cols[i]}: ${v == null ? 'chưa có' : chu(v, c.fmt)}`} className={v == null ? 'tr' : ''} style={v == null ? undefined : { background: `color-mix(in srgb, #6d28d9 ${Math.round(p * 72)}%, #f4f1fb)`, color: p > .8 ? '#fff' : '#17213a' }}>{v == null ? '' : c.fmt === 'd' ? gon(v, 'd') : chu(v, c.fmt)}</td>
  })}</tr>)}</tbody></table></div>
}

/* ---- bảng ---- */
function O({ x, fmt }) {
  const mo = useContext(Mo), nav = useNavigate()
  if (x === null || typeof x !== 'object') return chu(x, fmt)
  const t = chu(x.v, x.fmt ?? fmt)
  if (x.kh) return <button type="button" className="kh-lnk" onClick={() => nav(`/customers/${x.kh}?from=${mo.tu ?? 'baocao'}`)}>{t}</button>
  if (x.don) return <OrderNo id={x.don} no={t} />
  if (x.ng && mo.nguoi) return <button type="button" className="kh-lnk" onClick={() => mo.nguoi(x.bp, x.ng)}>{t}</button>
  if (x.bp && !x.ng && mo.bp) return <button type="button" className="kh-lnk" onClick={() => mo.bp(x.bp)}>{t}</button>
  if (x.rows && mo.rows) return <button type="button" className="kh-lnk" onClick={() => mo.rows(x.rows)}>{t}</button>
  if (x.go) return <button type="button" className="kh-lnk" onClick={() => nav(x.go)}>{t}</button>
  if (x.fmt === 'c' && x.v != null) return <span className={!x.v ? '' : (x.v > 0) !== !!x.low ? 'bc-up' : 'bc-dn'}>{t}</span>
  if (x.tone && typeof x.v === 'string') return <Tag tone={x.tone} plain>{t}</Tag>
  return x.b || x.tone ? <b className={{ ok: 'bc-up', rd: 'bc-dn' }[x.tone] ?? ''}>{t}</b> : t
}
const phai = f => !['t', 'D', 'T', 'H'].includes(f)
export function BangNho({ c }) {
  const [het, setHet] = useState(false), rows = het ? c.rows : c.rows.slice(0, 50)
  if (!c.rows.length) return <p className="kh-mu">{c.empty ?? 'Chưa có số liệu.'}</p>
  return <><div className="bc-cuon"><table className="bc-tb"><thead><tr>{c.cols.map((h, i) => <th key={i} className={i && phai(h.fmt) ? 'n' : ''}>{h.label}</th>)}</tr></thead>
    <tbody>{rows.map((r, i) => <tr key={i}>{r.map((x, k) => <td key={k} className={k && phai(c.cols[k].fmt) ? 'n' : ''}><O x={x} fmt={c.cols[k].fmt} /></td>)}</tr>)}</tbody></table></div>
    {c.rows.length > 50 && !het && <Btn s onClick={() => setHet(true)}>Hiện cả {so(c.rows.length)} dòng</Btn>}</>
}

/* ---- các khối khác ---- */
function MucTieu({ c }) {
  const mo = useContext(Mo)
  if (!c.goal) return <p className="kh-mu">{c.whole ? 'Chưa đặt mục tiêu cho tháng này.' : 'Mục tiêu đặt theo tháng. Chọn khoảng tròn tháng để xem.'}{mo.datMucTieu && c.whole && <> <button type="button" className="kh-lnk" onClick={mo.datMucTieu}>Đặt mục tiêu</button></>}</p>
  const p = Math.round(c.value / c.goal * 100), thieu = c.goal - c.value
  return <><div className="kh-fx"><b className="bc-to">{p}%</b><span className="kh-mu">thu {chu(c.value, 'd')} trên {chu(c.goal, 'd')}</span></div><div className="bc-tt" role="progressbar" aria-valuenow={p} aria-valuemin={0} aria-valuemax={100} aria-label={c.title}><i style={{ width: `${Math.max(0, Math.min(100, p))}%` }} /></div>
    <p className="kh-mu">{thieu <= 0 ? `Vượt ${chu(-thieu, 'd')}.` : `Còn thiếu ${chu(thieu, 'd')}${c.left > 0 ? `, mỗi ngày cần ${chu(Math.ceil(thieu / (c.left + 1)), 'd')} trong ${c.left + 1} ngày còn lại` : ''}.`}</p></>
}
function ChuY({ c }) {
  const mo = useContext(Mo)
  return c.rows.length ? <ul className="bc-cy">{c.rows.map((r, i) => <li key={i}><Tag tone={r.tone}>{r.tag}</Tag><span>{r.text}. {r.go && mo.sang && <button type="button" className="kh-lnk" onClick={() => mo.sang(r.go)}>Xem</button>}</span></li>)}</ul> : <p className="kh-mu">Không có gì vượt mức đặt trong Cài đặt.</p>
}
function Pheu({ c }) {
  const max = Math.max(...c.rows.map(r => r.value), 1)
  return <div className="bc-ph">{c.rows.map((r, i) => <div key={r.label}><span>{r.label}</span><span className="b"><i style={{ width: `${r.value / max * 100}%` }} /></span><span><b>{so(r.value)}</b>{i > 0 && c.rows[i - 1].value > 0 && <small>{Math.round(r.value / c.rows[i - 1].value * 100)}% bước trước</small>}</span></div>)}</div>
}
function CanLam({ c }) {
  const mo = useContext(Mo), nav = useNavigate()
  return c.rows.length ? <div className="bc-cl">{c.rows.map(r => <button type="button" key={r.label} disabled={!r.count} onClick={() => (r.go ? nav(r.go) : mo.rows?.(r.key))}><span>{r.label}</span><b className={r.tone === 'rd' ? 'bc-dn' : ''}>{r.money ? `${chu(r.money, 'd')}, ` : ''}{so(r.count)}</b></button>)}</div> : <p className="kh-mu">Hôm nay không có việc tồn.</p>
}
const KHOI = { line: Duong, bars: Thanh, heat: Nhiet, table: BangNho, goal: MucTieu, notes: ChuY, funnel: Pheu, todo: CanLam }
export function Khoi({ c }) {
  const K = KHOI[c.type], mo = useContext(Mo), nav = useNavigate(), trong = (['bars', 'heat'].includes(c.type) && !c.rows.length) || (c.type === 'line' && !c.series.some(s => s.values.some(Boolean)))
  return <Card title={c.title} extra={<span className="kh-r">{c.go && (c.go.startsWith('/') ? <button type="button" className="kh-lnk" onClick={() => nav(c.go)}>{c.go_text}</button> : mo.sang && <button type="button" className="kh-lnk" onClick={() => mo.sang(c.go)}>Xem chi tiết</button>)}{c.type === 'goal' && c.goal && mo.datMucTieu && <Btn s onClick={mo.datMucTieu}>Đặt mục tiêu</Btn>}{c.datChiTieu && <Btn s onClick={c.datChiTieu}>Đặt chỉ tiêu</Btn>}</span>}>
    <div className="kh-bd bc-bd">{trong ? <p className="kh-mu">{c.empty ?? 'Chưa có số liệu.'}</p> : <K c={c} />}{c.note && <p className="kh-mu kh-sm">{c.note}</p>}</div></Card>
}
/** Xếp khối thành hai cột; khối wide chiếm cả hàng. */
export function Luoi({ cards }) {
  const hang = []
  cards.forEach(c => { if (c.wide) hang.push(c); else if (Array.isArray(hang.at(-1))) hang.at(-1).push(c); else hang.push([c]) })
  return hang.map((h, i) => (Array.isArray(h) ? <div key={i} className={h.length > 1 ? 'kh-two' : ''}>{h.length > 1 ? [0, 1].map(k => <div key={k} className="kh-stk bc-cot">{h.filter((_, j) => j % 2 === k).map(c => <Khoi key={c.title} c={c} />)}</div>) : <Khoi c={h[0]} />}</div> : <Khoi key={i} c={h} />))
}

/* ---- xuất Excel: các ô số rồi từng bảng, nối tiếp nhau trong một file ---- */
const tho = (x, fmt) => { const v = x !== null && typeof x === 'object' ? x.v : x, f = x?.fmt ?? fmt; return v == null ? '' : ['D', 'T', 'H'].includes(f) ? chu(v, f) : v }
export function xuatExcel(ten, mo_ta, d) {
  const out = [[mo_ta], []]
  if (d.kpis?.length) { out.push(['Chỉ số', 'Kỳ này', 'Kỳ trước', 'Mục tiêu']); d.kpis.forEach(x => out.push([x.label, x.value ?? '', x.prev ?? '', x.goal ?? ''])); out.push([]) }
  d.cards.forEach(c => {
    const r = { table: () => [c.cols?.map(x => x.label), ...c.rows.map(l => l.map((x, i) => tho(x, c.cols[i].fmt)))], bars: () => c.rows.map(x => [x.label, x.value ?? '']), funnel: () => c.rows.map(x => [x.label, x.value]), todo: () => c.rows.map(x => [x.label, x.count]), notes: () => c.rows.map(x => [x.tag, x.text]),
      goal: () => [['Đạt được', c.value ?? ''], ['Mục tiêu', c.goal ?? '']], heat: () => [['', ...c.cols], ...c.rows.map(x => [x.label, ...x.values.map(v => v ?? '')])], line: () => [['', ...c.series.map(s => s.name)], ...c.xs.map((x, i) => [x, ...c.series.map(s => s.values[i] ?? '')])] }[c.type]?.()
    if (r?.length) out.push([c.title], ...r, [])
  })
  toExcel(ten, out[0], out.slice(1))
}
