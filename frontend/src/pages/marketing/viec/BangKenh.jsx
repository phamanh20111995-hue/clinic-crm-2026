/* Bảng riêng của từng kênh: từ khoá, bản đồ và đánh giá, tin gửi người quan tâm, livestream; người theo dõi. Kênh dùng bảng nào chọn ở Cài đặt. */
import { useRef, useState } from 'react'
import toast from 'react-hot-toast'
import { deleteChannelRow, importWords, saveChannelRow, saveFans, stopWord } from '../../../api/marketing2'
import { Btn, Card, Field, Menu, Modal, dm, errText } from '../../../components/khung'
import { NumIn, addMonth, monthName, nf, thisMonth } from '../ads'
import { Table } from '../quangcao/theodoi'
import { today, useMkt } from './shared'

const dec = v => String(v).replace('.', ','), so = v => (v == null ? <span className="kh-mu">—</span> : nf(v))
const Rank = ({ r }) => { const a = r.data.rank, b = r.before; if (a == null) return <span className="kh-mu">Chưa nhập</span>; return <><b className={a <= 10 ? 'kh-good' : ''}>{dec(a)}</b>{b != null && <div className={`kh-sm ${a < b ? 'kh-good' : a > b ? 'kh-bad' : 'kh-mu'}`}>{a < b ? `lên ${dec(+(b - a).toFixed(1))}` : a > b ? `xuống ${dec(+(a - b).toFixed(1))}` : 'giữ nguyên'}</div>}</> }
/** cols: [tên cột, cách hiện, là số] · fields: [ô, tên, số lẻ] */
const BANG = {
  tk: { title: 'Từ khoá đang theo dõi', add: 'Thêm từ khoá', name: 'Từ khoá', cols: [['Thứ hạng', r => <Rank r={r} />], ['Lần trước', r => (r.before == null ? '—' : dec(r.before))], ['Lượt vào', r => so(r.data.click)], ['Hiển thị', r => so(r.data.view)]], fields: [['rank', 'Thứ hạng', 1], ['click', 'Lượt vào'], ['view', 'Hiển thị']],
    note: 'Mỗi tháng một lần. Từ khoá tháng trước tự hiện lại. Có file từ Google Search Console thì nhập một lần cho cả bảng.' },
  bd: { title: 'Bản đồ và đánh giá', name: 'Cơ sở', cols: [['Điểm', r => (r.data.star == null ? <span className="kh-mu">Chưa nhập</span> : <b>{dec(r.data.star)}</b>)], ['Đánh giá mới', r => so(r.data.new)], ['Chưa trả lời', r => (r.data.wait ? <b className="kh-bad">{nf(r.data.wait)}</b> : so(r.data.wait))], ['Gọi điện', r => so(r.data.call)], ['Chỉ đường', r => so(r.data.way)]],
    fields: [['star', 'Điểm đánh giá', 1], ['new', 'Đánh giá mới'], ['wait', 'Chưa trả lời'], ['call', 'Bấm gọi điện'], ['way', 'Bấm chỉ đường']], note: 'Còn đánh giá chưa trả lời thì màn Điều hành nhắc. Trả lời xong thì sửa số về 0.' },
  tin: { title: 'Tin gửi người quan tâm', add: 'Thêm tin đã gửi', name: 'Tên tin', day: 'Ngày gửi', cols: [['Đã gửi', r => so(r.data.sent)], ['Đã mở', r => <>{so(r.data.open)}{r.data.sent > 0 && r.data.open != null && <div className="kh-mu kh-sm">{Math.round(r.data.open / r.data.sent * 100)}%</div>}</>], ['Trả lời', r => so(r.data.reply)]], fields: [['sent', 'Đã gửi'], ['open', 'Đã mở'], ['reply', 'Trả lời']],
    note: 'Tin gửi hàng loạt. Tin trả lời từng khách nằm ở Trực page.' },
  live: { title: 'Livestream', add: 'Thêm buổi', name: 'Tên buổi', day: 'Ngày phát', cols: [['Người xem', r => (r.data.view == null && !r.id ? <span className="kh-mu">Chưa nhập</span> : so(r.data.view))], ['Bình luận', r => so(r.data.comment)], ['Để lại số', r => so(r.data.lead)]], fields: [['view', 'Người xem'], ['comment', 'Bình luận'], ['lead', 'Để lại số']],
    note: 'Việc loại Livestream đăng xong thì tự có dòng ở đây, chỉ cần điền số.' },
}

