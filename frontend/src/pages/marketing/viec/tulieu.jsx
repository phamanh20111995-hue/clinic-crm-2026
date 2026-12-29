import { useState } from 'react'
import { IconArrowUp, IconX } from '@tabler/icons-react'
import { getAssets } from '../../../api/marketing2'
import { Btn, Field, Tag, showErr } from '../../../components/khung'
import { ACCEPT } from './shared'

/* Tư liệu gốc, bài tham khảo, nội dung từng cảnh hoặc từng ảnh. Dùng chung cho form tạo và khung chi tiết. */
const X = ({ label, onClick }) => <button type="button" className="kh-ic" aria-label={label} onClick={onClick}><IconX size={16} /></button>

export function Refs({ rows, onChange }) {
  const set = (i, v) => onChange(rows.map((r, k) => (k === i ? { ...r, ...v } : r)))
  return <>{rows.map((r, i) => <div key={i} className="tv-r"><div><input className="kh-in" type="url" aria-label={`Link tham khảo ${i + 1}`} placeholder="Dán link bài Facebook, TikTok, website" maxLength={500} value={r.url} onChange={e => set(i, { url: e.target.value })} />
    <input className="kh-in" aria-label={`Ghi chú tham khảo ${i + 1}`} placeholder="Học điểm gì. Ví dụ: cách mở đầu, bố cục, màu" maxLength={300} value={r.note} onChange={e => set(i, { note: e.target.value })} /></div><X label={`Bỏ tham khảo ${i + 1}`} onClick={() => onChange(rows.filter((_, k) => k !== i))} /></div>)}
    <div className="tv-b"><Btn disabled={rows.length >= 20} onClick={() => onChange([...rows, { url: '', note: '' }])}>+ Dán link</Btn></div></>
}

export const srcName = (s, i) => s.name || s.file?.name || `Link ${i + 1}`
export const newSrc = v => ({ link: '', note: '', ...v })
/** rows: [{id?, link, note, asset?, name?, file?}]. onRemove(i) để nơi gọi sửa phần đang trỏ vào tư liệu đó. */
export function Sources({ rows, onChange, onRemove }) {
  const [kho, setKho] = useState(null), set = (i, v) => onChange(rows.map((r, k) => (k === i ? { ...r, ...v } : r)))
  const open = () => { if (!kho) getAssets().then(r => setKho(r.data.results.filter(a => !a.is_text && a.is_active))).catch(showErr) }
  const left = (kho ?? []).filter(a => !rows.some(r => r.asset === a.id))
  return <>{rows.map((r, i) => <div key={i} className="tv-r"><div>{r.file || r.asset || (r.id && r.kind !== 'link') ? <div style={{ overflowWrap: 'anywhere' }}><b>{srcName(r, i)}</b> <Tag plain tone="vi">{r.asset ? 'Trong kho' : 'File tải lên'}</Tag></div>
    : <input className="kh-in" type="url" aria-label={`Link tư liệu ${i + 1}`} placeholder="Dán link Drive, video, thư mục ảnh" maxLength={500} value={r.link} onChange={e => set(i, { link: e.target.value })} />}
    <input className="kh-in" aria-label={`Ghi chú tư liệu ${i + 1}`} placeholder="Dùng đoạn nào, ảnh nào. Ví dụ: 0:35 tới 1:20" maxLength={300} value={r.note} onChange={e => set(i, { note: e.target.value })} /></div><X label={`Bỏ tư liệu ${i + 1}`} onClick={() => onRemove(i)} /></div>)}
    <div className="tv-b"><Btn onClick={() => onChange([...rows, newSrc()])}>+ Dán link</Btn>
      <label className="kh-btn" tabIndex={0} onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.currentTarget.querySelector('input').click() } }}>+ Tải file<input type="file" multiple hidden accept={ACCEPT} aria-label="Tải file tư liệu" onChange={e => { const files = [...e.target.files]; e.target.value = ''; onChange([...rows, ...files.map(file => newSrc({ file }))]) }} /></label>
      <select className="kh-in" aria-label="Lấy từ kho" value="" onFocus={open} onMouseDown={open} onChange={e => { const a = left.find(x => x.id === +e.target.value); if (a) onChange([...rows, newSrc({ asset: a.id, name: a.name })]) }}><option value="">+ Lấy từ kho</option>{kho && !left.length && <option disabled>Kho chưa có tư liệu</option>}{left.map(a => <option key={a.id} value={a.id}>{a.name}{a.consent === 'dead' ? ' (hết hạn dùng ảnh)' : ''}</option>)}</select></div></>
}
/** Tách thành JSON và file để gửi. Dòng link để trống thì bỏ qua. Trả thêm vị trí mới của từng dòng cũ. */
export function packSources(rows) {
  const files = [], items = [], at = rows.map(() => null)
  rows.forEach((r, i) => {
    if (!r.id && !r.file && !r.asset && !r.link.trim()) return
    at[i] = items.length
    const base = { note: r.note.trim() }
    if (r.id) items.push({ id: r.id, link: r.link, ...base })
    else if (r.file) { items.push({ file: files.length, ...base }); files.push(r.file) } else if (r.asset) items.push({ asset: r.asset, ...base })
    else items.push({ link: r.link.trim(), ...base })
  })
  return { items, files, at }
}
export const toForm = (data, files) => { if (!files.length) return data; const f = new FormData(); f.append('data', JSON.stringify(data)); files.forEach((x, i) => f.append(`f${i}`, x)); return f }

