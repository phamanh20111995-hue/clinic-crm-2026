/* Kho ảnh khách: mỗi khách một kho, ảnh và video gốc theo từng buổi. Chỉ xem và tải; thêm, sửa thì làm ở hồ sơ khách. */
import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { dungAnh, getAlbum, getKhoKhach, taiXuong } from '../../api/anh'
import { Body, Btn, Drawer, Empty, Failed, Field, Loading, Modal, Page, Pick, Search, Seg, Tag, showErr, useUrlState } from '../../components/khung'
import { useCan, useSetting } from '../../store/configStore'
import { dmy } from '../../utils/timeRange'
import { useTai } from '../ketoan/chung'
import { ngay } from '../lich/chung'
import KhoMkt from './KhoMkt'
import { Hinh, LOAI, LoaiTag, luuTep, nang, tenAnh, tenTep } from './chung'

const TT = { khong: ['Khách không cho đăng', 'rd'], chua: ['Chưa ký phiếu', 'wa'], che: ['Đăng thì phải che mặt', ''] }
/** Khách đã ký cho dùng quảng cáo thì không hiện nhãn gì. */
const TinhTrang = ({ s }) => (TT[s] ? <Tag tone={TT[s][1]}>{TT[s][0]}</Tag> : null)

export default function KhoAnhPage() {
  const can = useCan(), nav = useNavigate(), xem = can('photos.all'), cap = can('photos.library', 'photos.approve'), [f, set] = useUrlState({ kieu: '', q: '', dv: '', tt: '', trong: '', trang: '', kh: '' }), kieu = f.kieu === 'cap' && cap ? 'cap' : xem ? '' : 'cap'
  const tabs = [xem && { key: '', label: 'Từng khách' }, cap && { key: 'cap', label: 'Cặp trước sau để đăng' }].filter(Boolean)
  return <Page title="Ảnh khách" groups={[{ key: 'anh', label: 'Ảnh khách', tabs }]} tab={kieu} onTab={k => set({ kieu: k, kh: '' })}>
    {kieu === 'cap' ? <KhoMkt moKho={tl => nav(`/marketing?tab=kho&tl=${tl}`)} /> : <TungKhach f={f} set={set} />}</Page>
}

function TungKhach({ f, set }) {
  const [q, setQ] = useState(f.q), trang = +f.trang || 1
  useEffect(() => { if (q.trim() === f.q) return; const h = setTimeout(() => set({ q: q.trim(), trang: '' }), 300); return () => clearTimeout(h) }, [q])
  const [d, tai, hong] = useTai(() => getKhoKhach({ q: f.q, service: f.dv, state: f.tt, empty: f.trong, page: trang }).then(r => r.data), JSON.stringify([f.q, f.dv, f.tt, f.trong, trang]))
  if (!d) return <Body>{hong ? <Failed onRetry={tai} /> : <Loading />}</Body>
  const so = Math.ceil(d.total / d.per), loc = f.q || f.dv || f.tt
  return <Body>
    <div className="kh-fx"><Search value={q} onChange={setQ} placeholder={d.names ? 'Tìm tên hoặc mã khách' : 'Tìm mã khách'} /><Pick all="Mọi dịch vụ" label="Dịch vụ" value={f.dv} onChange={dv => set({ dv, trang: '' })} options={d.services.map(s => [String(s.id), s.name])} />
      <Pick all="Mọi tình trạng" label="Cho đăng hay không" value={f.tt} onChange={tt => set({ tt, trang: '' })} options={[['dung', 'Đăng được'], ['khong', 'Chưa ký, không cho đăng']]} /><Pick all="Khách đã có ảnh" label="Có ảnh hay chưa" value={f.trong} onChange={trong => set({ trong, trang: '' })} options={[['1', 'Cả khách chưa có ảnh']]} />
      <span className="kh-mu kh-r">{d.total.toLocaleString('vi-VN')} khách đã mua liệu trình</span></div>
    {!d.results.length ? <div className="kh-card"><Empty title={loc ? 'Không có khách khớp' : 'Chưa có kho ảnh nào'}>{!loc && <span>Khách mua liệu trình và có ảnh thì hiện ở đây.</span>}</Empty></div> : <div className="an-kk an-kn2">{d.results.map(k => <button type="button" key={k.id} className="kh-card an-kc" onClick={() => set({ kh: String(k.id) })}>
      <span className="an-p">{k.cover ? <img src={k.cover} alt="" loading="lazy" /> : <span className="kh-mu">{k.count ? 'Chỉ có video' : 'Chưa có ảnh'}</span>}</span>
      <span className="kh-bd kh-stk" style={{ gap: 5 }}><b>{k.name || k.code}</b><span className="kh-mu kh-sm">{k.name ? `${k.code}, ` : ''}{k.services}</span><span className="kh-sm">{k.count - k.videos} ảnh{k.videos > 0 && `, ${k.videos} video`}{k.last && `, mới nhất ${dmy(ngay(k.last))}`}</span>{k.state && <span><TinhTrang s={k.state} /></span>}</span></button>)}</div>}
    {so > 1 && <div className="kh-fx" style={{ justifyContent: 'center' }}><Btn disabled={trang <= 1} onClick={() => set({ trang: String(trang - 1) })}>Trang trước</Btn><span>{trang} / {so}</span><Btn disabled={trang >= so} onClick={() => set({ trang: String(trang + 1) })}>Trang sau</Btn></div>}
    {f.kh && <Album key={f.kh} id={+f.kh} onClose={() => set({ kh: '' })} />}
  </Body>
}

