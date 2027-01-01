/* Mọi phiếu nhập, xuất, chuyển, huỷ, trả. Bấm mã mở khung phiếu: duyệt, nhận hàng, sửa, hoàn tác. */
import { useEffect, useRef, useState } from 'react'
import toast from 'react-hot-toast'
import { getMotPhieu, getPhieu, kemFile, lamPhieu } from '../../api/inventory'
import TimeFilter from '../../components/common/TimeFilter'
import useTimeRange from '../../components/common/useTimeRange'
import { Body, Btn, Card, Drawer, Failed, Field, HeadActions, Loading, Menu, Modal, Pick, Search, Tag, showErr, useUrlState } from '../../components/khung'
import { Bang, LyDo, co, lucVN, mang, ngayVN, useTai, vnd } from '../ketoan/chung'
import { Gia, Han, LOAI, LichSu, LoaiTag, TT, sl, useKho } from './chung'
import NutPhieu from './NutPhieu'
import TaoPhieu from './TaoPhieu'
import { ChonKho } from './Ton'

const TRA = { paid: 'Đã trả đủ', debt: 'Còn nợ lúc nhập', partial: 'Trả một phần' }
export default function Phieu() {
  const t = useTimeRange('kho-phieu', { def: 'mo' }), kho = useKho(), [s, set] = useUrlState({ cs: '', loai: '', tt: '', q: '', phieu: '' }), [d, tai, hong] = useTai(() => getPhieu({ ...t.params, clinic: s.cs || undefined }).then(mang), JSON.stringify([t.params, s.cs])), lai = () => { tai(); kho.tai() }
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const rows = d.filter(e => (!s.loai || e.kind === s.loai) && (!s.tt || (s.tt === 'cho' ? ['pending', 'moving'].includes(e.status) : e.status === s.tt)) && co(s.q, e.code, e.what, e.supplier_name, e.who, e.note)), mo = e => set({ phieu: String(e.id) })
  const cot = [{ key: 'ma', label: 'Mã', lock: true, sort: e => e.code, render: e => <button type="button" className="kh-lnk" onClick={() => mo(e)}>{e.code}</button> }, { key: 'loai', label: 'Loại', sort: e => e.kind_name, x: e => e.kind_name, render: e => <LoaiTag k={e.kind} /> }, { key: 'luc', label: 'Lúc', sort: e => e.at, x: e => lucVN(e.at), render: e => lucVN(e.at) },
    { key: 'cs', label: 'Cơ sở', sort: e => e.clinic_name, x: e => `${e.clinic_name}${e.to_name ? ` sang ${e.to_name}` : ''}`, render: e => <>{e.clinic_name}{e.to_name && ` sang ${e.to_name}`}{e.supplier_name && <div className="kh-mu kh-sm">{e.supplier_name}</div>}</> }, { key: 'hang', label: 'Hàng', min: 220, x: e => e.what, render: e => <>{e.what}{(e.reason_name || e.note) && <div className="kh-mu kh-sm">{[e.reason_name, e.note].filter(Boolean).join(', ')}</div>}</> },
    { key: 'gt', label: 'Giá trị', num: true, sort: e => e.total, render: e => <Gia v={e.total} /> }, { key: 'tt', label: 'Trạng thái', sort: e => e.status_name, x: e => e.status_name, render: e => <><Tag tone={TT[e.status]} plain={!TT[e.status]}>{e.status_name}</Tag>{e.waiting && <div className="kh-mu kh-sm">{e.waiting}</div>}</> }, { key: 'ai', label: 'Người lập', sort: e => e.who, render: e => e.who }]
  return <Body><HeadActions><NutPhieu clinic={s.cs} onDone={r => { lai(); mo(r) }} /></HeadActions>
    <div className="kh-fx"><ChonKho value={s.cs} onChange={cs => set({ cs })} /><TimeFilter t={t} /><Search value={s.q} onChange={q => set({ q })} placeholder="Tìm mã phiếu, hàng, nhà cung cấp" /><Pick all="Mọi loại phiếu" value={s.loai} onChange={loai => set({ loai })} options={Object.entries(LOAI).map(([k, [l]]) => [k, l])} /><Pick all="Mọi trạng thái" value={s.tt} onChange={tt => set({ tt })} options={[['cho', 'Chờ nhận, chờ duyệt'], ['pending', 'Chờ duyệt'], ['moving', 'Đang đi đường'], ['done', 'Xong'], ['rejected', 'Không duyệt'], ['undone', 'Đã hoàn tác']]} /></div>
    <Bang ten="phieu-kho" columns={cot} rows={rows} empty="Không có phiếu nào trong khoảng này." actions={e => <Btn s p={e.acts.includes('receive') || e.acts.includes('approve')} onClick={() => mo(e)}>{e.acts.includes('receive') ? 'Nhận hàng' : e.acts.includes('approve') ? 'Xem, duyệt' : 'Mở'}</Btn>} />
    {s.phieu && <KhungPhieu key={s.phieu} id={s.phieu} onClose={() => set({ phieu: '' })} onDoi={lai} onMo={mo} />}
  </Body>
}