export const DETAIL = {
  canh: { title: 'Storyboard', one: 'Cảnh', low: 'cảnh', add: 'Content hoặc biên tập viết tiếp ở bước Kịch bản.' },
  anh: { title: 'Nội dung từng ảnh', one: 'Ảnh', low: 'ảnh', add: 'Content viết tiếp ở bước Viết bài, thiết kế nhìn vào đây để làm.' },
}
export const shotSum = (rows, kind) => `${rows.length} ${DETAIL[kind].low}${kind === 'canh' ? `, ${rows.reduce((a, r) => a + (+r.sec || 0), 0)} giây` : ''}`
/** rows: [{sec, pic, text, src}], options: [[src, tên tư liệu]] */
export function Shots({ kind, rows, onChange, options }) {
  const k = DETAIL[kind], video = kind === 'canh', set = (i, v) => onChange(rows.map((r, n) => (n === i ? { ...r, ...v } : r)))
  const up = i => { const l = [...rows]; [l[i - 1], l[i]] = [l[i], l[i - 1]]; onChange(l) }
  const area = (i, key, label, ph) => <textarea className="kh-in" rows={2} maxLength={key === 'pic' ? 1000 : 2000} aria-label={`${label} ${k.low} ${i + 1}`} placeholder={ph} value={rows[i][key]} onChange={e => set(i, { [key]: e.target.value })} />
  return <>{rows.length > 0 && <div className={`tv-c hd ${kind}`}><span>{k.one}</span>{video ? <><span>Giây</span><span>Hình ảnh</span><span>Lời thoại, chữ trên màn hình</span></> : <><span>Chữ trên ảnh</span><span>Hình, bố cục</span></>}<span>Tư liệu dùng</span><span /></div>}
    {rows.map((r, i) => <div key={i} className={`tv-c ${kind}`}><b>{i + 1}</b>
      {video ? <><input className="kh-in" type="number" min={0} max={7200} aria-label={`Giây cảnh ${i + 1}`} value={r.sec ?? ''} onChange={e => set(i, { sec: e.target.value === '' ? null : parseInt(e.target.value, 10) })} />{area(i, 'pic', 'Hình ảnh', 'Quay gì, góc nào')}{area(i, 'text', 'Lời thoại', 'Nói gì, chữ gì')}</>
        : <>{area(i, 'text', 'Chữ trên', i ? 'Chữ thiết kế đặt lên ảnh' : 'Tiêu đề, dòng phụ, giá, nút kêu gọi')}{area(i, 'pic', 'Hình, bố cục', 'Ảnh gì, đặt ở đâu, màu gì')}</>}
      <select className="kh-in" aria-label={`Tư liệu ${k.low} ${i + 1}`} value={r.src ?? ''} onChange={e => set(i, { src: e.target.value === '' ? null : +e.target.value })}><option value="">Chưa chọn</option>{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
      <span><button type="button" className="kh-ic" aria-label={`Đưa ${k.low} ${i + 1} lên`} disabled={!i} onClick={() => up(i)}><IconArrowUp size={16} /></button><X label={`Xoá ${k.low} ${i + 1}`} onClick={() => onChange(rows.filter((_, n) => n !== i))} /></span></div>)}
    <div className="tv-b" style={{ alignItems: 'center' }}><Btn disabled={rows.length >= 60} onClick={() => onChange([...rows, { sec: null, pic: '', text: '', src: null }])}>+ Thêm {k.low}</Btn>{rows.length > 0 && <span className="kh-mu kh-sm">{shotSum(rows, kind)}</span>}</div></>
}
export const Caption = ({ value, onChange, rows = 3 }) => <Field label="Chữ đăng kèm bài" help="Dùng chung cho mọi kênh. Kênh nào cần khác thì sửa ở mục Từng kênh trong chi tiết việc."><textarea className="kh-in" rows={rows} maxLength={5000} placeholder="Phần chữ hiện phía trên hoặc dưới bài khi đăng" value={value} onChange={e => onChange(e.target.value)} /></Field>
