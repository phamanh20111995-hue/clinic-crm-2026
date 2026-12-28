import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { createUsers, deleteUser, getHoldings, getUserLog, lockUser, unlockUser } from '../../../api/auth'
import { Avatar } from '../../../components/khung'
import { useSetting } from '../../../store/configStore'
import { Dialog, Field } from '../ui'
import { Chips, Group, copy, day, errText, inviteText, linkOf, onlyHere } from './chung'

/** Một việc có nút xác nhận: gọi máy chủ, hỏng thì báo ngay trong hộp. */
function useAct(done) {
  const [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  return { err, busy, setErr, act: async (fn) => { setBusy(true); setErr(''); try { done(await fn()) } catch (e) { setErr(errText(e)); setBusy(false) } } }
}
const Close = ({ onClose, children = 'Đóng' }) => <button type="button" className="cd-btn" onClick={onClose}>{children}</button>
const Here = () => onlyHere && <div className="cd-note">Phần mềm đang chạy trên máy này nên link chỉ mở được ở đây. Đưa lên máy chủ có tên miền thì nhân viên mới mở được từ máy của họ.</div>

export function LinkDialog({ person: p, link, isNew, onClose, onMore }) {
  const slot = p.status === 'cho', reset = link.kind === 'dat_lai', text = inviteText(p, link)
  return (
    <Dialog title={slot ? 'Mở dùng thử' : reset ? 'Link đặt lại mật khẩu' : isNew ? 'Đã tạo tài khoản' : 'Link mời'} width={580} keep onClose={onClose}
      actions={<>{isNew && !slot ? <button type="button" className="cd-btn" onClick={onMore}>Thêm người nữa</button> : <Close onClose={onClose} />}
        <button type="button" className="cd-btn p" onClick={() => (slot ? copy(linkOf(link), 'Đã chép link, dán vào cửa sổ ẩn danh') : copy(text, `Đã chép, dán vào Zalo cho ${p.name}`))}>{slot ? 'Chép link' : 'Chép tin'}</button></>}>
      <div className="tk-n"><Avatar name={p.name} /><div><b>{p.name}</b><div className="cd-mut cd-sm">{[p.role_display, ...p.assigned_clinics.map(c => c.name)].join(', ')}</div></div></div>
      {slot ? <>
        <div>Bấm Ctrl + Shift + N để mở cửa sổ ẩn danh, dán link này vào rồi đặt mật khẩu tạm. Mở ở cửa sổ thường thì máy này sẽ chuyển sang tài khoản thử.</div>
        <Field label="Link dùng thử" help={`Lần sau đăng nhập bằng tên ${p.username}. Tạo link mới thì link này hỏng.`}><input className="cd-in" readOnly value={linkOf(link)} onFocus={e => e.target.select()} /></Field>
      </> : <Field label="Tin gửi qua Zalo" help={reset ? 'Mật khẩu cũ vẫn dùng được cho tới khi đặt xong mật khẩu mới. Người này đã được báo là có link đặt lại.' : 'Phần mềm không tự gửi. Bạn chép rồi dán cho đúng người. Ai có link này đều đặt được mật khẩu.'}><textarea className="cd-in" rows={5} readOnly value={text} /></Field>}
      {!slot && <Here />}
    </Dialog>
  )
}

export function LinksDialog({ made, onClose }) {
  const [done, setDone] = useState([])
  return (
    <Dialog title={`Đã tạo ${made.length} tài khoản`} width={560} keep onClose={onClose} actions={<button type="button" className="cd-btn p" onClick={onClose}>Xong</button>}>
      <div className="cd-mut">Chép tin của từng người rồi dán vào Zalo của họ. Đóng bảng này vẫn lấy lại link được ở danh sách.</div>
      <div>{made.map(p => <div className="cd-row" key={p.id}><div><b>{p.name}</b><div className="cd-mut cd-sm">{p.role_display}, {p.phone}</div></div>
        <button type="button" className="cd-btn s" onClick={() => { copy(inviteText(p, p.link), `Đã chép tin của ${p.name}`); setDone(d => [...d, p.id]) }}>{done.includes(p.id) ? 'Đã chép' : 'Chép tin'}</button></div>)}</div>
      <Here />
    </Dialog>
  )
}

export function LockDialog({ person: p, onClose, onDone }) {
  const [items, setItems] = useState(null), [to, setTo] = useState({}), must = useSetting('auth.need_handover', true)
  const { err, busy, act, setErr } = useAct(() => { toast.success(`Đã khoá ${p.name}`); onDone() })
  useEffect(() => { getHoldings(p.id).then(r => setItems(r.data)).catch(e => setErr(errText(e, 'Không tải được danh sách việc'))) }, [p.id])
  const save = () => (must && items.some(i => !to[i.key]) ? setErr('Chọn người nhận cho từng dòng, hoặc chọn để giao sau.') : act(() => lockUser(p.id, Object.fromEntries(Object.entries(to).filter(([, v]) => v).map(([k, v]) => [k, v === 'later' ? v : Number(v)])))))
  return (
    <Dialog title={`Khoá tài khoản ${p.name}`} width={560} danger submitText="Khoá tài khoản" busy={busy} disabled={!items} error={err} onClose={onClose} onSubmit={save}>
      <div>Người này bị thoát ra ngay và không đăng nhập được nữa. Lịch sử, doanh số, lương cũ vẫn giữ nguyên.</div>
      {!items ? !err && <div className="cd-mut">Đang xem người này giữ những gì…</div> : !items.length ? <div className="cd-mut">Người này không giữ khách, lịch hay việc nào.</div> : <Group label="Chuyển cho ai">
        {items.map(i => <div className="tk-h2" key={i.key}><div>{i.label}<div className="cd-mut cd-sm">{i.count} {i.unit}</div></div>
          <select className="cd-in" aria-label={`${i.label} chuyển cho`} value={to[i.key] ?? ''} onChange={e => { setErr(''); setTo({ ...to, [i.key]: e.target.value }) }}>
            <option value="">{i.people.length ? 'Chọn người nhận' : 'Chưa có ai cùng vai trò'}</option>{i.people.map(u => <option key={u.id} value={u.id}>{u.name}</option>)}<option value="later">{i.later}</option></select></div>)}
        {items.some(i => i.key.startsWith('lich_') || i.key.startsWith('quay')) && <small>Lịch chuyển sang có thể trùng giờ với lịch sẵn có của người nhận, nên xem lại màn Lịch hẹn.</small>}
      </Group>}
    </Dialog>
  )
}

export function UnlockDialog({ person: p, onClose, onDone }) {
  const { err, busy, act } = useAct(() => { toast.success(`Đã mở lại ${p.name}`); onDone() })
  return <Dialog title={`Mở lại tài khoản ${p.name}`} submitText="Mở lại" busy={busy} error={err} onClose={onClose} onSubmit={() => act(() => unlockUser(p.id))}>
    <div>{p.name} đăng nhập lại được với vai <b>{p.role_display}</b>. Khách và việc đã chuyển đi thì không tự quay về.</div>
    <div className="cd-mut">Nên kiểm tra lại vai trò, cơ sở sau khi mở. Nếu quên mật khẩu thì tạo link đặt lại.</div>
  </Dialog>
}

export function DeleteDialog({ person: p, onClose, onDone }) {
  const { err, busy, act } = useAct(() => { toast.success('Đã xoá'); onDone() })
  return <Dialog title={p.status === 'cho' ? `Xoá vị trí ${p.name}` : `Xoá lời mời của ${p.name}`} submitText="Xoá" danger busy={busy} error={err} onClose={onClose} onSubmit={() => act(() => deleteUser(p.id))}>
    <div>Chưa ai đăng nhập lần nào nên xoá được hẳn. Link đã gửi (nếu có) sẽ hỏng.</div>
  </Dialog>
}

export function NewLinkDialog({ person: p, onClose, onGo }) {
  const { err, busy, act } = useAct(() => {})
  return <Dialog title="Tạo link đặt lại mật khẩu" submitText="Tạo link" busy={busy} error={err} onClose={onClose} onSubmit={() => act(onGo)}>
    <div>{p.name} sẽ được báo là bạn vừa tạo link đặt lại mật khẩu. Mật khẩu cũ vẫn dùng được cho tới khi đặt xong mật khẩu mới.</div>
  </Dialog>
}

const ACT = { 'user.create': 'Tạo tài khoản', 'user.update': 'Sửa', 'user.give': 'Giao vị trí', 'user.link': 'Tạo link', 'user.password': 'Đặt mật khẩu', 'user.lock': 'Khoá tài khoản', 'user.unlock': 'Mở lại tài khoản', 'user.blocked': 'Tạm chặn vì nhập sai nhiều lần' }
export function LogDialog({ person: p, onClose }) {
  const [list, setList] = useState(null), [err, setErr] = useState('')
  useEffect(() => { getUserLog(p.id).then(r => setList(r.data)).catch(e => setErr(errText(e, 'Không tải được nhật ký'))) }, [p.id])
  return <Dialog title={`Nhật ký của ${p.name}`} width={560} error={err} onClose={onClose} actions={<Close onClose={onClose} />}>
    {!list ? !err && <div className="cd-mut">Đang tải…</div> : !list.length ? <div className="cd-mut">Chưa có gì. Tài khoản này tạo từ trước khi có nhật ký.</div> : <div>{list.map(x => (
      <div className="cd-row" key={x.id} style={{ gridTemplateColumns: '130px 1fr' }}><span className="cd-mut cd-sm">{day(x.at)} {new Date(x.at).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })}</span>
        <div>{ACT[x.action] ?? x.action}{!['user.update', 'user.unlock'].includes(x.action) && x.summary && <span className="cd-mut">: {x.summary}</span>}
          {Object.entries(x.changes).map(([k, [a, b]]) => <div key={k} className="cd-sm"><span className="cd-mut">{k}: {a || '(trống)'} → </span>{b || '(trống)'}</div>)}<div className="cd-mut cd-sm">{x.by || 'Hệ thống'}</div></div></div>))}</div>}
  </Dialog>
}

