/* Kho tư liệu: bộ lọc, thẻ tư liệu dùng chung cho màn Kho và khung Lấy từ kho trong việc. */
import { useEffect, useRef, useState } from 'react'
import { getAssets } from '../../../api/marketing2'
import { useCatalog } from '../../../store/configStore'
import { Btn, Pick, Seg, Search, Tag, dm } from '../../../components/khung'
import { Channels, today } from './shared'
import './kho.css'

const full = d => `${dm(d)}/${d.slice(0, 4)}`
export function Consent({ a }) {
  if (!a.consent) return null
  if (a.consent === 'missing') return <span className="kh-bad">Chưa ghi khách cho dùng tới khi nào</span>
  if (a.consent === 'dead') return <span className="kh-bad">Hết hạn đồng ý dùng ảnh {full(a.consent_until)}</span>
  if (a.consent_open) return <span className="kh-good">Khách cho dùng không thời hạn</span>
  return <span className={a.consent === 'soon' ? 'kh-warn' : 'kh-good'}>Khách cho dùng đến {full(a.consent_until)}{a.consent === 'soon' && ', sắp hết'}</span>
}
export const LOC0 = { q: '', loai: '', dv: '', noi: '', loc: '' }
export const toQuery = (f, page, pick) => Object.fromEntries(Object.entries({ q: f.q.trim(), kind: f.loai, service: f.dv, place: f.noi, loc: f.loc, page: page > 1 ? page : '', pick: pick ? 1 : '' }).filter(([, v]) => v !== ''))

/** Tải từng trang, gõ tìm thì đợi một nhịp. Trả [dữ liệu, tải lại, hỏng, xem thêm, đang tải]. */
export function useKho(f, pick, stamp) {
  const [d, setD] = useState(null), [hong, setHong] = useState(false), [ban, setBan] = useState(false), turn = useRef(0), key = JSON.stringify(f), wait = useRef('')
  const load = (page = 1) => { const n = ++turn.current; setBan(true); return getAssets(toQuery(f, page, pick)).then(r => { if (n !== turn.current) return; setHong(false); setD(o => ({ ...r.data, page, results: page > 1 && o ? [...o.results, ...r.data.results] : r.data.results })) }).catch(() => n === turn.current && setHong(true)).finally(() => n === turn.current && setBan(false)) }
  useEffect(() => { const late = wait.current !== f.q; wait.current = f.q; const h = setTimeout(() => load(), late ? 300 : 0); return () => clearTimeout(h) }, [key, stamp]) // eslint-disable-line react-hooks/exhaustive-deps
  return [d, load, hong, () => load(d.page + 1), ban]
}

export function Loc({ f, set, d, pick, children }) {
  const kinds = useCatalog('mkt_asset').filter(k => k.is_active && !(pick && k.data.text))
  return <div className="kh-fx"><Seg label="Loại tư liệu" value={f.loai} onChange={loai => set({ loai })} options={[['', 'Tất cả'], ...kinds.map(k => [k.code, k.name])]} />
    <Search value={f.q} onChange={q => set({ q })} placeholder="Tìm tên, thư mục, mail" />
    <Pick all="Mọi dịch vụ" label="Dịch vụ" value={f.dv} onChange={dv => set({ dv })} options={[['chung', 'Dùng chung'], ...d.services.map(s => [String(s.id), s.name])]} />
    <Pick all="Đang dùng" label="Tình trạng" value={f.loc} onChange={loc => set({ loc })} options={[['new', 'Chưa dùng lần nào'], ['tot', 'Từng ra bài tốt'], ['xep', 'Mới về, chưa sắp xếp'], ['han', 'Ảnh khách cần gia hạn'], !pick && ['ngung', 'Đã ngừng dùng']].filter(Boolean)} />
    {d.drive.mails.length > 0 && <Pick all="Mọi nơi lưu" label="Nơi lưu" value={f.noi} onChange={noi => set({ noi })} options={[['0', 'Trong phần mềm'], ...d.drive.mails.map(m => [String(m.id), m.mail])]} />}{children}</div>
}

/** Đã dùng ở bài nào, kênh nào, kết quả ra sao. */
export function DaDung({ a, all }) {
  const l = a.tasks.flatMap(t => t.channels.map(c => ({ t, c, m: t.marks[c] }))).sort((x, y) => y.t.due.localeCompare(x.t.due))
  if (!l.length) return <span className="kh-mu kh-sm">Chưa dùng lần nào</span>
  return <span className="kh-sm kho-d">{(all ? l : l.slice(0, 2)).map(({ t, c, m }) => <span key={`${t.id}${c}`} title={t.title}><Channels codes={[c]} />{dm(t.due)}{m ? <Tag plain={!m[1]} tone={m[1]}>{m[0]}</Tag> : <span className="kh-mu">{t.done ? '' : 'chưa đăng'}</span>}</span>)}{!all && l.length > 2 && <span className="kh-mu">và {l.length - 2} lần khác</span>}</span>
}
export const NoiLuu = ({ a }) => (a.mail ? <span className="kh-sm kho-m"><Tag tone="bl" plain>Drive</Tag><span className="kh-mu">{a.mail}</span></span> : <span className="kh-mu kh-sm">Lưu trong phần mềm</span>)
export function Hinh({ a, kind, onClick }) {
  const src = a.thumb || (a.preview === 'image' && !a.drive ? a.url : '')
  return <button type="button" className="v" aria-label={`Xem ${a.name}`} onClick={onClick}>{src ? <img src={src} alt="" loading="lazy" /> : a.preview === 'video' ? '▶ Video' : kind}{src && a.preview === 'video' && <i>▶ Video</i>}</button>
}

/** Ngày hết hạn hoặc không thời hạn. */
export function HanDung({ f, set, need }) {
  return <><label className="kh-ck"><input type="checkbox" checked={f.consent_open} onChange={e => set({ consent_open: e.target.checked })} /><span>Khách cho dùng không thời hạn</span></label>
    {!f.consent_open && <label className="kh-f"><span>Khách cho dùng đến ngày{need && <em> *</em>}</span><input type="date" className="kh-in" style={{ width: 180 }} min={need ? today() : undefined} value={f.consent_until} onChange={e => set({ consent_until: e.target.value })} /><small>Ghi theo giấy khách đã ký. Hết hạn thì không đăng được bài gắn tư liệu này.</small></label>}</>
}
export const XemThem = ({ d, more, ban }) => (d.results.length < d.total ? <div className="kh-fx" style={{ justifyContent: 'center' }}><Btn disabled={ban} onClick={more}>{ban ? 'Đang tải…' : `Xem thêm, còn ${(d.total - d.results.length).toLocaleString('vi-VN')}`}</Btn></div> : null)
