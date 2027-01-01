import { useCallback, useEffect, useMemo, useState } from 'react'
import toast from 'react-hot-toast'
import { IconCopy, IconPaperclip, IconPlus } from '@tabler/icons-react'
import { actAsset, createAsset, deleteAsset, getAsset, getAssets, updateAsset } from '../../../api/marketing2'
import { useCatalog } from '../../../store/configStore'
import { Body, Btn, Card, Check, Drawer, Empty, Failed, Field, HeadActions, Loading, Menu, Modal, Pick, Search, Seg, Tag, dm, showErr, useUrlState } from '../../../components/khung'
import { copy, plain } from '../../cai-dat/nhansu/chung'
import { ACCEPT, dmt, today, useMkt } from './shared'
import './kho.css'

const full = d => `${dm(d)}/${d.slice(0, 4)}`
export function Consent({ a }) {
  if (!a.consent) return null
  if (a.consent === 'missing') return <span className="kh-bad">Chưa ghi hạn khách cho dùng</span>
  if (a.consent === 'dead') return <span className="kh-bad">Hết hạn đồng ý dùng ảnh {full(a.consent_until)}</span>
  if (a.consent_open) return <span className="kh-good">Khách cho dùng không thời hạn</span>
  return <span className={a.consent === 'soon' ? 'kh-warn' : 'kh-good'}>Khách cho dùng đến {full(a.consent_until)}{a.consent === 'soon' && ', sắp hết'}</span>
}
const used = a => (a.tasks.length ? `Dùng trong ${a.tasks.length} bài` : 'Chưa dùng')
const about = a => [a.service_name || 'Chung', `bản ${a.is_text ? a.live_no || a.no : a.no}`, a.approved_by && `${a.approved_by} đã duyệt`].filter(Boolean).join(', ')

