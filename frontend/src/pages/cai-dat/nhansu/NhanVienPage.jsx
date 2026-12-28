import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { IconPlus, IconSearch } from '@tabler/icons-react'
import { getRoles, getUserLink, getUsers, newUserLink } from '../../../api/auth'
import { getClinics } from '../../../api/clinics'
import { Avatar, Menu, Tag } from '../../../components/khung'
import useAuthStore from '../../../store/authStore'
import useConfigStore, { useCan, useCatalog } from '../../../store/configStore'
import { toExcel } from '../../marketing/ads'
import { Head, LoadError, Loading, showErr } from '../ui'
import { DeleteDialog, LinkDialog, LinksDialog, LockDialog, LogDialog, NewLinkDialog, SlotsDialog, UnlockDialog } from './dialogs'
import PersonForm from './PersonForm'
import QuyDinhTaiKhoan from './QuyDinhTaiKhoan'
import ThemNhieu from './ThemNhieu'
import { STATUS, day, deptsFor, digits, phoneText, plain, when } from './chung'
import './nhansu.css'

const under = u => ({ cho: u.trial ? 'Đang dùng thử' : 'Chưa ai đăng nhập được', moi: u.link_until && `Link dùng đến ${day(u.link_until)}`, het: u.link_until ? `Hết hạn ${day(u.link_until)}` : 'Chưa có link', khoa: u.locked_at && `Từ ${day(u.locked_at)}` })[u.status] || (u.blocked ? 'Tạm chặn vì nhập sai' : u.reset ? 'Đang chờ đặt lại mật khẩu' : '')

