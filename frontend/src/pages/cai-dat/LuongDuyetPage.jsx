import { useState, useEffect, useCallback } from 'react'
import { useSearchParams } from 'react-router-dom'
import toast from 'react-hot-toast'
import { IconArrowUp, IconArrowRight, IconEye, IconGitMerge, IconInfoCircle, IconPlus, IconShieldCheck, IconTrash } from '@tabler/icons-react'
import useAuthStore from '../../store/authStore'
import useConfigStore from '../../store/configStore'
import { getUserRole } from '../../utils/rolesV2'
import { getFlows, saveFlow } from '../../api/cauhinh'
import useSettingsForm from './useSettingsForm'
import { Head, Loading, LoadError, Switch, showErr } from './ui'
import SaveBar from './SaveBar'

const OWNER = 'CHU_DN'
const money = (n) => `${Number(n || 0).toLocaleString('vi-VN')}đ`

export default function LuongDuyetPage({ onDirty }) {
  const [data, setData] = useState(null)
  const [failed, setFailed] = useState(false)
  const [dirty, setDirty] = useState(false)
  const [params, setParams] = useSearchParams()
  const isOwner = getUserRole(useAuthStore(s => s.user)) === OWNER
  const mark = useCallback((v) => { setDirty(v); onDirty?.(v) }, [onDirty])
  const load = useCallback(() => { setFailed(false); getFlows().then(r => setData(r.data)).catch(() => setFailed(true)) }, [])
  useEffect(load, [load])

  if (failed) return <><Head title="Luồng duyệt" /><LoadError onRetry={load} /></>
  if (!data) return <><Head title="Luồng duyệt" /><Loading /></>

  const tabs = [...data.flows.map(f => ({ key: f.code, label: f.label })), { key: 'ngan-sach', label: 'Tiền Marketing theo kế hoạch' }, { key: 'thu-tien', label: 'Xác nhận thu, cọc' }]
  const tab = (tabs.find(t => t.key === params.get('tab')) ?? tabs[0]).key
  const flow = data.flows.find(f => f.code === tab)

  return (
    <>
      <Head title="Luồng duyệt" />
      <div className="cd-tabs" role="tablist">
        {tabs.map(t => (
          <button key={t.key} role="tab" aria-selected={t.key === tab} className={t.key === tab ? 'on' : ''} disabled={dirty && t.key !== tab}
            title={dirty && t.key !== tab ? 'Lưu hoặc bỏ thay đổi trước khi chuyển' : undefined}
            onClick={() => setParams({ trang: 'luong-duyet', tab: t.key })}>{t.label}</button>
        ))}
      </div>
      {flow
        ? <FlowForm key={flow.code} flow={flow} who={data.who} roles={data.roles} isOwner={isOwner} onDirty={mark}
            onSaved={(f) => setData(d => ({ ...d, flows: d.flows.map(x => (x.code === f.code ? f : x)) }))} />
        : <CongTac key={tab} {...(tab === 'ngan-sach' ? NGAN_SACH : THU_TIEN)} isOwner={isOwner} onDirty={mark} />}
    </>
  )
}

/** Các bước mà một vai sẽ đi qua, tính trên bản đang sửa. Cùng luật với build_chain ở máy chủ. */
function chainOf(groups, roles, role, amount) {
  const lead = roles.find(r => r.code === role).lead
  const out = []
  for (const s of groups.find(g => g.roles.includes(role)).steps) {
    const r = s.who === 'LEAD' ? lead : s.who
    if (r && r !== role && amount >= s.min && !out.includes(r)) out.push(r)
  }
  return out
}

