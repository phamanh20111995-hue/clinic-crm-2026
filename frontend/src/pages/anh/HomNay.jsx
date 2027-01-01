/* Ảnh hôm nay, cho Lễ tân, Bác sĩ, KTV: buổi nào còn thiếu góc nào, ảnh chưa biết của ai, ảnh phải che mắt. */
import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { IconUpload } from '@tabler/icons-react'
import { getChuaGan, getHomNay, nhieuAnh, suaAnh } from '../../api/anh'
import { Body, Btn, Card, Empty, Failed, Field, Kpis, Loading, Modal, Seg, Tag, showErr, useUrlState } from '../../components/khung'
import { useSetting } from '../../store/configStore'
import { dmy, today } from '../../utils/timeRange'
import { Bang, useTai } from '../ketoan/chung'
import { TTTag, gio, ngay } from '../lich/chung'
import { ChonTep, DanhDau, MaChup, O, TimKhach, XoaAnh, taiLoat, useGoc } from './HopAnh'
import { cauThieu, loaiOpt, tenAnh } from './chung'

const lucChup = a => +new Date(a.taken_at)
export default function HomNay({ tu = 'letan', canXoa }) {
  const nav = useNavigate(), [f, set] = useUrlState({ xl: '', d: '' }), hn = f.d || today(), [hop, setHop] = useState(null)
  const [d, tai, hong] = useTai(() => getHomNay(hn).then(r => r.data), hn), [c, taiC, hongC] = useTai(() => getChuaGan().then(r => r.data), f.xl), moi = () => { tai(); taiC() }
  if (!d) return <Body>{hong ? <Failed onRetry={tai} /> : <Loading />}</Body>
  const l = d.results, thieu = l.filter(x => x.missing), chuaKy = l.filter(x => !x.consent), dem = x => x.need.filter(n => n.due).flatMap(n => n.angles)
  const cot = [
    { key: 'gio', label: 'Giờ', sort: r => r.at, x: r => gio(r.at), render: r => gio(r.at) },
    { key: 'kh', label: 'Khách hàng', min: 150, sort: r => r.customer_name, render: r => <button type="button" className="kh-lnk" onClick={() => nav(`/kham/${r.id}?tab=anh`)}>{r.customer_name}</button> },
    { key: 'dv', label: 'Dịch vụ', min: 150, sort: r => r.services, render: r => r.services || '—' }, { key: 'nl', label: 'Người làm', sort: r => r.people, render: r => r.people || '—' },
    { key: 'tt', label: 'Trạng thái', sort: r => r.status, render: r => <TTTag a={r} /> },
    { key: 'anh', label: 'Ảnh', min: 210, sort: r => -r.missing, x: r => cauThieu(r.need) || 'Đủ', render: r => { const g = dem(r), co = g.filter(a => a.done).length; return <><Tag tone={!r.missing ? 'ok' : co ? 'wa' : 'rd'}>{r.missing ? `Có ${co} trên ${g.length} góc` : `Đủ ${g.length} góc`}</Tag>{r.missing > 0 && <div className="kh-mu kh-sm">Thiếu {cauThieu(r.need)}</div>}</> } },
    { key: 'ky', label: 'Đồng ý dùng ảnh', sort: r => r.consent, render: r => (r.consent ? <Tag tone="ok">{r.consent}</Tag> : <Tag tone="wa">Chưa ký</Tag>) },
  ]
  const xem = f.xl
  return <Body>
    <Kpis items={[{ label: hn === today() ? 'Buổi hôm nay cần ảnh' : `Buổi ${dmy(hn)} cần ảnh`, value: l.length }, { label: 'Đủ ảnh', value: l.length - thieu.length, tone: 'ok' }, { label: 'Còn thiếu', value: thieu.length, tone: thieu.length ? 'rd' : '', onClick: () => set({ xl: 'thieu' }) },
      { label: 'Chưa ký đồng ý', value: chuaKy.length, tone: chuaKy.length ? 'wa' : '', onClick: () => set({ xl: 'ky' }) }, { label: 'Ảnh chưa gắn khách', value: d.waiting, tone: d.waiting ? 'wa' : '', onClick: () => set({ xl: 'cho' }) }, d.mask > 0 && { label: 'Ảnh cần che mắt', value: d.mask, tone: 'wa', onClick: () => set({ xl: 'che' }) }].filter(Boolean)} />
    <div className="kh-fx"><Seg label="Danh sách" value={xem} onChange={xl => set({ xl })} options={[['', 'Buổi trong ngày'], ['thieu', 'Còn thiếu ảnh'], ['ky', 'Chưa ký'], ['cho', `Ảnh chưa gắn khách ${d.waiting || ''}`], (d.mask > 0 || xem === 'che') && ['che', `Cần che mắt ${d.mask || ''}`]].filter(Boolean)} />
      {!['cho', 'che'].includes(xem) && <input type="date" className="kh-in w0" aria-label="Ngày" value={hn} onChange={e => e.target.value && set({ d: e.target.value === today() ? '' : e.target.value })} />}
      <span className="kh-r"><Btn p={xem === 'cho'} onClick={() => setHop({ k: 'tai' })}><IconUpload size={16} />Tải cả loạt từ máy ảnh</Btn></span></div>
    {xem === 'cho' ? !c ? hongC ? <Failed onRetry={taiC} /> : <Loading /> : <ChuaGan c={c} canXoa={canXoa} onDone={moi} /> : xem === 'che' ? !c ? hongC ? <Failed onRetry={taiC} /> : <Loading /> : <Card title="Khách cho dùng quảng cáo nhưng phải che mắt"><div className="kh-bd kh-stk"><span className="kh-mu">Che xong thì Marketing mới xin dùng được. Ảnh gốc trong hồ sơ giữ nguyên.</span><div className="an-a ba">{c.mask.map(a => <div key={a.id}><button type="button" className="an-o" aria-label={`Che mắt ${a.customer_name} ${tenAnh(a)}`} onClick={() => setHop({ k: 'che', a })}><img src={a.thumb} alt="" /></button><b>{a.customer_name}</b><div className="kh-mu kh-sm">{tenAnh(a)}</div></div>)}{!c.mask.length && <span className="kh-mu">Không còn ảnh nào.</span>}</div></div></Card>
      : <Bang ten={`anh_${tu}`} columns={cot} rows={xem === 'thieu' ? thieu : xem === 'ky' ? chuaKy : l} sort="gio" empty="Không có buổi nào." actions={r => <Btn s p={r.missing > 0} onClick={() => setHop({ k: 'chup', r })}>Chụp</Btn>} />}
    {hop?.k === 'chup' && <MaChup khach={hop.r.customer} buoi={hop.r.id} ten={hop.r.customer_name} coDongY={!!hop.r.consent} onClose={() => setHop(null)} onDone={tai} />}
    {hop?.k === 'che' && <DanhDau a={hop.a} cong="che" onClose={() => setHop(null)} onDone={moi} />}
    {hop?.k === 'tai' && <TaiLoat onClose={() => setHop(null)} onDone={() => { set({ xl: 'cho' }); moi() }} />}
  </Body>
}

