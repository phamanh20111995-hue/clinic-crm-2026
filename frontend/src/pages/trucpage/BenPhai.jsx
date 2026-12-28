import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { actConversation, saveConversation } from '../../api/trucpage'
import { Btn, Tag, showErr } from '../../components/khung'
import { useSetting } from '../../store/configStore'
import { phoneText } from '../cai-dat/nhansu/chung'
import { dmt } from '../marketing/viec/shared'
import { OldNote, makeLead } from './Forms'
import { goodPhone, phoneOf, useChoices, useOld, useTags, useTruc } from './chung'

const CARE = { complaint: 'Đang khiếu nại, cần xử lý', winback: 'Mời quay lại làm tiếp', review: 'Hỏi cảm nhận sau khi xong gói', callback: 'Hẹn quay lại, chưa có ngày', missed: 'Lỡ hẹn, chưa hẹn lại', care: 'Hỏi thăm sau buổi vừa làm', risk: 'Lâu chưa quay lại', book: 'Nhắc đặt lịch buổi tiếp', low: 'Sắp hết gói' }
const Step = ({ ok, now, children }) => <div className={`tp-stp${ok ? ' ok' : now ? ' now' : ''}`}><i>{ok ? '✓' : ''}</i><span>{children}</span></div>
const Sec = ({ title, extra, children }) => <div className="tp-sec"><h4>{title}{extra}</h4>{children}</div>

/** Cột phải: khách đến từ đâu, các bước, hồ sơ khách, nhãn, ghi chú. Không có tiền. */
export default function BenPhai({ c, onDone, open }) {
  const tags = useTags(), [note, setNote] = useState(c.note)
  const save = (d, msg) => saveConversation(c.id, d).then(r => onDone(r.data, msg)).catch(showErr)
  return <section aria-label="Thông tin khách"><div className="tp-sc">
    <Sec title="Khách đến từ" extra={c.can_edit && !c.customer && <button type="button" className="kh-lnk kh-sm" onClick={() => open('form')}>Sửa</button>}>
      <div>{c.program_name || <span className="kh-mu">Chưa rõ chương trình</span>}</div>{c.origin_name && <div className="kh-sm">{c.origin_name}</div>}</Sec>
    {c.card ? <Khach c={c} onDone={onDone} open={open} /> : <Tao key={c.id} c={c} onDone={onDone} open={open} />}
    <Sec title="Nhãn"><div className="tp-tags">{tags.filter(t => t.is_active || c.tags.includes(t.code)).map(t => { const on = c.tags.includes(t.code); return <button key={t.code} type="button" className="tp-tg" disabled={!c.can_edit} aria-pressed={on} style={on ? { background: t.color, borderColor: t.color, color: '#fff' } : undefined} onClick={() => save({ tags: on ? c.tags.filter(x => x !== t.code) : [...c.tags, t.code] })}>{t.name}</button> })}</div></Sec>
    <Sec title="Ghi chú nội bộ"><textarea rows={3} className="kh-in" maxLength={2000} disabled={!c.can_edit} aria-label="Ghi chú nội bộ" placeholder="Chỉ nhân viên thấy" value={note} onChange={e => setNote(e.target.value)} />{note.trim() !== c.note && <div><Btn s p onClick={() => save({ note }, 'Đã lưu ghi chú')}>Lưu ghi chú</Btn></div>}</Sec>
  </div></section>
}

