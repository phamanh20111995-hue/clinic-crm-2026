/* Nhập số bài đăng từ file của từng kênh. Máy tự nhận bài, chưa chắc thì người chọn. */
import { useEffect, useRef, useState } from 'react'
import toast from 'react-hot-toast'
import { getPostImports, importPosts, undoPostImport } from '../../../api/marketing2'
import { Btn, Card, Field, Modal, Tag, dm, errText, showErr } from '../../../components/khung'
import { nf } from '../ads'
import { Table } from '../quangcao/theodoi'
import '../quangcao/theodoi.css'
import { dmt, today, useMkt } from './shared'

const GUIDE = {
  fb: 'Meta Business Suite, Thông tin chi tiết, Nội dung, Xuất dữ liệu. Chọn Facebook.', ig: 'Meta Business Suite, Thông tin chi tiết, Nội dung, Xuất dữ liệu. Chọn Instagram.',
  tt: 'TikTok Studio trên máy tính, Số liệu, Nội dung, Tải xuống. Chỉ có 60 ngày gần nhất nên mỗi tháng tải một lần.', yt: 'YouTube Studio, Số liệu phân tích, Chế độ nâng cao, Xuất. Chọn CSV rồi lấy file Dữ liệu trong bảng.',
}
export default function NhapBai({ channel, onClose, onDone }) {
  const m = useMkt(), list = m.channels.filter(c => c.is_active), [f, setF] = useState({ channel: channel || 'fb', as_of: today() }), [file, setFile] = useState(null), [cols, setCols] = useState(null), [d, setD] = useState(null), [pick, setPick] = useState({}), [err, setErr] = useState(''), [ban, setBan] = useState(false), [sua, setSua] = useState(false), turn = useRef(0), input = useRef(null)
  const body = (x, c, tep, more = {}) => { const b = new FormData(); Object.entries({ channel: x.channel, as_of: x.as_of, ...(c && { columns: JSON.stringify(c) }), ...more }).forEach(([k, v]) => b.append(k, v)); b.append('file', tep); return b }
  const look = async (x = f, c = cols, tep = file) => { if (!tep || !x.as_of) return; const n = ++turn.current; setBan(true); setErr(''); setPick({}); try { const r = await importPosts(body(x, c, tep)); if (n === turn.current) { setD(r.data); setCols(r.data.columns); setSua(!!r.data.lack) } } catch (e) { if (n === turn.current) { setErr(errText(e, 'Không đọc được file.')); setD(o => o && { ...o, rows: undefined }) } } finally { if (n === turn.current) setBan(false) } }
  const doi = v => { const x = { ...f, ...v }; setF(x); if (v.channel) setCols(null); look(x, v.channel ? null : cols) }
  const setCol = (k, v) => { const c = { ...cols, [k]: v }; if (!v) delete c[k]; else Object.keys(c).forEach(o => { if (o !== k && c[o] === v) delete c[o] }); setCols(c); look(f, c) }
  const rows = d?.rows ?? [], to = i => pick[i] ?? rows[i].to, used = rows.filter((_, i) => to(i)).length, dem = g => rows.filter(g).length, ready = used > 0 && !ban && !err && !d?.lack, trung = i => to(i) && to(i) !== 'new' && rows.some((_, j) => j !== i && to(j) === to(i))
  return <Modal title="Nhập số bài đăng từ file" width={d?.rows ? 960 : 680} ready={ready && !rows.some((_, i) => trung(i))} submitText={used ? `Ghi số ${nf(used)} bài` : 'Ghi số'} onClose={onClose} onSubmit={async () => { const r = await importPosts(body(f, cols, file, { picks: JSON.stringify(pick), save: '1' })); toast.success(`Đã ghi số ${r.data.n} bài${r.data.made ? `, ${r.data.made} bài ngoài kế hoạch` : ''}`); onDone?.(f.channel); m.refresh() }}>
    <div className="kh-g2"><Field label="Kênh" need><select className="kh-in" value={f.channel} onChange={e => doi({ channel: e.target.value })}>{list.map(c => <option key={c.code} value={c.code}>{c.name}</option>)}</select></Field>
      <Field label="Số tính tới ngày" need help="Là ngày tải file. Bài mới đăng vài hôm thì số còn tăng."><input type="date" className="kh-in" max={today()} value={f.as_of} onChange={e => doi({ as_of: e.target.value })} /></Field></div>
    <div className="kh-f"><span>File Excel hoặc CSV<em> *</em></span><input ref={input} type="file" accept=".xlsx,.csv,.txt" aria-label="Chọn file số bài đăng" style={{ display: 'none' }} onChange={e => { const t = e.target.files[0]; e.target.value = ''; if (t) { setFile(t); setCols(null); setD(null); look(f, null, t) } }} /><span><Btn onClick={() => input.current.click()} style={{ maxWidth: '100%', overflow: 'hidden', textOverflow: 'ellipsis' }}>{file ? file.name : 'Chọn file'}</Btn></span></div>
    {!d && <div className="kh-note"><b>Lấy file ở đâu:</b> {GUIDE[f.channel] ?? 'Trang quản lý của kênh, mục số liệu nội dung, tải xuống Excel hoặc CSV.'} File phải có tên bài, ngày đăng và ít nhất một cột số.</div>}
    {ban && <div className="kh-mu" role="status">Đang đọc file…</div>}{err && <div role="alert" className="kh-err">{err}</div>}
    {d && !ban && <>{d.lack && <div className="kh-note wa">Chưa nhận ra cột: <b>{d.lack.join(', ')}</b>. Chọn ở dưới.</div>}
      {d.rows && <div className="kh-fx"><Tag tone="ok">{dem(r => r.to)} bài khớp</Tag>{dem(r => r.ask) > 0 && <Tag tone="wa">{dem(r => r.ask)} bài cần bạn chọn</Tag>}{dem(r => !r.to && !r.ask) > 0 && <Tag>{dem(r => !r.to && !r.ask)} bài ngoài kế hoạch</Tag>}<span className="kh-mu kh-sm">Cột trong file máy tự nhận, sai thì <button type="button" className="kh-lnk" onClick={() => setSua(!sua)}>chọn lại</button>.{d.bad > 0 && ` ${d.bad} dòng không đọc được ngày đăng, bỏ qua.`}</span></div>}
      {sua && <div className="kh-g2" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))' }}>{d.fields.map(x => <Field key={x.key} label={x.name} need={x.need}><select className="kh-in" style={{ height: 30 }} value={cols?.[x.key] ?? ''} onChange={e => setCol(x.key, e.target.value)}><option value="">Không có</option>{d.head.map(h => <option key={h} value={h}>{h}</option>)}</select></Field>)}</div>}
      {d.rows && <><div style={{ maxHeight: '46vh', overflow: 'auto' }}><Table cols={[['Bài trong file'], ['Xem', 1], ['Tương tác', 1], ['Bình luận', 1], ['Ghi vào bài']]}>{rows.map((r, i) => <tr key={i}><td style={{ whiteSpace: 'normal', minWidth: 190, maxWidth: 330 }}><b className="nb-t">{r.title || 'Không có chữ'}</b><div className="kh-mu kh-sm">{dm(r.date)}</div></td>{['view', 'react', 'comment'].map(k => <td key={k} className="n">{r[k] == null ? '—' : nf(r[k])}</td>)}
        <td style={{ minWidth: 240 }}><select className="kh-in" style={{ width: '100%', ...(trung(i) && { borderColor: 'var(--rd)' }) }} aria-label={`Ghi vào bài nào: ${r.title}`} value={to(i)} onChange={e => setPick({ ...pick, [i]: e.target.value === 'new' ? 'new' : +e.target.value })}><option value={0}>Bỏ qua</option><option value="new">Ghi thành bài đã đăng ngoài kế hoạch</option>{d.tasks.map(t => <option key={t.id} value={t.id}>{dm(t.due)} {t.title}{t.has ? ' (đã có số)' : ''}</option>)}</select>
          <div className={`kh-sm ${trung(i) ? 'kh-bad' : r.ask && pick[i] === undefined ? 'kh-warn' : 'kh-mu'}`}>{trung(i) ? 'Hai dòng cùng chọn một bài' : pick[i] !== undefined ? 'Bạn chọn' : r.by}</div></td></tr>)}</Table></div>
        <div className="kh-mu kh-sm">Ô nào file không có thì số nhập tay giữ nguyên. Lần sau gặp lại bài này máy tự nhớ đã ghi vào đâu.</div></>}</>}
  </Modal>
}

