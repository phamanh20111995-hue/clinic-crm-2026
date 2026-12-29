/* Lịch dạng lưới: ngày, theo nhân viên, tuần, tháng. Bấm ô trống để đặt lịch vào giờ đó. */
import { useEffect, useRef, useState } from 'react'
import { IconChevronLeft, IconChevronRight } from '@tabler/icons-react'
import { getDayNote } from '../../api/letan'
import { getSoLich } from '../../api/lich'
import { useSetting } from '../../store/configStore'
import { addDays, monthRange, today } from '../../utils/timeRange'
import { TT, gio, maTT, ngay, tenNguoi, useKho } from './chung'

const PX = 52, THU = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'], wd = d => (new Date(d + 'T00:00').getDay() + 6) % 7, phut = v => { const d = new Date(v); return d.getHours() * 60 + d.getMinutes() }
export const khoang = (kieu, d) => (kieu === 'tuan' ? [addDays(d, -wd(d)), addDays(d, 6 - wd(d))] : kieu === 'thang' ? monthRange(+d.slice(0, 4), +d.slice(5, 7)) : [d, d])
const song = a => !['cancelled', 'chua_chot'].includes(a.status)

/** Lịch chồng giờ thì chia cột trong đúng cụm chồng nhau. */
function xep(l) {
  const out = []; let cum = [], cols = [], het = 0
  const chot = () => { out.push(...cum.map(([a, i]) => [a, i, cols.length])); cum = []; cols = [] }
  l.forEach(a => { const s = phut(a.scheduled_at); if (s >= het) chot(); let i = cols.findIndex(e => e <= s); if (i < 0) i = cols.push(0) - 1; cols[i] = s + a.minutes; het = Math.max(het, cols[i]); cum.push([a, i]) })
  chot()
  return out
}

function Cot({ rows, d, h0, h1, off, now, moKham, dat }) {
  const top = v => (v / 60 - h0) * PX
  const click = e => { if (!dat || e.target !== e.currentTarget) return; const m = Math.floor((e.clientY - e.currentTarget.getBoundingClientRect().top) / PX * 2) * 30 + h0 * 60; dat(d, `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`) }
  return <div className={`lh-cot${off ? ' off' : ''}`} style={{ height: (h1 - h0) * PX, cursor: dat ? 'cell' : 'default' }} onClick={click} title={dat ? 'Bấm ô trống để đặt lịch' : undefined}>
    {d === today() && <i style={{ top: top(phut(now)) }} />}
    {xep(rows).map(([a, i, n]) => <button type="button" key={a.id} className={`lh-o ${TT[maTT(a)][1]}`} title={`${gio(a.scheduled_at)} ${a.customer_name}, ${a.service_names.join(', ')}`} style={{ top: top(phut(a.scheduled_at)), height: Math.max(22, a.minutes / 60 * PX - 3), left: `${i * 100 / n}%`, width: `calc(${100 / n}% - 4px)` }} onClick={() => moKham(a)}><b>{gio(a.scheduled_at)} {a.customer_name}</b>{a.minutes >= 40 && <span>{a.service_names.join(', ')}</span>}</button>)}
  </div>
}