function Album({ id, onClose }) {
  const nav = useNavigate(), dongDau = useSetting('photo.stamp', false), [d, tai, hong] = useTai(() => getAlbum(id).then(r => r.data), id), [chon, setChon] = useState([]), [loai, setLoai] = useState(''), [mo, setMo] = useState(null), [dem, setDem] = useState(''), [dung, setDung] = useState(false)
  const nhom = useMemo(() => {
    const m = new Map(); (d?.results ?? []).filter(a => !loai || (loai === 'video' ? a.media === 'video' : a.type === loai)).forEach(a => { const k = a.appointment ?? 0; if (!m.has(k)) m.set(k, []); m.get(k).push(a) })
    return [...m.entries()].map(([k, l]) => { const b = d.visits.find(v => v.id === k); return { k, l: l.sort((x, y) => x.taken_at.localeCompare(y.taken_at)), luc: b?.at ?? l[0].taken_at, ten: b ? `${b.no ? `Buổi ${b.no}, ` : ''}${b.names}, ${dmy(ngay(b.at))}` : 'Chưa gắn buổi' } }).sort((a, b) => b.luc.localeCompare(a.luc))
  }, [d, loai])
  const phang = nhom.flatMap(n => n.l), dau = d && <><h2>{d.name || d.code}</h2>{d.name && <Tag plain>{d.code}</Tag>}<TinhTrang s={d.state} /><span className="kh-r kh-fx">{d.folder && <a className="kh-btn" href={d.folder} target="_blank" rel="noreferrer">Mở trên Drive</a>}{d.mine && <Btn onClick={() => nav(`/customers/${id}?tab=anh&from=anh`)}>Mở hồ sơ khách</Btn>}</span></>
  if (!d) return <Drawer label="Kho ảnh" onClose={onClose} head={<h2 style={{ flex: 1 }}>Kho ảnh</h2>}>{hong ? <Failed onRetry={tai} /> : <Loading />}</Drawer>
  const xuong = async l => {
    for (let i = 0; i < l.length; i++) { setDem(l.length > 1 ? `Đang tải ${i + 1}/${l.length}` : 'Đang tải…'); try { const r = await taiXuong(l[i].id); luuTep(r.data, dongDau && l[i].media === 'anh' ? `${d.code}-${l[i].id}.jpg` : d.name ? tenTep(l[i]) : `${d.code}-${l[i].id}.${l[i].ext}`) } catch (e) { showErr(e, `Không tải được ${tenAnh(l[i])}`); break } }
    setDem('')
  }
  const da = d.results.filter(a => chon.includes(a.id)), i = mo == null ? -1 : phang.findIndex(a => a.id === mo), a = phang[i], dangDuoc = ['', 'che'].includes(d.state)
  return <Drawer label={`Kho ảnh ${d.name || d.code}`} onClose={onClose} head={dau} foot={chon.length > 0 && <footer className="an-thanh"><b>Đã chọn {chon.length}, {nang(da.reduce((n, x) => n + x.size, 0))}</b><span className="kh-r kh-fx"><Btn onClick={() => setChon([])}>Bỏ chọn</Btn><Btn p={!d.can_use} disabled={!!dem} onClick={() => xuong(da)}>{dem || 'Tải bản gốc'}</Btn>{d.can_use && <Btn p disabled={!dangDuoc} title={dangDuoc ? undefined : TT[d.state][0]} onClick={() => setDung(true)}>{d.ask ? 'Xin dùng để đăng' : 'Đưa vào Kho tư liệu'}</Btn>}</span></footer>}>
    <div className="kh-stk">
      <div className="kh-fx"><Seg label="Loại" value={loai} onChange={setLoai} options={[['', 'Tất cả'], ...['truoc', 'trong', 'sau'].filter(k => d.results.some(x => x.type === k)).map(k => [k, LOAI[k][0]]), ...(d.results.some(x => x.media === 'video') ? [['video', 'Video']] : [])]} /><span className="kh-r">{phang.length > 0 && <Btn s onClick={() => setChon(chon.length === phang.length ? [] : phang.map(x => x.id))}>{chon.length === phang.length ? 'Bỏ chọn hết' : 'Chọn hết'}</Btn>}</span></div>
      {!phang.length && <div className="kh-card"><Empty title="Chưa có ảnh nào" /></div>}
      {nhom.map(n => <section key={n.k} className="kh-card"><div className="kh-hd"><h3>{n.ten}</h3><Tag plain>{n.l.length}</Tag></div><div className="kh-bd"><div className="an-a ba">{n.l.map(x => <div key={x.id} style={{ position: 'relative' }}><button type="button" className={`an-o${chon.includes(x.id) ? ' ch' : ''}`} aria-label={`Xem ${tenAnh(x)}`} onClick={() => setMo(x.id)}>{x.media === 'video' ? <i className="vd">▶ Video</i> : <img src={x.thumb} alt="" loading="lazy" />}<span><LoaiTag a={x} />{x.used && <Tag tone="ok">{x.used === 'cho' ? 'Chờ duyệt' : 'Trong kho tư liệu'}</Tag>}</span></button>
        <input type="checkbox" className="an-ch" aria-label={`Chọn ${tenAnh(x)}`} checked={chon.includes(x.id)} onChange={e => setChon(e.target.checked ? [...chon, x.id] : chon.filter(y => y !== x.id))} /></div>)}</div></div></section>)}</div>
    {a && <Modal title={tenAnh(a)} width={1080} onClose={() => setMo(null)} extra={<><Btn disabled={i <= 0} aria-label="Xem tấm liền trước" onClick={() => setMo(phang[i - 1].id)}>‹</Btn><span>{i + 1}/{phang.length}</span><Btn disabled={i >= phang.length - 1} aria-label="Xem tấm kế tiếp" onClick={() => setMo(phang[i + 1].id)}>›</Btn><Btn p disabled={!!dem} onClick={() => xuong([a])}>{dem || 'Tải bản gốc'}</Btn></>}>
      <div className="an-v" key={a.id}><div style={{ height: 'min(66vh,680px)' }}><div className="an-h"><Hinh a={a} /></div></div></div><div className="kh-mu kh-sm">{a.size > 0 && `Bản gốc ${nang(a.size)}. `}{a.by && `${a.by} đưa lên. `}{!a.whole && 'Ảnh tải lên trước khi phần mềm giữ bản gốc, đây là bản nét nhất còn lại.'}{a.notes}</div></Modal>}
    {dung && <Dung ids={chon} d={d} onClose={() => setDung(false)} onDone={() => { setChon([]); tai() }} />}
  </Drawer>
}
function Dung({ ids, d, onClose, onDone }) {
  const [v, setV] = useState('')
  return <Modal title={d.ask ? `Xin dùng ${ids.length} ảnh, video` : `Đưa ${ids.length} ảnh, video vào Kho tư liệu`} submitText={d.ask ? 'Gửi xin dùng' : 'Đưa vào kho'} width={480} onClose={onClose} onSubmit={async () => { const r = await dungAnh(ids, v.trim()); toast.success(r.data.asked ? 'Đã gửi, chờ duyệt' : `Đã đưa ${r.data.ok} bản gốc vào Kho tư liệu`); onDone() }}>
    <div>Kho tư liệu nhận đúng bản gốc, không kèm tên khách.{d.state === 'che' && ' Khách yêu cầu che mặt: ảnh phải che trước, video thì tải về che rồi mới thêm vào kho.'}</div><Field label="Dùng để làm gì"><input className="kh-in" autoFocus maxLength={255} value={v} placeholder="Ví dụ: bài đăng trị sẹo tháng 1" onChange={e => setV(e.target.value)} /></Field></Modal>
}