function FlowForm({ flow, who, roles, isOwner, onDirty, onSaved }) {
  const [groups, setGroups] = useState(flow.groups)
  const [override, setOverride] = useState(flow.manager_override)
  const [busy, setBusy] = useState(false)
  const [sim, setSim] = useState({ role: 'SALE', amount: 1500000 })
  const dirty = JSON.stringify([groups, override]) !== JSON.stringify([flow.groups, flow.manager_override])
  useEffect(() => { onDirty(dirty); return () => onDirty(false) }, [dirty, onDirty])

  const edit = (code, fn) => setGroups(gs => gs.map(g => (g.code === code ? { ...g, steps: fn(g.steps) } : g)))
  const put = (code, i, patch) => edit(code, ss => ss.map((s, k) => (k === i ? { ...s, ...patch } : s)))
  const discard = () => { setGroups(flow.groups); setOverride(flow.manager_override) }
  const save = async () => {
    setBusy(true)
    try {
      const { data } = await saveFlow(flow.code, { groups: Object.fromEntries(groups.map(g => [g.code, g.steps])), manager_override: override })
      onSaved(data)
      setGroups(data.groups)
      setOverride(data.manager_override)
      toast.success('Đã lưu. Phiếu đang chờ duyệt vẫn theo các bước cũ.')
      useConfigStore.getState().reload().catch(() => {})
    } catch (e) { showErr(e) } finally { setBusy(false) }
  }

  const role = (code) => roles.find(r => r.code === code)
  const chain = chainOf(groups, roles, sim.role, flow.has_amount ? sim.amount : 0)

  return (
    <>
      {groups.map(g => {
        const free = who.filter(w => !g.steps.some(s => s.who === w.code) && (isOwner || w.code !== OWNER))
        return (
          <section key={g.code} className="cd-card">
            <div className="cd-ct"><span className="cd-ci"><IconGitMerge size={17} /></span>Khi người đề xuất là: {g.label}</div>
            {g.steps.length === 0 && <div className="cd-mut">Không có bước nào: phiếu gửi lên là tự động thông qua.</div>}
            {g.steps.map((s, i) => {
              const locked = busy || (s.who === OWNER && !isOwner)
              return (
                <div key={s.who} className="cd-stp">
                  <span className="no">{i + 1}</span>
                  <select className="cd-in" style={{ width: 200 }} aria-label={`Người duyệt bước ${i + 1}`} value={s.who} disabled={locked}
                    onChange={e => put(g.code, i, { who: e.target.value })}>
                    {who.filter(w => w.code === s.who || free.includes(w)).map(w => <option key={w.code} value={w.code}>{w.label}</option>)}
                  </select>
                  {flow.has_amount && <>
                    <span className="cd-mut">chỉ khi số tiền từ</span>
                    <input className="cd-in num" style={{ width: 140 }} inputMode="numeric" aria-label={`Bước ${i + 1}: số tiền từ`} placeholder="mọi mức" disabled={locked}
                      value={s.min ? s.min.toLocaleString('vi-VN') : ''} onChange={e => put(g.code, i, { min: Number(e.target.value.replace(/\D/g, '').slice(0, 11)) })} />
                    <span className="cd-mut">đ</span>
                  </>}
                  {locked && !busy && <span className="cd-tag">Chỉ Chủ doanh nghiệp chỉnh</span>}
                  <span className="cd-r" style={{ display: 'flex' }}>
                    <button className="cd-ib" aria-label={`Đưa bước ${i + 1} lên trên`} disabled={busy || i === 0} style={i === 0 ? { opacity: .3 } : undefined}
                      onClick={() => edit(g.code, ss => { const n = [...ss]; [n[i - 1], n[i]] = [n[i], n[i - 1]]; return n })}><IconArrowUp size={17} /></button>
                    <button className="cd-ib" aria-label={`Xoá bước ${i + 1}`} disabled={locked} style={locked ? { opacity: .3 } : undefined}
                      onClick={() => edit(g.code, ss => ss.filter((_, k) => k !== i))}><IconTrash size={17} /></button>
                  </span>
                </div>
              )
            })}
            {free.length > 0 && <button className="cd-btn s" style={{ marginTop: 10 }} disabled={busy}
              onClick={() => edit(g.code, ss => [...ss, { who: free[0].code, min: 0 }])}><IconPlus size={15} /> Thêm bước</button>}
          </section>
        )
      })}

      <section className="cd-card">
        <div className="cd-row" style={{ padding: 0 }}>
          <div><b>Quản lý được duyệt thay mọi bước</b>
            <div className="cd-mut cd-sm">Dùng khi Trưởng bộ phận nghỉ hoặc chưa có người. Chủ doanh nghiệp thì luôn duyệt thay được.{!isOwner && ' Chỉ Chủ doanh nghiệp bật được.'}</div></div>
          <Switch label="Quản lý được duyệt thay mọi bước" checked={override} disabled={busy || (!isOwner && !flow.manager_override)} onChange={setOverride} />
        </div>
      </section>

      <section className="cd-card">
        <div className="cd-ct"><span className="cd-ci"><IconEye size={17} /></span>Thử xem ai phải duyệt</div>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap', marginTop: 10 }}>
          <select className="cd-in" style={{ width: 190 }} aria-label="Vai người đề xuất" value={sim.role} onChange={e => setSim(s => ({ ...s, role: e.target.value }))}>
            {roles.map(r => <option key={r.code} value={r.code}>{r.label}</option>)}
          </select>
          {flow.has_amount && <>đề xuất chi
            <input className="cd-in num" style={{ width: 140 }} inputMode="numeric" aria-label="Số tiền thử" value={sim.amount.toLocaleString('vi-VN')}
              onChange={e => setSim(s => ({ ...s, amount: Number(e.target.value.replace(/\D/g, '').slice(0, 11)) }))} /> đ</>}
        </div>
        <div className="cd-sim" style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', marginTop: 12 }}>
          {chain.length === 0 && <span className="cd-tag ok">Không cần ai duyệt, tự động thông qua</span>}
          {chain.map((r, i) => (
            <span key={r} style={{ display: 'inline-flex', gap: 8, alignItems: 'center' }}>
              {i > 0 && <IconArrowRight size={15} color="#64708a" />}
              <span className="cd-stp" style={{ margin: 0 }}><span className="no">{i + 1}</span>{role(r).label}
                {role(r).people === 0 && <span className="cd-tag" style={{ background: '#fef3c7', color: '#92400e' }}>Chưa có ai giữ vai này</span>}</span>
            </span>
          ))}
        </div>
        <div className="cd-mut cd-sm" style={{ marginTop: 10 }}>
          Bước mà chính người đề xuất phải ký thì tự bỏ. Vai không có Lead riêng thì bỏ bước Trưởng bộ phận.
          {flow.has_amount && ` Ví dụ trên tính cho ${money(sim.amount)}.`} Bước chưa có ai giữ vai thì Chủ doanh nghiệp duyệt thay.
        </div>
      </section>
      <SaveBar form={{ dirty, busy, discard, save }} />
    </>
  )
}