export default function KhoTuLieu() {
  const m = useMkt(), kinds = useCatalog('mkt_asset'), [f, set] = useUrlState({ loai: '', q: '', loc: '', tl: '' }), [d, setD] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null)
  const load = useCallback(() => getAssets(f.loc === 'ngung').then(r => { setD(r.data); setFailed(false) }).catch(() => setFailed(true)), [f.loc === 'ngung'])
  useEffect(() => { load() }, [load, m.stamp])
  const rows = useMemo(() => { const w = plain(f.q).split(' ').filter(Boolean); return (d?.results ?? []).filter(a => (!f.loai || a.kind === f.loai) && (f.loc !== 'ngung' || !a.is_active) && (f.loc !== 'han' || ['dead', 'soon', 'missing'].includes(a.consent)) && w.every(k => plain(`${a.name} ${a.service_name} ${a.text}`).includes(k))).sort((a, b) => a.is_text - b.is_text) }, [d, f.loai, f.q, f.loc])
  if (!d) return <Body>{failed ? <Failed onRetry={load} /> : <Loading />}</Body>
  const kind = c => kinds.find(k => k.code === c)?.name ?? c, done = msg => { toast.success(msg); m.refresh(); return load() }
  const act = (a, action, data, msg) => actAsset(a.id, action, data).then(() => done(msg)).catch(e => { showErr(e); load() })
  const menu = a => [
    ['Xem chi tiết', () => set({ tl: String(a.id) })],
    a.url && ['Mở file', () => window.open(a.url, '_blank', 'noopener')],
    a.can_edit && ['Sửa, thay bản mới', () => setAsk({ type: 'form', a })],
    a.can_edit && [a.is_active ? 'Ngừng dùng' : 'Dùng lại', () => act(a, a.is_active ? 'off' : 'on', {}, a.is_active ? 'Đã ngừng dùng' : 'Đã dùng lại')],
    a.can_edit && !a.tasks.length && ['Xoá', () => setAsk({ type: 'del', a })],
  ]
  return <Body>
    {d.can_edit && <HeadActions><Btn p onClick={() => setAsk({ type: 'form', kind: f.loai })}><IconPlus size={16} />Thêm tư liệu</Btn></HeadActions>}
    <div className="kh-fx">
      <Seg label="Loại tư liệu" value={f.loai} onChange={loai => set({ loai })} options={[['', 'Tất cả'], ...kinds.filter(k => k.is_active || d.results.some(a => a.kind === k.code)).map(k => [k.code, k.name])]} />
      <Search value={f.q} onChange={q => set({ q })} placeholder="Tìm tư liệu" />
      <Pick all="Đang dùng" label="Lọc tình trạng" value={f.loc} onChange={loc => set({ loc })} options={[['han', 'Ảnh khách cần gia hạn'], ['ngung', 'Đã ngừng dùng']]} />
      <span className="kh-mu kh-sm kh-r">Bài đăng xong tự vào kho. Tele, Sale, Trực page chép được câu trả lời mẫu.</span>
    </div>
    {!rows.length ? <Empty title={d.results.length ? 'Không có tư liệu khớp' : 'Kho chưa có gì'}>{!d.results.length && d.can_edit && <Btn p onClick={() => setAsk({ type: 'form' })}>Thêm tư liệu đầu tiên</Btn>}</Empty>
      : <div className="kho">{rows.map(a => <article key={a.id} className={a.is_active ? '' : 'off'}>
        <Menu label={`Thao tác ${a.name}`} items={menu(a)} />
        {a.is_text ? <div className="t">{a.text}</div> : <button type="button" className="v" aria-label={`Xem ${a.name}`} onClick={() => set({ tl: String(a.id) })}>{a.preview === 'image' ? <img src={a.url} alt="" loading="lazy" /> : kind(a.kind)}</button>}
        <div className="b"><button type="button" className="kh-lnk" onClick={() => set({ tl: String(a.id) })}>{a.name}</button><span className="kh-mu kh-sm">{about(a)}</span>
          {a.consent && <b className="kh-sm"><Consent a={a} /></b>}
          {!a.is_text && <span className="kh-mu kh-sm">{used(a)}</span>}
          {a.waiting && <span><Tag tone="wa">{a.live_no ? `Bản ${a.no} chờ duyệt` : 'Chờ duyệt'}</Tag></span>}
          {!a.is_active && <span className="kh-mu kh-sm">Đã ngừng dùng</span>}
          {a.is_text && <span className="kh-fx" style={{ gap: 6, marginTop: 4 }}>{a.live_no > 0 && a.is_active && <Btn s onClick={() => copy(a.text, 'Đã chép câu trả lời')}><IconCopy size={15} />Chép câu này</Btn>}{a.can_approve && <Btn s p onClick={() => set({ tl: String(a.id) })}>Xem, duyệt</Btn>}</span>}
        </div></article>)}</div>}
    {f.tl && <AssetDrawer key={f.tl} id={+f.tl} kind={kind} stamp={d} onClose={() => set({ tl: '' })} onEdit={a => setAsk({ type: 'form', a })} act={act} />}
    {ask?.type === 'form' && <AssetForm a={ask.a} kind0={ask.kind} services={d.services} onClose={() => setAsk(null)} onDone={done} />}
    {ask?.type === 'del' && <Modal title={`Xoá "${ask.a.name}"?`} submitText="Xoá" danger onClose={() => setAsk(null)} onSubmit={async () => { await deleteAsset(ask.a.id); await done('Đã xoá') }}><div>Xoá cả {ask.a.no} bản, không lấy lại được. Chỉ muốn cất đi thì chọn Ngừng dùng.</div></Modal>}
  </Body>
}

