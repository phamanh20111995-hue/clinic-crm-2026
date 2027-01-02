import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { IconCopy, IconPaperclip, IconPlus } from '@tabler/icons-react'
import { actAsset, arrangeAssets, createAsset, deleteAsset, getAsset, pullDrive, updateAsset } from '../../../api/marketing2'
import { useCan, useCatalog } from '../../../store/configStore'
import { Body, Btn, Card, Check, Drawer, Empty, Failed, Field, HeadActions, Loading, Menu, Modal, Tag, showErr, useUrlState } from '../../../components/khung'
import { copy } from '../../cai-dat/nhansu/chung'
import { nf } from '../ads'
import { Consent, DaDung, HanDung, Hinh, LOC0, Loc, NoiLuu, XemThem, useKho } from './khoChung'
import { XemFile } from './LayTuKho'
import { ACCEPT, dmt, useMkt } from './shared'

const about = a => [a.service_name || 'Dùng chung', a.is_text && `bản ${a.live_no || a.no}`, a.approved_by && `${a.approved_by} đã duyệt`].filter(Boolean).join(', ')

export default function KhoTuLieu({ dau }) {
  const m = useMkt(), can = useCan(), nav = useNavigate(), kinds = useCatalog('mkt_asset'), [f, set] = useUrlState({ ...LOC0, tl: '' }), { tl, ...loc } = f, [ask, setAsk] = useState(null), [tick, setTick] = useState([]), [d, load, hong, more, ban] = useKho(loc, false, m.stamp)
  const cho = useRef(false)
  useEffect(() => { setTick([]) }, [f.q, f.loai, f.dv, f.noi, f.loc])
  // đang lấy từ Drive thì hỏi lại tới khi xong
  useEffect(() => { if (!d?.drive.running) { if (cho.current && d) { cho.current = false; toast.success('Đã lấy xong từ Drive') } return undefined } cho.current = true; const h = setTimeout(() => load(), 3000); return () => clearTimeout(h) }, [d]) // eslint-disable-line react-hooks/exhaustive-deps
  if (!d) return <Body>{dau}{hong ? <Failed onRetry={() => load()} /> : <Loading />}</Body>
  const kind = c => kinds.find(k => k.code === c)?.name ?? c, done = msg => { toast.success(msg); m.refresh() }, lost = d.drive.mails.filter(x => x.on && x.lost_at), off = d.drive.mails.filter(x => x.on && !x.lost_at && x.keeper_off)
  const act = (a, action, data, msg) => actAsset(a.id, action, data).then(() => done(msg)).catch(e => { showErr(e); load() })
  const keo = async () => { try { await pullDrive(); cho.current = true; setTimeout(() => load(), 700) } catch (e) { showErr(e) } }
  const menu = a => [
    ['Xem chi tiết', () => set({ tl: String(a.id) })],
    a.url && !a.gone && ['Mở file', () => window.open(a.url, '_blank', 'noopener')],
    a.drive && !a.gone && ['Mở trên Drive', () => window.open(a.drive.open, '_blank', 'noopener')],
    a.can_edit && [a.drive ? 'Sửa' : 'Sửa, thay bản mới', () => setAsk({ type: 'form', a })],
    a.can_edit && [a.is_active ? 'Ngừng dùng' : 'Dùng lại', () => act(a, a.is_active ? 'off' : 'on', {}, a.is_active ? 'Đã ngừng dùng' : 'Đã dùng lại')],
    a.can_edit && !a.tasks.length && (!a.drive || a.gone) && ['Xoá', () => setAsk({ type: 'del', a })],
  ]
  const chon = d.results.filter(a => tick.includes(a.id)), duoc = a => a.can_edit && !a.is_text && a.is_active
  return <Body>{dau}
    <HeadActions>{d.drive.on && d.can_edit && <Btn disabled={d.drive.running} onClick={keo}>{d.drive.running ? 'Đang lấy từ Drive…' : 'Lấy file mới từ Drive'}</Btn>}{d.can_edit && <Btn p onClick={() => setAsk({ type: 'form', kind: f.loai })}><IconPlus size={16} />Thêm tư liệu</Btn>}</HeadActions>
    {lost.length > 0 && <div className="kh-note wa kh-fx"><span><b>{lost.map(x => x.mail).join(', ')} mất quyền xem</b>, tư liệu ở đó chưa mở được. Đăng nhập mail này, chia sẻ lại thư mục cho địa chỉ của phần mềm.</span>{can('connect.manage') && <span className="kh-r"><Btn s onClick={() => nav('/cai-dat?trang=ket-noi')}>Mở Cài đặt</Btn></span>}</div>}
    {off.length > 0 && <div className="kh-note wa"><b>{off.map(x => x.mail).join(', ')} chưa có người giữ.</b> Người giữ cũ đã nghỉ hoặc chưa chọn. Chủ doanh nghiệp chọn lại ở Cài đặt, Kết nối.</div>}
    {d.fresh > 0 && f.loc !== 'xep' && <div className="kh-note kh-fx"><span><b>{nf(d.fresh)} ảnh khách mới về từ Drive</b> chưa ghi khách cho dùng tới khi nào nên chưa dùng được.</span><span className="kh-r"><Btn s onClick={() => set({ ...LOC0, loc: 'xep' })}>Xem các ảnh này</Btn></span></div>}
    <Loc f={f} set={set} d={d}><span className="kh-mu kh-sm kh-r">{nf(d.total)} tư liệu</span></Loc>
    {!d.results.length ? <Empty title={Object.values(loc).some(Boolean) ? 'Không có tư liệu khớp' : 'Kho chưa có gì'}>{!Object.values(loc).some(Boolean) && d.can_edit && <Btn p onClick={() => setAsk({ type: 'form' })}>Thêm tư liệu đầu tiên</Btn>}</Empty>
      : <div className="kho">{d.results.map(a => <article key={a.id} className={tick.includes(a.id) ? 'on' : !a.is_active || a.gone ? 'off' : ''}>
        <Menu label={`Thao tác ${a.name}`} items={menu(a)} />
        {a.is_text ? <div className="t">{a.text}</div> : <Hinh a={a} kind={kind(a.kind)} onClick={() => set({ tl: String(a.id) })} />}
        {duoc(a) && <input type="checkbox" className="kho-c" aria-label={`Chọn ${a.name}`} checked={tick.includes(a.id)} onChange={e => setTick(e.target.checked ? [...tick, a.id] : tick.filter(i => i !== a.id))} />}
        <div className="b"><button type="button" className="kh-lnk" onClick={() => set({ tl: String(a.id) })}>{a.name}</button><span className="kh-mu kh-sm">{about(a)}</span>
          {!a.is_text && <NoiLuu a={a} />}
          {a.consent && <b className="kh-sm"><Consent a={a} /></b>}{a.block && a.is_active && !['dead', 'missing'].includes(a.consent) && <b className="kh-sm kh-bad">{a.block}</b>}
          {!a.is_text && <DaDung a={a} />}
          {a.waiting && <span><Tag tone="wa">{a.live_no ? `Bản ${a.no} chờ duyệt` : 'Chờ duyệt'}</Tag></span>}
          {!a.is_active && <span className="kh-mu kh-sm">Đã ngừng dùng</span>}
          {a.is_text && <span className="kh-fx" style={{ gap: 6, marginTop: 4 }}>{a.live_no > 0 && a.is_active && <Btn s onClick={() => copy(a.text, 'Đã chép câu trả lời')}><IconCopy size={15} />Chép câu này</Btn>}{a.can_approve && <Btn s p onClick={() => set({ tl: String(a.id) })}>Xem, duyệt</Btn>}</span>}
        </div></article>)}</div>}
    <XemThem d={d} more={more} ban={ban} />
    {chon.length > 0 && <div className="kho-b kh-fx"><b>Đã chọn {chon.length}</b><span className="kh-r kh-fx"><Btn s onClick={() => setTick(d.results.filter(duoc).map(a => a.id))}>Chọn hết đang hiện</Btn><Btn s onClick={() => setTick([])}>Bỏ chọn</Btn><Btn s p onClick={() => setAsk({ type: 'xep' })}>Sắp xếp cùng lúc</Btn></span></div>}
    {tl && <AssetDrawer key={tl} id={+tl} kind={kind} stamp={d} onClose={() => set({ tl: '' })} onEdit={a => setAsk({ type: 'form', a })} act={act} />}
    {ask?.type === 'form' && <AssetForm a={ask.a} kind0={ask.kind} services={d.services} onClose={() => setAsk(null)} onDone={done} />}
    {ask?.type === 'xep' && <SapXep l={chon} services={d.services} onClose={() => setAsk(null)} onDone={msg => { setTick([]); done(msg) }} />}
    {ask?.type === 'del' && <Modal title={`Xoá "${ask.a.name}"?`} submitText="Xoá" danger onClose={() => setAsk(null)} onSubmit={async () => { await deleteAsset(ask.a.id); done('Đã xoá') }}><div>{ask.a.drive ? 'File đã không còn trên Drive. Xoá khỏi kho thì không lấy lại được.' : `Xoá cả ${ask.a.no} bản, không lấy lại được. Chỉ muốn cất đi thì chọn Ngừng dùng.`}</div></Modal>}
  </Body>
}

