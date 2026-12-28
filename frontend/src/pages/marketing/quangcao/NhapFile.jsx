import { useEffect, useRef, useState } from 'react'
import toast from 'react-hot-toast'
import { getImports, importAds, undoImport } from '../../../api/marketing2'
import { Btn, Card, Field, Menu, Modal, Tag, dm, errText, showErr } from '../../../components/khung'
import { Platform, nf, usePlatforms, vnd } from '../ads'
import { dmt } from '../viec/shared'
import { Table } from './theodoi'
import './theodoi.css'

/** Nhập số quảng cáo từ file: chọn file là xem trước ngay, bấm Nhập mới ghi. */
export default function NhapFile({ onClose, onDone }) {
  const pf = usePlatforms(), [platform, setPlatform] = useState(pf.active[0]?.code ?? ''), [file, setFile] = useState(null), [cols, setCols] = useState(null), [d, setD] = useState(null), [err, setErr] = useState(''), [busy, setBusy] = useState(false), input = useRef(null), turn = useRef(0)
  const send = (save, f = file, c = cols, p = platform) => { const b = new FormData(); b.append('file', f); b.append('platform', p); if (c) b.append('columns', JSON.stringify(c)); if (save) b.append('save', '1'); return importAds(b) }
  const look = async (f, c, p) => { const n = ++turn.current; setBusy(true); setErr(''); try { const r = await send(false, f, c, p); if (n === turn.current) { setD(r.data); setCols(r.data.columns) } } catch (e) { if (n === turn.current) { setErr(errText(e, 'Không đọc được file.')); setD(x => x && { ...x, rows: undefined, lack: undefined }) } } finally { if (n === turn.current) setBusy(false) } }
  const pick = f => { if (!f) return; setFile(f); setCols(null); setD(null); look(f, null, platform) }
  const setCol = (k, v) => { const c = { ...cols, [k]: v }; if (!v) delete c[k]; else Object.keys(c).forEach(o => { if (o !== k && c[o] === v) delete c[o] }); setCols(c); look(file, c, platform) }
  const ready = !!d && d.rows !== undefined && !d.lack && !busy && !err
  return <Modal title="Nhập số quảng cáo từ file" width={760} submitText={ready ? `Nhập ${nf(d.rows)} dòng` : 'Nhập'} ready={ready} onClose={onClose} onSubmit={async () => { const r = await send(true); toast.success(r.data.loose.rows ? `Đã nhập ${r.data.campaigns} chiến dịch, còn chiến dịch cần gom` : `Đã nhập ${r.data.campaigns} chiến dịch`); onDone(r.data) }}>
    <div className="kh-g2 w"><Field label="Nền tảng" need><select className="kh-in" value={platform} onChange={e => { setPlatform(e.target.value); if (file) { setCols(null); look(file, null, e.target.value) } }}>{pf.active.map(p => <option key={p.code} value={p.code}>{p.name}</option>)}</select></Field>
      <div className="kh-f"><span>File xuất từ trình quản lý quảng cáo<em> *</em></span><input ref={input} type="file" accept=".xlsx,.csv,.txt" aria-label="Chọn file" style={{ display: 'none' }} onChange={e => { pick(e.target.files[0]); e.target.value = '' }} /><Btn onClick={() => input.current.click()} style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{file ? file.name : 'Chọn file Excel hoặc CSV'}</Btn><small>Xuất báo cáo cấp chiến dịch hoặc quảng cáo, chia theo ngày.</small></div></div>
    {busy && <div className="kh-mu" role="status">Đang đọc file…</div>}{err && <div role="alert" className="kh-err">{err}</div>}
    {d?.head && <><div><b>Cột trong file ứng với</b> <span className="kh-mu kh-sm">Máy đoán sẵn, sai thì chọn lại. Lần sau tự nhớ.</span></div>
      <div className="kh-g2" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))' }}>{d.fields.map(x => <Field key={x.key} label={x.name} need={x.need}><select className="kh-in" style={{ height: 30, ...(x.need && !cols?.[x.key] && { borderColor: 'var(--rd)' }) }} value={cols?.[x.key] ?? ''} onChange={e => setCol(x.key, e.target.value)}><option value="">Không có</option>{d.head.map(h => <option key={h} value={h}>{h}</option>)}</select></Field>)}</div></>}
    {d?.lack && <div className="kh-note wa">Chọn cột cho: <b>{d.lack.join(', ')}</b>.</div>}
    {d?.rows !== undefined && !d.lack && <Preview d={d} />}
  </Modal>
}

