/* Sơ đồ vùng điều trị của khách: mặt, cơ thể, răng. Mỗi ngày một sơ đồ, lưu cả tờ, có phiên bản để hai người không đè nhau. */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import toast from 'react-hot-toast'
import { getCacSoDo, getLichSuVung, getMauSoDo, getSoDo, luuSoDo, taoSoDo } from '../../api/kham'
import { Btn, Card, Check, Failed, Loading, Seg, Tag, errText, showErr } from '../../components/khung'
import { useCan } from '../../store/configStore'
import { dmy, today } from '../../utils/timeRange'
import { MAT, NETMAT, NHOM, NHOM_TE, RANG, RANG_TE, SAU, TRUOC, VIEN, VUNG } from './sodo.js'
import { inBaoGia } from './InPhieu'
import { Nut, vnd } from '../lich/chung'

const TT = { hien_tai: ['Hiện tại', ''], ke_hoach: ['Kế hoạch', 'vi'], da_lam: ['Đã làm', 'ok'] }, MUC = [['nhe', 'Nhẹ'], ['vua', 'Vừa'], ['nang', 'Nặng']], MUC_TEN = Object.fromEntries(MUC)
const MATRANG = [['ngoai', 'Ngoài'], ['trong', 'Trong'], ['gan', 'Gần'], ['xa', 'Xa'], ['nhai', 'Nhai']]
const NOTRANG = m => (m.kind === 'tinh_trang' && m.state === 'da_lam' ? 'Đã hết' : TT[m.state][0]), tenVung = m => VUNG[`${m.map}:${m.zone}`] || m.zone_name, rangSua = m => m.map === 'rang' && /^R[5-8]/.test(m.zone)
const TRONG = { id: null, version: null, markers: [], strokes: [] }

/** Gom tiền kế hoạch, đúng luật máy chủ đang dùng (charts/services.py, billing_region). */
function khoaGom(m, rules) {
  const rieng = rules.services[String(m.service)], r = rules.maps[m.map]
  if (rieng === 'mot_lan') return ''
  if ((rieng || r.billing) === 'mot_lan') return m.map
  const bo = (r.merge_sides ? 'lr' : '') + (r.merge_front_back ? 'fb' : ''), d = m.zone.match(/(?:_[lrfb])+$/)
  return m.map + ':' + (d && bo ? [m.zone.slice(0, d.index), ...d[0].slice(1).split('_').filter(x => !bo.includes(x))].join('_') : m.zone)
}
export function keHoach(markers, rules, gia = {}) {
  const o = new Map()
  markers.filter(m => m.kind === 'dich_vu' && m.state === 'ke_hoach').forEach(m => {
    const k = m.service ?? m.item_name, x = o.get(k) ?? { service: m.service, name: m.item_name, gia: +(m.unit_price ?? gia[m.service] ?? 0), vung: [], lan: new Set(), map: m.map }
    if (!x.vung.includes(tenVung(m))) x.vung.push(tenVung(m))
    x.lan.add(khoaGom(m, rules)); o.set(k, x)
  })
  return [...o.values()].map(x => ({ ...x, lan: x.lan.size, tien: x.lan.size * x.gia }))
}

