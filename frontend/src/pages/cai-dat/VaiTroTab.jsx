import { useState, useEffect, useCallback, useRef } from 'react'
import toast from 'react-hot-toast'
import {
  IconSearch, IconLock, IconChevronRight, IconCalendarEvent, IconUsers, IconUserCheck, IconPhone, IconFileText, IconCash,
  IconBuildingBank, IconCoin, IconColumns3, IconNotes, IconPackage, IconPencil, IconPlus, IconTrash, IconChartBar, IconShieldLock, IconLayoutDashboard, IconSpeakerphone } from '@tabler/icons-react'
import { createRole, deleteRole, getRolePerms, renameRole, resetRolePerms, saveRolePerms } from '../../api/cauhinh'
import useConfigStore from '../../store/configStore'
import { Dialog, Field, Loading, LoadError, Switch, showErr } from './ui'
import SaveBar from './SaveBar'

const ICONS = {
  marketing: IconSpeakerphone,
  screen: IconLayoutDashboard, appointments: IconCalendarEvent, customers: IconUsers, assign: IconUserCheck, leads: IconPhone, contracts: IconFileText,
  columns: IconColumns3, payments: IconCash, cashbook: IconBuildingBank, hr: IconCoin, clinical: IconNotes, inventory: IconPackage, reports: IconChartBar, admin: IconShieldLock,
}
const SCOPES = [['mine', 'Của mình'], ['team', 'Nhóm mình'], ['all', 'Tất cả']]
const plain = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase()
const count = (perms) => Object.values(perms).filter(Boolean).length

