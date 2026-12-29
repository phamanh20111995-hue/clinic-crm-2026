import { useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { IconInfoCircle, IconPlus, IconUsersGroup } from '@tabler/icons-react'
import { createCatalogItem, deleteCatalogItem, getCatalog, getRolePerms, getUsersLite, updateCatalogItem } from '../../api/cauhinh'
import { Menu } from '../../components/khung'
import useConfigStore from '../../store/configStore'
import { ROLES } from '../../utils/rolesV2'
import Control from './Control'
import { Dialog, Field, Head, LoadError, Loading, Switch, errText, showErr } from './ui'

const K = 'work_dept'

/** Bộ phận của cả công ty: vai nào thuộc, ai nhận việc được nhờ, các loại việc. */
export default function BoPhanPage() {
  const [rows, setRows] = useState(null), [users, setUsers] = useState([]), [custom, setCustom] = useState([]), [failed, setFailed] = useState(false), [form, setForm] = useState(null), [del, setDel] = useState(null), [busy, setBusy] = useState(false), [err, setErr] = useState('')
  const load = useCallback(() => { setFailed(false); getCatalog(K).then(r => setRows(r.data.items ?? r.data)).catch(() => setFailed(true)) }, [])
  useEffect(() => { load(); getUsersLite().then(r => setUsers(r.data?.results ?? r.data ?? [])).catch(() => {}); getRolePerms().then(r => setCustom((r.data.roles ?? []).filter(x => x.custom || x.base).map(x => [x.role ?? x.code, x.label]))).catch(() => {}) }, [load])
  if (failed) return <><Head title="Bộ phận, việc nhờ nhau" /><LoadError onRetry={load} /></>
  if (!rows) return <><Head title="Bộ phận, việc nhờ nhau" /><Loading /></>
  const roleName = Object.fromEntries([...Object.entries(ROLES).filter(([k]) => k !== 'HCNS').map(([k, v]) => [k, v.label]), ...custom]), userName = id => users.find(u => u.id === id)?.display_name
  const after = msg => { toast.success(msg); setForm(null); setDel(null); load(); useConfigStore.getState().reload().catch(() => {}) }
  const run = async (fn, msg) => { setBusy(true); setErr(''); try { await fn(); after(msg) } catch (e) { if (form) setErr(errText(e)); else showErr(e) } finally { setBusy(false) } }
  const taker = r => (r.code === 'mkt' ? 'Người quản lý Marketing' : r.data.who ? userName(r.data.who) ?? 'Người đã nghỉ' : r.data.take?.length ? r.data.take.map(x => roleName[x] ?? x).join(', ') : 'Quản lý')
  const open = r => { setErr(''); setForm(r ? { id: r.id, code: r.code, name: r.name, who: r.data.who ?? '', roles: r.data.roles ?? [], types: r.data.types ?? [], add: '' } : { name: '', who: '', roles: [], types: [], add: '' }) }
  const types = form && [...form.types, ...(form.add.trim() ? [form.add.trim()] : [])]
  const submit = () => run(() => { const body = { name: form.name.trim(), data: { roles: form.roles, who: form.who || null, types } }; return form.id ? updateCatalogItem(K, form.id, body) : createCatalogItem(K, body) }, form.id ? 'Đã lưu' : 'Đã thêm bộ phận')
  const taken = r => rows.some(x => x.id !== form.id && x.data.roles?.includes(r))
  return <>
    <Head title="Bộ phận, việc nhờ nhau"><button className="cd-btn p" onClick={() => open(null)}><IconPlus size={16} />Thêm bộ phận</button></Head>
    <div className="cd-note"><IconInfoCircle size={17} style={{ flex: 'none', marginTop: 2 }} />Dùng cho Nhờ bộ phận khác, Lịch và ngày nghỉ chung. Bộ phận chưa có người nhận thì việc nhờ về Quản lý, không có nữa thì về Chủ doanh nghiệp.</div>
    <section className="cd-card"><div className="cd-ct"><span className="cd-ci"><IconUsersGroup size={17} /></span>Danh sách</div><div style={{ overflow: 'auto' }}><table>
      <thead><tr><th>Bộ phận</th><th>Gồm các vai</th><th>Ai nhận việc nhờ</th><th>Loại việc</th><th>Đang dùng</th><th aria-label="Thao tác" /></tr></thead>
      <tbody>{rows.map(r => <tr key={r.id} className={r.is_active ? '' : 'off'}><td><b>{r.name}</b></td><td>{r.data.roles?.map(x => roleName[x] ?? x).join(', ') || <span className="cd-mut">Chưa xếp vai nào</span>}</td><td>{taker(r)}</td><td style={{ minWidth: 200 }}>{r.data.types?.join(', ') || <span className="cd-mut">Chỉ có Việc khác</span>}</td>
        <td className="keep"><Switch label={`Dùng ${r.name}`} checked={r.is_active} disabled={busy || r.is_system} onChange={v => run(() => updateCatalogItem(K, r.id, { is_active: v }), v ? 'Đã dùng lại' : 'Đã ngưng dùng')} /></td>
        <td className="n keep"><Menu label={`Thao tác ${r.name}`} items={[['Sửa', () => open(r)], !r.is_system && !r.used && ['Xoá', () => setDel(r)]]} /></td></tr>)}</tbody></table></div></section>
    {form && <Dialog title={form.id ? `Sửa bộ phận ${form.name}` : 'Thêm bộ phận'} width={620} busy={busy} disabled={!form.name.trim()} error={err} onClose={() => setForm(null)} onSubmit={submit}>
      <Field label="Tên"><input autoFocus className="cd-in" maxLength={100} value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} /></Field>
      <div className="cd-f"><span>Gồm các vai</span><div><Control kind={{ many: Object.entries(roleName).filter(([k]) => form.roles.includes(k) || !taken(k)) }} label="Gồm các vai" value={form.roles} onChange={roles => setForm({ ...form, roles })} /><small className="cd-mut">Vai đã thuộc bộ phận khác thì không hiện. Vai tự tạo như HCNS chọn ở đây.</small></div></div>
      {form.code !== 'mkt' && <Field label="Ai nhận việc nhờ" help="Để theo vai thì mọi người giữ vai nhận việc đều nhận được, ai bấm trước thì nhận."><select className="cd-in" value={form.who} onChange={e => setForm({ ...form, who: e.target.value ? Number(e.target.value) : '' })}><option value="">Theo vai</option>{users.map(u => <option key={u.id} value={u.id}>{u.display_name}</option>)}</select></Field>}
      <div className="cd-f"><span>Loại việc</span><div><div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 8 }}>{form.types.map(t => <span className="cd-tag" key={t}>{t} <button type="button" aria-label={`Bỏ ${t}`} style={{ border: 0, background: 'none', cursor: 'pointer' }} onClick={() => setForm({ ...form, types: form.types.filter(x => x !== t) })}>✕</button></span>)}</div>
        <div style={{ display: 'flex', gap: 8 }}><input className="cd-in" maxLength={80} placeholder="Thêm loại việc rồi bấm Enter" aria-label="Thêm loại việc" value={form.add} onChange={e => setForm({ ...form, add: e.target.value })} onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); setForm({ ...form, types: [...new Set(types)], add: '' }) } }} />
          <button type="button" className="cd-btn" disabled={!form.add.trim()} onClick={() => setForm({ ...form, types: [...new Set(types)], add: '' })}>Thêm</button></div><small className="cd-mut">"Việc khác" luôn có sẵn.</small></div></div>
    </Dialog>}
    {del && <Dialog title={`Xoá bộ phận ${del.name}?`} submitText="Xoá" danger busy={busy} onClose={() => setDel(null)} onSubmit={() => run(() => deleteCatalogItem(K, del.id), 'Đã xoá')}><div>Các vai trong bộ phận này sẽ chưa thuộc bộ phận nào.</div></Dialog>}
  </>
}
