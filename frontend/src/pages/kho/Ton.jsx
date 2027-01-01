/* Tồn kho theo hàng hoặc theo lô; từ đây nhập, truy lô, đề nghị mua, trừ bù vật tư. */
import { useState } from 'react'
import toast from 'react-hot-toast'
import { deNghiMua, getSoKho, getSuppliers, getTon, getThieuVatTu, truyLo, xuLyThieu } from '../../api/inventory'
import { Body, Btn, Card, Drawer, Failed, Field, HeadActions, Kpis, Loading, Modal, Pick, Search, Seg, Tag, showErr, useUrlState } from '../../components/khung'
import { useCan } from '../../store/configStore'
import { Bang, LyDo, Tien, co, lucVN, mang, ngayVN, useTai, vnd } from '../ketoan/chung'
import { Gia, Han, gop, quyDoi, sl, useKho, useNhom } from './chung'
import HangForm from './HangForm'
import NutPhieu from './NutPhieu'

export const ChonKho = ({ value, onChange }) => { const { clinics } = useKho(); return clinics.length > 1 ? <Pick all="Mọi cơ sở" label="Cơ sở" value={value} onChange={onChange} options={clinics.map(c => [String(c.id), c.name])} /> : <Tag tone="vi">{clinics[0]?.name ?? 'Chưa được gán cơ sở'}</Tag> }

