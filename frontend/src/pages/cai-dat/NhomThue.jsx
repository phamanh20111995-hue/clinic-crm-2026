/* Mức thuế theo ngày áp dụng, và xếp từng dịch vụ, hàng vào nhóm thuế. */
import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { IconPercentage, IconPlus, IconTag } from '@tabler/icons-react'
import { getTaxGroups, setTaxGroups } from '../../api/payments'
import useAuthStore from '../../store/authStore'
import { catalogOptions, useCatalog } from '../../store/configStore'
import { Dialog, Field, Loading, LoadError, showErr } from './ui'

const LH = [['company', 'Công ty: thuế GTGT đã gồm trong giá'], ['vat', 'Hộ kinh doanh: GTGT trên doanh thu'], ['pit', 'Hộ kinh doanh: TNCN trên doanh thu']], ngay = d => d.split('-').reverse().join('/')
/** f: form của trang, dùng chung nút Lưu. Chỉ Chủ doanh nghiệp sửa được, và chỉ khi xem chung toàn hệ. */
export function MucThue({ f, clinic }) {
  const laChu = useAuthStore(s => s.user?.role) === 'CHU_DN', khoa = clinic != null || !laChu, nhom = useCatalog('tax_group'), rows = f.value('tax.rates'), hn = new Date().toLocaleDateString('sv'), dang = [...rows].reverse().find(r => r.from <= hn) ?? rows[0], [chon, setChon] = useState(dang.from), [moi, setMoi] = useState(null), r = rows.find(x => x.from === chon) ?? dang
  const dat = (p, g, v) => f.set('tax.rates', rows.map(x => (x === r ? { ...x, [p]: { ...x[p], [g]: v === '' ? null : Number(v) } } : x)))
  const them = () => { f.set('tax.rates', [...rows, { ...structuredClone([...rows].reverse().find(x => x.from <= moi) ?? rows[0]), from: moi }].sort((a, b) => (a.from < b.from ? -1 : 1))); setChon(moi); setMoi(null) }
  return <section className="cd-card">
    <div className="cd-ct"><span className="cd-ci"><IconPercentage size={17} /></span>Mức thuế theo nhóm <button type="button" className="cd-btn s cd-r" disabled={khoa || f.busy} onClick={() => setMoi('')}><IconPlus size={14} />Thêm mức từ ngày khác</button></div>
    <div className="cd-tabs">{rows.map(x => <button type="button" key={x.from} className={x === r ? 'on' : ''} onClick={() => setChon(x.from)}>Từ {ngay(x.from)} {x === dang && <span className="cd-tag ok">Đang áp dụng</span>}</button>)}</div>
    <div style={{ overflowX: 'auto' }}><table><thead><tr><th>Nhóm</th>{LH.map(([k, l]) => <th key={k} className="n">{l}</th>)}</tr></thead><tbody>{nhom.filter(g => g.is_active !== false).map(g => <tr key={g.code}><td>{g.name}</td>{LH.map(([k, l]) => <td key={k} className="n"><span className="cd-unit"><input type="number" min={0} max={100} step="0.1" className="cd-in num" disabled={khoa || f.busy} placeholder="Không" aria-label={`${g.name}, ${l}`} value={r[k][g.code] ?? ''} onChange={e => dat(k, g.code, e.target.value)} /> %</span></td>)}</tr>)}</tbody></table></div>
    <div className="cd-mut cd-sm" style={{ marginTop: 8 }}>Để trống là không chịu thuế. Doanh thu ngày nào tính theo mức đang có hiệu lực ngày đó, nên đổi mức mới không làm sai sổ cũ. Đây là số để ước tính, kế toán xác nhận lại theo quy định đang áp dụng cho phòng khám.{!laChu && ' Chỉ Chủ doanh nghiệp đổi được.'}</div>
    <div className="cd-row"><div><b>Dịch vụ chưa xếp nhóm thì tính là</b></div><select className="cd-in" style={{ width: 'auto' }} aria-label="Dịch vụ chưa xếp nhóm thì tính là" disabled={khoa || f.busy} value={f.value('tax.default')} onChange={e => f.set('tax.default', e.target.value)}>{catalogOptions(nhom, f.value('tax.default')).map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select></div>
    {rows.length > 1 && !khoa && <button type="button" className="cd-btn s" disabled={f.busy} onClick={() => { f.set('tax.rates', rows.filter(x => x !== r)); setChon('') }}>Bỏ mức từ {ngay(r.from)}</button>}
    {moi != null && <Dialog title="Thêm mức thuế" submitText="Thêm" width={420} disabled={!moi || rows.some(x => x.from === moi)} onClose={() => setMoi(null)} onSubmit={them}><Field label="Áp dụng từ ngày" help={rows.some(x => x.from === moi) ? 'Ngày này đã có mức.' : 'Chép sẵn mức đang có hiệu lực ngày đó để sửa.'}><input type="date" className="cd-in" value={moi} onChange={e => setMoi(e.target.value)} /></Field></Dialog>}
  </section>
}

export default function NhomThue() {
  const nhom = useCatalog('tax_group'), [d, setD] = useState(null), [q, setQ] = useState(''), [loc, setLoc] = useState('chua'), [chon, setChon] = useState([]), [ban, setBan] = useState(false)
  const tai = () => getTaxGroups().then(r => setD(r.data)).catch(() => setD(false)); useEffect(() => { tai() }, [])
  if (d === false) return <LoadError onRetry={tai} />
  if (!d) return <Loading />
  const kh = x => x.kind + x.id, plain = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase(), l = d.filter(x => x.active && (loc === '' || (loc === 'chua' ? !x.group : x.group === loc)) && plain(x.name).includes(plain(q.trim()))), chua = d.filter(x => x.active && !x.group).length
  const luu = async (xs, group) => { setBan(true); try { for (const kind of ['service', 'product']) { const ids = xs.filter(x => x.kind === kind).map(x => x.id); if (ids.length) setD((await setTaxGroups({ kind, ids, group })).data) } setChon([]); toast.success('Đã xếp nhóm thuế') } catch (e) { showErr(e) } setBan(false) }
  const opt = v => catalogOptions(nhom, v).map(o => <option key={o.value} value={o.value}>{o.label}</option>), dangChon = l.filter(x => chon.includes(kh(x)))
  return <section className="cd-card">
    <div className="cd-ct"><span className="cd-ci"><IconTag size={17} /></span>Xếp dịch vụ, hàng vào nhóm thuế {chua > 0 && <span className="cd-tag">Chưa xếp {chua}</span>}</div>
    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 8 }}><input className="cd-in" style={{ width: 220 }} placeholder="Tìm dịch vụ, hàng" aria-label="Tìm dịch vụ, hàng" value={q} onChange={e => setQ(e.target.value)} /><select className="cd-in" style={{ width: 'auto' }} aria-label="Lọc nhóm thuế" value={loc} onChange={e => { setLoc(e.target.value); setChon([]) }}><option value="chua">Chưa xếp</option><option value="">Tất cả</option>{opt('')}</select>{dangChon.length > 0 && <select className="cd-in" style={{ width: 'auto' }} aria-label="Xếp các dòng đã chọn vào" disabled={ban} value="" onChange={e => luu(dangChon, e.target.value)}><option value="">Xếp {dangChon.length} dòng vào…</option>{opt('')}</select>}</div>
    <div style={{ maxHeight: 380, overflow: 'auto' }}><table style={{ width: '100%' }}><thead><tr style={{ textAlign: 'left' }}><th><input type="checkbox" aria-label="Chọn tất cả" checked={l.length > 0 && dangChon.length === l.length} onChange={e => setChon(e.target.checked ? l.map(kh) : [])} /></th><th>Tên</th><th>Loại</th><th>Nhóm thuế</th></tr></thead><tbody>{l.map(x => <tr key={kh(x)}><td><input type="checkbox" aria-label={`Chọn ${x.name}`} checked={chon.includes(kh(x))} onChange={() => setChon(c => (c.includes(kh(x)) ? c.filter(k => k !== kh(x)) : [...c, kh(x)]))} /></td><td>{x.name}</td><td>{x.kind === 'service' ? 'Dịch vụ' : 'Hàng'}</td><td><select className="cd-in" style={{ width: 'auto' }} aria-label={`Nhóm thuế của ${x.name}`} disabled={ban} value={x.group} onChange={e => luu([x], e.target.value)}><option value="">Chưa xếp</option>{opt(x.group)}</select></td></tr>)}</tbody></table>{!l.length && <div className="cd-em">{loc === 'chua' && !q ? 'Mọi dịch vụ, hàng đã xếp nhóm.' : 'Không có dòng nào khớp.'}</div>}</div>
    <div className="cd-mut cd-sm" style={{ marginTop: 8 }}>Hàng chưa xếp thì tính là Bán hàng. Đổi nhóm có tác dụng ngay trên sổ, kể cả đơn cũ, và có ghi nhật ký.</div></section>
}