/** Sắp xếp nhiều tư liệu cùng lúc: tên chung, dịch vụ, khách cho dùng tới khi nào. */
function SapXep({ l, services, onClose, onDone }) {
  const sv = new Set(l.map(a => a.service ?? '')), kh = l.filter(a => a.has_customer), thieu = kh.some(a => a.consent === 'missing'), [f, setF] = useState({ name: '', service: sv.size === 1 ? String([...sv][0]) : 'giu', consent_until: '', consent_open: false }), set = v => setF(o => ({ ...o, ...v }))
  const ready = (!thieu || f.consent_open || !!f.consent_until) && !!(f.name.trim() || f.service !== 'giu' || f.consent_open || f.consent_until)
  return <Modal title={`Sắp xếp ${l.length} tư liệu cùng lúc`} ready={ready} onClose={onClose} onSubmit={async () => { const r = await arrangeAssets({ ids: l.map(a => a.id), name: f.name.trim(), ...(f.service !== 'giu' && { service: f.service ? +f.service : null }), ...(f.consent_open ? { consent_open: true, consent_until: null } : f.consent_until ? { consent_until: f.consent_until } : {}) }); onDone(`Đã sắp xếp ${r.data.n} tư liệu`) }}>
    <Field label="Tên chung" help={`${l.length > 1 ? 'Mỗi cái tự thêm số 1, 2, 3 ở cuối. ' : ''}Để trống thì giữ tên cũ. Tên file trên Drive không đổi.`}><input autoFocus className="kh-in" maxLength={140} placeholder="Ví dụ: Ca sẹo rỗ, sau 3 tháng" value={f.name} onChange={e => set({ name: e.target.value })} /></Field>
    <Field label="Dịch vụ"><select className="kh-in" value={f.service} onChange={e => set({ service: e.target.value })}>{sv.size > 1 && <option value="giu">Giữ dịch vụ của từng cái</option>}<option value="">Dùng chung</option>{services.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>
    {kh.length > 0 && <><div className="kh-note">{kh.length === l.length ? 'Các tư liệu này có hình khách.' : `${kh.length} tư liệu có hình khách, hạn dưới đây chỉ ghi cho các tư liệu đó.`}</div><HanDung f={f} set={set} need={thieu} /></>}</Modal>
}

function AssetDrawer({ id, kind, stamp, onClose, onEdit, act }) {
  const { show } = useMkt(), [a, setA] = useState(null), [failed, setFailed] = useState(false)
  const load = useCallback(() => { setFailed(false); getAsset(id).then(r => setA(r.data)).catch(() => setFailed(true)) }, [id])
  useEffect(() => { load() }, [load, stamp])
  if (!a) return <Drawer label="Tư liệu" onClose={onClose} head={<h2 style={{ flex: 1 }}>Tư liệu</h2>}>{failed ? <Failed onRetry={load} /> : <Loading />}</Drawer>
  const now = a.new_text || a.text
  return <Drawer label={`Chi tiết ${a.name}`} onClose={onClose} head={<><h2>{a.name}</h2><Tag plain>{kind(a.kind)}</Tag>{a.waiting && <Tag tone="wa">Chờ duyệt</Tag>}<span className="kh-r kh-fx">
    {!a.is_text && !a.gone && a.url && <a className="kh-btn" href={a.url} target="_blank" rel="noreferrer">Mở file</a>}{a.drive && !a.gone && <a className="kh-btn" href={a.drive.open} target="_blank" rel="noreferrer">Mở trên Drive</a>}{a.can_edit && <Btn onClick={() => onEdit(a)}>{a.drive ? 'Sửa' : 'Sửa, thay bản mới'}</Btn>}{a.can_approve && <Btn p onClick={() => act(a, 'approve', { no: a.no }, 'Đã duyệt, mọi người chép được')}>Duyệt bản {a.no}</Btn>}</span></>}>
    <div className="kh-two"><div className="kh-stk">
      {a.is_text ? <Card title={a.waiting ? `Bản ${a.no}, chờ duyệt` : 'Câu trả lời'} extra={!a.waiting && <Btn s className="kh-r" onClick={() => copy(a.text, 'Đã chép câu trả lời')}><IconCopy size={15} />Chép câu này</Btn>}><div className="kh-bd" style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{now}</div>{a.new_text && <div className="kh-note" style={{ margin: '0 16px 14px' }}><b>Đang dùng bản {a.live_no}:</b> {a.text}</div>}</Card>
        : <Card title={a.drive ? a.drive.name : 'Bản mới nhất'}><XemFile a={a} /></Card>}
      {!a.drive && <Card title="Các bản">{a.versions.map(v => <div key={v.id} className="kh-row" style={{ alignItems: 'flex-start' }}><Tag plain tone={v.no === a.no ? 'vi' : ''}>Bản {v.no}</Tag><span className="g" style={{ minWidth: 0 }}>{v.text ? <span style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{v.text}</span> : <a href={v.url} target="_blank" rel="noreferrer" className="kh-lnk" style={{ color: 'var(--c1)', overflowWrap: 'anywhere' }}><IconPaperclip size={14} style={{ display: 'inline', verticalAlign: -2 }} /> {v.name}</a>}<div className="kh-mu kh-sm">{v.by}, {dmt(v.at)}{v.text && (v.approved_by ? `, ${v.approved_by} duyệt` : ', chưa duyệt')}</div></span></div>)}</Card>}
    </div><div className="kh-stk">
      <Card title="Thông tin"><div className="kh-bd" style={{ display: 'grid', gridTemplateColumns: '120px 1fr', gap: '7px 12px' }}><span className="kh-mu">Dịch vụ</span><span>{a.service_name || 'Dùng chung'}</span>{!a.is_text && <><span className="kh-mu">Hình khách</span><span>{a.has_customer ? <Consent a={a} /> : 'Không có'}</span></>}{a.drive && <><span className="kh-mu">Lưu ở</span><span style={{ overflowWrap: 'anywhere' }}><b>{a.mail || 'Mail đã bỏ'}</b>{a.drive.folder && `, thư mục ${a.drive.folder}`}</span><span className="kh-mu">Ai giữ mail</span><span>{a.drive.keeper || 'Chưa có ai'}</span></>}<span className="kh-mu">Tình trạng</span><span>{a.block ? <b className="kh-bad">{a.block}</b> : 'Dùng được'}</span></div></Card>
      {!a.is_text && <Card title="Dùng trong bài">{a.tasks.map(t => <div key={t.id} className="kh-row"><button type="button" className="kh-lnk" onClick={() => show(t.id)}>{t.title}</button></div>)}{a.tasks.length > 0 && <div className="kh-bd"><DaDung a={a} all /></div>}{!a.tasks.length && <div className="kh-bd kh-mu">Chưa gắn với bài nào. Mở bài trong Công việc, thẻ Tư liệu, để gắn.</div>}</Card>}
    </div></div>
  </Drawer>
}

function AssetForm({ a, kind0, services, onClose, onDone }) {
  const kinds = useCatalog('mkt_asset').filter(k => k.is_active || k.code === a?.kind), first = kinds.find(k => k.code === (a?.kind ?? kind0)) ?? kinds[0]
  const [f, setF] = useState({ kind: first?.code ?? '', name: a?.name ?? '', service: a?.service ?? '', has_customer: a?.has_customer ?? !!first?.data.customer, consent_until: a?.consent_until ?? '', consent_open: a?.consent_open ?? false, link: '', text: a ? a.new_text || a.text : '' }), [file, setFile] = useState(null)
  const set = v => setF(o => ({ ...o, ...v })), text = !!kinds.find(k => k.code === f.kind)?.data.text, content = text ? !!f.text.trim() : !!(file || f.link.trim())
  const far = !!a?.drive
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
      {far ? <div className="kh-note">File nằm trên Drive, mail {a.mail}. Chỉ đổi tên trong phần mềm, tên file trên Drive giữ nguyên.</div> : <><Field label={a ? 'Thay bằng file mới' : 'File'} help={`Tối đa 50 MB. Lớn hơn thì dán link.${a ? ' Để trống thì giữ bản đang có.' : ''}`}><input type="file" accept={ACCEPT} onChange={e => setFile(e.target.files[0] ?? null)} /></Field>
      <Field label="Hoặc link"><input className="kh-in" type="url" placeholder="https://drive.google.com/..." value={f.link} onChange={e => set({ link: e.target.value })} /></Field></>}
      <Check checked={f.has_customer} onChange={v => set({ has_customer: v })}>Có hình của khách</Check>
      {f.has_customer && <HanDung f={f} set={set} need={!a} />}</>}
  </Modal>
}