function Preview({ d }) {
  const L = [[d.grouped.rows, 'Tự gom vào chương trình', d.grouped.cost], [d.loose.rows, <><Tag tone="wa">Cần gom</Tag> Chưa biết thuộc chương trình nào</>, d.loose.cost]]
  const more = [d.replaced.rows > 0 && `${nf(d.replaced.rows)} số cũ của cùng chiến dịch, cùng ngày được thay bằng số mới`, d.new > 0 && `${nf(d.new)} chiến dịch lần đầu xuất hiện`, d.ads > 0 && `${nf(d.ads)} mẫu quảng cáo được cập nhật số`, d.ads_miss > 0 && `${nf(d.ads_miss)} quảng cáo chưa có trong màn Mẫu quảng cáo nên chỉ tính vào chiến dịch`, d.total > 0 && `${nf(d.total)} dòng cộng của báo cáo, bỏ qua`].filter(Boolean)
  return <><Card title="Xem trước" extra={<span className="kh-mu kh-sm">{d.start && `${dm(d.start)} đến ${dm(d.end)}, `}{nf(d.campaigns)} chiến dịch, {nf(d.rows)} dòng</span>}><Table cols={[['Việc sẽ làm'], ['Số dòng', 1], ['Chi phí', 1]]} foot={<tr><td>Cộng</td><td className="n">{nf(d.grouped.rows + d.loose.rows)}</td><td className="n">{vnd(d.grouped.cost + d.loose.cost)}</td></tr>}>{L.filter(x => x[0] > 0).map(([n, t, c], i) => <tr key={i}><td>{t}</td><td className="n">{nf(n)}</td><td className="n">{vnd(c)}</td></tr>)}</Table>
    {more.length > 0 && <div className="kh-bd kh-mu kh-sm">{more.map(x => <div key={x}>{x}.</div>)}</div>}</Card>
    {d.loose.names?.length > 0 && <div className="kh-mu kh-sm" style={{ overflowWrap: 'anywhere' }}>Chưa gom: {d.loose.names.slice(0, 8).join(', ')}{d.loose.names.length > 8 && ' và các chiến dịch khác'}. Nhập xong gom được ngay ở bảng.</div>}
    {d.hand > 0 && <div className="kh-note wa">{nf(d.hand)} ngày đang có số nhập tay. Số trong file sẽ thay vào. Bỏ lần nhập này thì số nhập tay trở lại.</div>}
    {d.locked > 0 && <div className="kh-note wa">{nf(d.locked)} dòng thuộc tháng đã chốt nên bỏ qua.</div>}
    {d.bad > 0 && <div className="kh-note wa"><b>{nf(d.bad)} dòng lỗi, bỏ qua:</b> {d.errors.slice(0, 5).map(e => `dòng ${e.row} ${e.text}`).join('; ')}{d.bad > 5 && '…'}</div>}</>
}

/** Các lần đã nhập, bỏ được cả lần nếu nhập nhầm file. */
export function LanNhap({ stamp, onDone }) {
  const [rows, setRows] = useState([]), [del, setDel] = useState(null)
  useEffect(() => { let on = true; getImports().then(r => on && setRows(r.data)).catch(showErr); return () => { on = false } }, [stamp])
  if (!rows.length) return null
  return <Card title="Các lần nhập từ file"><Table cols={[['Lúc'], ['File'], ['Nền tảng'], ['Khoảng ngày'], ['Chiến dịch', 1], ['Người nhập'], ['']]}>{rows.map(b => <tr key={b.id}><td>{dmt(b.at)}</td><td style={{ whiteSpace: 'normal', overflowWrap: 'anywhere' }}><b>{b.name}</b></td><td><Platform code={b.platform} /></td><td>{b.start ? `${dm(b.start)} đến ${dm(b.end)}` : '—'}</td><td className="n">{b.campaigns}</td><td>{b.by}</td><td className="act">{b.left > 0 ? <Menu label={`Thao tác lần nhập ${b.name}`} items={[['Bỏ lần nhập này', () => setDel(b)]]} /> : <span className="kh-mu kh-sm">Đã bị thay</span>}</td></tr>)}</Table>
    {del && <Modal title="Bỏ lần nhập này?" danger submitText="Bỏ" onClose={() => setDel(null)} onSubmit={async () => { const r = await undoImport(del.id); toast.success(r.data.locked ? 'Đã bỏ, trừ tháng đã chốt' : 'Đã bỏ lần nhập'); onDone() }}><div>Xoá số lấy từ <b>{del.name}</b>. Ngày nào trước đó nhập tay thì số nhập tay trở lại. Số của lần nhập file trước mà lần này đã thay thì không lấy lại được, phải nhập lại file đó.</div></Modal>}</Card>
}