/* ---- hình ---- */
function Vung({ z, map, ms, chon, onZone }) {
  const a = ms.filter(m => m.map === map && m.zone === z.id), v = a.find(x => x.kind === 'tinh_trang' && x.state !== 'da_lam') || a.find(x => x.state === 'da_lam') || a[0]
  const kh = a.some(x => x.state === 'ke_hoach'), c = chon.includes(z.id), dam = !v ? 1 : { nhe: .28, vua: .42, nang: .62 }[v.severity] || (v.state === 'ke_hoach' ? .2 : .42)
  return <path d={z.d} data-z={z.id} {...(onZone && { tabIndex: 0, role: 'button', 'aria-pressed': c, onClick: () => onZone(z.id), onKeyDown: e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onZone(z.id) } } })} aria-label={`${z.ten}${a.length ? `, ${a.length} mốc` : ''}`}
    fill={v ? v.color : z.ngoai ? '#e9edf5' : '#fff'} fillOpacity={dam} stroke={c ? '#6d28d9' : kh ? v.color : '#b9c4d8'} strokeWidth={c ? 2.6 : kh ? 2 : 1} strokeDasharray={kh && !c ? '5 3' : undefined}><title>{z.ten}{a.length > 0 && `: ${a.map(x => x.item_name).join(', ')}`}</title></path>
}
function Hinh({ map, te, ms, strokes, chon = [], onZone, ve }) {
  const [net, setNet] = useState(null), ref = useRef(null)
  const diem = e => { const s = e.currentTarget, p = s.createSVGPoint(); p.x = e.clientX; p.y = e.clientY; const q = p.matrixTransform(s.getScreenCTM().inverse()); return [Math.round(q.x * 10) / 10, Math.round(q.y * 10) / 10] }
  const but = side => ve && { className: 'hs-sd ve', onPointerDown: e => { e.preventDefault(); e.currentTarget.setPointerCapture(e.pointerId); ref.current = [diem(e)]; setNet({ side, points: ref.current }) }, onPointerMove: e => { if (ref.current && ref.current.length < 1500) { ref.current = [...ref.current, diem(e)]; setNet({ side, points: ref.current }) } }, onPointerUp: () => { if (ref.current?.length > 2) ve.xong({ map, side, color: ve.mau, width: 3, points: ref.current }); ref.current = null; setNet(null) }, onPointerCancel: () => { ref.current = null; setNet(null) } }
  const duong = side => [...strokes.filter(s => s.map === map && s.side === side), ...(net?.side === side ? [{ color: ve.mau, width: 3, points: net.points }] : [])].map((s, i) => <polyline key={i} points={s.points.map(p => p.join(',')).join(' ')} fill="none" stroke={s.color} strokeWidth={s.width} strokeLinecap="round" strokeLinejoin="round" pointerEvents="none" />)
  const v = z => <Vung key={z.id} z={z} map={map} ms={ms} chon={chon} onZone={ve ? undefined : onZone} />
  if (map === 'mat') return <><svg className="hs-sd" viewBox="0 0 360 446" role="group" aria-label="Sơ đồ mặt" {...but('')}><defs><clipPath id="sd-mat"><path d={VIEN} /></clipPath></defs>{MAT.filter(z => z.ngoai).map(v)}<path d={VIEN} fill="#fff" /><g clipPath="url(#sd-mat)">{MAT.filter(z => !z.ngoai).map(v)}</g><path d={VIEN} fill="none" stroke="#6b7a99" strokeWidth="1.8" pointerEvents="none" /><g dangerouslySetInnerHTML={{ __html: NETMAT }} />{duong('')}</svg><div className="kh-fx kh-mu kh-sm hs-ph"><span>Bên phải của khách</span><span className="kh-r">Bên trái của khách</span></div></>
  if (map === 'cothe') return <div className="hs-ct">{[['Mặt trước', TRUOC, 'front'], ['Mặt sau', SAU, 'back']].map(([t, z, side]) => <figure key={side}><svg className="hs-sd" viewBox="14 0 172 430" role="group" aria-label={`Sơ đồ cơ thể ${t.toLowerCase()}`} {...but(side)}>{z.map(v)}{duong(side)}</svg><figcaption className="kh-mu">{t}</figcaption></figure>)}</div>
  return <div className="hs-rg">{(te ? RANG_TE : RANG).map((h, i) => <div key={i} className={`hs-hr${te ? ' te' : ''}`}>{h.map(n => {
    const z = `R${n}`, a = ms.filter(m => m.map === 'rang' && m.zone === z), t = a.find(x => x.kind === 'tinh_trang' && x.state !== 'da_lam') || a.find(x => x.state === 'da_lam') || a[0], kh = a.some(x => x.state === 'ke_hoach'), c = chon.includes(z), d = n % 10
    const b = d > (te ? 3 : 5) ? 'M4,6 C4,2 28,2 28,6 L30,28 C30,36 24,34 22,44 L18,44 L16,34 L14,44 L10,44 C8,34 2,36 2,28 Z' : d > 3 || (te && d === 3) ? 'M7,6 C7,2 25,2 25,6 L26,26 C26,34 20,36 18,46 L14,46 C12,36 6,34 6,26 Z' : 'M8,4 C8,2 24,2 24,4 L23,24 C22,34 18,38 17,48 L15,48 C14,38 10,34 9,24 Z'
    return <button type="button" key={n} data-z={z} disabled={!onZone} aria-pressed={c} aria-label={`${VUNG[`rang:${z}`]}${a.length ? `, ${a.length} mốc` : ''}`} title={a.map(x => x.item_name).join(', ')} className={c ? 'on' : ''} onClick={() => onZone(z)}>{i > 0 && <small>{n}</small>}<svg viewBox="0 0 32 50" style={i ? undefined : { transform: 'scaleY(-1)' }}><path d={b} fill={t ? t.color : '#fff'} fillOpacity={t ? ({ nhe: .28, vua: .42, nang: .62 }[t.severity] || (t.state === 'ke_hoach' ? .2 : .42)) : 1} stroke={t ? t.color : '#94a3b8'} strokeDasharray={kh ? '4 2' : undefined} strokeWidth="1.5" /></svg>{!i && <small>{n}</small>}</button>
  })}</div>)}</div>
}

