import { useState, useEffect, useCallback } from 'react'
import { IconInfoCircle, IconPencil } from '@tabler/icons-react'
import { getEvents } from '../../api/cauhinh'
import useSettingsForm from './useSettingsForm'
import SaveBar from './SaveBar'
import { Dialog, Head, Loading, LoadError, Switch } from './ui'

const RULES = 'notify.rules'
const KEYS = [RULES]
const same = (a, b) => a.person === b.person && a.roles.length === b.roles.length && a.roles.every(r => b.roles.includes(r))

export default function ThongBaoPage({ onDirty }) {
  const f = useSettingsForm(KEYS, null, onDirty)
  const [data, setData] = useState(null)
  const [failed, setFailed] = useState(false)
  const [form, setForm] = useState(null)       // { event, roles } đang chọn vai
  const load = useCallback(() => { setFailed(false); getEvents().then(r => setData(r.data)).catch(() => setFailed(true)) }, [])
  useEffect(() => { load() }, [load])

  if (failed || f.failed) return <><Head title="Thông báo" /><LoadError onRetry={() => { load(); f.load() }} /></>
  if (!data || !f.info) return <><Head title="Thông báo" /><Loading /></>
  const saved = f.value(RULES)
  const of = (e) => saved[e.code] ?? e.default
  // chỉ lưu việc khác mặc định
  const put = (e, next) => {
    const rest = Object.fromEntries(Object.entries(saved).filter(([k]) => k !== e.code))
    f.set(RULES, same(next, e.default) ? rest : { ...rest, [e.code]: next })
  }
  const name = (r) => data.roles.find(x => x.code === r)?.label ?? r

  return (
    <>
      <Head title="Thông báo" />
      <div className="cd-note"><IconInfoCircle size={17} style={{ flex: 'none', marginTop: 2 }} />Phiếu chờ duyệt báo cho người duyệt theo trang Luồng duyệt. Tin xác nhận tua luôn gửi cho người được chia.</div>
      <div className="cd-tw"><table>
        <thead><tr><th>Khi có việc</th><th>Báo người liên quan</th><th>Báo thêm các vai</th><th aria-label="Thao tác" /></tr></thead>
        <tbody>{data.events.map(e => {
          const r = of(e)
          return (
            <tr key={e.code}>
              <td>{e.label} {!same(r, e.default) && <span className="cd-tag vi">Đã chỉnh</span>}</td>
              <td>{e.person ? <span className="cd-unit" style={{ flexWrap: 'nowrap' }}><Switch label={`${e.label}: báo ${e.person}`} checked={r.person} disabled={f.busy} onChange={v => put(e, { ...r, person: v })} />{e.person}</span> : <span className="cd-mut">Không có</span>}</td>
              <td><span className="cd-unit" style={{ gap: 5 }}>{r.roles.length ? r.roles.map(x => <span key={x} className="cd-tag">{name(x)}</span>) : <span className="cd-mut">Không báo vai nào</span>}</span></td>
              <td className="n"><button className="cd-ib" aria-label={`Chọn vai: ${e.label}`} onClick={() => setForm({ event: e, roles: r.roles })}><IconPencil size={16} /></button></td>
            </tr>
          )
        })}</tbody>
      </table></div>
      <SaveBar form={f} />
      {form && (
        <Dialog title={form.event.label} submitText="Chọn" onClose={() => setForm(null)} onSubmit={() => { put(form.event, { ...of(form.event), roles: form.roles }); setForm(null) }}>
          <div className="cd-f"><span>Báo thêm các vai</span>
            <div className="cd-checks">{data.roles.map(r => (
              <label key={r.code}><input type="checkbox" checked={form.roles.includes(r.code)}
                onChange={e => setForm({ ...form, roles: e.target.checked ? [...form.roles, r.code] : form.roles.filter(x => x !== r.code) })} />{r.label}</label>
            ))}</div>
            <small>Vai tự tạo nhận theo vai gốc.</small></div>
        </Dialog>
      )}
    </>
  )
}