export default function LuoiLich({ kieu, d, setD, rows, now, moKham, dat, onNote, stamp }) {
  const kho = useKho(), hours = useSetting('appt.hours', [7, 20]), live = rows.filter(song)
  const h0 = Math.min(hours[0], ...live.map(a => Math.floor(phut(a.scheduled_at) / 60))), h1 = Math.max(hours[1], ...live.map(a => Math.min(24, Math.ceil((phut(a.scheduled_at) + a.minutes) / 60))))
  const [th, setTh] = useState(d.slice(0, 7)), [so, setSo] = useState({}), [note, setNote] = useState(null)
  useEffect(() => setTh(d.slice(0, 7)), [d])
  const dau = addDays(th + '-01', -wd(th + '-01')), o42 = Array.from({ length: 42 }, (_, i) => addDays(dau, i))
  useEffect(() => { let on = true; getSoLich({ from: dau, to: addDays(dau, 41) }).then(r => on && setSo(r.data)).catch(() => {}); return () => { on = false } }, [dau, stamp])
  useEffect(() => { let on = true; getDayNote(d).then(r => on && setNote(r.data)).catch(() => on && setNote(null)); return () => { on = false } }, [d, stamp])
  const shift = n => { const [y, m] = th.split('-').map(Number), x = new Date(y, m - 1 + n, 1); setTh(`${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, '0')}`) }
  const by = x => live.filter(a => ngay(a.scheduled_at) === x)
  const nghi = new Set(note?.summary?.nhan_vien_nghi?.map(x => x.name) ?? [])
  const nv = kieu === 'nv' && [...kho.bs.map(u => [u, 'bs']), ...kho.ktv.map(u => [u, 'ktv'])]
  const cols = nv ? [...nv.map(([u, loai]) => ({ k: u.id, n: tenNguoi(u), d, l: by(d).filter(a => [a.doctor, a.bs_dieu_tri, a.ktv].includes(u.id)), off: nghi.has(u.display_name), moi: loai === 'bs' ? { bs: u.id, doctor: u.id } : { ktv: u.id } })), { k: 0, n: 'Chưa xếp người', d, l: by(d).filter(a => !a.doctor && !a.bs_dieu_tri && !a.ktv) }]
    : (kieu === 'tuan' ? Array.from({ length: 7 }, (_, i) => addDays(khoang('tuan', d)[0], i)) : [d]).map(x => ({ k: x, n: `${THU[wd(x)]} ${x.slice(8)}/${x.slice(5, 7)}`, d: x, l: by(x) }))
  const rong = cols.map(c => Math.min(240, Math.max(118, 80 * Math.max(1, ...xep(c.l).map(x => x[2])))))      // cột nhiều lịch chồng giờ thì rộng hơn
  const khung = useRef(null), coNay = kieu !== 'thang' && cols.some(c => c.d === today())
  useEffect(() => { if (khung.current) khung.current.scrollTop = coNay ? Math.max(0, (new Date().getHours() - h0 - 1) * PX) : 0 }, [kieu, d, coNay])
  const toi = rows.filter(a => a.status !== 'cancelled' || a.cancel_reason === 'khong_den').filter(a => a.status !== 'pending' || new Date(a.scheduled_at) < now), den = toi.filter(a => !['pending', 'cancelled'].includes(a.status)).length
  return <div className="lh-lich kh-fill">
    <div className="kh-lst"><div className="kh-tw" ref={khung}>{kieu === 'thang' ? <div className="lh-thang">{THU.map(t => <b key={t}>{t}</b>)}{o42.map(x => { const l = by(x); return <div key={x} className={`${x.slice(0, 7) === d.slice(0, 7) ? '' : 'mo'}${x === today() ? ' now' : ''}`}><button type="button" onClick={() => setD(x, 'ngay')}>{+x.slice(8)}</button>{l.slice(0, 3).map(a => <button type="button" key={a.id} className={`lh-o2 ${TT[maTT(a)][1]}`} onClick={() => moKham(a)}>{gio(a.scheduled_at)} {a.customer_name}</button>)}{l.length > 3 && <button type="button" className="kh-lnk kh-sm" onClick={() => setD(x, 'ngay')}>và {l.length - 3} lịch</button>}</div> })}</div>
      : <div className="lh-luoi" style={{ '--c': `56px ${rong.map(w => `minmax(${w}px, 1fr)`).join(' ')}`, minWidth: 56 + rong.reduce((s, w) => s + w, 0) }}><div className="h"><span />{cols.map(c => <b key={c.k} className={!nv && c.d === today() ? 'now' : ''}>{c.n}<small>{c.l.length} lịch{c.off ? ', nghỉ phép' : ''}</small></b>)}</div>
        <div className="t"><div>{Array.from({ length: h1 - h0 }, (_, i) => <span key={i} style={{ height: PX }}>{h0 + i}:00</span>)}</div>{cols.map(c => <Cot key={c.k} rows={c.l} d={c.d} h0={h0} h1={h1} off={c.off} now={now} moKham={moKham} dat={dat && ((x, t) => dat({ day: x, time: t, ...c.moi }))} />)}</div></div>}</div></div>
    <div className="lh-phai"><div className="kh-card kh-bd"><div className="kh-fx"><button type="button" className="kh-ic" aria-label="Tháng trước" onClick={() => shift(-1)}><IconChevronLeft size={16} /></button><b style={{ flex: 1, textAlign: 'center' }}>Tháng {+th.slice(5)}/{th.slice(0, 4)}</b><button type="button" className="kh-ic" aria-label="Tháng sau" onClick={() => shift(1)}><IconChevronRight size={16} /></button></div>
      <div className="lh-nho">{THU.map(t => <small key={t}>{t}</small>)}{o42.map(x => <button type="button" key={x} className={`${x === d ? 'on' : ''}${x.slice(0, 7) === th ? '' : ' mo'}`} onClick={() => setD(x)}>{+x.slice(8)}<small>{so[x] || ''}</small></button>)}</div></div>
      <div className="kh-card kh-bd"><div className="kh-fx"><b>Ghi chú ngày {d.slice(8)}/{d.slice(5, 7)}</b><button type="button" className="kh-lnk kh-r" onClick={onNote}>Xem, sửa</button></div><div style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', marginTop: 6 }}>{note?.thong_bao || <span className="kh-mu">Chưa có ghi chú.</span>}</div>{nghi.size > 0 && <div className="kh-sm" style={{ marginTop: 6 }}>Nghỉ: {[...nghi].join(', ')}</div>}</div>
      <div className="kh-card kh-bd"><div className="kh-fx"><span>Tỉ lệ đến</span><b className="kh-r">{toi.length ? Math.round(den / toi.length * 100) : 0}%</b></div><small className="kh-mu">{den} trên {toi.length} lịch đã tới giờ</small></div></div>
  </div>
}
