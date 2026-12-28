import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import toast from 'react-hot-toast'
import { getCosts, saveCosts } from '../../../api/marketing2'
import { Body, Btn, Check, Empty, Failed, HeadActions, Loading, Modal, Pick, Seg, dm, showErr, useUrlState } from '../../../components/khung'
import { useSetting } from '../../../store/configStore'
import { getClinics } from '../../../api/clinics'
import { addDays, today } from '../viec/shared'
import { Month, monthName, nf, parseNum, short, thisMonth, usePlatforms, vnd } from '../ads'
import './nhap.css'

const COL = { cost: 'Chi phí', msg: 'Tin nhắn', view: 'Hiển thị', click: 'Bấm' }, DOW = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7']
const dow = d => DOW[new Date(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8)).getDay()]

/** Bảng tháng kiểu Excel: hàng là ngày, cột là chương trình theo nền tảng. Gõ 850k, 1,2tr; dán khối từ Excel; Lưu mới ghi. */
export default function NhapChiPhi({ goPlan, tabs }) {
  const [f, set] = useUrlState({ thang: thisMonth(), nt: '', ngc: '', kieu: window.innerWidth < 768 ? 'ngay' : 'thang', them: '', ngay: '', cs: '' }), pf = usePlatforms()
  const [d, setD] = useState(null), [failed, setFailed] = useState(false), [edits, setEdits] = useState({}), [busy, setBusy] = useState(false), [ask, setAsk] = useState(null), [clinics, setClinics] = useState([]), times = useSetting('mkt.warn_times', 3), box = useRef(null)
  const load = useCallback(() => getCosts(f.thang).then(r => { setD(r.data); setFailed(false) }).catch(() => setFailed(true)), [f.thang])
  useEffect(() => { setD(null); setEdits({}); load() }, [load])
  useEffect(() => { getClinics().then(r => setClinics(r.data.results ?? r.data)) }, [])
  const n = Object.keys(edits).length
  useEffect(() => { const h = e => { if (n) e.preventDefault() }; window.addEventListener('beforeunload', h); return () => window.removeEventListener('beforeunload', h) }, [n])

  const saved = useMemo(() => { const m = {}; (d?.cells ?? []).forEach(c => Object.keys(COL).forEach(k => { if (c[k] != null) m[`${c.program}|${c.platform}|${c.date}|${k}`] = c[k] })); return m }, [d])
  const auto = useMemo(() => new Set((d?.cells ?? []).filter(c => c.auto).map(c => `${c.program}|${c.platform}|${c.date}`)), [d])
  const won = useMemo(() => Object.fromEntries((d?.got ?? []).map(g => [`${g.program}|${g.platform}|${g.date}`, g])), [d])
  const val = (l, day, k) => { const key = `${l.program}|${l.platform}|${day}|${k}`; return key in edits ? parseNum(edits[key]) : saved[key] ?? null }
  const now = d?.today ?? today(), last = d ? addDays(`${f.thang}-28`, 4).slice(0, 8) + '01' : '', days = useMemo(() => { const o = []; if (d) for (let x = `${f.thang}-01`; x < last && x <= now; x = addDays(x, 1)) o.push(x); return o }, [d, f.thang, last, now])
  const runners = [...new Map((d?.lines ?? []).filter(l => l.runner).map(l => [l.runner, l.runner_name])).entries()], used = [...new Set((d?.lines ?? []).map(l => l.platform))]
  const pick = (l, nt = f.nt) => (!nt || l.platform === nt) && (!f.ngc || l.runner === +f.ngc) && (!f.cs || !l.clinic || l.clinic === +f.cs), lines = (d?.lines ?? []).filter(l => pick(l))
  const colsOf = l => ['cost', ...['msg', 'view', 'click'].filter(k => pf.cols(l.platform).includes(k) && (k === 'msg' || f.them || f.kieu === 'ngay'))]
  const yesterday = addDays(now, -1), miss = (l, day) => l.start && day >= l.start && (!l.end || day <= l.end) && day <= yesterday && val(l, day, 'cost') === null
  const lack = nt => (d?.lines ?? []).filter(l => pick(l, nt)).reduce((s, l) => s + days.filter(x => miss(l, x)).length, 0)
  const holes = lines.flatMap(l => days.filter(x => miss(l, x)).map(x => [l, x])), locked = day => !!d?.closed || (!!d?.lock_before && day < d.lock_before)
  const bad = Object.values(edits).some(v => Number.isNaN(parseNum(v)))

  const put = (key, raw) => setEdits(e => { const v = parseNum(raw), old = saved[key] ?? null, next = { ...e }; if (v === old) delete next[key]; else next[key] = Number.isNaN(v) ? raw : v === null ? '' : String(v); return next })
  /** Chi phí lệch hẳn so với trung bình 7 ngày nhập gần nhất: thường là gõ thừa hoặc thiếu số 0. */
  const odd = () => !times ? [] : Object.entries(edits).flatMap(([key, v]) => {
    const [program, platform, day, k] = key.split('|'), x = parseNum(v)
    if (k !== 'cost' || !x) return []
    const old = days.filter(z => z < day).reverse().map(z => saved[`${program}|${platform}|${z}|cost`]).filter(z => z > 0).slice(0, 7), avg = old.reduce((s, z) => s + z, 0) / old.length
    return old.length >= 3 && (x > avg * times || x < avg / times) ? [{ key, day, name: d.lines.find(l => l.program === +program && l.platform === platform)?.name, platform, x, avg }] : []
  })
  const check = () => { const l = odd(); if (l.length) setAsk(l); else save() }
  const save = async () => {
    const by = {}
    Object.entries(edits).forEach(([key, v]) => { const [program, platform, date, k] = key.split('|'), id = `${program}|${platform}|${date}`; by[id] ??= { program: +program, platform, date }; by[id][k] = parseNum(v) })
    setBusy(true)
    try { const r = await saveCosts(f.thang, Object.values(by)); setD(r.data); setEdits({}); toast.success(`Đã lưu ${n} ô`) } catch (e) { showErr(e) } finally { setBusy(false) }
  }
  const leave = v => { if (n) return toast.error('Còn ô chưa lưu. Lưu hoặc bỏ thay đổi trước.'); set(v) }

  const focus = (r, c, dr, dc) => { for (let i = 0; i < 80; i++) { r += dr; c += dc; const el = box.current.querySelector(`input[data-r="${r}"][data-c="${c}"]`); if (el && !el.disabled) { el.focus(); return true } if (!el) { if (dc > 0) { r += 1; c = -1 } else if (dc < 0) { r -= 1; const w = box.current.querySelectorAll(`input[data-r="${r}"]`).length; if (!w) return false; c = w } else return false } } return false }
  const key = e => { const r = +e.target.dataset.r, c = +e.target.dataset.c, mv = { Enter: [1, 0], ArrowDown: [1, 0], ArrowUp: [-1, 0], Tab: [0, e.shiftKey ? -1 : 1] }[e.key]; if (mv && focus(r, c, ...mv)) e.preventDefault(); else if (e.key === 'Enter' || e.key === 'ArrowDown') { e.preventDefault(); e.target.blur() } }
  const paste = e => {
    const text = e.clipboardData.getData('text').replace(/\r/g, '').replace(/\n$/, '')
    if (!/[\t\n]/.test(text)) return
    e.preventDefault()
    let ok = 0, skip = 0
    const r = +e.target.dataset.r, c = +e.target.dataset.c
    text.split('\n').forEach((row, i) => row.split('\t').forEach((v, j) => { if (!v.trim()) return; const el = box.current.querySelector(`input[data-r="${r + i}"][data-c="${c + j}"]`); if (el && !el.disabled && !Number.isNaN(parseNum(v))) { put(el.dataset.key, v); ok++ } else skip++ }))
    toast(`Đã dán ${ok} ô${skip ? `, bỏ qua ${skip} ô bị khoá, ngoài bảng hoặc không phải số` : ''}. Bấm Lưu để ghi.`)
  }
  const off = (l, day) => !!l.start && (day < l.start || (!!l.end && day > l.end))
  const cell = (l, day, k, r, c) => {
    const id = `${l.program}|${l.platform}|${day}|${k}`, on = id in edits, v = on ? parseNum(edits[id]) : saved[id] ?? null
    return <CellIn key={id} id={id} r={r} c={c} text={on && Number.isNaN(v) ? edits[id] : v === null ? '' : nf(v)} disabled={locked(day) || busy || auto.has(id.slice(0, -k.length - 1))} title={auto.has(id.slice(0, -k.length - 1)) ? 'Cộng từ các chiến dịch. Sửa ở Chương trình, Chiến dịch quảng cáo' : locked(day) ? (d.closed ? 'Tháng đã chốt' : 'Quá hạn tự sửa, nhờ Lead Marketing') : undefined} put={put} cls={auto.has(id.slice(0, -k.length - 1)) ? 'au' : on ? (Number.isNaN(v) ? 'bad' : 'ed') : k === 'cost' && miss(l, day) ? 'ms' : ''} label={`${COL[k]} ${l.name} ${pf.name(l.platform)} ${dm(day)}`} />
  }
  const day = f.ngay && days.includes(f.ngay) ? f.ngay : days.at(-1), total = (l, k) => days.reduce((s, x) => s + (val(l, x, k) || 0), 0), all = x => lines.reduce((s, l) => s + (val(l, x, 'cost') || 0), 0), msgs = x => lines.reduce((s, l) => s + (val(l, x, 'msg') || 0), 0)
  // số tự tính: k = leads | arrived; ds: các ngày cần cộng
  const got = (ls, ds, k) => ls.reduce((s, l) => s + ds.reduce((t, x) => t + (won[`${l.program}|${l.platform}|${x}`]?.[k] ?? 0), 0), 0)
  const chat = lines.filter(l => pf.cols(l.platform).includes('msg')), each = (c, n) => (c && n ? short(Math.round(c / n)) : '—')
  const Sum = ({ ds, T }) => { const c = ds.reduce((s, x) => s + all(x), 0), m = ds.reduce((s, x) => s + msgs(x), 0), mc = ds.reduce((s, x) => s + chat.reduce((t, l) => t + (val(l, x, 'cost') || 0), 0), 0), g = got(lines, ds, 'leads'), a = got(lines, ds, 'arrived'); return [nf(c), nf(m), g || '—', each(mc, m), each(c, g), a || '—', each(c, a)].map((v, i) => <T key={i} className={`n t${i > 1 ? ' a' : ''}`}>{v}</T>) }
  const zero = () => setEdits(e => ({ ...e, ...Object.fromEntries(holes.filter(([, x]) => !locked(x)).map(([l, x]) => [`${l.program}|${l.platform}|${x}|cost`, '0'])) }))
  const first = holes[0]

  // mở ra là thấy các ngày gần nhất
  useEffect(() => { const el = box.current?.querySelector('.nh'); if (el) el.scrollTop = el.scrollHeight }, [f.thang, f.kieu, days.length, lines.length])
  return <Body>
    <HeadActions>{n > 0 && <Btn disabled={busy} onClick={() => setEdits({})}>Bỏ thay đổi</Btn>}<Btn p disabled={!n || busy || bad} title={bad ? 'Có ô chưa đúng số' : undefined} onClick={check}>{busy ? 'Đang lưu…' : n ? `Lưu ${n} ô` : 'Đã lưu hết'}</Btn></HeadActions>
    <div className="kh-fx">{n > 0 && tabs ? <span onClickCapture={e => { e.stopPropagation(); toast.error('Còn ô chưa lưu. Lưu hoặc bỏ thay đổi trước.') }}>{tabs}</span> : tabs}<Month value={f.thang} onChange={thang => leave({ thang, ngay: '' })} />{clinics.length > 1 && <Pick all="Mọi cơ sở" value={f.cs} onChange={cs => set({ cs })} options={clinics.map(c => [String(c.id), c.name])} />}</div>
    {d?.lines.length > 0 && <div className="kh-card kh-bd kh-stk">
      <div className="kh-chip" role="group" aria-label="Nền tảng"><span>Nền tảng</span>{[['', 'Tất cả'], ...used.map(c => [c, pf.name(c)])].map(([c, l]) => <Btn key={c} s className={f.nt === c ? 'on' : ''} aria-pressed={f.nt === c} onClick={() => set({ nt: c })}>{l}{lack(c) > 0 && <span className="kh-nb">{lack(c)}</span>}</Btn>)}</div>
      {runners.length > 1 && <div className="kh-chip" role="group" aria-label="Người chạy"><span>Người chạy</span>{[['', 'Tất cả'], ...runners].map(([id, l]) => <Btn key={id} s className={f.ngc === String(id) ? 'on' : ''} aria-pressed={f.ngc === String(id)} onClick={() => set({ ngc: String(id) })}>{l}</Btn>)}</div>}
      <div className="kh-fx"><Seg label="Cách nhập" value={f.kieu} onChange={kieu => set({ kieu })} options={[['thang', 'Cả tháng'], ['ngay', 'Một ngày']]} />{f.kieu === 'thang' && <Check checked={f.them} onChange={v => set({ them: v ? '1' : '' })}>Thêm hiển thị, bấm</Check>}</div>
    </div>}
    {d?.closed && <div className="kh-note"><b>Tháng này đã chốt.</b> Cần sửa thì mở lại tháng ở Mục tiêu tháng.</div>}
    {first && !d.closed && <div className="kh-note wa kh-fx"><span><b>Còn thiếu {holes.length} ô chi phí:</b> {first[0].name}, {pf.name(first[0].platform)} ngày {dm(first[1])}{holes.length > 1 && ' và các ô khác'}</span><span className="kh-r kh-fx">{f.kieu === 'thang' && <Btn s onClick={() => { const el = [...box.current.querySelectorAll('input.ms')].find(x => !x.disabled); el?.scrollIntoView({ block: 'center', inline: 'center' }); el?.focus() }}>Tới ô thiếu</Btn>}<Btn s onClick={zero}>Các hôm đó không chạy, ghi 0</Btn></span></div>}
    {failed && !d ? <Failed onRetry={load} /> : !d ? <Loading /> : !days.length ? <Empty title="Tháng này chưa tới" /> : !lines.length ? <Empty title={d.lines.length ? 'Không có dòng nào khớp bộ lọc' : `Chưa có chương trình nào chạy trong ${monthName(f.thang)}`}>{!d.lines.length && (goPlan ? <Btn p onClick={() => goPlan(f.thang)}>Mở kế hoạch tháng</Btn> : <span>Lead Marketing lập kế hoạch và giao bạn làm người chạy thì bảng này tự có cột.</span>)}</Empty>
      : f.kieu === 'ngay' ? <div ref={box} onKeyDown={key} onPaste={paste}>
        <div className="kh-fx" style={{ marginBottom: 9 }}><Btn s disabled={day === days[0]} onClick={() => set({ ngay: addDays(day, -1) })}>Ngày trước</Btn><input type="date" className="kh-in w0" aria-label="Ngày" min={days[0]} max={days.at(-1)} value={day} onChange={e => e.target.value && set({ ngay: e.target.value })} /><Btn s disabled={day === days.at(-1)} onClick={() => set({ ngay: addDays(day, 1) })}>Ngày sau</Btn><span className="kh-mu">Tổng ngày {vnd(all(day))}, {nf(got(lines, [day], 'leads'))} SĐT</span></div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))', gap: 9 }}>{lines.map((l, r) => <section key={`${l.program}${l.platform}`} className="kh-card kh-bd"><b>{l.name}</b><div className="kh-mu kh-sm" style={{ marginBottom: 8 }}>{pf.name(l.platform)}{l.runner_name && `, ${l.runner_name}`}, {nf(got([l], [day], 'leads'))} SĐT hôm đó</div><div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 9 }}>{colsOf(l).map((k, c) => <label key={k} className="kh-f nh-day"><span className="kh-sm">{COL[k]}</span>{cell(l, day, k, r, c)}<small>Hôm trước {days.includes(addDays(day, -1)) ? nf(val(l, addDays(day, -1), k)) : '—'}</small></label>)}</div></section>)}</div></div>
      : <div className="kh-lst kh-fill" ref={box} onKeyDown={key} onPaste={paste}><div className="kh-tw nh"><table>
        <thead><tr><th rowSpan={2} className="d">Ngày</th><th colSpan={7} className="t">Tổng ngày, tự tính</th>{lines.map(l => <th key={`${l.program}${l.platform}`} colSpan={colsOf(l).length + 1} style={{ background: `color-mix(in srgb, ${pf.of[l.platform]?.color ?? '#64748b'} 12%, #fff)` }} className="g">{l.name}, {pf.name(l.platform)}<small>{l.runner_name || (l.start ? 'Chưa giao người chạy' : 'Đã bỏ khỏi kế hoạch')}</small></th>)}</tr>
          <tr>{['Chi phí', 'Tin nhắn', 'SĐT', 'Mỗi tin', 'Mỗi SĐT', 'Khách đến', 'Mỗi khách'].map((h, i) => <th key={h} className={`n t${i > 1 ? ' a' : ''}`} title={h === 'Khách đến' ? 'Khách đến tính vào ngày để lại số, hoặc ngày đến nếu quá ngày chốt. Đổi cách tính ở Cài đặt, Khách và chương trình.' : undefined}>{h}</th>)}{lines.flatMap(l => [...colsOf(l).map((k, i) => <th key={`${l.program}${l.platform}${k}`} className={`n${i ? '' : ' g'}`}>{COL[k]}</th>), <th key={`${l.program}${l.platform}s`} className="n a">SĐT</th>])}</tr>
          <tr className="sum"><th className="d">Cả tháng</th><Sum ds={days} T="th" />{lines.flatMap(l => [...colsOf(l).map((k, i) => <th key={`${l.program}${l.platform}${k}`} className={`n${i ? '' : ' g'}`}>{nf(total(l, k))}{k === 'cost' && l.budget > 0 && <small className={total(l, k) > l.budget ? 'kh-bad' : ''}>/ {short(l.budget)}</small>}</th>), <th key={`${l.program}${l.platform}s`} className="n a">{got([l], days, 'leads') || '—'}</th>])}</tr></thead>
        <tbody>{days.map((x, r) => { let c = 0; return <tr key={x}><td className="d"><b>{dm(x)}</b> <span className="kh-mu">{dow(x)}</span></td><Sum ds={[x]} T="td" />{lines.flatMap(l => { const cs = colsOf(l); if (off(l, x) && cs.every(k => val(l, x, k) === null) && !got([l], [x], 'leads')) { c += cs.length; return [<td key={`${l.program}${l.platform}`} colSpan={cs.length + 1} className="g kh-mu kh-sm" style={{ textAlign: 'center', background: '#f6f8fb' }}>không chạy</td>] } return [...cs.map((k, i) => <td key={`${l.program}${l.platform}${k}`} className={i ? '' : 'g'}>{cell(l, x, k, r, c++)}</td>), <td key={`${l.program}${l.platform}s`} className="n a">{got([l], [x], 'leads') || '—'}</td>] })}</tr> })}</tbody></table></div>
        <div className="kh-pag kh-mu kh-sm"><span className="nh-k"><i style={{ background: '#fef9c3' }} />Chưa nhập</span><span className="nh-k"><i style={{ background: 'var(--c1s)' }} />Vừa sửa, chưa lưu</span><span className="nh-k"><i style={{ background: '#fffbeb' }} />Tự tính</span>{auto.size > 0 && <span className="nh-k"><i style={{ background: '#e0f2fe' }} />Lấy từ chiến dịch</span>}<span>Gõ được 850k, 1,2tr. Enter xuống dòng, Tab sang ô, dán được cả khối từ Excel. Ghi 0 nếu hôm đó không chạy.{d.lock_before && ` Trước ngày ${dm(d.lock_before)} thì nhờ Lead Marketing sửa.`}</span></div></div>}
    {ask && <Modal title="Kiểm tra lại trước khi lưu" submitText="Số đúng, vẫn lưu" onClose={() => setAsk(null)} onSubmit={save}>{ask.map(x => <div key={x.key}><b>{x.name}, {pf.name(x.platform)}, {dm(x.day)}</b><div>Bạn nhập {vnd(x.x)}, trung bình các ngày trước là {vnd(x.avg)}.</div></div>)}</Modal>}
  </Body>
}

function CellIn({ id, r, c, text, disabled, title, put, cls, label }) {
  const [v, setV] = useState(null)
  const done = () => { if (v !== null) { put(id, v); setV(null) } }
  return <input className={`nh-in ${v !== null ? 'ed' : cls}`} inputMode="decimal" data-key={id} data-r={r} data-c={c} aria-label={label} title={title} disabled={disabled} value={v ?? text} onChange={e => setV(e.target.value)} onBlur={done} onFocus={e => e.target.select()} onKeyDown={e => { if (e.key === 'Escape') { e.stopPropagation(); setV(null) } }} />
}