export default function Ton({ onTab, moPhieu }) {
  const can = useCan(), nhom = useNhom(), [s, set] = useUrlState({ cs: '', xem: 'hang', loc: '', nh: '', q: '', thieu: '' }), [chon, setChon] = useState([]), [hop, setHop] = useState(s.thieu ? { k: 'thieu' } : null)
  const [d, tai, hong] = useTai(() => getTon({ clinic: s.cs || undefined }).then(r => r.data), s.cs)
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const n = d.numbers, gia = can('inventory.cost'), lam = can('inventory.stock'), dong = () => { setHop(null); if (s.thieu) set({ thieu: '' }) }, bat = k => () => set({ loc: s.loc === k ? '' : k })
  const hanO = x => x.lots.some(l => (s.loc === 'qua' ? l.state === 'qua' : l.state === 'sap' || l.state === 'gap'))
  const rows = d.rows.filter(r => (!s.nh || r.category === s.nh) && co(s.q, r.name, r.sku, r.barcode) && (s.loc === 'het' ? r.low.length > 0 : s.loc ? hanO(r) : true))
  const lo = rows.flatMap(r => r.lots.map(l => ({ ...l, r, code0: l.code }))).filter(l => s.loc === 'qua' ? l.state === 'qua' : s.loc === 'han' ? l.state === 'sap' || l.state === 'gap' : true)
  const ten = r => <><button type="button" className="kh-lnk" onClick={() => setHop({ k: 'hang', id: r.id })}>{r.name}</button>{(r.sku || !r.active) && <div className="kh-mu kh-sm">{[r.sku, !r.active && 'ngưng dùng'].filter(Boolean).join(', ')}</div>}</>
  const cot = [{ key: 'ten', label: 'Hàng', lock: true, min: 190, sort: r => r.name, render: ten }, { key: 'nhom', label: 'Nhóm', sort: r => nhom.ten(r.category), render: r => nhom.ten(r.category) },
    { key: 'ton', label: 'Tồn', num: true, sort: r => r.qty, render: r => <><b className={r.low.length ? 'kh-bad' : ''}>{sl(r.qty)} {r.unit.toLowerCase()}</b>{quyDoi(r, r.qty) && <div className="kh-mu kh-sm">{quyDoi(r, r.qty)}</div>}</> },
    { key: 'min', label: 'Tối thiểu', num: true, sort: r => r.min, render: r => <>{r.min ? sl(r.min) : '—'}{r.low.length > 0 && d.rows && <div className="kh-bad kh-sm">{r.low.join(', ')} thiếu</div>}</> },
    { key: 'du', label: 'Đủ dùng', num: true, sort: r => r.days ?? 1e9, x: r => r.days ?? '', render: r => (r.days == null ? <span className="kh-mu">chưa dùng</span> : <span className={r.days <= 14 ? 'kh-bad' : ''}>{sl(r.days)} ngày</span>) },
    { key: 'han', label: 'Hạn gần nhất', sort: r => r.expiry ?? '9999', x: r => (r.expiry ? ngayVN(r.expiry) : ''), render: r => { const l = r.lots.find(x => x.expiry); return <Han d={l?.expiry} state={l?.state} /> } },
    gia && { key: 'von', label: 'Giá vốn', num: true, sort: r => r.cost, render: r => vnd(r.cost) }, gia && { key: 'gt', label: 'Giá trị', num: true, sort: r => r.value, render: r => vnd(r.value) }].filter(Boolean)
  const cotLo = [{ key: 'ten', label: 'Hàng', lock: true, min: 190, sort: l => l.r.name, x: l => l.r.name, render: l => ten(l.r) }, { key: 'lo', label: 'Số lô', sort: l => l.code, render: l => l.code || <span className="kh-mu">không theo lô</span> }, { key: 'cs', label: 'Cơ sở', sort: l => l.clinic_name, render: l => l.clinic_name },
    { key: 'han', label: 'Hạn dùng', sort: l => l.expiry ?? '9999', x: l => (l.expiry ? ngayVN(l.expiry) : ''), render: l => <Han d={l.expiry} state={l.state} /> }, { key: 'sl', label: 'Còn', num: true, sort: l => l.qty, render: l => <b>{sl(l.qty)} {l.r.unit.toLowerCase()}</b> }, gia && { key: 'gt', label: 'Giá trị', num: true, sort: l => l.qty * l.r.cost, render: l => vnd(l.qty * l.r.cost) }].filter(Boolean)
  return <Body>
    <HeadActions><NutPhieu clinic={s.cs} onDone={r => { tai(); moPhieu(r.id) }} /></HeadActions>
    <Kpis items={[{ label: 'Sắp hết', value: n.low, tone: n.low ? 'rd' : '', sub: 'bằng hoặc dưới mức tối thiểu', onClick: bat('het') }, { label: 'Sắp hết hạn', value: `${n.soon} lô`, tone: n.soon ? 'wa' : '', sub: `trong ${d.expiry_days} ngày`, onClick: bat('han') }, { label: 'Đã quá hạn', value: `${n.expired} lô`, tone: n.expired ? 'rd' : '', sub: 'phần mềm không cho dùng', onClick: bat('qua') },
      { label: 'Chờ nhận, chờ duyệt', value: n.waiting, tone: n.waiting ? 'bl' : '', onClick: () => onTab('phieu', { tt: 'cho' }) }, { label: 'Buổi chưa trừ đủ vật tư', value: n.short, tone: n.short ? 'wa' : '', onClick: () => setHop({ k: 'thieu' }) }, gia && { label: 'Giá trị kho', value: vnd(n.value), sub: 'theo giá vốn bình quân' }].filter(Boolean)} />
    <div className="kh-fx"><ChonKho value={s.cs} onChange={cs => { set({ cs }); setChon([]) }} /><Seg label="Cách xem" value={s.xem} onChange={xem => set({ xem })} options={[['hang', 'Theo hàng'], ['lo', 'Theo lô']]} /><Search value={s.q} onChange={q => set({ q })} placeholder="Tìm tên, mã, mã vạch" /><Pick all="Mọi nhóm" value={s.nh} onChange={nh => set({ nh })} options={nhom.l.map(x => [x.code, x.name])} />{s.loc && <Btn s onClick={() => set({ loc: '' })}>Bỏ lọc {{ het: 'sắp hết', han: 'sắp hết hạn', qua: 'quá hạn' }[s.loc]}</Btn>}
      {lam && s.xem === 'hang' && <span className="kh-r kh-fx">{chon.length ? <>Đã chọn {chon.length}<Btn s p onClick={() => setHop({ k: 'mua' })}>Tạo đề nghị mua</Btn></> : <span className="kh-mu">Tích hàng để tạo đề nghị mua</span>}</span>}</div>
    {s.xem === 'lo' ? <Bang key="lo" ten="ton-theo-lo" sort="han" columns={cotLo} rows={lo} empty="Không có lô nào khớp." actions={l => <Btn s onClick={() => setHop({ k: 'truy', l })}>Truy lô</Btn>} />
      : <Bang key="hang" ten="kho-ton" columns={cot} rows={rows} empty={d.rows.length ? 'Không có hàng nào khớp.' : 'Chưa có hàng nào. Thêm ở mục Hàng hoá.'} picked={lam ? chon : undefined} onPick={lam ? setChon : undefined} actions={lam ? r => <Btn s onClick={() => setHop({ k: 'nhap', r })}>Nhập</Btn> : undefined} />}
    {hop?.k === 'nhap' && <NutPhieu mo="nhap" san={{ lines: [{ product: hop.r.id, cost: hop.r.cost ?? 0 }] }} clinic={s.cs} onClose={dong} onDone={r => { tai(); moPhieu(r.id) }} />}
    {hop?.k === 'hang' && <MotHang r={d.rows.find(x => x.id === hop.id)} onClose={dong} onLo={l => setHop({ k: 'truy', l })} onSo={id => onTab('so', { hang: String(id) })} onDone={tai} />}
    {hop?.k === 'truy' && <TruyLo l={hop.l} onClose={dong} />}
    {hop?.k === 'thieu' && <Thieu cs={s.cs} onClose={dong} onDone={tai} />}
    {hop?.k === 'mua' && <Mua rows={d.rows.filter(r => chon.includes(r.id))} ngay={d.buy_days} cs={s.cs} onClose={dong} onDone={() => { setChon([]); tai() }} />}
  </Body>
}

