/* Ảnh, video của khách: thư viện theo buổi và khung so sánh trước sau. Dùng ở Hồ sơ khách và Buổi khám. */
import { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import toast from 'react-hot-toast'
import { IconCamera, IconSignature, IconUpload } from '@tabler/icons-react'
import { getAnh, taiXuong } from '../../../api/anh'
import { Btn, Empty, Failed, Loading, Menu, Pick, Seg, showErr } from '../../../components/khung'
import { useCan, useSetting } from '../../../store/configStore'
import { dmy, today } from '../../../utils/timeRange'
import { useTai } from '../../ketoan/chung'
import { inGiay } from '../../kham/InPhieu'
import { ngay } from '../../lich/chung'
import DongY, { MucTag } from '../../anh/DongY'
import { ChuyenKhach, DanhDau, GanVung, MaChup, SuaAnh, TaiLen, ThungRac, XoaAnh, useGoc } from '../../anh/HopAnh'
import { Hinh, LOAI, LoaiTag, cauThieu, loaiOpt, luuTep, ngayChup, tenAnh, tenTep } from '../../anh/chung'

const KIEU = [['mot', 'Một ảnh'], ['canh', 'Cạnh nhau'], ['truot', 'Trượt'], ['chong', 'Chồng mờ'], ['dong', 'Dòng thời gian']], esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
const LUC = [['gui', 'Khách gửi qua tin nhắn'], ['soi', 'Tư vấn, soi da tại cơ sở'], ['buoi', 'Trong buổi điều trị'], ['khac', 'Chưa gắn buổi']]
const DAU = ['truoc', 'tinh_trang']
/** Cặp mở sẵn: cùng góc, ảnh trước sớm nhất với ảnh sau mới nhất. */
function capSan(l) {
  const x = l.filter(a => a.media === 'anh').sort((a, b) => a.taken_at.localeCompare(b.taken_at)), sau = [...x].reverse().filter(a => a.type === 'sau')
  for (const b of sau) { const a = x.find(y => DAU.includes(y.type) && y.angle === b.angle && y.taken_at <= b.taken_at); if (a) return [a.id, b.id] }
  return [x[0]?.id ?? l[0]?.id ?? null, x.length > 1 ? x.at(-1).id : null]
}

export default function AnhTab({ customer, canUpload, buoi, onChanged }) {
  const [d, tai, hong] = useTai(() => getAnh(customer.id, buoi).then(r => r.data), `${customer.id}-${buoi ?? ''}`), nhacKy = useSetting('photo.remind_consent', true), dongDau = useSetting('photo.stamp', false), goc = useGoc(), [sp, setSp] = useSearchParams()
  const [loai, setLoai] = useState(''), [luc, setLuc] = useState(''), can = useCan(), khongGap = !can('appointments.reception') && !can('appointments.record') && !can('screen.sale'), [g, setG] = useState(''), [chon, setChon] = useState(null), [ab, setAb] = useState([null, null]), [o, setO] = useState(0), [kieu, setKieu] = useState('canh'), [hop, setHop] = useState(null)
  const [zo, setZo] = useState(100), [lech, setLech] = useState([0, 0]), [luoi, setLuoi] = useState(false), [dau, setDau] = useState(true), [tr, setTr] = useState(50), [mo, setMo] = useState(50), keo = useRef(null), dat = useRef(false)
  const l = d?.results ?? [], lucCua = a => { const b = a.appointment && d.visits.find(v => v.id === a.appointment); return b ? (b.no ? 'buoi' : 'soi') : a.source === 'tin' ? 'gui' : a.type === 'soi' ? 'soi' : a.appointment ? 'soi' : 'khac' }
  useEffect(() => { if (!d) return; const co = i => l.some(a => a.id === i); if (!dat.current || !co(ab[0])) { if (l.length) dat.current = true; setAb(capSan(l)) } else if (ab[1] && !co(ab[1])) setAb([ab[0], null]); setChon(c => c && c.filter(co)) }, [d])
  useEffect(() => { dat.current = false; setChon(null) }, [customer.id])
  useEffect(() => { if (d && canUpload && sp.get('chup')) { setHop({ k: 'chup' }); sp.delete('chup'); setSp(sp, { replace: true }) } }, [!!d])
  const nhom = useMemo(() => {
    const x = l.filter(a => (!loai || a.type === loai) && (!luc || lucCua(a) === luc) && (!g || a.angle === g)), m = new Map()
    x.forEach(a => { const k = a.appointment ? `b${a.appointment}` : `${a.source === 'tin' ? 't' : ''}${ngay(a.taken_at)}`; if (!m.has(k)) m.set(k, []); m.get(k).push(a) })
    return [...m.entries()].map(([k, anh]) => { const b = k[0] === 'b' && d.visits.find(v => v.id === anh[0].appointment); return { k, anh, luc: b ? b.at : anh.reduce((t, a) => (a.taken_at > t ? a.taken_at : t), ''), ten: b ? `${b.no ? `Buổi ${b.no}, ` : ''}${b.names}` : k[0] === 'b' ? anh[0].appt_code : k[0] === 't' ? 'Khách gửi qua tin nhắn' : 'Không gắn buổi', phu: b ? `${dmy(ngay(b.at))}, ${b.code}` : dmy(ngay(anh[0].taken_at)) } }).sort((a, b) => b.luc.localeCompare(a.luc))
  }, [d, loai, g, luc])
  if (!d) return hong ? <Failed onRetry={tai} /> : <Loading />

  const a = l.find(x => x.id === ab[0]), b = l.find(x => x.id === ab[1]), dang = o ? b ?? a : a ?? b, sua = canUpload && d.can_edit, bc = buoi ?? d.visits.find(v => ngay(v.at) === today())?.id, doi = () => { tai(); onChanged?.() }, dong = () => setHop(null), thieu = cauThieu(d.need)
  const bam = x => { if (chon) return setChon(chon.includes(x.id) ? chon.filter(i => i !== x.id) : [...chon, x.id]); if (kieu === 'mot' || kieu === 'dong') { setAb([x.id, ab[1]]); setO(0) } else { setAb(o ? [ab[0], x.id] : [x.id, ab[1]]); setO(o ? 0 : 1) } }
  const phong = z => { setZo(z); if (z <= 100) setLech([0, 0]) }, kieuHinh = { transform: `translate(${lech[0]}px,${lech[1]}px) scale(${zo / 100})` }
  const nam = zo > 100 && { onPointerDown: e => { if (e.target.closest('video')) return; e.currentTarget.setPointerCapture(e.pointerId); keo.current = [e.clientX - lech[0], e.clientY - lech[1]] }, onPointerMove: e => keo.current && setLech([e.clientX - keo.current[0], e.clientY - keo.current[1]]), onPointerUp: () => { keo.current = null }, onPointerCancel: () => { keo.current = null } }
  const H = x => <div className="an-h" style={kieuHinh}><Hinh a={x} dau={dau} /></div>, N = (x, k) => <span className="an-n">{k && <i className={`an-k ${k}`}>{k.toUpperCase()}</i>}{tenAnh(x)}</span>, Lu = luoi && <div className="an-l" />, trong = <div className="kh-emp" style={{ height: '100%' }}>Bấm một ảnh bên trái</div>
  const khung = () => {
    if (kieu === 'mot') return <div className={`an-v ${nam ? 'keo' : ''}`} {...nam}><div>{dang ? <>{N(dang)}{H(dang)}{Lu}</> : trong}</div></div>
    if (kieu === 'canh') return <div className={`an-v hai ${nam ? 'keo' : ''}`} {...nam}>{[[a, 'a'], [b, 'b']].map(([x, k]) => <div key={k}>{x ? <>{N(x, k)}{H(x)}{Lu}</> : trong}</div>)}</div>
    if (kieu === 'dong') { const moc = [...l].filter(x => x.media === 'anh' && x.angle === (dang?.angle ?? '') && x.type !== 'soi').sort((x, y) => x.taken_at.localeCompare(y.taken_at)); return <><div className="kh-mu">Góc {dang?.angle_name || 'chưa chọn'}, từ cũ đến mới. Bấm ảnh góc khác bên trái để đổi.</div><div className="an-tl">{moc.map(x => <figure key={x.id}><div><div className="an-h"><Hinh a={x} dau={dau} /></div>{Lu}</div><figcaption><b>{LOAI[x.type]?.[0]}</b><br />{ngayChup(x)}</figcaption></figure>)}</div></> }
    if (!a || !b || a.media === 'video' || b.media === 'video') return <div className="an-v"><div><div className="kh-emp" style={{ height: '100%' }}>Chọn đủ hai ảnh A và B. Video chỉ xem được ở Một ảnh, Cạnh nhau.</div></div></div>
    if (kieu === 'truot') return <><div className={`an-v ${nam ? 'keo' : ''}`} {...nam}><div>{H(b)}<div className="an-h" style={{ clipPath: `inset(0 ${100 - tr}% 0 0)`, background: '#dfe6ee' }}>{H(a)}</div><i className="an-d" style={{ left: `${tr}%` }} />{Lu}{N(a, 'a')}</div></div><label className="kh-fx">Kéo vạch chia<input type="range" min="0" max="100" value={tr} aria-label="Vạch chia" style={{ flex: 1 }} onChange={e => setTr(+e.target.value)} /></label></>
    return <><div className={`an-v ${nam ? 'keo' : ''}`} {...nam}><div>{H(a)}<div className="an-h" style={{ opacity: mo / 100 }}>{H(b)}</div>{Lu}</div></div><label className="kh-fx">Độ rõ ảnh B<input type="range" min="0" max="100" value={mo} aria-label="Độ rõ ảnh B" style={{ flex: 1 }} onChange={e => setMo(+e.target.value)} /></label></>
  }
  const inRa = () => { const x = l.filter(y => chon.includes(y.id) && y.media === 'anh'); if (!x.length) return toast.error('Chọn ít nhất một ảnh, video không in được'); inGiay(`Ảnh ${customer.full_name}`, `<section><h1>Ảnh theo dõi điều trị</h1><div class="p">Khách: ${esc(customer.full_name)}</div><div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">${x.sort((p, q) => p.taken_at.localeCompare(q.taken_at)).map(y => `<figure style="margin:0;break-inside:avoid;text-align:center"><img src="${esc(y.url)}" style="width:100%;max-height:105mm;object-fit:contain"><figcaption>${esc(tenAnh(y))}${y.appointment ? `<br>${esc(d.visits.find(v => v.id === y.appointment)?.names)}` : ''}</figcaption></figure>`).join('')}</div></section>`, 'a4') }
  const xuong = x => taiXuong(x.id).then(r => luuTep(r.data, dongDau && x.media === 'anh' ? `anh-${x.id}.jpg` : tenTep(x))).catch(e => showErr(e, 'Không tải xuống được'))
  const O = (k, x) => <button type="button" className={`an-s${o === k ? ' on' : ''}`} aria-pressed={o === k} onClick={() => setO(k)}><i className={`an-k ${k ? 'b' : ''}`}>{k ? 'B' : 'A'}</i>{x ? tenAnh(x) : 'Chọn ảnh'}</button>

  return <>
    <div className="kh-fx"><MucTag c={d.consent} /><span className="kh-mu">{l.length ? `${l.length} ảnh, video` : ''}</span><span className="kh-r kh-fx">
      <Btn onClick={() => setHop({ k: 'ky' })}><IconSignature size={16} />{d.consent ? 'Xem phiếu đồng ý' : 'Khách ký đồng ý'}</Btn>
      {sua && <Btn onClick={() => setHop({ k: 'tai' })}><IconUpload size={16} />Tải ảnh, video</Btn>}{sua && bc && <Btn p onClick={() => setHop({ k: 'chup' })}><IconCamera size={16} />Chụp bằng điện thoại</Btn>}
      {d.folder && <a className="kh-btn" href={d.folder} target="_blank" rel="noreferrer">Mở thư mục trên Drive</a>}
      {d.can_delete && d.trash > 0 && <Menu label="Thao tác ảnh" items={[[`Thùng rác, ${d.trash} ảnh`, () => setHop({ k: 'rac' })]]} />}</span></div>
    {nhacKy && !d.consent && sua && <div className="kh-note wa kh-fx">Khách chưa ký đồng ý dùng ảnh. Mời khách ký trước khi chụp ảnh đầu tiên.<button type="button" className="kh-lnk" onClick={() => setHop({ k: 'ky' })}>Mở phiếu</button></div>}
    {thieu && <div className="kh-note wa kh-fx">Buổi này còn thiếu ảnh. {thieu}.{sua && <button type="button" className="kh-lnk" onClick={() => setHop({ k: 'chup' })}>Chụp nốt</button>}</div>}
    {!l.length ? <div className="kh-card"><Empty title="Chưa có ảnh nào">{sua && <Btn p onClick={() => setHop({ k: bc ? 'chup' : 'tai' })}>{bc ? 'Chụp bằng điện thoại' : 'Tải ảnh, video'}</Btn>}</Empty></div> : <div className="an-g">
      <section className="kh-card"><div className="kh-bd kh-stk" style={{ gap: 9 }}>
        <div className="kh-fx">{!buoi && <Pick all="Mọi lúc" label="Ảnh lúc nào" value={luc} onChange={setLuc} options={LUC.filter(([k]) => l.some(x => lucCua(x) === k))} />}<Pick all="Mọi loại" label="Loại ảnh" value={loai} onChange={setLoai} options={loaiOpt.filter(([k]) => l.some(x => x.type === k))} /><Pick all="Mọi góc" label="Góc chụp" value={g} onChange={setG} options={goc.filter(([k]) => l.some(x => x.angle === k))} /><span className="kh-r"><Btn s onClick={() => setChon(chon ? null : [])}>{chon ? 'Thôi chọn' : 'Chọn nhiều'}</Btn></span></div>
        {chon && <div className="kh-fx"><b>{chon.length} ảnh</b>{sua && <Btn s disabled={!chon.length} onClick={() => setHop({ k: 'vung' })}>Gắn vùng</Btn>}<Btn s disabled={!chon.length} onClick={inRa}>In, PDF</Btn>{sua && <Btn s disabled={!chon.length} onClick={() => setHop({ k: 'chuyen', ids: chon })}>Chuyển khách</Btn>}{d.can_delete && <Btn s d disabled={!chon.length} onClick={() => setHop({ k: 'xoa', ids: chon })}>Xoá</Btn>}</div>}
        <div className="an-t">{nhom.map(n => <div key={n.k}><div className="kh-fx" style={{ padding: '2px 0 5px' }}><b>{n.ten}</b><span className="kh-mu kh-r">{n.phu}</span></div><div className="an-a">{n.anh.map(x => <div key={x.id}><button type="button" className={`an-o${chon?.includes(x.id) ? ' ch' : ''}`} aria-label={tenAnh(x)} title={[tenAnh(x), x.by, x.notes].filter(Boolean).join('. ')} aria-pressed={chon ? chon.includes(x.id) : undefined} onClick={() => bam(x)}>
          {x.media === 'video' ? <i className="vd">Video</i> : <img src={x.thumb} alt="" loading="lazy" />}{!chon && x.id === ab[0] && <i className="an-k">A</i>}{!chon && x.id === ab[1] && <i className="an-k b">B</i>}<span><LoaiTag a={x} /></span></button>{x.by && <div className="an-ai">{x.by}</div>}</div>)}</div></div>)}{!nhom.length && <Empty title="Không có ảnh khớp" />}</div></div></section>
      <section className="kh-card"><div className="kh-bd kh-stk" style={{ gap: 10 }}>
        <div className="kh-fx">{kieu !== 'mot' && kieu !== 'dong' && <>{O(0, a)}{O(1, b)}<span className="kh-mu">Bấm ảnh bên trái để đặt vào ô đang chọn.</span></>}</div>
        <div className="kh-fx"><Seg label="Cách so sánh" value={kieu} onChange={setKieu} options={KIEU} /><span className="kh-r kh-fx">{kieu !== 'dong' && <><Btn s aria-label="Thu nhỏ" disabled={zo <= 100} onClick={() => phong(zo - 50)}>−</Btn><span>{zo}%</span><Btn s aria-label="Phóng to" disabled={zo >= 400} onClick={() => phong(zo + 50)}>+</Btn></>}<Btn s onClick={() => setLuoi(!luoi)}>{luoi ? 'Tắt lưới' : 'Lưới'}</Btn>{dang?.media === 'anh' && sua && <Btn s onClick={() => setHop({ k: 'dau', a: dang })}>Đánh dấu</Btn>}{dang && sua && <Btn s onClick={() => setHop({ k: 'sua', a: dang })}>Sửa ảnh</Btn>}
          {dang && <Menu label="Thao tác ảnh đang chọn" items={[l.some(x => x.marks.length) && [dau ? 'Ẩn phần đánh dấu' : 'Hiện phần đánh dấu', () => setDau(!dau)], d.can_edit && ['Tải bản gốc', () => xuong(dang)], sua && ['Chuyển sang khách khác', () => setHop({ k: 'chuyen', ids: [dang.id] })], d.can_delete && ['Xoá', () => setHop({ k: 'xoa', ids: [dang.id] })]]} />}</span></div>
        {khung()}{dang?.notes && <div className="kh-note">{dang.notes}</div>}</div></section></div>}
    {hop?.k === 'ky' && <DongY khach={customer} sua={sua} onClose={dong} onDone={doi} />}
    {hop?.k === 'tai' && <TaiLen khach={customer.id} buoi={bc} tin={!buoi && khongGap} visits={d.visits} onClose={dong} onDone={doi} />}
    {hop?.k === 'chup' && bc && <MaChup khach={customer.id} buoi={bc} ten={customer.full_name} coDongY={!nhacKy || !!d.consent} onClose={dong} onDone={doi} />}
    {hop?.k === 'sua' && <SuaAnh a={hop.a} visits={d.visits} onClose={() => setHop(h => (h?.k === 'sua' ? null : h))} onDone={doi} onChuyen={x => setHop({ k: 'chuyen', ids: [x.id] })} />}
    {hop?.k === 'dau' && <DanhDau a={hop.a} onClose={dong} onDone={doi} />}
    {hop?.k === 'vung' && <GanVung ids={chon} onClose={dong} onDone={() => { setChon(null); doi() }} />}
    {hop?.k === 'xoa' && <XoaAnh ids={hop.ids} onClose={dong} onDone={() => { setChon(null); doi() }} />}
    {hop?.k === 'chuyen' && <ChuyenKhach ids={hop.ids} onClose={dong} onDone={() => { setChon(null); doi() }} />}
    {hop?.k === 'rac' && <ThungRac khach={customer.id} onClose={dong} onDone={doi} />}
  </>
}
