/* Bộ giao diện dùng chung cho mọi màn (khung V2). Màn chỉ khai cột, trạng thái, nút; không tự viết bảng hay kanban riêng. */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useSearchParams } from 'react-router-dom'
import { IconAlertTriangle, IconArrowDown, IconArrowUp, IconBookmark, IconCheck, IconClock, IconColumns3, IconPlayerPlay, IconSearch, IconTrash, IconX } from '@tabler/icons-react'
import toast from 'react-hot-toast'
import AppLayout from '../layout/AppLayout'
import api from '../../api/client'
import './khung.css'

export const errText = (e, fallback = 'Không lưu được') => {
  const d = e?.response?.data?.detail, text = Array.isArray(d) ? d[0] : d
  return typeof text === 'string' ? text : e?.response ? fallback : 'Mất kết nối máy chủ, thử lại sau.'
}
export const showErr = (e, f) => toast.error(errText(e, f))
export const dm = d => (d ? `${d.slice(8, 10)}/${d.slice(5, 7)}` : '—')

/* ---- trang ---- */
/** groups: [{key, label, badge, tabs: [{key, label, badge, title}]}]. Một nhóm một tab thì không hiện hàng viên. */
export function Page({ title, groups, tab, onTab, actions, note, children }) {
  const cur = groups?.find(g => g.tabs.some(t => t.key === tab)), leaf = cur?.tabs.find(t => t.key === tab)
  const badge = n => (n ? <span className="kh-nb">{n}</span> : null)
  const sum = g => g.tabs.reduce((s, t) => s + (t.badge || 0), 0)
  return (
    <AppLayout title={title} meta={leaf?.label} bare full>
      <div className="kh kh-page">
        {groups?.length > 1 && <nav className="kh-nav" aria-label={title}>{groups.map(g => <button key={g.key} className={g === cur ? 'on' : ''} aria-current={g === cur ? 'page' : undefined} onClick={() => onTab(g.tabs[0].key)}>{g.label}{badge(sum(g))}</button>)}</nav>}
        <div className="kh-ttl"><h1>{leaf?.title ?? leaf?.label ?? title}</h1><div className="kh-r kh-fx">{actions}<span id="kh-act" style={{ display: 'contents' }} /></div></div>
        {cur?.tabs.length > 1 && <div className="kh-pills">{cur.tabs.map(t => <button key={t.key} className={t.key === tab ? 'on' : ''} aria-current={t.key === tab ? 'page' : undefined} onClick={() => onTab(t.key)}>{t.label}{badge(t.badge)}</button>)}</div>}
        {note}
        {children}
      </div>
    </AppLayout>
  )
}
/** Nút của màn con, hiện ở hàng tiêu đề như mọi nút chính khác. */
export function HeadActions({ children }) {
  const [box, setBox] = useState(null)
  useEffect(() => setBox(document.getElementById('kh-act')), [])
  return box && createPortal(children, box)
}
export const Body = ({ children }) => <div className="kh-body">{children}</div>