/* ---- trình chiếu cho khách ---- */
function TrinhChieu({ ten, ngay, map0, ms, strokes, kh, gia, onClose }) {
  const [i, setI] = useState(0), [sau, setSau] = useState(false), [hien, setHien] = useState(false), k = i ? kh[i - 1] : null, tong = kh.reduce((a, x) => a + x.tien, 0)
  useEffect(() => { const f = e => { if (e.key === 'Escape') onClose(); if (e.key === 'ArrowRight') setI(x => Math.min(kh.length, x + 1)); if (e.key === 'ArrowLeft') setI(x => Math.max(0, x - 1)) }; document.addEventListener('keydown', f); return () => document.removeEventListener('keydown', f) }, [onClose, kh.length])
  const vung = k ? ms.filter(m => m.kind === 'dich_vu' && m.state === 'ke_hoach' && (m.service ?? m.item_name) === (k.service ?? k.name)) : null, o = m => !vung || vung.some(x => x.map === m.map && x.zone === m.zone), map = vung?.[0]?.map ?? map0
  const xem = ms.filter(m => (sau ? (k ? vung.includes(m) : m.kind === 'dich_vu') : m.kind === 'tinh_trang' && o(m)))
  return createPortal(<div className="kh hs-cz" role="dialog" aria-modal="true" aria-label="Trình chiếu"><header className="kh-fx"><b style={{ fontSize: 17 }}>Kế hoạch điều trị của {ten}</b><span className="kh-mu">{dmy(ngay)}</span><span className="kh-r kh-fx"><Seg label="Xem" value={sau} onChange={setSau} options={[[false, 'Hiện trạng'], [true, 'Sẽ làm']]} />{gia && <Check checked={hien} onChange={setHien}>Hiện giá</Check>}<Btn onClick={onClose}>Thoát</Btn></span></header>
    <div className="hs-czb"><div className="hs-czh"><Hinh map={map} te={map === 'rang' && xem.some(rangSua) && !xem.some(m => m.map === 'rang' && !rangSua(m))} ms={xem} strokes={i ? [] : strokes} /></div><div className="kh-stk" style={{ alignContent: 'center', gap: 14 }}>{k ? <><h2 style={{ fontSize: 26 }}>{k.name}</h2><div style={{ fontSize: 16 }}>{k.vung.join(', ')}</div><div className="kh-fx">{[...new Set(ms.filter(m => m.kind === 'tinh_trang' && m.state !== 'da_lam' && o(m)).map(m => m.item_name))].map(t => <Tag key={t} plain tone="wa">Đang có: {t.toLowerCase()}</Tag>)}</div>{hien && k.gia > 0 && <b style={{ fontSize: 20 }}>{vnd(k.tien)} một buổi</b>}</>
      : <><h2 style={{ fontSize: 26 }}>Tình trạng và kế hoạch</h2>{kh.map((x, n) => <div key={n} className="kh-fx" style={{ fontSize: 16 }}><b>{n + 1}. {x.name}</b><span className="kh-mu">{x.vung.join(', ')}</span>{hien && x.gia > 0 && <b className="kh-r">{vnd(x.tien)}</b>}</div>)}{!kh.length && <span className="kh-mu">Chưa có dịch vụ trong kế hoạch.</span>}{hien && tong > 0 && <div className="kh-fx hs-tg" style={{ fontSize: 18 }}><b>Tổng một buổi</b><b className="kh-r">{vnd(tong)}</b></div>}</>}</div></div>
    <footer className="kh-fx"><Btn disabled={!i} onClick={() => setI(i - 1)}>‹ Trước</Btn><span className="kh-mu">Trang {i + 1}/{kh.length + 1}</span><Btn p disabled={i >= kh.length} onClick={() => setI(i + 1)}>Tiếp ›</Btn></footer></div>, document.body)
}