function TaiLoat({ onClose, onDone }) {
  const [fs, setFs] = useState([]), [i, setI] = useState(null), max = useSetting('photo.max_image', 20)
  const luu = async () => { const n = fs.length, [h, loi] = await taiLoat(fs, () => ({ source: 'may', image_type: 'khac' }), setI); if (h.length < n) { toast.success(`Đã tải ${n - h.length} tệp`); onDone() } if (h.length) { setFs(h); throw loi } }
  return <Modal title="Tải cả loạt từ máy ảnh" submitText={i != null ? `Đang tải ${i + 1}/${fs.length}` : fs.length ? `Tải lên ${fs.length} tệp` : 'Tải lên'} ready={fs.length > 0} width={520} onClose={onClose} onSubmit={luu}>
    <ChonTep onChon={l => setFs(o => [...o, ...l])}>Kéo cả thư mục ảnh vừa chụp vào đây hoặc bấm để chọn<br /><small>Mỗi ảnh tối đa {max} MB</small></ChonTep>{fs.length > 0 && <div className="kh-fx"><b>Đã chọn {fs.length} tệp</b><button type="button" className="kh-lnk" onClick={() => setFs([])}>Bỏ hết</button></div>}
    <div className="kh-note">Phần mềm đọc giờ chụp trong ảnh rồi gợi ý khách có hẹn quanh giờ đó. Bạn chỉ việc bấm gắn.</div></Modal>
}