/* ---- mảnh nhỏ ---- */
export const Btn = ({ p, d, s, className = '', ...rest }) => <button type="button" className={`kh-btn${p ? ' p' : ''}${d ? ' d' : ''}${s ? ' s' : ''} ${className}`} {...rest} />
const TAG_ICON = { ok: IconCheck, wa: IconClock, rd: IconAlertTriangle, bl: IconPlayerPlay }
/** tone: '' chưa làm · bl đang làm · wa đang chờ · ok xong · rd từ chối, trễ. color: màu của danh mục. */
export function Tag({ tone = '', color, plain, children, ...rest }) {
  const Icon = !color && !plain && TAG_ICON[tone]
  return <span className={`kh-tag ${tone}${color ? ' xs' : ''}`} style={color ? { background: `${color}18`, color } : undefined} {...rest}>{Icon && <Icon size={14} />}{children}</span>
}
const AV = [['#ede9fe', '#5b21b6'], ['#dcfce7', '#166534'], ['#ffedd5', '#9a3412'], ['#dbeafe', '#1e40af'], ['#fce7f3', '#9d174d']]
export function Avatar({ name }) {
  const w = (name || '').trim().split(/\s+/).filter(Boolean), [bg, c] = name ? AV[[...name].reduce((s, x) => s + x.charCodeAt(0), 0) % 5] : ['#fee2e2', '#b91c1c']
  return <span className="kh-av" title={name || 'Chưa giao'} style={{ background: bg, color: c }}>{name ? (w.length > 1 ? w[0][0] + w.at(-1)[0] : w[0].slice(0, 2)).toUpperCase() : '?'}</span>
}
export const Seg = ({ value, onChange, options, label }) => <div className="kh-seg" role="group" aria-label={label}>{options.map(([k, l]) => <button type="button" key={k} aria-pressed={value === k} className={value === k ? 'on' : ''} onClick={() => onChange(k)}>{l}</button>)}</div>
export const Search = ({ value, onChange, placeholder = 'Tìm' }) => <label className="kh-se"><IconSearch size={16} /><input className="kh-in" value={value} placeholder={placeholder} aria-label={placeholder} onChange={e => onChange(e.target.value)} /></label>
export const Pick = ({ value, onChange, options, all, label = all, ...rest }) => <select className="kh-in w0" value={value} aria-label={label} onChange={e => onChange(e.target.value)} {...rest}>{all && <option value="">{all}</option>}{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
export const Check = ({ checked, onChange, children, disabled }) => <label className="kh-ck"><input type="checkbox" checked={!!checked} disabled={disabled} onChange={e => onChange(e.target.checked)} /><span>{children}</span></label>
export const Field = ({ label, need, help, children }) => <label className="kh-f"><span>{label}{need && <em> *</em>}</span>{children}{help && <small>{help}</small>}</label>
export const Kpis = ({ items }) => <div className="kh-kpi">{items.map(({ label, value, sub, tone = '', onClick }) => { const T = onClick ? 'button' : 'div'; return <T key={label} className={tone} onClick={onClick}><span>{label}</span><b>{value}</b>{sub && <small>{sub}</small>}</T> })}</div>
export const Card = ({ title, extra, children }) => <section className="kh-card">{title && <div className="kh-hd"><h3>{title}</h3>{extra}</div>}{children}</section>
export const Empty = ({ title, children }) => <div className="kh-emp"><b>{title}</b>{children}</div>
export const Loading = () => <div className="kh-emp" role="status">Đang tải…</div>
export const Failed = ({ onRetry }) => <Empty title="Không tải được dữ liệu"><Btn onClick={onRetry}>Tải lại</Btn></Empty>
export const Bar = ({ done, total }) => <div className="kh-pr"><i style={{ width: `${total ? Math.round(Math.min(done, total) / total * 100) : 0}%` }} /></div>

/* ---- bảng chọn nhỏ: menu thao tác, cột, bộ xem ---- */
export function Popup({ button, children, width = 220 }) {
  const [at, setAt] = useState(null), box = useRef(null), pop = useRef(null)
  const open = e => { e.stopPropagation(); if (at) { setAt(null); return } const r = e.currentTarget.getBoundingClientRect(); setAt({ left: Math.max(8, Math.min(r.right - width, window.innerWidth - width - 8)), top: r.bottom + 4, y: r.top }) }
  useEffect(() => {
    if (!at) return
    const el = pop.current, over = el && at.top + el.offsetHeight > window.innerHeight - 8
    if (over && !at.up) setAt(a => ({ ...a, up: true, top: Math.max(8, Math.min(a.y - 4 - el.offsetHeight, window.innerHeight - 8 - el.offsetHeight)) }))
    const out = e => { if (!box.current?.contains(e.target) && !pop.current?.contains(e.target)) setAt(null) }
    const esc = e => { if (e.key === 'Escape') { e.stopPropagation(); setAt(null) } }
    document.addEventListener('mousedown', out); document.addEventListener('keydown', esc, true)
    return () => { document.removeEventListener('mousedown', out); document.removeEventListener('keydown', esc, true) }
  }, [at])
  return <span ref={box} style={{ display: 'contents' }} onClick={e => e.stopPropagation()}>{button(open, !!at)}{/* gắn thẳng vào trang để cột đứng yên của dòng dưới không đè lên */}{at && createPortal(<div className="kh" style={{ display: 'contents' }}><div ref={pop} className="kh-pop" role="menu" style={{ left: at.left, top: at.top, width }}>{children(() => setAt(null))}</div></div>, document.body)}</span>
}
/** items: [[nhãn, hàm]] — bỏ mục falsy. */
export const Menu = ({ items, label }) => <Popup button={open => <button type="button" className="kh-ic" aria-label={label} onClick={open}>⋯</button>}>{close => items.filter(Boolean).map(([l, fn]) => <button type="button" role="menuitem" key={l} onClick={() => { close(); fn() }}>{l}</button>)}</Popup>

/* ---- bảng ---- */
/** Xếp cột theo thứ tự đã lưu. Cột mới thêm sau này chưa có trong danh sách thì đứng ngay sau cột đứng trước nó. */
export function xepCot(columns, order) {
  if (!order?.length) return columns
  const by = Object.fromEntries(columns.map(c => [c.key, c])), out = order.filter(k => by[k])
  columns.forEach((c, i) => { if (!out.includes(c.key)) out.splice(i ? out.indexOf(columns[i - 1].key) + 1 : 0, 0, c.key) })
  return out.map(k => by[k])
}
/** Hộp chọn cột: tích để hiện, kéo hoặc bấm mũi tên để đổi chỗ. ghim: cột đầu đứng yên, không dời được. */
function ChonCot({ columns, hidden, onHidden, onOrder, ghim }) {
  const [keo, setKeo] = useState(null), [tren, setTren] = useState(null), keys = columns.map(c => c.key), dau = ghim ? 1 : 0
  const doi = (tu, den) => { if (tu === den || den < dau || den >= keys.length) return; const k = [...keys]; k.splice(den, 0, k.splice(tu, 1)[0]); onOrder(k) }
  return <>{columns.map((c, i) => { const co = onOrder && i >= dau; return <div key={c.key} className={`kh-cot${tren === i && keo != null ? ' on' : ''}`} draggable={co} onDragStart={e => { e.dataTransfer.setData('text', c.key); setKeo(i) }} onDragOver={e => { if (keo != null && co) { e.preventDefault(); setTren(i) } }} onDrop={e => { e.preventDefault(); if (keo != null) doi(keo, i); setKeo(null); setTren(null) }} onDragEnd={() => { setKeo(null); setTren(null) }}>
    <label><input type="checkbox" checked={!hidden?.includes(c.key)} disabled={c.lock} onChange={e => onHidden(e.target.checked ? hidden.filter(k => k !== c.key) : [...(hidden ?? []), c.key])} />{c.label}</label>
    {co && <><button type="button" aria-label={`Đưa cột ${c.label} lên`} disabled={i <= dau} onClick={() => doi(i, i - 1)}>↑</button><button type="button" aria-label={`Đưa cột ${c.label} xuống`} disabled={i === keys.length - 1} onClick={() => doi(i, i + 1)}>↓</button></>}</div> })}</>
}
/**
 * columns: [{key, label, render(row), sort?(row), num, hide (ẩn sẵn), lock (không tắt được), edit?: {can(row), value(row), type: 'date' | 'text' | options(row) => [[v, l]], save(row, v)}}]
 * hidden, onHidden: cột đang ẩn. actions(row): cột cuối đứng yên. pin: cột đầu đứng yên.
 * order, onOrder: thứ tự cột đang xếp (mảng key), kéo trong hộp Cột để đổi.
 * server: {page, size, count, onPage, onSize} khi máy chủ chia trang và sắp xếp; rows chỉ là trang đang xem.
 * picked, onPick: mảng id đang chọn; có onPick thì mỗi dòng có ô tích.
 * group: {keys: [...], of(row), label(key)} gom dòng theo nhóm gập được. foot: nút thêm ở chân bảng.
 */
export function DataTable({ columns: cot0, order, onOrder, rows, actions, empty = 'Không có dòng nào khớp.', hidden, onHidden, sort, onSort, group, pin, perPage = 20, foot, server, picked, onPick }) {
  const [page0, setPage0] = useState(1), [size0, setSize0] = useState(perPage), page = server?.page ?? page0, size = server?.size ?? size0, setPage = server?.onPage ?? setPage0, setSize = server?.onSize ?? setSize0, [shut, setShut] = useState([]), [edit, setEdit] = useState(null)
  const columns = useMemo(() => xepCot(cot0, order), [cot0, order]), shown = columns.filter(c => !hidden?.includes(c.key))
  const [sk, sd] = sort ? sort.split(':') : []
  const list = useMemo(() => {
    const c = columns.find(x => x.key === sk)
    const head = l => (group ? [...l].sort((a, b) => group.keys.indexOf(group.of(a)) - group.keys.indexOf(group.of(b))) : l)
    if (!c?.sort || server) return head(rows)
    const cmp = (a, b) => { const x = c.sort(a), y = c.sort(b); return x == null ? 1 : y == null ? -1 : typeof x === 'number' ? x - y : String(x).localeCompare(String(y), 'vi') }
    return head([...rows].sort((a, b) => cmp(a, b) * (sd === 'desc' ? -1 : 1)))
  }, [rows, columns, sk, sd, group, !!server])
  const total = server?.count ?? list.length, pages = Math.max(1, Math.ceil(total / size)), at = Math.min(page, pages)
  const here = server ? list : list.slice((at - 1) * size, at * size), all = here.length > 0 && here.every(r => picked?.includes(r.id))
  const pickAll = () => onPick(all ? picked.filter(i => !here.some(r => r.id === i)) : [...new Set([...picked, ...here.map(r => r.id)])])
  const click = c => onSort?.(sk !== c.key ? c.key : sd === 'desc' ? '' : `${c.key}:desc`)
  return (
    <div className="kh-lst kh-fill">
      <div className="kh-tw"><table className={pin ? 'kh-pin' : undefined}>
        <thead><tr>{shown.map((c, n) => <th key={c.key} className={c.num ? 'n' : ''} aria-sort={sk === c.key ? (sd === 'desc' ? 'descending' : 'ascending') : undefined}>{onPick && !n && <input type="checkbox" className="kh-pk" aria-label="Chọn tất cả dòng đang hiện" checked={all} onChange={pickAll} />}{c.sort && onSort ? <button type="button" onClick={() => click(c)}>{c.label}{sk === c.key && (sd === 'desc' ? <IconArrowDown size={13} /> : <IconArrowUp size={13} />)}</button> : c.label}</th>)}{actions && <th className="act" aria-label="Thao tác" />}</tr></thead>
        <tbody>{here.map((r, i, page) => { const g = group?.of(r); return [
          group && (!i || group.of(page[i - 1]) !== g) && <tr key={`g${g}`} className="kh-gr"><td colSpan={shown.length + (actions ? 1 : 0)}><button type="button" aria-expanded={!shut.includes(g)} onClick={() => setShut(o => (o.includes(g) ? o.filter(x => x !== g) : [...o, g]))}>{shut.includes(g) ? '▸' : '▾'} <b>{group.label(g)}</b> {list.filter(x => group.of(x) === g).length}</button></td></tr>,
          !shut.includes(g) && <tr key={r.id}>
            {shown.map((c, n) => {
              const can = c.edit?.can(r), on = edit === `${r.id}:${c.key}`
              return <td key={c.key} className={`${c.num ? 'n' : ''}${can ? ' ed' : ''}`} style={c.min ? { minWidth: c.min } : undefined} title={can && !on ? 'Bấm đúp để sửa' : undefined} onDoubleClick={can ? () => setEdit(`${r.id}:${c.key}`) : undefined}>
                {on ? <Cell edit={c.edit} row={r} label={c.label} done={() => setEdit(null)} /> : onPick && !n ? <span className="kh-pkr"><input type="checkbox" className="kh-pk" aria-label={`Chọn dòng ${r.full_name ?? r.name ?? r.id}`} checked={picked.includes(r.id)} onChange={() => onPick(picked.includes(r.id) ? picked.filter(x => x !== r.id) : [...picked, r.id])} /><span>{c.render(r)}</span></span> : c.render(r)}</td>
            })}
            {actions && <td className="act">{actions(r)}</td>}
          </tr>] })}</tbody>
      </table>{!list.length && <Empty title={empty} />}</div>
      <div className="kh-pag">
        <span className="kh-mu">Trang {at} / {pages} ({total.toLocaleString('vi-VN')} kết quả)</span>
        <span className="kh-r kh-fx">
          {foot}{onHidden && <Popup width={onOrder ? 290 : 230} button={open => <Btn s onClick={open}><IconColumns3 size={15} />Cột {shown.length}/{columns.length}</Btn>}>
            {() => <ChonCot columns={columns} hidden={hidden} onHidden={onHidden} onOrder={onOrder} ghim={pin} />}</Popup>}
          <select className="kh-in w0" style={{ height: 28 }} value={size} aria-label="Số dòng mỗi trang" onChange={e => { setSize(+e.target.value); setPage(1) }}>{(server ? [20, 50, 100, 200, 500, 1000] : [20, 50, 100, 200]).map(n => <option key={n} value={n}>{n} dòng</option>)}</select>
          <Btn s disabled={at <= 1} onClick={() => setPage(at - 1)}>Trước</Btn><Btn s disabled={at >= pages} onClick={() => setPage(at + 1)}>Sau</Btn>
        </span>
      </div>
    </div>
  )
}
/** Ô đang sửa: Enter lưu, Esc hoặc bấm ra ngoài thì bỏ. */
function Cell({ edit, row, label, done }) {
  const [v, setV] = useState(String(edit.value(row) ?? '')), [busy, setBusy] = useState(false)
  const save = async () => { if (v === String(edit.value(row) ?? '')) return done(); setBusy(true); try { await edit.save(row, v); done() } catch (e) { showErr(e); setBusy(false) } }
  const p = { className: 'kh-in', autoFocus: true, value: v, disabled: busy, 'aria-label': label, onChange: e => setV(e.target.value), onBlur: () => !busy && done(), onKeyDown: e => { if (e.key === 'Enter') { e.preventDefault(); save() } if (e.key === 'Escape') { e.stopPropagation(); done() } } }
  return <span title="Enter để lưu, Esc để bỏ">{typeof edit.type === 'function' ? <select {...p}>{edit.type(row).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select> : <input type={edit.type} {...p} />}</span>
}

/* ---- kanban ---- */
/** columns: [{key, label, sub, tone}] · colOf(item) · card(item) · canDrag(item) · onDrop(item, key) */
export function Kanban({ columns, items, colOf, card, canDrag, onDrop }) {
  const [drag, setDrag] = useState(null), [over, setOver] = useState(null)
  return <div className="kh-kb kh-fill">{columns.map(c => {
    const list = items.filter(i => colOf(i) === c.key)
    return (
      <section key={c.key} aria-label={c.label} className={`kh-col ${c.tone ?? ''}${over === c.key && drag ? ' over' : ''}`}
        onDragOver={e => { if (drag) { e.preventDefault(); setOver(c.key) } }} onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget)) setOver(null) }}
        onDrop={e => { e.preventDefault(); const i = drag; setDrag(null); setOver(null); if (i && colOf(i) !== c.key) onDrop(i, c.key) }}>
        <header><span>{c.label}{c.sub && <small>{c.sub}</small>}</span><i>{list.length}</i></header>
        <div>{list.map(i => card(i, { draggable: !!canDrag?.(i), onDragStart: e => { e.dataTransfer.setData('text', String(i.id)); setDrag(i) }, onDragEnd: () => { setDrag(null); setOver(null) }, 'data-drag': drag?.id === i.id || undefined }))}</div>
      </section>)
  })}</div>
}