export function BangRieng({ x, month, edit }) {
  const m = useMkt(), b = BANG[x.board], [ask, setAsk] = useState(null), [file, setFile] = useState(null), input = useRef(null)
  if (!b) return null
  const has = r => Object.keys(r.data).length > 0, xong = msg => { toast.success(msg); m.refresh() }
  return <Card title={b.title} extra={edit && <span className="kh-r kh-fx">{x.board === 'tk' && <><input ref={input} type="file" accept=".xlsx,.csv,.zip" aria-label="File Search Console" style={{ display: 'none' }} onChange={e => { const t = e.target.files[0]; e.target.value = ''; if (t) setFile(t) }} /><Btn s onClick={() => input.current.click()}>Nhập file Search Console</Btn></>}{b.add && <Btn s p onClick={() => setAsk({})}>{b.add}</Btn>}</span>}>
    <Table cols={[[b.name], b.day && [b.day], ...b.cols.map(([l]) => [l, 1]), edit && ['', 1]]}>{x.rows.map((r, i) => <tr key={r.id ?? `m${i}`}><td style={{ whiteSpace: 'normal', minWidth: 130 }}><b>{r.name}</b></td>{b.day && <td>{dm(r.day)}</td>}{b.cols.map(([l, f]) => <td key={l} className="n">{f(r)}</td>)}
      {edit && <td className="n">{has(r) ? <Menu label={`Thao tác ${r.name}`} items={[['Sửa', () => setAsk(r)], x.board === 'tk' && ['Thôi theo dõi', () => stopWord(x.code, r.name).then(() => xong('Tháng sau không hiện từ này nữa'))], ['Xoá số tháng này', () => setAsk({ del: r })]]} /> : <span className="kh-fx" style={{ justifyContent: 'flex-end', flexWrap: 'nowrap' }}><Btn s onClick={() => setAsk(r)}>Nhập số</Btn>{x.board === 'tk' && <Menu label={`Thao tác ${r.name}`} items={[['Thôi theo dõi', () => stopWord(x.code, r.name).then(() => xong('Đã thôi theo dõi'))]]} />}</span>}</td>}</tr>)}
      {!x.rows.length && <tr><td colSpan={9} className="kh-mu">Tháng này chưa có dòng nào.</td></tr>}</Table>
    <div className="kh-pag kh-mu kh-sm">{b.note}</div>
    {ask?.del ? <Modal title={`Xoá số ${monthName(month)} của "${ask.del.name}"?`} danger submitText="Xoá" onClose={() => setAsk(null)} onSubmit={async () => { await deleteChannelRow(ask.del.id); xong('Đã xoá') }}><div>Chỉ xoá số của tháng này, các tháng khác còn nguyên.</div></Modal>
      : ask && <Dong b={b} x={x} r={ask} month={month} onClose={() => setAsk(null)} onDone={() => xong('Đã lưu')} />}
    {file && <TuKhoa file={file} code={x.code} month={month} onClose={() => setFile(null)} onDone={n => xong(`Đã lấy ${n} từ khoá`)} />}</Card>
}

/** Ô số lẻ: gõ 4,7 hoặc 4.7. */
function LeIn({ value, onChange, label }) {
  const [t, setT] = useState(value == null ? '' : dec(value)), bad = t.trim() !== '' && !/^\d+([.,]\d)?$/.test(t.trim())
  return <input className="kh-in" inputMode="decimal" aria-label={label} aria-invalid={bad || undefined} style={{ height: 30, textAlign: 'right', ...(bad && { borderColor: 'var(--rd)' }) }} value={t} onChange={e => { setT(e.target.value); const v = e.target.value.trim(); if (v === '') onChange(null); else if (/^\d+([.,]\d)?$/.test(v)) onChange(parseFloat(v.replace(',', '.'))) }} />
}
function Dong({ b, x, r, month, onClose, onDone }) {
  const moi = !r.name, cuoi = month === thisMonth() ? today() : `${month}-${new Date(+month.slice(0, 4), +month.slice(5), 0).getDate()}`, [f, setF] = useState({ name: r.name ?? '', day: r.day ?? (b.day && month === thisMonth() ? today() : ''), data: Object.fromEntries(b.fields.map(([k]) => [k, r.data?.[k] ?? null])) }), set = v => setF(o => ({ ...o, ...v }))
  const ready = !!f.name.trim() && (!b.day || !!f.day) && Object.values(f.data).some(v => v != null), goc = moi || (x.board !== 'bd' && r.id)
  return <Modal title={moi ? b.add : r.name} width={560} ready={ready} onClose={onClose} onSubmit={async () => { await saveChannelRow(x.code, r.id, { ...(r.id ? {} : { month, board: x.board, clinic: r.clinic, task: r.task }), ...(x.board !== 'bd' && { name: f.name }), ...(b.day && { day: f.day }), data: f.data }); onDone() }}>
    {goc && <Field label={b.name} need><input autoFocus={moi} className="kh-in" maxLength={150} value={f.name} onChange={e => set({ name: e.target.value })} /></Field>}
    {b.day && <Field label={b.day} need><input type="date" className="kh-in" style={{ width: 180 }} min={`${month}-01`} max={cuoi} value={f.day} onChange={e => set({ day: e.target.value })} /></Field>}
    <div className="kh-g2" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))' }}>{b.fields.map(([k, l, le]) => <Field key={k} label={l}>{le ? <LeIn label={l} value={f.data[k]} onChange={v => set({ data: { ...f.data, [k]: v } })} /> : <NumIn nullable width="100%" label={l} value={f.data[k]} onChange={v => set({ data: { ...f.data, [k]: v } })} />}</Field>)}</div>
    <div className="kh-mu kh-sm">Số của {monthName(month)}. Ô nào chưa có thì để trống.{x.board === 'tk' && r.before != null && ` Lần trước hạng ${dec(r.before)}.`}</div></Modal>
}