function Tao({ c, onDone, open }) {
  const { base } = useTruc(), need = useSetting('inbox.need_photo', false), choices = useChoices(c.page)
  const svc = choices.all.find(p => p.id === c.program)?.service, [f, setF] = useState({ name: c.name, phone: null, service: null, tele: '' }), set = v => setF(o => ({ ...o, ...v })), [busy, setBusy] = useState(false)
  const typed = f.phone ?? c.phone, phone = phoneOf(typed), old = useOld(phone), service = f.service ?? String(base.services.find(s => s.name === svc)?.id ?? ''), ok = goodPhone(phone)
  const noPhoto = need && !c.has_photo && !old, noProgram = choices.need && !c.program && !old
  const save = async () => {
    setBusy(true)
    try { const r = await makeLead({ conversation: c.id, name: f.name.trim(), phone, program: c.program, origin: c.origin, service, tele: f.tele, images: [] }); onDone(r.conversation) } catch (e) { showErr(e) } finally { setBusy(false) }
  }
  const got = c.has_photo, so = ok || !!c.phone
  return <>
    <Sec title="Các bước"><Step ok={!!got} now={!got}>Xin ảnh tình trạng</Step><Step ok={so} now={got && !so}>Xin số điện thoại</Step><Step now={got && so}>Tạo khách, giao Tele</Step></Sec>
    {c.can_edit && <Sec title="Tạo khách, giao Tele">
      {c.phone && f.phone === null && <div className="kh-sm kh-good">Nhận ra số trong tin nhắn</div>}
      <input className="kh-in" inputMode="tel" aria-label="Số điện thoại" placeholder="Số điện thoại" value={typed} onChange={e => set({ phone: e.target.value })} />
      {typed && !ok && <div className="kh-sm kh-bad">Đủ 10 số, bắt đầu bằng 0.</div>}
      <input className="kh-in" aria-label="Họ tên" placeholder="Họ tên" maxLength={200} value={f.name} onChange={e => set({ name: e.target.value })} />
      <select className="kh-in" aria-label="Dịch vụ quan tâm" value={service} onChange={e => set({ service: e.target.value })}><option value="">Dịch vụ: chưa rõ</option>{base.services.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select>
      {base.teles.length > 0 && <select className="kh-in" aria-label="Giao Tele" value={f.tele} onChange={e => set({ tele: e.target.value })}><option value="">Lead Tele chia</option>{base.teles.map(t => <option key={t.id} value={t.id}>Giao {t.name}</option>)}</select>}
      {old ? <OldNote old={old} /> : !got && <div className={`kh-sm ${need ? 'kh-bad' : 'kh-mu'}`}>{need ? 'Chưa có ảnh nên chưa giao được.' : 'Chưa có ảnh, Tele sẽ khó tư vấn.'}</div>}
      {noProgram && <div className="kh-sm kh-bad">Chọn chương trình ở mục Khách đến từ trước.</div>}
      <Btn p disabled={busy || !ok || !f.name.trim() || noPhoto || noProgram} onClick={save}>{busy ? 'Đang lưu…' : old ? 'Gắn vào khách cũ' : 'Tạo khách, giao Tele'}</Btn>
      <Btn onClick={() => open('link')}>Gắn khách có sẵn</Btn>
      {!c.reason && <Btn onClick={() => open('drop')}>Không tiềm năng</Btn>}
    </Sec>}
  </>
}

function Khach({ c, onDone, open }) {
  const { base } = useTruc(), navigate = useNavigate(), k = c.card, [busy, setBusy] = useState(false)
  const act = async (action, d, msg) => { setBusy(true); try { onDone((await actConversation(c.id, action, d)).data, msg) } catch (e) { showErr(e) } finally { setBusy(false) } }
  const rows = [['Khách', <button key="n" type="button" className="kh-lnk" onClick={() => navigate(`/customers/${k.id}?from=truc`)}>{k.name}</button>], ['Điện thoại', <span key="p">{phoneText(k.phone)}</span>], ['Tele', k.tele || <span className="kh-mu">Chưa giao</span>], ['Tình trạng', k.status], k.services.length > 0 && ['Quan tâm', k.services.join(', ')]].filter(Boolean)
  return <>
    <Sec title="Khách hàng"><div className="tp-kv">{rows.map(([l, v]) => [<span key={l} className="kh-mu">{l}</span>, <span key={`${l}v`}>{v}</span>])}</div>
      {c.can_edit && <div className="kh-fx">{base.book && (!k.ahead || k.ahead.movable) && <Btn s p onClick={() => open('book')}>{k.ahead ? 'Đổi lịch' : 'Đặt lịch'}</Btn>}{!c.is_lead && <Btn s disabled={busy} onClick={() => act('unlink', {}, 'Đã bỏ gắn khách')}>Bỏ gắn</Btn>}</div>}</Sec>
    {k.ahead && <Sec title="Lịch sắp tới"><div>{dmt(k.ahead.at)}, {k.ahead.type}{k.ahead.clinic && `, ${k.ahead.clinic}`}</div></Sec>}
    {k.courses.length > 0 && <Sec title="Liệu trình">{k.courses.map((x, i) => <div key={i}>{x.name}: còn {x.left} trên {x.total} buổi</div>)}</Sec>}
    {k.care && <Sec title="Chăm sóc đến hạn"><div><Tag tone="wa">{CARE[k.care] ?? 'Cần liên hệ'}</Tag></div>
      {c.can_edit && <div className="kh-fx"><Btn s disabled={busy} onClick={() => act('care', { result: 'on' }, 'Đã ghi vào hồ sơ')}>Ổn</Btn><Btn s disabled={busy} onClick={() => act('care', { result: 'chua' }, 'Đã ghi vào hồ sơ')}>Chưa liên lạc được</Btn><Btn s onClick={() => open('care')}>Có vấn đề</Btn></div>}</Sec>}
  </>
}