function KhungPhieu({ id, onClose, onDoi, onMo }) {
  const [e, setE] = useState(null), [hong, setHong] = useState(''), [hop, setHop] = useState(''), [ban, setBan] = useState(false), file = useRef(null)
  const tai = () => getMotPhieu(id).then(r => { setE(r.data); setHong('') }).catch(x => setHong([403, 404].includes(x.response?.status) ? 'quyen' : 'mang'))
  useEffect(() => { tai() }, [id])
  if (hong) return <Modal title="Phiếu kho" onClose={onClose}>{hong === 'quyen' ? <div>Phiếu không còn, hoặc thuộc kho bạn không được xem.</div> : <Failed onRetry={tai} />}</Modal>
  if (!e) return <div className="kh"><Drawer label="Phiếu kho" head={<h2>Đang tải…</h2>} onClose={onClose}><Loading /></Drawer></div>
  const co = k => e.acts.includes(k), lam = async (viec, data, ok) => { const r = await lamPhieu(e.id, viec, data); setE(r.data); toast.success(ok); onDoi() }, bam = async (...a) => { setBan(true); try { await lam(...a) } catch (x) { showErr(x) } finally { setBan(false) } }
  const kem = async ev => { const l = ev.target.files; if (!l.length) return; setBan(true); try { const r = await kemFile(e.id, l); setE(r.data); toast.success('Đã đính kèm') } catch (x) { showErr(x) } finally { setBan(false); if (file.current) file.current.value = '' } }
  const nhan = e.kind === 'chuyen' && e.lines.some(x => x.got != null)
  const chan = co('approve') ? <><span className="kh-mu">Duyệt thì mới trừ kho.</span><span className="kh-r kh-fx"><Btn disabled={ban} onClick={() => setHop('khong')}>Không duyệt</Btn><Btn p disabled={ban} onClick={() => bam('approve', {}, 'Đã duyệt')}>Duyệt</Btn></span></>
    : e.status === 'pending' ? <><span className="kh-mu">Đang chờ {e.waiting} duyệt. Chưa trừ kho.</span>{co('withdraw') && <span className="kh-r"><Btn disabled={ban} onClick={() => bam('withdraw', {}, 'Đã rút phiếu')}>Rút phiếu</Btn></span>}</>
      : co('receive') ? <><span className="kh-mu">Hàng đã rời {e.clinic_name}.</span><span className="kh-r"><Btn p onClick={() => setHop('nhan')}>Nhận hàng</Btn></span></> : e.status === 'moving' ? <span className="kh-mu">Hàng đã rời {e.clinic_name}, chờ {e.to_name} đếm và nhận.</span> : null
  return <div className="kh"><Drawer label={e.code} onClose={onClose} foot={chan && <footer className="ko-ft">{chan}</footer>} head={<><h2>{e.code}</h2><LoaiTag k={e.kind} /><Tag tone={TT[e.status]} plain={!TT[e.status]}>{e.status_name}</Tag>{e.edits > 0 && <Tag plain>Đã sửa {e.edits} lần</Tag>}<span className="kh-r">{(co('edit') || co('undo') || co('again') || co('file')) && <Menu label="Thao tác phiếu" items={[co('edit') && ['Sửa phiếu', () => setHop('sua')], co('again') && ['Lập lại từ phiếu này', () => setHop('lai')], co('file') && ['Thêm ảnh, file', () => file.current?.click()], co('undo') && ['Hoàn tác', () => setHop('lui')]]} />}</span></>}>
    <input ref={file} type="file" multiple hidden accept="image/*,.pdf,.xlsx,.xls,.docx,.doc" onChange={kem} />
    <div className="ko-2"><div className="kh-stk">{e.close_note && <div className="kh-note wa">{{ rejected: 'Không duyệt: ', undone: 'Hoàn tác: ' }[e.status] ?? ''}{e.close_note}</div>}
      <Card title="Hàng trong phiếu"><div className="kh-bd" style={{ overflowX: 'auto' }}><table className="ko-p"><thead><tr><th>Hàng</th><th>Lô, hạn dùng</th><th className="n">{nhan ? 'Gửi' : 'Số lượng'}</th>{nhan && <th className="n">Nhận</th>}{e.total != null && <><th className="n">{e.kind === 'nhap' ? 'Giá nhập' : 'Giá vốn'}</th><th className="n">Thành tiền</th></>}</tr></thead><tbody>{e.lines.map(x => <tr key={x.id}><td><b>{x.name}</b>{x.gift && <> <Tag>Tặng</Tag></>}</td><td>{x.lot ? <div>{x.lot}</div> : !x.expiry && '—'}{x.expiry && <Han d={x.expiry} />}</td><td className="n">{sl(x.qty)} {x.unit.toLowerCase()}</td>{nhan && <td className={`n ${x.got < x.qty ? 'kh-bad' : ''}`}>{sl(x.got)}</td>}{e.total != null && <><td className="n">{vnd(x.cost)}</td><td className="n">{vnd(x.gift ? 0 : Math.round(x.qty * x.cost))}</td></>}</tr>)}{e.total != null && <tr><td colSpan={nhan ? 5 : 4}><b>Tổng</b></td><td className="n"><b>{vnd(e.total)}</b></td></tr>}</tbody></table></div></Card>
      {e.file_list.length > 0 && <Card title="Ảnh, file"><div className="kh-bd kh-fx">{e.file_list.map(f => <a key={f.id} className="kh-tag vi" href={f.url} target="_blank" rel="noreferrer">{f.name}</a>)}</div></Card>}</div>
    <div className="kh-stk"><Card><div className="kh-bd ko-i">{[['Kho', e.clinic_name], ['Chuyển tới', e.to_name], ['Nhà cung cấp', e.supplier_name], ['Lý do', e.reason_name], ['Ngày', ngayVN(e.date)], ['Người lập', `${e.who}, ${lucVN(e.at)}`], ['Trả tiền', TRA[e.pay]], ['Theo đề nghị', e.request?.code], ['Người nhận', e.received && `${e.received.who}, ${lucVN(e.received.at)}`], ['Ghi chú', e.note]].filter(x => x[1]).flatMap(([a, b]) => [<span key={a}>{a}</span>, <b key={`${a}b`}>{b}</b>])}</div></Card>
      {e.steps.length > 0 && <Card title="Duyệt"><div className="kh-bd kh-stk">{e.steps.map((x, i) => <div key={i} className="kh-fx"><Tag plain tone={{ duyet: 'ok', tu_choi: 'rd' }[x.status] ?? 'wa'}>{{ duyet: 'Đã duyệt', tu_choi: 'Không duyệt' }[x.status] ?? 'Đang chờ'}</Tag>{x.label}{x.by_name && `, ${x.by_name}`}</div>)}</div></Card>}
      <Card title="Lịch sử phiếu"><LichSu log={e.log} /></Card></div></div></Drawer>
    {hop === 'nhan' && <Nhan e={e} onClose={() => setHop('')} lam={lam} />}
    {hop === 'khong' && <LyDo title={`Không duyệt ${e.code}`} submitText="Không duyệt" danger onClose={() => setHop('')} onSubmit={reason => lam('reject', { reason }, 'Đã báo người lập')} />}
    {hop === 'lui' && <LyDo title={`Hoàn tác ${e.code}`} submitText="Hoàn tác" danger note="Tồn trả về như trước phiếu. Phiếu vẫn nằm lại, ghi rõ ai hoàn tác. Hàng nhập đã dùng mất một phần thì không hoàn tác được, phải sửa phiếu." onClose={() => setHop('')} onSubmit={reason => lam('undo', { reason }, 'Đã hoàn tác, tồn về như cũ')} />}
    {hop === 'sua' && <TaoPhieu loai={e.kind} cu={e} onClose={() => setHop('')} onDone={r => { setE(r); tai(); onDoi() }} />}
    {hop === 'lai' && <TaoPhieu loai={e.kind} san={{ clinic: e.clinic, supplier: e.supplier, note: e.note, lines: e.lines.map(x => ({ product: x.product, qty: x.qty, lot: x.lot, expiry: x.expiry ?? '', cost: x.cost ?? 0, gift: x.gift })) }} onClose={() => setHop('')} onDone={r => { onDoi(); onMo(r) }} />}
  </div>
}
function Nhan({ e, onClose, lam }) {
  const [n, setN] = useState(() => Object.fromEntries(e.lines.map(x => [x.id, x.qty]))), [ly, setLy] = useState(''), thieu = e.lines.some(x => Number(n[x.id]) < x.qty), ok = e.lines.every(x => n[x.id] !== '' && Number(n[x.id]) >= 0 && Number(n[x.id]) <= x.qty)
  return <Modal title={`Nhận hàng ${e.code}`} width={560} submitText="Xác nhận đã nhận" ready={ok && (!thieu || !!ly.trim())} onClose={onClose} onSubmit={() => lam('receive', { got: Object.fromEntries(Object.entries(n).map(([k, v]) => [k, Number(v)])), reason: ly.trim() }, thieu ? 'Đã nhận, báo phần thiếu cho bên gửi và Quản lý' : 'Đã nhận đủ, cộng vào kho')}>
    {e.lines.map(x => <div key={x.id} className="ko-vt"><span><b>{x.name}</b><small>gửi {sl(x.qty)} {x.unit.toLowerCase()}{x.lot && `, lô ${x.lot}`}</small></span><input type="number" min="0" max={x.qty} className="kh-in" aria-label={`Nhận ${x.name}`} value={n[x.id]} onChange={v => setN({ ...n, [x.id]: v.target.value })} />{x.unit.toLowerCase()}{Number(n[x.id]) < x.qty && <Tag plain tone="rd">thiếu {sl(x.qty - n[x.id])}</Tag>}</div>)}
    {thieu && <Field label="Vì sao thiếu" need><input className="kh-in" maxLength={200} value={ly} onChange={v => setLy(v.target.value)} /></Field>}
    <div className="kh-note">Đếm hàng thật rồi hãy bấm. Phần thiếu không vào kho nào, báo cho bên gửi và Quản lý.</div></Modal>
}