/** File Search Console: từ đang theo dõi chọn sẵn, thêm từ khác nếu muốn. */
function TuKhoa({ file, code, month, onClose, onDone }) {
  const [d, setD] = useState(null), [err, setErr] = useState(''), [pick, setPick] = useState([]), ran = useRef(false)
  const body = more => { const b = new FormData(); Object.entries({ month, ...more }).forEach(([k, v]) => b.append(k, v)); b.append('file', file); return b }
  if (!ran.current) { ran.current = true; importWords(code, body({})).then(r => { setD(r.data); const mine = r.data.rows.filter(x => x.mine); setPick((mine.length ? mine : r.data.rows.slice(0, 10)).map(x => x.name)) }).catch(e => setErr(errText(e, 'Không đọc được file.'))) }
  return <Modal title={`Từ khoá ${monthName(month)}, từ Search Console`} width={720} ready={pick.length > 0} submitText={`Lấy ${pick.length} từ khoá`} onClose={onClose} onSubmit={async () => { const r = await importWords(code, body({ picks: JSON.stringify(pick), save: '1' })); onDone(r.data.n) }}>
    {err ? <div role="alert" className="kh-err">{err}</div> : !d ? <div className="kh-mu" role="status">Đang đọc file…</div> : <><div className="kh-note">File có {nf(d.n)} từ khoá. Từ đang theo dõi đã chọn sẵn{d.miss > 0 && `, ${d.miss} từ đang theo dõi không có trong file`}. Kiểm tra lúc xuất file đã chọn đúng khoảng ngày của {monthName(month)}.</div>
      <div style={{ maxHeight: '48vh', overflow: 'auto' }}><Table cols={[['Từ khoá'], ['Thứ hạng', 1], ['Lượt vào', 1], ['Hiển thị', 1]]}>{d.rows.map(r => <tr key={r.name}><td style={{ whiteSpace: 'normal' }}><label className="kh-ck"><input type="checkbox" checked={pick.includes(r.name)} onChange={e => setPick(e.target.checked ? [...pick, r.name] : pick.filter(n => n !== r.name))} /><span>{r.name}</span></label></td><td className="n">{dec(r.data.rank)}</td><td className="n">{nf(r.data.click)}</td><td className="n">{nf(r.data.view)}</td></tr>)}</Table></div></>}</Modal>
}

export const fanText = f => { if (!f || f.n == null || f.before == null) return null; const d = f.n - f.before; return [d ? `${d > 0 ? 'Tăng' : 'Giảm'} ${nf(Math.abs(d))}` : 'Không đổi', d > 0 ? 'kh-good' : d < 0 ? 'kh-bad' : 'kh-mu'] }
export function TheoDoi({ x, name, month, onClose }) {
  const m = useMkt(), [n, setN] = useState(x.fans?.n ?? null), truoc = x.fans?.before
  return <Modal title={`Người theo dõi: ${name}`} width={440} ready={n != null} onClose={onClose} onSubmit={async () => { await saveFans(x.code, month, n); toast.success('Đã lưu'); m.refresh() }}>
    <Field label={month === thisMonth() ? 'Số người theo dõi hiện tại' : `Số người theo dõi cuối ${monthName(month)}`} need help={truoc == null ? 'Nhập tháng này, từ tháng sau sẽ thấy tăng giảm.' : `${x.fans.before_month === addMonth(month, -1) ? 'Tháng trước' : monthName(x.fans.before_month)}: ${nf(truoc)}`}><NumIn nullable width="100%" label="Số người theo dõi" autoFocus value={n} onChange={setN} /></Field></Modal>
}