/** Một vùng đã ghi gì qua từng ngày. Chỉ gồm phần đã lưu. */
function LichSuVung({ khach, map, zone, ten }) {
  const [l, setL] = useState(null)
  useEffect(() => { let on = true; setL(null); getLichSuVung(khach, map, zone).then(r => on && setL(r.data.results)).catch(() => on && setL(false)); return () => { on = false } }, [khach, map, zone])
  return <Card title={`Lịch sử ${ten.toLowerCase()}`}><div className="kh-bd kh-stk kh-sm">{l === null ? <span className="kh-mu">Đang tải…</span> : l === false ? <span className="kh-mu">Không tải được, bấm lại vùng này.</span> : <>{l.map((m, i) => <div key={i}><b>{dmy(m.chart_date)}</b> {m.item_name}, {NOTRANG(m).toLowerCase()}{m.severity && `, ${MUC_TEN[m.severity].toLowerCase()}`}{[m.product, m.dose].some(Boolean) && <div>{[m.product, m.dose].filter(Boolean).join(', ')}</div>}{m.note && <div className="kh-mu">{m.note}</div>}{m.created_by_name && <div className="kh-mu">{m.created_by_name}</div>}</div>)}{!l.length && <span className="kh-mu">Vùng này chưa ghi gì.</span>}</>}</div></Card>
}