const TACH = [
  ['pay.separate_verify', 'Người ghi thu không được tự xác nhận phiếu của mình', 'Áp cho lần thu và phiếu cọc. Ai sửa số trên phiếu cũng tính là người ghi.'],
  ['sell.refund_separate', 'Người gửi hoặc duyệt phiếu hoàn không được tự ghi đã chi', 'Hoàn tiền khách luôn có ít nhất hai người.'],
  ['pay.expense_separate', 'Người duyệt đề xuất chi không được tự ghi đã chi', 'Bật khi có người khác giữ quyền ghi chi, nếu không phiếu sẽ kẹt.'],
  ['salary.separate_pay', 'Người duyệt lương không được tự ghi đã trả', 'Mỗi bảng lương luôn có hai người xem qua.'],
  ['cash.lock_day', 'Chốt két xong thì khoá phiếu tiền mặt của ngày đó', 'Muốn sửa phải có người giữ quyền Mở lại ngày đã chốt, kèm lý do. Tắt thì ngày đã chốt vẫn sửa được.'],
]
const THU_TIEN = { title: 'Tách người ghi, người duyệt, người chi', rows: TACH, note: 'Ai được xác nhận thì bật ở Phân quyền: "Xác nhận thu, tiền trả góp về" và "Xác nhận, trừ vào đơn, ghi mất cọc".' }
const NGAN_SACH = { title: 'Đề xuất chi của Marketing so với kế hoạch tháng', note: 'Áp cho loại chi nạp quảng cáo và chi phí khác của Marketing. Khoản đã xin tính cả phiếu đang chờ. Các bước còn lại theo tab Đề xuất chi.', rows: [
  ['mkt.budget_skip', 'Trong ngân sách thì bỏ bước Chủ doanh nghiệp', 'Chủ doanh nghiệp đã duyệt ngân sách ở Kế hoạch tháng.'],
  ['mkt.budget_over', 'Vượt ngân sách hoặc chưa có kế hoạch thì thêm bước Chủ doanh nghiệp', 'Kể cả khoản nhỏ hơn mức phải qua Chủ doanh nghiệp.'],
] }
/** Trang chỉ gồm công tắc mà Chủ doanh nghiệp giữ. */
function CongTac({ title, rows, note, isOwner, onDirty }) {
  const f = useSettingsForm(rows.map(r => r[0]), null, onDirty)
  if (f.failed) return <LoadError onRetry={f.load} />
  if (!f.info) return <Loading />
  return (
    <>
      <section className="cd-card">
        <div className="cd-ct"><span className="cd-ci"><IconShieldCheck size={17} /></span>{title}</div>
        {rows.map(([key, label, help]) => (
          <div className="cd-row" key={key}>
            <div><b>{label}</b><div className="cd-mut cd-sm">{help} {!isOwner && 'Chỉ Chủ doanh nghiệp đổi được.'}</div></div>
            <Switch label={label} checked={f.value(key)} disabled={!isOwner || f.busy} onChange={v => f.set(key, v)} />
          </div>))}
      </section>
      <div className="cd-note"><IconInfoCircle size={17} style={{ flex: 'none', marginTop: 2 }} />{note}</div>
      <SaveBar form={f} />
    </>
  )
}