function AssetDrawer({ id, kind, stamp, onClose, onEdit, act }) {
  const { show } = useMkt(), [a, setA] = useState(null), [failed, setFailed] = useState(false)
  const load = useCallback(() => { setFailed(false); getAsset(id).then(r => setA(r.data)).catch(() => setFailed(true)) }, [id])
  useEffect(() => { load() }, [load, stamp])
  if (!a) return <Drawer label="Tư liệu" onClose={onClose} head={<h2 style={{ flex: 1 }}>Tư liệu</h2>}>{failed ? <Failed onRetry={load} /> : <Loading />}</Drawer>
  const now = a.new_text || a.text
  return <Drawer label={`Chi tiết ${a.name}`} onClose={onClose} head={<><h2>{a.name}</h2><Tag plain>{kind(a.kind)}</Tag>{a.waiting && <Tag tone="wa">Chờ duyệt</Tag>}<span className="kh-r kh-fx">
    {a.can_edit && <Btn onClick={() => onEdit(a)}>Sửa, thay bản mới</Btn>}{a.can_approve && <Btn p onClick={() => act(a, 'approve', { no: a.no }, 'Đã duyệt, mọi người chép được')}>Duyệt bản {a.no}</Btn>}</span></>}>
    <div className="kh-two"><div className="kh-stk">
      {a.is_text ? <Card title={a.waiting ? `Bản ${a.no}, chờ duyệt` : 'Câu trả lời'} extra={!a.waiting && <Btn s className="kh-r" onClick={() => copy(a.text, 'Đã chép câu trả lời')}><IconCopy size={15} />Chép câu này</Btn>}><div className="kh-bd" style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{now}</div>{a.new_text && <div className="kh-note" style={{ margin: '0 16px 14px' }}><b>Đang dùng bản {a.live_no}:</b> {a.text}</div>}</Card>
        : <Card title="Bản mới nhất">{a.preview === 'image' ? <a href={a.url} target="_blank" rel="noreferrer"><img src={a.url} alt={a.name} style={{ display: 'block', maxWidth: '100%', maxHeight: 420, margin: '0 auto' }} /></a> : a.preview === 'video' ? <video src={a.url} controls preload="metadata" style={{ display: 'block', width: '100%', maxHeight: 420, background: '#000' }} /> : <div className="kh-bd"><a href={a.url} target="_blank" rel="noreferrer" className="kh-lnk" style={{ color: 'var(--c1)', overflowWrap: 'anywhere' }}>{a.file_name}</a></div>}</Card>}
      <Card title="Các bản">{a.versions.map(v => <div key={v.id} className="kh-row" style={{ alignItems: 'flex-start' }}><Tag plain tone={v.no === a.no ? 'vi' : ''}>Bản {v.no}</Tag><span className="g" style={{ minWidth: 0 }}>{v.text ? <span style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{v.text}</span> : <a href={v.url} target="_blank" rel="noreferrer" className="kh-lnk" style={{ color: 'var(--c1)', overflowWrap: 'anywhere' }}><IconPaperclip size={14} style={{ display: 'inline', verticalAlign: -2 }} /> {v.name}</a>}<div className="kh-mu kh-sm">{v.by}, {dmt(v.at)}{v.text && (v.approved_by ? `, ${v.approved_by} duyệt` : ', chưa duyệt')}</div></span></div>)}</Card>
    </div><div className="kh-stk">
      <Card title="Thông tin"><div className="kh-bd" style={{ display: 'grid', gridTemplateColumns: '120px 1fr', gap: '7px 12px' }}><span className="kh-mu">Dịch vụ</span><span>{a.service_name || 'Dùng chung'}</span>{!a.is_text && <><span className="kh-mu">Hình khách</span><span>{a.has_customer ? <Consent a={a} /> : 'Không có'}</span></>}<span className="kh-mu">Tình trạng</span><span>{a.is_active ? 'Đang dùng' : 'Đã ngừng dùng'}</span></div></Card>
      {!a.is_text && <Card title="Dùng trong bài">{a.tasks.map(t => <div key={t.id} className="kh-row"><button type="button" className="kh-lnk" onClick={() => show(t.id)}>{t.title}</button></div>)}{!a.tasks.length && <div className="kh-bd kh-mu">Chưa gắn với bài nào. Mở bài trong Công việc, thẻ Tư liệu, để gắn.</div>}</Card>}
    </div></div>
  </Drawer>
}

