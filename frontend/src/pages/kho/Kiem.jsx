/* Kiểm kho: đếm trên kệ, gửi duyệt, duyệt xong mới chỉnh tồn. */
import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { IconPlus } from '@tabler/icons-react'
import { getKiem, getMotKiem, getProducts, lamKiem, taoKiem } from '../../api/inventory'
import { Body, Btn, Card, Drawer, Failed, Field, HeadActions, Loading, Menu, Modal, Search, Tag, showErr, useUrlState } from '../../components/khung'
import { useCan, useSetting } from '../../store/configStore'
import { Bang, LyDo, co, lucVN, mang, useTai, vnd } from '../ketoan/chung'
import { Han, LichSu, TTK, gop, sl, useKho, useNhom } from './chung'
import { ChonKho } from './Ton'

export default function Kiem() {
  const can = useCan(), kho = useKho(), [s, set] = useUrlState({ cs: '', phieu: '' }), [moi, setMoi] = useState(false), [d, tai, hong] = useTai(() => getKiem({ clinic: s.cs || undefined }).then(mang), s.cs), lai = () => { tai(); kho.tai() }
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const mo = c => set({ phieu: String(c.id) })
  const cot = [{ key: 'ma', label: 'Mã', lock: true, sort: c => c.code, render: c => <button type="button" className="kh-lnk" onClick={() => mo(c)}>{c.code}</button> }, { key: 'luc', label: 'Bắt đầu', sort: c => c.at, x: c => lucVN(c.at), render: c => lucVN(c.at) }, { key: 'cs', label: 'Cơ sở', sort: c => c.clinic_name, render: c => c.clinic_name }, { key: 'nh', label: 'Nhóm hàng', render: c => c.group, x: c => c.group }, { key: 'dem', label: 'Đã đếm', num: true, sort: c => c.counted, render: c => `${c.counted}/${c.total}` },
    { key: 'lech', label: 'Lệch', num: true, sort: c => c.wrong ?? -1, render: c => (c.wrong == null ? '—' : <b className={c.wrong ? 'kh-bad' : ''}>{c.wrong}</b>) }, { key: 'tt', label: 'Trạng thái', sort: c => c.status_name, x: c => c.status_name, render: c => <Tag tone={TTK[c.status]} plain={!TTK[c.status]}>{c.status_name}</Tag> }, { key: 'ai', label: 'Người đếm', sort: c => c.who, render: c => c.who }, { key: 'du', label: 'Người duyệt', render: c => c.done_by || '—', x: c => c.done_by }]
  return <Body><HeadActions>{can('inventory.stock') && kho.clinics.length > 0 && <Btn p onClick={() => setMoi(true)}><IconPlus size={16} />Kiểm kho</Btn>}</HeadActions>
    <div className="kh-fx"><ChonKho value={s.cs} onChange={cs => set({ cs })} /></div>
    <Bang ten="kiem-kho" columns={cot} rows={d} empty="Chưa kiểm kho lần nào." actions={c => <Btn s p={c.acts.includes('count') || c.acts.includes('approve')} onClick={() => mo(c)}>{c.acts.includes('count') ? 'Đếm tiếp' : c.acts.includes('approve') ? 'Xem, duyệt' : 'Mở'}</Btn>} />
    {moi && <Moi cs={s.cs} onClose={() => setMoi(false)} onDone={c => { lai(); mo(c) }} />}
    {s.phieu && <Dem key={s.phieu} id={s.phieu} onClose={() => set({ phieu: '' })} onDoi={lai} />}
  </Body>
}
function Moi({ cs, onClose, onDone }) {
  const kho = useKho(), nhom = useNhom(), [f, setF] = useState({ clinic: cs || kho.home, category: '' }), an = useSetting('stock.hide_system', true)
  return <Modal title="Kiểm kho" width={520} submitText="Bắt đầu đếm" ready={!!f.clinic} onClose={onClose} onSubmit={async () => { const r = await taoKiem({ clinic: Number(f.clinic), category: f.category }); onDone(r.data) }}>
    <div className="kh-g2"><Field label="Kho" need><select className="kh-in" disabled={kho.clinics.length < 2} value={f.clinic ?? ''} onChange={e => setF({ ...f, clinic: e.target.value })}>{kho.clinics.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field><Field label="Đếm nhóm nào"><select className="kh-in" value={f.category} onChange={e => setF({ ...f, category: e.target.value })}><option value="">Tất cả hàng</option>{nhom.l.filter(x => x.is_active).map(x => <option key={x.code} value={x.code}>{x.name}</option>)}</select></Field></div>
    <div className="kh-note">Trong lúc đếm vẫn bán, vẫn dùng được, phần mềm tự tính các lần nhập xuất xảy ra sau khi gõ số.{an && ' Số trong phần mềm chỉ hiện sau khi gửi.'}</div></Modal>
}
function Dem({ id, onClose, onDoi }) {
  const nhom = useNhom(), [c, setC] = useState(null), [hong, setHong] = useState(false), [q, setQ] = useState(''), [chua, setChua] = useState(false), [hop, setHop] = useState(''), [ban, setBan] = useState(false)
  const tai = () => getMotKiem(id).then(r => { setC(r.data); setHong(false) }).catch(() => setHong(true))
  useEffect(() => { tai() }, [id])
  if (hong) return <Modal title="Kiểm kho" onClose={onClose}><Failed onRetry={tai} /></Modal>
  if (!c) return <div className="kh"><Drawer label="Kiểm kho" head={<h2>Đang tải…</h2>} onClose={onClose}><Loading /></Drawer></div>
  const duoc = k => c.acts.includes(k), dem = duoc('count'), gia = !c.hide && c.lines.some(x => x.cost != null), lech = x => (x.counted == null || x.system == null ? null : x.counted - x.system), lam = async (viec, data, ok) => { const r = await lamKiem(c.id, viec, data); setC(r.data); if (ok) { toast.success(ok); onDoi() } }, bam = async (...a) => { setBan(true); try { await lam(...a) } catch (e) { showErr(e) } finally { setBan(false) } }
  const ghi = async (x, v) => { try { const r = await lamKiem(c.id, 'line', { line: x.id, ...v }); setC(r.data) } catch (e) { showErr(e); tai() } }
  const rows = c.lines.filter(x => co(q, x.name, x.lot) && (!chua || x.counted == null)), tienLech = gop(c.lines, x => (lech(x) ?? 0) * (x.cost ?? 0)), con = c.total - c.counted
  const chan = dem ? <><span className="kh-mu">Đã đếm {c.counted} trên {c.total} dòng. Gõ tới đâu lưu tới đó.</span><span className="kh-r"><Btn p disabled={ban || con > 0} onClick={() => bam('send', {}, 'Đã gửi')}>{con ? `Còn ${con} dòng` : 'Gửi duyệt'}</Btn></span></>
    : c.status === 'pending' ? <><span className="kh-mu">Lệch {c.wrong} dòng{gia && `, ${vnd(tienLech)}`}.{!duoc('approve') && ` Chờ ${c.waiting} duyệt.`}</span>{duoc('approve') && <span className="kh-r kh-fx"><Btn disabled={ban} onClick={() => setHop('lai')}>Đếm lại</Btn><Btn p disabled={ban} onClick={() => bam('approve', {}, 'Đã duyệt, tồn theo số đếm')}>Duyệt, chỉnh tồn</Btn></span>}</>
      : c.status === 'done' ? <span className="kh-mu">{c.done_by} {c.wrong ? 'đã duyệt, tồn đã chỉnh theo số đếm' : 'hoàn tất, không lệch dòng nào'}, {lucVN(c.done_at)}.</span> : null
  return <div className="kh"><Drawer label={c.code} onClose={onClose} foot={chan && <footer className="ko-ft">{chan}</footer>} head={<><h2>{c.code}</h2><Tag plain>{c.clinic_name}, {c.group}</Tag><Tag tone={TTK[c.status]} plain={!TTK[c.status]}>{c.status_name}</Tag><span className="kh-r">{(dem || duoc('withdraw')) && <Menu label="Thao tác phiếu kiểm" items={[dem && ['Thêm lô thấy trên kệ', () => setHop('them')], duoc('withdraw') && ['Huỷ phiếu kiểm', () => setHop('huy')]]} />}</span></>}><div className="kh-stk">
    {c.status === 'recount' && c.close_note && <div className="kh-note wa">Cần đếm lại: {c.close_note}</div>}{c.hide && dem && <div className="kh-note">Đếm trên kệ rồi gõ số. Số phần mềm chỉ hiện sau khi gửi.</div>}
    <div className="kh-fx"><Search value={q} onChange={setQ} placeholder="Tìm hàng, số lô" />{dem && con > 0 && <Btn s className={chua ? 'on' : ''} aria-pressed={chua} onClick={() => setChua(!chua)}>Chỉ dòng chưa đếm</Btn>}</div>
    <Card><div className="kh-bd" style={{ overflowX: 'auto' }}><table className="ko-p"><thead><tr><th>Hàng</th><th>Lô, hạn dùng</th>{!c.hide && <th className="n">Phần mềm</th>}<th className="n">Đếm được</th>{!c.hide && <><th className="n">Lệch</th>{gia && <th className="n">Thành tiền</th>}</>}<th>Lý do nếu lệch</th></tr></thead><tbody>{rows.map(x => { const l = lech(x); return <tr key={x.id}><td><b>{x.name}</b><div className="kh-mu kh-sm">{nhom.ten(x.category)}, {x.unit.toLowerCase()}</div></td><td>{x.lot ? <div>{x.lot}</div> : !x.expiry && '—'}{x.expiry && <Han d={x.expiry} />}</td>{!c.hide && <td className="n">{x.system == null ? '—' : sl(x.system)}</td>}
      <td className="n">{dem ? <OGo key={`${x.id}${x.counted}`} so label={`Đếm ${x.name}${x.lot ? ` lô ${x.lot}` : ''}`} v={x.counted ?? ''} luu={v => ghi(x, { counted: v === '' ? null : Number(v) })} /> : x.counted == null ? '—' : sl(x.counted)}</td>{!c.hide && <><td className={`n ${l ? 'kh-bad' : ''}`}>{l == null ? '' : l > 0 ? `+${sl(l)}` : sl(l)}</td>{gia && <td className="n">{l ? vnd(l * x.cost) : ''}</td>}</>}
      <td>{dem ? <OGo key={`${x.id}${x.reason}`} label={`Lý do ${x.name}`} v={x.reason} luu={v => ghi(x, { reason: v })} /> : x.reason || '—'}</td></tr> })}</tbody></table>{!rows.length && <div className="kh-mu">Không có dòng nào khớp.</div>}</div></Card>
    <Card title="Lịch sử phiếu"><LichSu log={c.log} /></Card></div></Drawer>
    {hop === 'lai' && <LyDo title={`Yêu cầu đếm lại ${c.code}`} label="Đếm lại vì sao" submitText="Đếm lại" onClose={() => setHop('')} onSubmit={reason => lam('reject', { reason }, 'Đã trả lại để đếm lại')} />}
    {hop === 'huy' && <Modal title={`Huỷ ${c.code}?`} danger submitText="Huỷ phiếu kiểm" width={440} onClose={() => setHop('')} onSubmit={() => lam('withdraw', {}, 'Đã huỷ phiếu kiểm')}><div>Số đã đếm không được dùng. Tồn kho giữ nguyên.</div></Modal>}
    {hop === 'them' && <ThemLo c={c} onClose={() => setHop('')} luu={v => lam('line', v)} />}</div>
}
/** Ô lưu khi rời ô hoặc Enter. Enter ở ô số thì nhảy xuống dòng kế tiếp. */
function OGo({ v, luu, label, so }) {
  const [x, setX] = useState(String(v))
  return <input className="kh-in" style={so ? { width: 96 } : { minWidth: 150 }} type={so ? 'number' : 'text'} min={so ? 0 : undefined} maxLength={200} data-dem={so ? '' : undefined} aria-label={label} value={x} onChange={e => setX(e.target.value)} onBlur={() => x.trim() !== String(v) && luu(x.trim())}
    onKeyDown={e => { if (e.key === 'Enter') { const l = [...document.querySelectorAll('[data-dem]')], i = l.indexOf(e.currentTarget), ke = so && l[i + 1]; if (ke) { ke.focus(); ke.select() } else e.currentTarget.blur() } if (e.key === 'Escape') { e.stopPropagation(); setX(String(v)) } }} />
}
function ThemLo({ c, onClose, luu }) {
  const [hang] = useTai(() => getProducts(c.category ? { category: c.category } : {}).then(mang).catch(() => [])), [f, setF] = useState({ product: '', lot: '', expiry: '', counted: '' }), set = v => setF({ ...f, ...v })
  return <Modal title="Thêm lô thấy trên kệ" width={520} ready={!!f.product && f.counted !== ''} onClose={onClose} onSubmit={() => luu({ product: Number(f.product), lot: f.lot.trim(), expiry: f.expiry || null, counted: Number(f.counted) })}>
    <Field label="Hàng" need><select className="kh-in" value={f.product} onChange={e => set({ product: e.target.value })}><option value="">Chọn hàng</option>{(hang ?? []).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
    <div className="kh-g2"><Field label="Số lô"><input className="kh-in" maxLength={40} value={f.lot} onChange={e => set({ lot: e.target.value })} /></Field><Field label="Hạn dùng"><input type="date" className="kh-in" value={f.expiry} onChange={e => set({ expiry: e.target.value })} /></Field><Field label="Đếm được" need><input type="number" min="0" className="kh-in" value={f.counted} onChange={e => set({ counted: e.target.value })} /></Field></div></Modal>
}