/** khach: {id, name}. buoi: {id, ngay, khoa} khi mở từ Buổi khám. onDon(dòng dịch vụ): mở form lên đơn. onDem: báo số mốc ra ngoài tab. */
export default function SoDo({ khach, buoi, onDon, onDem }) {
  const can = useCan(), [mau, setMau] = useState(null), [ds, setDs] = useState(null), [hong, setHong] = useState(false), hom = buoi?.ngay || today()
  const [ngay, setNgay] = useState(hom), [d, setD] = useState(null), [ban, setBan] = useState(false), [busy, setBusy] = useState(false), [lui, setLui] = useState([]), [chieu, setChieu] = useState(false)
  const [map, setMap] = useState('mat'), [che, setChe] = useState('cham'), [chon, setChon] = useState([]), [f, setF] = useState({ kind: 'tinh_trang', ma: null, state: 'hien_tai', severity: '', note: '', product: '', dose: '', surfaces: [] }), [te, setTe] = useState(null), [giu, setGiu] = useState(false), [but, setBut] = useState('#dc2626')
  const set = x => setF(o => ({ ...o, ...x })), kid = khach.id

  const tai = useCallback(() => { setHong(false); return Promise.all([getMauSoDo(), getCacSoDo(kid)]).then(([m, l]) => { setMau(m.data); setDs(l.data.results); setMap(x => (m.data.maps.find(y => y.map === x)?.is_active ? x : m.data.maps.find(y => y.is_active)?.map ?? x)) }).catch(() => setHong(true)) }, [kid])
  useEffect(() => { tai() }, [tai])
  const cac = useMemo(() => [...new Set([hom, ...(ds ?? []).map(x => x.chart_date)])].sort().reverse(), [ds, hom]), tai1 = ds?.find(x => x.chart_date === ngay)?.id, vt = cac.indexOf(ngay)
  const turn = useRef(0)
  const mo = useCallback(async () => { const me = ++turn.current; setLui([]); setBan(false); setChon([]); if (!tai1) return setD({ ...TRONG }); setD(null); try { const r = await getSoDo(tai1); if (me === turn.current) setD(r.data) } catch { if (me === turn.current) setHong(true) } }, [tai1])
  const san = !!ds
  useEffect(() => { if (san) mo() }, [mo, san])
  const n = d?.markers.length ?? 0
  useEffect(() => { if (d && ngay === hom) onDem?.(n) }, [d, n, ngay, hom, onDem])

  const sua = can('charts.update') && ngay === hom && !buoi?.khoa
  const doi = x => { setLui(o => [...o.slice(-49), { markers: d.markers, strokes: d.strokes }]); setD(o => ({ ...o, ...x })); setBan(true) }
  const luu = async (d1, im) => {
    let o = d1
    if (!o.id) { const r = await taoSoDo(kid, { chart_date: hom, ...(buoi && { appointment: buoi.id }) }); if (r.data.markers.length || r.data.strokes.length) throw new Error('trung'); o = { ...o, id: r.data.id, version: r.data.version } }
    const r = await luuSoDo(o.id, { version: o.version, markers: o.markers.map(m => ({ ...(m.id > 0 && { id: m.id }), map: m.map, zone: m.zone, zone_name: m.zone_name, kind: m.kind, condition: m.condition, service: m.service, severity: m.severity, state: m.state, surfaces: m.surfaces, note: m.note, product: m.product, dose: m.dose })), strokes: o.strokes.map(({ map: a, side, color, width, points }) => ({ map: a, side, color, width, points })) })
    if (!im) { setD(r.data); setLui([]); setBan(false); getCacSoDo(kid).then(l => { turn.current++; setDs(l.data.results) }).catch(() => {}) }
    toast.success(`Đã lưu sơ đồ ngày ${dmy(hom)}`)
  }
  const baoHong = e => (e.message === 'trung' || e.response?.status === 409 ? toast.error('Người khác vừa sửa sơ đồ này. Bấm Tải bản mới rồi ghi lại phần của bạn.', { duration: 7000 }) : showErr(e))
  const bam = async () => { setBusy(true); try { await luu(d) } catch (e) { baoHong(e); setHong(e.message === 'trung' || e.response?.status === 409 ? 'moi' : false) } finally { setBusy(false) } }
  // rời trang khi chưa bấm Lưu: tự lưu, không để mất
  const cho = useRef(null); useEffect(() => { cho.current = ban ? () => luu(d, true).catch(e => toast.error(`Sơ đồ chưa lưu được: ${e.message === 'trung' || e.response?.status === 409 ? 'người khác vừa sửa' : errText(e)}`, { duration: 7000 })) : null })
  useEffect(() => { const h = e => { if (cho.current) e.preventDefault() }; window.addEventListener('beforeunload', h); return () => { window.removeEventListener('beforeunload', h); cho.current?.() } }, [])

  if (hong === true) return <Failed onRetry={() => { tai(); mo() }} />
  if (!mau || !ds || !d) return <Loading />
  const maps = mau.maps.filter(m => m.is_active), ms = d.markers.filter(m => m.map === map), nhomTT = map === 'rang' ? 'rang' : 'da', dsTT = mau.conditions[nhomTT] ?? [], gia = Object.fromEntries(mau.services.map(s => [s.id, s.unit_price])), rules = ban || !d.billing_rules ? mau.billing_rules : d.billing_rules
  if (!maps.length) return <div className="kh-note">Chưa bật loại sơ đồ nào trong Cài đặt.</div>
  const kh = keHoach(d.markers, rules, gia), tien = mau.sees_price, muc = f.ma && (f.kind === 'tinh_trang' ? dsTT : mau.services).find(x => x.id === f.ma)
  const them = (kind, x, o) => {
    const moi = [...d.markers]
    chon.forEach(z => {
      const co = moi.findIndex(m => m.map === map && m.zone === z && m.kind === kind && (kind === 'tinh_trang' ? m.condition : m.service) === x.id)
      const g = { state: o.state, severity: kind === 'tinh_trang' ? o.severity || '' : '', note: o.note || '', product: kind === 'dich_vu' ? o.product || '' : '', dose: kind === 'dich_vu' ? o.dose || '' : '', surfaces: map === 'rang' ? o.surfaces ?? [] : [] }
      if (co >= 0) moi[co] = { ...moi[co], state: g.state, severity: g.severity || moi[co].severity, note: g.note || moi[co].note, product: g.product || moi[co].product, dose: g.dose || moi[co].dose, surfaces: g.surfaces.length ? g.surfaces : moi[co].surfaces }
      else moi.push({ id: -Date.now() - moi.length, map, zone: z, zone_name: VUNG[`${map}:${z}`], kind, condition: kind === 'tinh_trang' ? x.id : null, service: kind === 'dich_vu' ? x.id : null, item_name: x.name, color: x.color || '#6d28d9', unit_price: kind === 'dich_vu' ? x.unit_price : null, ...g })
    })
    doi({ markers: moi }); set({ note: '', dose: '', surfaces: [] }); if (!giu) setChon([])
  }
  const treEm = te ?? (d.markers.some(rangSua) && !d.markers.some(m => m.map === 'rang' && !rangSua(m))), cum = Object.values(ms.reduce((o, m) => { (o[m.kind + m.item_name + m.state] ??= []).push(m); return o }, {})), ten = chon.map(z => VUNG[`${map}:${z}`])
  const di = k => { if (ban) return toast('Lưu sơ đồ trước khi xem ngày khác.'); setNgay(cac[vt + k]) }
  const nhat = (mau.templates[nhomTT] ?? []).slice(0, 8)
  return <>
    <div className="kh-fx"><Seg label="Loại sơ đồ" value={map} onChange={k => { setMap(k); setChon([]); setChe('cham'); set({ ma: null }) }} options={maps.map(m => [m.map, m.name])} />
      {map === 'rang' && <Seg label="Bộ răng" value={treEm} onChange={k => { setTe(k); setChon([]) }} options={[[false, 'Người lớn'], [true, 'Trẻ em']]} />}
      {sua && map !== 'rang' && <Seg label="Kiểu ghi" value={che} onChange={k => { setChe(k); setChon([]) }} options={[['cham', 'Chọn vùng'], ['ve', 'Nét vẽ']]} />}
      <span className="kh-fx" style={{ gap: 3 }}><Btn aria-label="Ngày trước" disabled={vt >= cac.length - 1} onClick={() => di(1)}>‹</Btn><span className="kh-btn" style={{ pointerEvents: 'none' }}><b>{dmy(ngay)}</b>{ngay === hom && (buoi ? ' buổi này' : ' hôm nay')}</span><Btn aria-label="Ngày sau" disabled={vt <= 0} onClick={() => di(-1)}>›</Btn></span>
      <span className="kh-r kh-fx">{hong === 'moi' && <Btn onClick={() => { setHong(false); tai().then(mo) }}>Tải bản mới</Btn>}{sua && <Btn disabled={!lui.length} onClick={() => { const o = lui.at(-1); setLui(lui.slice(0, -1)); setD({ ...d, ...o }); setBan(true) }}>Hoàn tác</Btn>}{can('charts.update') && <Btn disabled={!d.markers.length} onClick={() => setChieu(true)}>Trình chiếu cho khách</Btn>}{sua && <Btn p disabled={!ban || busy} onClick={bam}>{busy ? 'Đang lưu…' : ban ? 'Lưu' : 'Đã lưu'}</Btn>}</span></div>
    {!can('charts.update') ? <div className="kh-note">Vai của bạn chỉ xem sơ đồ.</div> : ngay !== hom ? <div className="kh-note">Đang xem ngày cũ, không sửa được.</div> : buoi?.khoa && <div className="kh-note">Buổi này đã kết thúc, chỉ xem.</div>}
    <div className="hs-sdg"><section className="kh-card kh-bd hs-sdh"><Hinh map={map} te={treEm} ms={ms} strokes={d.strokes} chon={chon} onZone={z => setChon(o => (o.includes(z) ? o.filter(x => x !== z) : sua ? [...o, z] : [z]))} ve={sua && che === 've' ? { mau: but, xong: s => doi({ strokes: [...d.strokes, s] }) } : undefined} />
      {sua && che === 'cham' && <div className="kh-chip" style={{ justifyContent: 'center' }}>{(map === 'rang' && treEm ? NHOM_TE : NHOM[map]).map(([t, z]) => <Btn s key={t} onClick={() => setChon(o => [...new Set([...o, ...z])])}>{t}</Btn>)}{chon.length > 0 && <Btn s onClick={() => setChon([])}>Bỏ chọn</Btn>}</div>}
      {sua && che === 've' && <div className="kh-chip" style={{ justifyContent: 'center' }}>{['#dc2626', '#1d4ed8', '#15803d', '#17213a'].map(c => <button type="button" key={c} className={`hs-cl${but === c ? ' on' : ''}`} style={{ background: c }} aria-label={`Màu bút ${c}`} aria-pressed={but === c} onClick={() => setBut(c)} />)}<Btn s disabled={!d.strokes.some(s => s.map === map)} onClick={() => { const i = d.strokes.findLastIndex(s => s.map === map); doi({ strokes: d.strokes.filter((_, k) => k !== i) }) }}>Xoá nét cuối</Btn></div>}</section>
      <div className="kh-stk">
        {!sua && !chon.length && <div className="kh-note">Bấm vào một vùng để xem đã làm gì qua các ngày.</div>}{sua && che === 'cham' && <Card title={chon.length ? `${chon.length} vùng đang chọn` : 'Bấm vào sơ đồ để chọn vùng'}>{!chon.length ? <div className="kh-bd kh-mu">Chọn một hoặc nhiều vùng, rồi ghi tình trạng hoặc dịch vụ.</div> : <div className="kh-bd kh-stk" style={{ gap: 12 }}>
          <div className="kh-sm">{ten.slice(0, 6).join(', ')}{ten.length > 6 && ` và ${ten.length - 6} vùng nữa`}</div>
          {nhat.length > 0 && <div className="kh-chip"><span>Hay dùng</span>{nhat.map(t => <Btn s key={t.id} onClick={() => them('tinh_trang', { id: t.condition, name: t.condition_name, color: t.color }, { state: t.state, severity: t.severity })}>{t.condition_name}{t.severity && ` ${MUC_TEN[t.severity].toLowerCase()}`}, {TT[t.state][0].toLowerCase()}</Btn>)}</div>}
          <Seg label="Ghi gì" value={f.kind} onChange={k => set({ kind: k, ma: null, state: k === 'tinh_trang' ? 'hien_tai' : 'ke_hoach' })} options={[['tinh_trang', 'Tình trạng'], ['dich_vu', 'Dịch vụ']]} />
          <div className="kh-chip">{(f.kind === 'tinh_trang' ? dsTT : mau.services).map(x => <Nut key={x.id} on={f.ma === x.id} onClick={() => set({ ma: x.id })}><i className="hs-ch2" style={{ background: x.color || '#6d28d9' }} />{x.name}</Nut>)}</div>
          <div className="kh-fx"><Seg label="Trạng thái mốc" value={f.state} onChange={k => set({ state: k })} options={f.kind === 'tinh_trang' ? [['hien_tai', 'Hiện tại'], ['da_lam', 'Đã hết']] : [['ke_hoach', 'Kế hoạch'], ['da_lam', 'Đã làm']]} />{f.kind === 'tinh_trang' && <Seg label="Mức độ" value={f.severity} onChange={k => set({ severity: f.severity === k ? '' : k })} options={MUC} />}</div>
          {map === 'rang' && <div className="kh-chip"><span>Mặt răng</span>{MATRANG.map(([k, l]) => <Nut key={k} on={f.surfaces.includes(k)} onClick={() => set({ surfaces: f.surfaces.includes(k) ? f.surfaces.filter(x => x !== k) : [...f.surfaces, k] })}>{l}</Nut>)}</div>}
          {f.kind === 'dich_vu' && <div className="kh-fx" style={{ flexWrap: 'nowrap' }}><label className="kh-f" style={{ flex: 2 }}><span>Sản phẩm</span><input className="kh-in" maxLength={200} value={f.product} placeholder="Ví dụ: PRP, meso" onChange={e => set({ product: e.target.value })} /></label><label className="kh-f" style={{ flex: 1 }}><span>Liều mỗi vùng</span><input className="kh-in" maxLength={100} value={f.dose} placeholder="Ví dụ: 0,5 ml" onChange={e => set({ dose: e.target.value })} /></label></div>}
          <label className="kh-f"><span>Ghi chú</span><input className="kh-in" maxLength={500} value={f.note} onChange={e => set({ note: e.target.value })} /></label>
          {mau.note_presets.length > 0 && <div className="kh-chip">{mau.note_presets.slice(0, 8).map(c => <Btn s key={c.id} onClick={() => set({ note: [f.note, c.text].filter(Boolean).join(', ') })}>{c.text}</Btn>)}</div>}
          <div className="kh-fx"><Check checked={giu} onChange={setGiu}>Giữ vùng đang chọn</Check><span className="kh-r"><Btn p disabled={!muc} onClick={() => them(f.kind, muc, f)}>Thêm</Btn></span></div></div>}</Card>}
        {chon.length === 1 && <LichSuVung khach={kid} map={map} zone={chon[0]} ten={ten[0]} />}
        <Card title={`Đã ghi ${ms.length} mốc`}>{cum.map(a => <div key={a[0].id} className="hs-mc"><i className={`hs-ch2 ${a[0].state === 'ke_hoach' ? 'kehoach' : ''}`} style={{ '--k': a[0].color }} /><div><span><b>{a[0].item_name}</b> <span className={`kh-tag xs ${TT[a[0].state][1]}`}>{NOTRANG(a[0])}</span></span>
          <div className="kh-sm">{a.map(m => <span key={m.id} className="hs-vz">{tenVung(m)}{m.dose && `: ${m.dose}`}{m.severity && ` (${MUC_TEN[m.severity].toLowerCase()})`}{m.surfaces?.length > 0 && ` (${m.surfaces.map(x => MATRANG.find(y => y[0] === x)?.[1].toLowerCase()).join(', ')})`}{sua && <button type="button" aria-label={`Bỏ ${m.item_name} ở ${tenVung(m)}`} onClick={() => doi({ markers: d.markers.filter(x => x !== m) })}>✕</button>}</span>)}</div>
          {[...new Set(a.map(m => m.product).filter(Boolean))].map(x => <div key={x} className="kh-sm">Sản phẩm: {x}</div>)}
          {[...new Set(a.map(m => m.note).filter(Boolean))].map(x => <div key={x} className="kh-mu kh-sm">{x}</div>)}</div></div>)}{!cum.length && <div className="kh-bd kh-mu">Chưa đánh dấu vùng nào.</div>}</Card>
        {kh.length > 0 && <Card title="Kế hoạch điều trị"><div className="kh-bd kh-stk">{kh.map(k => <div key={k.service ?? k.name} className="kh-fx" style={{ flexWrap: 'nowrap' }}><div><b>{k.name}</b><div className="kh-mu kh-sm">{k.vung.join(', ')}</div></div><span className="kh-r" style={{ whiteSpace: 'nowrap' }}>{!tien ? `${k.lan} lần` : k.gia ? `${k.lan > 1 ? `${k.lan} × ` : ''}${vnd(k.gia)}` : 'Chưa có giá'}</span></div>)}
          {tien && <><div className="kh-fx hs-tg"><b>Tạm tính một buổi</b><b className="kh-r">{vnd(kh.reduce((a, k) => a + k.tien, 0))}</b></div>
            <div className="kh-fx"><Btn s onClick={() => inBaoGia({ khach: khach.name, ngay, kh })}>In báo giá</Btn>{onDon && can('contracts.create') && <Btn s p onClick={() => onDon(kh.filter(k => k.service).map(k => ({ service_id: k.service, name: k.name, unit_price: k.gia, sessions: k.lan })))}>Lên đơn từ kế hoạch</Btn>}</div></>}</div></Card>}
      </div></div>
    {chieu && <TrinhChieu ten={khach.name} ngay={ngay} map0={map} ms={d.markers} strokes={d.strokes} kh={kh} gia={tien} onClose={() => setChieu(false)} />}
  </>
}