/** Ảnh chưa gắn khách: gom các ảnh chụp liền nhau, gợi ý khách có hẹn quanh giờ chụp. */
function ChuaGan({ c, canXoa, onDone }) {
  const [chon, setChon] = useState([]), [loai, setLoai] = useState('truoc'), [khac, setKhac] = useState(null), [ban, setBan] = useState(false), [xoa, setXoa] = useState(false), goc = useGoc()
  const loat = useMemo(() => c.results.reduce((o, a) => { const g = o.at(-1); if (g && lucChup(a) - lucChup(g.at(-1)) < 15 * 6e4) g.push(a); else o.push([a]); return o }, []), [c])
  const co = c.results.filter(a => chon.includes(a.id)), luc = co.length ? co.reduce((t, a) => t + lucChup(a), 0) / co.length : null
  const goiY = luc == null ? [] : c.visits.filter(v => ngay(v.at) === ngay(luc)).map(v => ({ ...v, xa: Math.abs(new Date(v.at) - luc) / 6e4 })).sort((a, b) => a.xa - b.xa).slice(0, 6)
  const gan = async (customer, appointment, ten) => { setBan(true); try { await nhieuAnh(co.map(a => a.id), 'assign', { customer, appointment, image_type: loai }); toast.success(`Đã gắn ${co.length} ảnh cho ${ten}`); setChon([]); setKhac(null); onDone() } catch (e) { showErr(e) } finally { setBan(false) } }
  if (!c.results.length) return <div className="kh-card"><Empty title="Không có ảnh nào chờ gắn khách" /></div>
  return <div className="an-gb"><section className="kh-card"><div className="kh-bd kh-stk">{loat.map(g => { const ids = g.map(a => a.id), het = ids.every(i => chon.includes(i)); return <div key={g[0].id}><div className="kh-fx" style={{ paddingBottom: 6 }}><b>Chụp {gio(g[0].taken_at)}{g.length > 1 && gio(g.at(-1).taken_at) !== gio(g[0].taken_at) && ` đến ${gio(g.at(-1).taken_at)}`} {dmy(ngay(g[0].taken_at))}</b><span className="kh-mu">{g.length} ảnh</span><span className="kh-r"><Btn s onClick={() => setChon(het ? chon.filter(i => !ids.includes(i)) : [...new Set([...chon, ...ids])])}>{het ? 'Bỏ chọn' : 'Chọn cả loạt'}</Btn></span></div>
    <div className="an-a ba">{g.map(a => <div key={a.id} className="kh-stk" style={{ gap: 5 }}><button type="button" className={`an-o${chon.includes(a.id) ? ' ch' : ''}`} aria-pressed={chon.includes(a.id)} aria-label={`Chọn ${a.file_name}`} onClick={() => setChon(chon.includes(a.id) ? chon.filter(i => i !== a.id) : [...chon, a.id])}>{a.media === 'video' ? <i className="vd">Video</i> : <img src={a.thumb} alt="" loading="lazy" />}</button><O label={`Góc chụp ${a.file_name}`} value={a.angle} onChange={angle => suaAnh(a.id, { angle }).then(onDone).catch(showErr)} options={goc} trong="Góc chụp" /></div>)}</div></div> })}</div></section>
    <Card title="Gắn vào khách"><div className="kh-bd kh-stk">{!co.length ? <span className="kh-mu">Chọn ảnh bên trái trước.</span> : <>
      <b>{co.length} ảnh đã chọn</b><Field label="Loại ảnh"><O label="Loại ảnh" value={loai} onChange={setLoai} options={loaiOpt} /></Field>
      <div className="kh-stk" style={{ gap: 6 }}><span className="kh-mu">Khách có mặt gần giờ chụp nhất</span>{goiY.map((v, i) => <div key={v.id} className="kh-row" style={{ padding: '7px 0' }}><span className="g"><b>{v.customer_name}</b><div className="kh-mu kh-sm">{gio(v.at)}, {v.services || 'chưa chọn dịch vụ'}</div></span><Btn s p={!i} disabled={ban} onClick={() => gan(v.customer, v.id, v.customer_name)}>Gắn</Btn></div>)}{!goiY.length && <span>Ngày chụp không có buổi nào.</span>}</div>
      <Field label="Hoặc tìm khách khác"><TimKhach value={khac} onChange={setKhac} /></Field>{khac && <Btn p disabled={ban} onClick={() => gan(khac.id, null, khac.full_name)}>Gắn cho {khac.full_name}</Btn>}
      {canXoa && <div><Btn s d onClick={() => setXoa(true)}>Xoá ảnh đã chọn</Btn></div>}</>}</div></Card>
    {xoa && <XoaAnh ids={co.map(a => a.id)} onClose={() => setXoa(false)} onDone={() => { setChon([]); onDone() }} />}</div>
}