/* ---- khung phải, hộp thoại ---- */
const useEsc = fn => { const f = useRef(fn); useEffect(() => { f.current = fn }); useEffect(() => { const h = e => { if (e.key === 'Escape') f.current() }; document.addEventListener('keydown', h); return () => document.removeEventListener('keydown', h) }, []) }
export function Drawer({ label, head, foot, onClose, children }) {
  useEsc(() => { if (!document.querySelector('.kh-ov.m, [data-hop]')) onClose() })
  return <div className="kh-ov" onMouseDown={e => e.target === e.currentTarget && onClose()}><section className="kh-dr" role="dialog" aria-modal="true" aria-label={label}><header>{head}<button type="button" className="kh-ic" aria-label="Đóng" onClick={onClose}><IconX size={18} /></button></header><div>{children}</div>{foot}</section></div>
}
/** Hộp thoại có nút chính. onSubmit trả promise: hỏng thì hiện lỗi ngay trong hộp, đạt thì tự đóng. alt: [chữ, hàm, bấm được] nút phụ bên trái, chạy y như nút chính. Hàm trả O_LAI thì hộp không đóng (hộp nhiều bước). */
export const O_LAI = Symbol('o lai')
export function Modal({ title, onClose, onSubmit, submitText = 'Lưu', danger, ready = true, extra, alt, width, children }) {
  const [busy, setBusy] = useState(false), [err, setErr] = useState('')
  const hop = useRef(null)
  useEsc(() => { if (!busy && [...document.querySelectorAll('.kh-ov.m')].at(-1) === hop.current) onClose() })      // nhiều hộp chồng nhau thì chỉ đóng hộp trên cùng
  const run = async fn => { setBusy(true); setErr(''); try { if ((await fn()) === O_LAI) setBusy(false); else onClose() } catch (x) { setErr(errText(x)); setBusy(false) } }
  const go = e => { e.preventDefault(); e.stopPropagation(); if (!busy && ready) run(onSubmit) }
  return <div ref={hop} className="kh kh-ov m"><form className="kh-md" style={width ? { width: `min(${width}px, 100%)` } : undefined} role="dialog" aria-modal="true" aria-label={title} noValidate onSubmit={go}>
    <header><h2>{title}</h2><button type="button" className="kh-ic kh-r" aria-label="Đóng" onClick={onClose}><IconX size={18} /></button></header>
    <div className="b">{children}{err && <div role="alert" className="kh-err">{err}</div>}</div>
    <footer>{alt && <Btn style={{ marginRight: 'auto' }} disabled={busy || !alt[2]} onClick={() => run(alt[1])}>{alt[0]}</Btn>}{extra}<Btn onClick={onClose}>Đóng</Btn>{onSubmit && <button className={`kh-btn ${danger ? 'd' : 'p'}`} disabled={busy || !ready}>{busy ? 'Đang lưu…' : submitText}</button>}</footer></form></div>
}