export default function VaiTroTab({ onDirty }) {
  const [data, setData] = useState(null)
  const [failed, setFailed] = useState(false)
  const [role, setRole] = useState(null)
  const [draft, setDraft] = useState({})
  const [open, setOpen] = useState(() => new Set())
  const [q, setQ] = useState('')
  const [show, setShow] = useState('all')
  const [busy, setBusy] = useState(false)
  const [ask, setAsk] = useState(null)          // { role } khi đổi vai mà còn thay đổi, { reset } khi về mặc định, { create | rename | remove } với vai tự tạo

  const load = useCallback(() => {
    setFailed(false)
    getRolePerms().then(r => { setData(r.data); setRole(cur => (r.data.roles.some(x => x.role === cur) ? cur : r.data.roles.find(x => !x.locked).role)) }).catch(() => setFailed(true))
  }, [])
  useEffect(load, [load])

  const row = data?.roles.find(r => r.role === role)
  const dirty = !!row && Object.keys(draft).some(k => draft[k] !== row.perms[k])
  const tell = useRef(onDirty)
  useEffect(() => { tell.current = onDirty })
  useEffect(() => { tell.current?.(dirty) }, [dirty])
  useEffect(() => () => tell.current?.(false), [])

  if (failed) return <LoadError onRetry={load} />
  if (!row) return <Loading />

  const value = (code) => (code in draft ? draft[code] : row.perms[code])
  const now = { ...row.perms, ...draft }
  const set = (values) => setDraft(d => ({ ...d, ...values }))
  // Bật lại: dùng phạm vi mặc định của vai, không có thì "Của mình"
  const onValue = (p) => (p.scoped ? row.perms[p.code] || row.defaults[p.code] || 'mine' : true)
  const pick = (r) => { if (r === role) return; if (dirty) { setAsk({ role: r }); return } setDraft({}); setRole(r) }

  const apply = async (run, msg) => {
    setBusy(true)
    try {
      const { data: saved } = await run()
      setData(d => ({ ...d, roles: d.roles.map(r => (r.role === saved.role ? saved : r)) }))
      setDraft({})
      toast.success(msg)
      useConfigStore.getState().reload().catch(() => {})
    } catch (e) { showErr(e) } finally { setBusy(false) }
  }
  const save = () => apply(() => saveRolePerms(role, Object.fromEntries(Object.entries(draft).filter(([k, v]) => v !== row.perms[k]))), 'Đã lưu phân quyền')

  const change = async (run, msg, next) => {
    setBusy(true)
    try { const r = await run(); setAsk(null); setDraft({}); toast.success(msg); if (next) setRole(next(r)); load() } catch (e) { showErr(e) } finally { setBusy(false) }
  }
  const baseLabel = (code) => data.bases.find(b => b.value === code)?.label

  const words = plain(q.trim()).split(/\s+/).filter(Boolean)
  const match = (g) => (p) => words.every(w => plain(`${p.label} ${p.code} ${g.label}`).includes(w))
    && (show === 'all' || (show === 'on') === !!value(p.code))
  const groups = data.groups.map(g => ({ ...g, shown: g.perms.filter(match(g)) })).filter(g => g.shown.length)
  const filtering = words.length > 0 || show !== 'all'
  const isOpen = (g) => filtering || open.has(g.code)
  const allOpen = open.size === data.groups.length
  const edited = Object.keys(row.defaults).some(k => now[k] !== row.defaults[k])

  const roleBtn = (r) => (
    <button key={r.role} className={r.role === role ? 'on' : ''} aria-current={r.role === role ? 'true' : undefined} onClick={() => pick(r.role)}>
      {r.label}
      <span className="cd-r" style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
        {r.locked && <IconLock size={15} aria-label="Không sửa được" />}
        <span className="cd-tag">{r.role === role ? count(now) : count(r.perms)}</span>
      </span>
    </button>
  )

  return (
    <>
      <div className="cd-pq">
        <nav className="cd-pr" aria-label="Vai trò">
          <h2>Vai có sẵn</h2>
          {data.roles.filter(r => !r.base).map(roleBtn)}
          <h2>Vai tự tạo</h2>
          {data.roles.filter(r => r.base).map(roleBtn)}
          <button className="add" disabled={dirty || busy} title={dirty ? 'Lưu hoặc bỏ thay đổi trước' : undefined} onClick={() => setAsk({ create: true, name: '', base: 'KHAC' })}><IconPlus size={16} />Thêm vai</button>
        </nav>

        <section className="cd-pm" aria-label={`Quyền của ${row.label}`}>
          <div className="cd-pt">
            <b style={{ fontWeight: 600, fontSize: 14.5 }}>{row.label}</b>
            <span className="cd-tag">{count(now)}/{Object.keys(row.perms).length} quyền</span>
            <span className="cd-tag">{row.users} người dùng</span>
            {row.base && <>
              <span className="cd-tag vi">Dựa trên {baseLabel(row.base)}</span>
              <button className="cd-ib" aria-label="Đổi tên vai" title="Đổi tên" disabled={dirty || busy} onClick={() => setAsk({ rename: true, name: row.label })}><IconPencil size={16} /></button>
              <button className="cd-ib" aria-label="Xoá vai" title={row.users ? 'Còn người giữ vai này' : 'Xoá vai'} disabled={dirty || busy} onClick={() => setAsk({ remove: true })}><IconTrash size={16} /></button>
            </>}
            {!row.locked && <span className="cd-r" style={{ display: 'flex', gap: 8 }}>
              <select className="cd-in" style={{ width: 'auto' }} aria-label="Chép quyền từ vai khác" value="" disabled={busy}
                onChange={e => setDraft({ ...data.roles.find(r => r.role === e.target.value).perms })}>
                <option value="" disabled>Chép quyền từ…</option>
                {data.roles.filter(r => r.role !== role && !r.locked).map(r => <option key={r.role} value={r.role}>{r.label}</option>)}
              </select>
              {edited && <button className="cd-btn" disabled={busy} onClick={() => setAsk({ reset: true })}>Về mặc định</button>}
            </span>}
          </div>
          {row.locked && <div className="cd-note"><IconLock size={17} style={{ flex: 'none', marginTop: 2 }} />Chủ doanh nghiệp luôn đủ quyền, không tắt được.</div>}
          <div className="cd-pt" style={{ marginBottom: 0 }}>
            <div className="cd-find" style={{ width: 270 }}><IconSearch size={16} /><input value={q} onChange={e => setQ(e.target.value)} placeholder="Tên quyền, mã quyền, nhóm" aria-label="Tìm quyền" /></div>
            <select className="cd-in" style={{ width: 'auto' }} aria-label="Lọc quyền" value={show} onChange={e => setShow(e.target.value)}>
              <option value="all">Tất cả</option><option value="on">Đang bật</option><option value="off">Đang tắt</option>
            </select>
            {!filtering && <button className="cd-r" style={{ color: '#5b21b6', fontWeight: 500 }} onClick={() => setOpen(new Set(allOpen ? [] : data.groups.map(g => g.code)))}>{allOpen ? 'Thu gọn tất cả' : 'Mở tất cả'}</button>}
          </div>

          {groups.length === 0 && <div className="cd-em">Không có quyền nào khớp.</div>}
          {groups.map(g => {
            const Icon = ICONS[g.code] ?? IconShieldLock
            const on = g.perms.filter(p => value(p.code)).length
            const full = on === g.perms.length
            return (
              <div key={g.code} className="cd-pg">
                <div className="cd-ph">
                  <button className={`tg${isOpen(g) ? ' open' : ''}`} aria-expanded={isOpen(g)} disabled={filtering}
                    onClick={() => setOpen(s => { const n = new Set(s); if (!n.delete(g.code)) n.add(g.code); return n })}>
                    <span className="cd-ci" style={on ? undefined : { background: '#f0f2f7', color: '#64708a' }}><Icon size={17} /></span>
                    <div>
                      <span style={{ fontWeight: 500 }}>{g.label}</span> <span className="cd-mut">{on}/{g.perms.length}</span>
                      <div className="cd-bars" aria-hidden="true">{g.perms.map(p => <i key={p.code} className={value(p.code) ? 'on' : ''} />)}</div>
                    </div>
                    <IconChevronRight size={16} className="ch" />
                  </button>
                  <Switch label={`Bật hoặc tắt cả nhóm ${g.label}`} checked={full} disabled={row.locked || busy}
                    onChange={v => set(Object.fromEntries(g.perms.map(p => [p.code, v ? value(p.code) || onValue(p) : false])))} />
                </div>
                {isOpen(g) && g.shown.map(p => {
                  const v = value(p.code)
                  return (
                    <div key={p.code} className={`cd-pi${v !== row.perms[p.code] ? ' cd-chg' : ''}`}>
                      <div style={{ flex: 1, minWidth: 0 }}>
                        {p.label} <span className="cd-mut cd-sm">{p.code}</span>
                        {p.help && <div className="cd-mut cd-sm">{p.help}</div>}
                      </div>
                      {p.scoped && v && <div className="cd-seg" role="group" aria-label={`Phạm vi: ${p.label}`}>
                        {SCOPES.map(([s, l]) => <button key={s} className={v === s ? 'on' : ''} aria-pressed={v === s} disabled={row.locked || busy} onClick={() => set({ [p.code]: s })}>{l}</button>)}
                      </div>}
                      <Switch label={p.label} checked={!!v} disabled={row.locked || busy} onChange={x => set({ [p.code]: x ? onValue(p) : false })} />
                    </div>
                  )
                })}
              </div>
            )
          })}
        </section>
      </div>
      <SaveBar form={{ dirty, busy, discard: () => setDraft({}), save }} />

      {(ask?.create || ask?.rename) && (
        <Dialog title={ask.create ? 'Thêm vai' : 'Đổi tên vai'} busy={busy} onClose={() => setAsk(null)}
          onSubmit={() => (ask.create
            ? change(() => createRole({ name: ask.name, base: ask.base }), 'Đã thêm vai', r => r.data.role)
            : change(() => renameRole(role, ask.name), 'Đã đổi tên'))}>
          <Field label="Tên vai"><input autoFocus maxLength={60} className="cd-in" placeholder="Ví dụ: Trợ lý bác sĩ" value={ask.name} onChange={e => setAsk({ ...ask, name: e.target.value })} /></Field>
          {ask.create && <Field label="Dựa trên vai" help="Vai mới chép quyền của vai này, sau đó chỉnh riêng được. Chia khách, duyệt phiếu và thông báo cũng theo vai này. Không giống vai nào thì chọn Nhân viên khác.">
            <select className="cd-in" value={ask.base} onChange={e => setAsk({ ...ask, base: e.target.value })}>{data.bases.map(b => <option key={b.value} value={b.value}>{b.label}</option>)}</select></Field>}
        </Dialog>
      )}
      {ask?.remove && (
        <Dialog title={`Xoá vai "${row.label}"?`} submitText="Xoá" danger busy={busy} onClose={() => setAsk(null)} onSubmit={() => change(() => deleteRole(role), 'Đã xoá vai')}>
          <div>Bộ quyền riêng của vai này mất theo, không lấy lại được.</div>
        </Dialog>
      )}
      {ask?.role && (
        <Dialog title="Bỏ thay đổi chưa lưu?" submitText="Bỏ thay đổi" danger onClose={() => setAsk(null)}
          onSubmit={() => { setDraft({}); setRole(ask.role); setAsk(null) }}>
          <div>Quyền của {row.label} có thay đổi chưa lưu. Sang vai khác thì các thay đổi đó mất.</div>
        </Dialog>
      )}
      {ask?.reset && (
        <Dialog title={`Đưa ${row.label} về quyền mặc định${row.base ? ` của ${baseLabel(row.base)}` : ''}?`} submitText="Về mặc định" busy={busy} onClose={() => setAsk(null)}
          onSubmit={async () => { await apply(() => resetRolePerms(role), 'Đã về quyền mặc định'); setAsk(null) }}>
          <div>Mọi chỗ đã chỉnh cho vai này sẽ mất, áp dụng ngay cho {row.users} người dùng.</div>
        </Dialog>
      )}
    </>
  )
}