/** Các lần đã nhập của một kênh, bỏ được cả lần. */
export function LanNhapBai({ channel, stamp }) {
  const m = useMkt(), [rows, setRows] = useState([]), [del, setDel] = useState(null)
  useEffect(() => { let on = true; getPostImports(channel).then(r => on && setRows(r.data)).catch(showErr); return () => { on = false } }, [channel, stamp])
  if (!rows.length) return null
  return <Card title="Các lần nhập từ file"><Table cols={[['Lúc'], ['File'], ['Số tính tới'], ['Bài', 1], ['Người nhập'], ['', 1]]}>{rows.map(b => <tr key={b.id}><td>{dmt(b.at)}</td><td style={{ whiteSpace: 'normal', overflowWrap: 'anywhere' }}><b>{b.name}</b></td><td>{dm(b.as_of)}</td><td className="n">{b.n}</td><td>{b.by}</td><td className="n"><Btn s onClick={() => setDel(b)}>Bỏ lần nhập này</Btn></td></tr>)}</Table>
    {del && <Modal title="Bỏ lần nhập này?" danger submitText="Bỏ" onClose={() => setDel(null)} onSubmit={async () => { const r = await undoPostImport(del.id); toast.success(`Đã bỏ, ${r.data.n} bài trở lại số trước`); m.refresh() }}><div>Số của các bài trong <b>{del.name}</b> trở lại như trước lần nhập. Bài nào sau đó đã sửa tay hoặc nhập lại thì giữ số mới. Bài ghi thêm ngoài kế hoạch thì xoá.</div></Modal>}</Card>
}