function AssetForm({ a, kind0, services, onClose, onDone }) {
  const kinds = useCatalog('mkt_asset').filter(k => k.is_active || k.code === a?.kind), first = kinds.find(k => k.code === (a?.kind ?? kind0)) ?? kinds[0]
  const [f, setF] = useState({ kind: first?.code ?? '', name: a?.name ?? '', service: a?.service ?? '', has_customer: a?.has_customer ?? !!first?.data.customer, consent_until: a?.consent_until ?? '', consent_open: a?.consent_open ?? false, link: '', text: a ? a.new_text || a.text : '' }), [file, setFile] = useState(null)
  const set = v => setF(o => ({ ...o, ...v })), text = !!kinds.find(k => k.code === f.kind)?.data.text, content = text ? !!f.text.trim() : !!(file || f.link.trim())
  const save = async () => {
    const info = { name: f.name.trim(), service: f.service || '', ...(!text && { has_customer: f.has_customer, consent_until: f.has_customer && !f.consent_open ? f.consent_until || '' : '', consent_open: f.has_customer && f.consent_open }) }, body = new FormData()
    if (text) body.append('text', f.text.trim()); else { if (file) body.append('file', file); if (f.link.trim()) body.append('link', f.link.trim()) }
    if (!a) { Object.entries({ kind: f.kind, ...info }).forEach(([k, v]) => body.append(k, v)); await createAsset(body); return onDone('Đã thêm vào kho') }
    await updateAsset(a.id, { ...info, consent_until: info.consent_until || null })
    const fresh = text ? f.text.trim() !== (a.new_text || a.text) : content
    if (fresh) await actAsset(a.id, 'version', body)
    await onDone(fresh ? 'Đã lưu, bản cũ vẫn giữ' : 'Đã lưu')
  }
  return <Modal title={a ? `Sửa: ${a.name}` : 'Thêm tư liệu'} width={640} ready={!!(f.kind && f.name.trim() && (a ? !text || content : content))} onClose={onClose} onSubmit={save}>
    <div className="kh-g2"><Field label="Loại" need><select className="kh-in" disabled={!!a} value={f.kind} onChange={e => set({ kind: e.target.value, has_customer: !!kinds.find(k => k.code === e.target.value)?.data.customer })}>{kinds.map(k => <option key={k.code} value={k.code}>{k.name}</option>)}</select></Field>
      <Field label="Dịch vụ"><select className="kh-in" value={f.service} onChange={e => set({ service: e.target.value })}><option value="">Dùng chung</option>{a?.service && !services.some(s => s.id === a.service) && <option value={a.service}>{a.service_name}</option>}{services.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field></div>
    <Field label={text ? 'Câu hỏi của khách' : 'Tên tư liệu'} need><input autoFocus className="kh-in" maxLength={150} placeholder={text ? 'Ví dụ: Trị sẹo có đau không?' : ''} value={f.name} onChange={e => set({ name: e.target.value })} /></Field>
    {text ? <Field label="Câu trả lời" need help="Phải duyệt xong Tele, Sale, Trực page mới chép được. Không hứa khỏi hẳn, không cam kết kết quả."><textarea rows={5} className="kh-in" maxLength={2000} value={f.text} onChange={e => set({ text: e.target.value })} /></Field> : <>
      <Field label={a ? 'Thay bằng file mới' : 'File'} help={`Tối đa 50 MB. Lớn hơn thì dán link.${a ? ' Để trống thì giữ bản đang có.' : ''}`}><input type="file" accept={ACCEPT} onChange={e => setFile(e.target.files[0] ?? null)} /></Field>
      <Field label="Hoặc link"><input className="kh-in" type="url" placeholder="https://drive.google.com/..." value={f.link} onChange={e => set({ link: e.target.value })} /></Field>
      <Check checked={f.has_customer} onChange={v => set({ has_customer: v })}>Có hình của khách</Check>
      {f.has_customer && <Check checked={f.consent_open} onChange={v => set({ consent_open: v })}>Khách cho dùng không thời hạn</Check>}
      {f.has_customer && !f.consent_open && <Field label="Khách cho dùng đến ngày" help="Ghi theo giấy đồng ý khách đã ký. Hết hạn thì không đăng được bài gắn tư liệu này."><input type="date" className="kh-in" style={{ width: 180 }} min={a ? undefined : today()} value={f.consent_until} onChange={e => set({ consent_until: e.target.value })} /></Field>}</>}
  </Modal>
}