export default function NhanVienPage({ onDirty }) {
  const isOwner = useAuthStore(s => s.user?.role) === 'CHU_DN', can = useCan(), depts = useCatalog('mkt_dept'), channels = useCatalog('mkt_channel')
  const [params, setParams] = useSearchParams(), tab = params.get('tab') === 'quy-dinh' && can('settings.update') ? 'quy-dinh' : 'ds'
  const [d, setD] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null), [f, setF] = useState({ q: '', role: '', clinic: '', status: '' }), [dirty, setDirty] = useState(false)
  const load = useCallback(() => Promise.all([getUsers(), getClinics(), getRoles()]).then(([u, c, r]) => { setD({ users: u.data, clinics: (c.data.results ?? c.data).filter(x => x.is_active !== false), roles: r.data }); setFailed(false) }).catch(() => setFailed(true)), [])
  useEffect(() => { load() }, [load])
  const mark = useCallback(v => { setDirty(v); onDirty?.(v) }, [onDirty])
  const close = () => setAsk(null)
  const refresh = () => { load(); useConfigStore.getState().reload().catch(() => {}) }        // bộ phận, kênh có thể vừa đổi người
  const saved = () => { close(); refresh() }

  const list = useMemo(() => (d?.users ?? []).filter(u => (!f.role || u.role_key === f.role) && (!f.clinic || u.role === 'CHU_DN' || u.assigned_clinics.some(c => c.id === Number(f.clinic))) && (!f.status || u.status === f.status)
    && (!f.q.trim() || plain(`${u.name} ${u.email} ${u.username}`).includes(plain(f.q)) || (digits(f.q) && digits(u.phone).includes(digits(f.q))))), [d, f])
  const empty = (d?.roles ?? []).filter(r => r.value === r.base && !['KHAC', 'CHU_DN'].includes(r.value) && (isOwner || !r.owner_only) && !d.users.some(u => u.role === r.value && u.is_active))
  // Nhân viên Marketing thì xét từng bộ phận: đủ người ở Content vẫn có thể trống Quay dựng
  const gaps = d?.roles.some(r => r.value === 'MKT') ? deptsFor(depts, 'MKT').filter(x => !['bs', 'ctv', 'lead'].includes(x.code) && !d.users.some(u => u.is_active && u.role === 'MKT' && u.depts.includes(x.code))) : []
  const missing = [...empty.filter(r => r.value !== 'MKT' || !gaps.length).map(r => ({ key: r.value, role: r.value, label: r.label, ...(r.value === 'LEAD_MKT' && { depts: ['lead'] }) })), ...gaps.map(x => ({ key: `d-${x.code}`, role: 'MKT', label: x.name, depts: [x.code] }))]
  const tabs = [['ds', 'Danh sách'], ...(can('settings.update') ? [['quy-dinh', 'Quy định tài khoản']] : [])]

  const link = async (person, make) => { const r = await (make ? newUserLink : getUserLink)(person.id); setAsk({ kind: 'link', person, link: r.data }); load() }
  const go = (person, make) => link(person, make).catch(showErr)
  const menu = u => {
    const open = kind => () => setAsk({ kind, person: u }), ok = u.can_edit
    return [
      ok && u.status === 'cho' && ['Giao cho nhân viên', open('give')],
      ok && u.status === 'cho' && ['Mở dùng thử', () => go(u, true)],
      ok && ['Sửa', open('edit')],
      ok && u.status === 'moi' && ['Lấy lại link mời', () => go(u)],
      ok && ['moi', 'het'].includes(u.status) && ['Tạo link mời mới', () => go(u, true)],
      ok && u.status === 'on' && !u.me && ['Tạo link đặt lại mật khẩu', open('reset')],
      ['Xem nhật ký', open('log')],
      ok && !u.me && u.status !== 'khoa' && !(u.status === 'cho' && !u.trial) && ['Khoá tài khoản', open('lock')],
      ok && u.status === 'khoa' && ['Mở lại', open('unlock')],
      ok && ['moi', 'het'].includes(u.status) && !u.last_login && ['Xoá lời mời', open('delete')],
      ok && u.status === 'cho' && !u.trial && ['Xoá vị trí', open('delete')],
    ]
  }
  const names = (codes, items) => codes.map(c => items.find(i => i.code === c)?.name ?? c).join(', ')
  const excel = () => toExcel('nhan-vien', ['Họ tên', 'Điện thoại', 'Email', 'Vai trò', 'Cơ sở', 'Bộ phận Marketing', 'Kênh', 'Trạng thái', 'Đăng nhập gần nhất'],
    list.map(u => [u.name, phoneText(u.phone), u.email, u.role_display, u.role === 'CHU_DN' ? 'Tất cả' : u.assigned_clinics.map(c => c.name).join(', '), u.role.includes('MKT') ? names(u.depts, depts) : '', names(u.channels, channels), STATUS[u.status][0], u.last_login ? day(u.last_login) : '']))
  const pick = (k, all, options) => <select className="cd-in" aria-label={all} value={f[k]} onChange={e => setF({ ...f, [k]: e.target.value })}><option value="">{all}</option>{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
  const person = ask?.person, form = d && { users: d.users, roles: d.roles, clinics: d.clinics, isOwner, onClose: close }

  return <>
    <Head title="Nhân viên, tài khoản">{tab === 'ds' && d && <><button className="cd-btn" onClick={() => setAsk({ kind: 'many' })}>Thêm nhiều người</button><button className="cd-btn p" onClick={() => setAsk({ kind: 'new' })}><IconPlus size={16} />Thêm nhân viên</button></>}</Head>
    {tabs.length > 1 && <div className="cd-tabs" role="tablist">{tabs.map(([k, l]) => <button key={k} role="tab" aria-selected={k === tab} className={k === tab ? 'on' : ''} disabled={dirty && k !== tab} title={dirty && k !== tab ? 'Lưu hoặc bỏ thay đổi trước khi chuyển' : undefined} onClick={() => setParams(k === 'ds' ? { trang: 'nhan-vien' } : { trang: 'nhan-vien', tab: k })}>{l}</button>)}</div>}
    {tab === 'quy-dinh' ? <QuyDinhTaiKhoan isOwner={isOwner} onDirty={mark} /> : !d ? (failed ? <LoadError onRetry={load} /> : <Loading />) : <>
      {missing.length > 0 && <div className="cd-card tk-miss"><b>Vị trí chưa có ai</b><span className="cd-mut cd-sm">Bấm để thêm từng vị trí</span><button className="cd-btn s cd-r" onClick={() => setAsk({ kind: 'slots' })}>Tạo sẵn cả {missing.length} vị trí</button>
        <div className="cd-chips">{missing.map(r => <button key={r.key} className="cd-chip" onClick={() => setAsk({ kind: 'new', role: r.role, depts: r.depts })}><IconPlus size={15} />{r.label}</button>)}</div></div>}
      <div className="cd-bar">
        <label className="cd-find"><IconSearch size={16} /><input value={f.q} placeholder="Tìm tên, SĐT, email" aria-label="Tìm tên, SĐT, email" onChange={e => setF({ ...f, q: e.target.value })} /></label>
        {pick('role', 'Mọi vai trò', d.roles.map(r => [r.value, r.label]))}{pick('clinic', 'Mọi cơ sở', d.clinics.map(c => [c.id, c.name]))}{pick('status', 'Mọi trạng thái', Object.entries(STATUS).map(([k, v]) => [k, v[0]]))}
        <button className="cd-btn cd-r" disabled={!list.length} onClick={excel}>Xuất Excel</button>
      </div>
      <div className="cd-tw tk-tw"><table>
        <thead><tr><th>Nhân viên</th><th>Điện thoại</th><th>Vai trò</th><th>Cơ sở</th><th>Trạng thái</th><th>Đăng nhập gần nhất</th><th aria-label="Thao tác" /></tr></thead>
        <tbody>{list.map(u => (
          <tr key={u.id} className={u.status === 'khoa' ? 'off' : ''}>
            <td><div className="tk-n"><Avatar name={u.name} /><div>{u.can_edit ? <button className="tk-l" onClick={() => setAsk({ kind: 'edit', person: u })}>{u.name}</button> : <b>{u.name}</b>}{u.me && <> <span className="cd-tag vi">Bạn</span></>}<div className="cd-mut cd-sm">{u.status === 'cho' ? 'Vị trí tạo sẵn' : u.email || 'Chưa có email'}</div></div></div></td>
            <td style={{ whiteSpace: 'nowrap' }}>{u.phone ? phoneText(u.phone) : <span className="cd-mut">Chưa có</span>}</td>
            <td>{u.role_display}{u.role.includes('MKT') && u.depts.length > 0 && <div className="tk-t">{u.depts.map(c => { const x = depts.find(i => i.code === c); return x && <Tag key={c} color={x.color}>{x.name}</Tag> })}</div>}</td>
            <td>{u.role === 'CHU_DN' ? <span className="cd-tag vi">Tất cả</span> : u.assigned_clinics.length ? <span className="cd-chips" style={{ gap: 4 }}>{u.assigned_clinics.map(c => <span key={c.id} className="cd-tag">{c.name}{u.home_clinic === c.id && u.assigned_clinics.length > 1 && ', chính'}</span>)}</span> : <span className="tk-r">Chưa gán</span>}</td>
            <td className="keep"><Tag tone={STATUS[u.status][1]}>{STATUS[u.status][0]}</Tag><div className="cd-mut cd-sm">{under(u)}</div></td>
            <td style={{ whiteSpace: 'nowrap' }}>{when(u.last_login) || <span className="cd-mut">Chưa lần nào</span>}</td>
            <td className="keep" style={{ textAlign: 'right' }}><span className="kh" style={{ display: 'contents' }}><Menu label={`Thao tác với ${u.name}`} items={menu(u)} /></span></td>
          </tr>))}</tbody>
      </table>{!list.length && <div className="cd-em">Không có ai khớp bộ lọc.</div>}</div>
    </>}

    {ask?.kind === 'new' && <PersonForm key={ask.n} mode="new" preRole={ask.role} preDepts={ask.depts} {...form} onSaved={(p, l) => { refresh(); setAsk(l ? { kind: 'link', person: p, link: l, isNew: true } : null) }} />}
    {ask?.kind === 'edit' && <PersonForm mode="edit" person={person} {...form} onSaved={saved} />}
    {ask?.kind === 'give' && <PersonForm mode="give" person={person} {...form} onSaved={(p, l) => { refresh(); setAsk({ kind: 'link', person: p, link: l }) }} />}
    {ask?.kind === 'link' && <LinkDialog person={person} link={ask.link} isNew={ask.isNew} onClose={close} onMore={() => setAsk({ kind: 'new', n: Date.now() })} />}
    {ask?.kind === 'many' && <ThemNhieu {...form} onDone={made => { refresh(); setAsk({ kind: 'links', made }) }} />}
    {ask?.kind === 'links' && <LinksDialog made={ask.made} onClose={close} />}
    {ask?.kind === 'slots' && <SlotsDialog missing={missing} clinics={d.clinics} onClose={close} onDone={saved} />}
    {ask?.kind === 'reset' && <NewLinkDialog person={person} onClose={close} onGo={() => link(person, true)} />}
    {ask?.kind === 'lock' && <LockDialog person={person} onClose={close} onDone={saved} />}
    {ask?.kind === 'unlock' && <UnlockDialog person={person} onClose={close} onDone={saved} />}
    {ask?.kind === 'delete' && <DeleteDialog person={person} onClose={close} onDone={saved} />}
    {ask?.kind === 'log' && <LogDialog person={person} onClose={close} />}
  </>
}