/* ---- trạng thái lọc giữ trên địa chỉ trang, bộ xem đã lưu theo tài khoản ---- */
/** defaults: {q: '', loai: ''...}. Chỉ ô khác mặc định mới lên địa chỉ. Trả [giá trị, đổi({..}), đặt lại({..})]. */
export function useUrlState(defaults) {
  const [params, setParams] = useSearchParams(), base = useRef(defaults).current
  const state = useMemo(() => Object.fromEntries(Object.entries(base).map(([k, d]) => [k, params.get(k) ?? d])), [params, base])
  const write = useCallback(v => {
    const p = new URLSearchParams(window.location.search)      // bộ lọc thời gian ghi thẳng lên địa chỉ nên đọc từ đây
    Object.entries(v).forEach(([k, x]) => (x === base[k] || x == null ? p.delete(k) : p.set(k, x)))
    setParams(p, { replace: true })
  }, [setParams, base])
  return [state, write, useCallback(v => write({ ...base, ...v }), [write, base])]
}
/** Bộ xem đã lưu: mỗi người một danh sách riêng, theo tài khoản. */
export function SavedViews({ name, state, onApply }) {
  const key = `views_${name}`, [list, setList] = useState([]), [title, setTitle] = useState('')
  const url = '/api/auth/ui-prefs/'
  useEffect(() => { let on = true; api.get(url).then(r => on && Array.isArray(r.data?.[key]) && setList(r.data[key])).catch(() => {}); return () => { on = false } }, [key])
  const save = async (next, msg) => { try { await api.patch(url, { [key]: next }); setList(next); toast.success(msg); return true } catch (e) { showErr(e) } }
  const same = v => JSON.stringify(v.state) === JSON.stringify(state), cur = list.find(same)
  const add = async close => { const t = title.trim(); if (t && await save([...list.filter(v => v.name !== t), { name: t, state }], `Đã lưu bộ xem "${t}"`)) { setTitle(''); close() } }
  return <Popup width={260} button={open => <Btn onClick={open} title="Lưu cách lọc đang dùng để lần sau mở lại"><IconBookmark size={15} />{cur?.name ?? 'Bộ xem'}</Btn>}>{close => <>
    {list.map(v => <span className="vw" key={v.name}><button type="button" onClick={() => { onApply(v.state); close() }}>{same(v) ? <b>{v.name}</b> : v.name}</button><button type="button" aria-label={`Xoá bộ xem ${v.name}`} onClick={() => save(list.filter(x => x !== v), 'Đã xoá bộ xem')}><IconTrash size={14} /></button></span>)}
    {!list.length && <span className="kh-mu kh-sm" style={{ padding: '6px 10px' }}>Lọc, chọn cột xong thì đặt tên và lưu lại.</span>}<hr />
    <form style={{ display: 'flex', gap: 6, padding: 4 }} onSubmit={e => { e.preventDefault(); add(close) }}><input className="kh-in" maxLength={40} placeholder="Tên bộ xem" aria-label="Tên bộ xem" value={title} onChange={e => setTitle(e.target.value)} /><button className="kh-btn p" style={{ color: '#fff' }} disabled={!title.trim()}>Lưu</button></form></>}</Popup>
}