export function SlotsDialog({ missing, clinics, onClose, onDone }) {
  const [clinic, setClinic] = useState(() => [(clinics.find(c => c.is_main) ?? clinics[0])?.id])
  const { err, busy, act } = useAct(r => { toast.success(`Đã tạo ${r.data.length} vị trí`); onDone() })
  return <Dialog title={`Tạo sẵn ${missing.length} vị trí`} width={560} submitText={`Tạo ${missing.length} vị trí`} busy={busy} error={err} onClose={onClose}
    onSubmit={() => act(() => createUsers(missing.map(r => ({ name: `${r.label} 1`, role: r.value, is_slot: true, clinic_ids: clinic, home_clinic: clinic[0], ...(r.value === 'LEAD_MKT' ? { depts: ['lead'] } : {}) }))))}>
    <div>Mỗi vị trí một tài khoản, chưa ai đăng nhập được. Có người thì bấm ⋯, chọn <b>Giao cho nhân viên</b>.</div>
    <Group label="Cơ sở"><Chips options={clinics.map(c => [c.id, c.name])} value={clinic} onChange={v => v.length && setClinic(v)} /></Group>
    <div className="cd-chips">{missing.map(r => <span className="cd-tag" key={r.value}>{r.label} 1</span>)}</div>
  </Dialog>
}