function MotHang({ r, onClose, onLo, onSo, onDone }) {
  const can = useCan(), nhom = useNhom(), [sua, setSua] = useState(false), [so] = useTai(() => getSoKho({ product: r.id }).then(x => mang(x).slice(0, 6)).catch(() => []), r.id)
  return <div className="kh"><Drawer label={r.name} onClose={onClose} head={<><h2>{r.name}</h2><Tag plain>{nhom.ten(r.category)}</Tag>{!r.active && <Tag>Ngưng dùng</Tag>}<span className="kh-r">{can('inventory.manage') && <Btn s onClick={() => setSua(true)}>Sửa</Btn>}</span></>}><div className="kh-stk">
    <Kpis items={[{ label: 'Tồn', value: `${sl(r.qty)} ${r.unit.toLowerCase()}`, sub: quyDoi(r, r.qty) }, { label: 'Đủ dùng', value: r.days == null ? '—' : `${sl(r.days)} ngày`, tone: r.days != null && r.days <= 14 ? 'rd' : '', sub: `30 ngày qua dùng ${sl(r.used)} ${r.unit.toLowerCase()}` }, { label: 'Giá vốn bình quân', value: <Gia v={r.cost} /> }, { label: 'Giá trị tồn', value: <Gia v={r.value} /> }]} />
    <Card title="Theo cơ sở và lô"><div className="kh-bd" style={{ overflowX: 'auto' }}>{r.lots.length ? <table className="ko-p"><thead><tr><th>Cơ sở</th><th>Số lô</th><th>Hạn dùng</th><th className="n">Còn</th><th /></tr></thead><tbody>{r.lots.map(l => <tr key={l.id}><td>{l.clinic_name}</td><td>{l.code || 'Không theo lô'}</td><td><Han d={l.expiry} state={l.state} /></td><td className="n"><b>{sl(l.qty)}</b></td><td className="n"><Btn s onClick={() => onLo({ ...l, r })}>Truy lô</Btn></td></tr>)}</tbody></table> : <span className="kh-mu">Hết hàng.</span>}</div></Card>
    <Card title="Nhập, xuất gần đây" extra={<span className="kh-r"><Btn s onClick={() => onSo(r.id)}>Xem sổ kho</Btn></span>}><div className="kh-bd"><DongSo ds={so} /></div></Card></div></Drawer>
    {sua && <HangForm id={r.id} onClose={() => setSua(false)} onDone={onDone} />}</div>
}
const DongSo = ({ ds }) => (!ds ? <Loading /> : !ds.length ? <span className="kh-mu">Chưa có.</span> : <table className="ko-p"><tbody>{ds.map(m => <tr key={m.id}><td className="kh-mu" style={{ whiteSpace: 'nowrap' }}>{lucVN(m.at)}</td><td>{m.reason_name}{m.doc && `, ${m.doc}`}{m.customer && `, ${m.customer}`}<div className="kh-mu kh-sm">{[m.clinic_name, m.who].filter(Boolean).join(', ')}</div></td><td className="n"><b className={m.change < 0 ? 'kh-bad' : 'kh-good'}>{m.change > 0 ? '+' : '−'}{sl(Math.abs(m.change))}</b></td></tr>)}</tbody></table>)
function TruyLo({ l, onClose }) {
  const [d, tai, hong] = useTai(() => truyLo({ product: l.r.id, lot: l.code, expiry: l.expiry || undefined }).then(mang), l.id), khach = [...new Set((d ?? []).filter(m => m.customer).map(m => m.customer_id))].length
  return <Modal title={l.code ? `Lô ${l.code}, ${l.r.name}` : l.r.name} width={620} onClose={onClose}><div className="kh-note">Khi nhà sản xuất thu hồi hoặc khách bị phản ứng, danh sách này cho biết lô đã bán, đã dùng cho ai.{khach > 0 && <> Lô này đã tới <b>{khach} khách</b>.</>}</div>{hong ? <Failed onRetry={tai} /> : <DongSo ds={d} />}</Modal>
}
function Thieu({ cs, onClose, onDone }) {
  const can = useCan(), [d, tai, hong] = useTai(() => getThieuVatTu({ clinic: cs || undefined }).then(mang), cs), [ban, setBan] = useState(0), [thoi, setThoi] = useState(null)
  const bu = async x => { setBan(x.id); try { await xuLyThieu(x.id); toast.success('Đã trừ bù'); tai(); onDone() } catch (e) { showErr(e) } finally { setBan(0) } }
  return <><Modal title="Buổi chưa trừ đủ vật tư" width={640} onClose={onClose}>{hong ? <Failed onRetry={tai} /> : !d ? <Loading /> : <>{d.map(x => <div key={x.id} className="ko-vt"><span><b>{x.customer}</b><small>{[x.service, ngayVN(x.day)].filter(Boolean).join(', ')}. {x.product} thiếu {sl(x.left)} {x.unit.toLowerCase()}, kho đang có {sl(x.have)}</small></span>{can('inventory.stock') && <><Btn s onClick={() => setThoi(x)}>Không trừ</Btn><Btn s p disabled={!x.have || ban === x.id} onClick={() => bu(x)}>Trừ bù</Btn></>}</div>)}{!d.length && <div className="kh-mu">Không còn buổi nào.</div>}</>}
    <div className="kh-note">Khách vẫn về bình thường. Nhập thêm hàng hoặc kiểm kho xong thì bấm Trừ bù, nên tồn không bao giờ âm.</div></Modal>
    {thoi && <LyDo title={`Không trừ ${thoi.product} nữa?`} note="Dùng khi thực tế không dùng tới, hoặc đã trừ bằng phiếu khác." submitText="Không trừ" onClose={() => setThoi(null)} onSubmit={async reason => { await xuLyThieu(thoi.id, { skip: true, reason }); toast.success('Đã bỏ khỏi danh sách'); tai(); onDone() }} />}</>
}
function Mua({ rows, ngay, cs, onClose, onDone }) {
  const kho = useKho(), [ncc] = useTai(() => getSuppliers().then(mang).catch(() => [])), goi = r => r.pack_unit && r.pack_size > 1
  const [f, setF] = useState(() => ({ clinic: cs || kho.home, supplier: '', note: '' })), [l, setL] = useState(() => rows.map(r => ({ r, qty: Math.max(1, Math.ceil(r.suggest / (goi(r) ? r.pack_size : 1))) })))
  const uoc = gop(l, x => Number(x.qty) * (goi(x.r) ? x.r.pack_size : 1) * (x.r.cost ?? 0)), [tien, setTien] = useState(null), so = tien ?? Math.round(uoc)
  const gui = async () => { const r = await deNghiMua({ clinic: Number(f.clinic), supplier: f.supplier ? Number(f.supplier) : null, note: f.note.trim(), amount: so, lines: l.map(x => ({ product: x.r.id, qty: Number(x.qty), pack: !!goi(x.r) })) }); toast.success(r.data.status === 'cho_duyet' ? `Đã gửi ${r.data.code}, chờ duyệt ở Đề xuất chi` : `Đã tạo ${r.data.code}`); onDone() }
  return <Modal title="Đề nghị mua" width={680} submitText="Gửi đề xuất" ready={l.length > 0 && l.every(x => Number(x.qty) > 0) && so > 0} onClose={onClose} onSubmit={gui}>
    {l.map(x => <div key={x.r.id} className="ko-vt"><span><b>{x.r.name}</b><small>còn {sl(x.r.good)} {x.r.unit.toLowerCase()}{x.r.days != null && `, đủ ${sl(x.r.days)} ngày`}</small></span><input type="number" min="1" className="kh-in" aria-label={`Số lượng ${x.r.name}`} value={x.qty} onChange={e => setL(a => a.map(y => (y === x ? { ...y, qty: e.target.value } : y)))} />{goi(x.r) ? `${x.r.pack_unit.toLowerCase()} (${sl(x.r.pack_size)} ${x.r.unit.toLowerCase()})` : x.r.unit.toLowerCase()}</div>)}
    <div className="kh-g2"><Field label="Mua cho kho" need><select className="kh-in" disabled={kho.clinics.length < 2} value={f.clinic ?? ''} onChange={e => setF({ ...f, clinic: e.target.value })}>{kho.clinics.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field><Field label="Nhà cung cấp"><select className="kh-in" value={f.supplier} onChange={e => setF({ ...f, supplier: e.target.value })}><option value="">Chưa chọn</option>{(ncc ?? []).map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>
      <Field label="Số tiền dự kiến" need help="Tính theo giá vốn hiện tại, sửa được."><Tien value={so} onChange={setTien} /></Field><Field label="Ghi chú"><input className="kh-in" maxLength={500} value={f.note} onChange={e => setF({ ...f, note: e.target.value })} /></Field></div>
    <div className="kh-note">Gợi ý đủ dùng {ngay} ngày theo mức dùng 30 ngày qua. Gửi đi thành Đề xuất chi, duyệt như hiện nay. Hàng về thì chọn đề nghị này ở phiếu Nhập hàng, khỏi gõ lại.</div></Modal>
}
