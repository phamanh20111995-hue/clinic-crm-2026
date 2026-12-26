import { useState, useEffect } from 'react'
import { IconCalendarCog, IconInfoCircle, IconWalk } from '@tabler/icons-react'
import { getClinics } from '../../api/clinics'
import useSettingsForm from './useSettingsForm'
import SaveBar from './SaveBar'
import { Head, Loading, LoadError, Switch } from './ui'

const USABLE = [
  ['submitted', 'Đã gửi duyệt hoặc đã duyệt'],
  ['approved', 'Đã duyệt'],
  ['approved_paid', 'Đã duyệt và thu đủ tiền'],
]
const BLOCKS = [
  { title: 'Khi cho khách về', Icon: IconCalendarCog, rows: [
    ['appt.session_usable', 'Buổi trong gói dùng được khi hợp đồng', 'Hợp đồng nháp, bị từ chối hoặc đã xoá thì không bao giờ trừ buổi được.'],
    ['appt.need_operator', 'Buổi điều trị phải chọn KTV hoặc BS', 'Tắt thì vẫn cho về và trừ buổi được khi chưa chọn người làm.'],
    ['appt.require_payment', 'Bắt buộc có thu tiền mới cho khách về', 'Áp cho buổi có trừ gói. Hợp đồng đã thu một phần là đủ.'],
  ] },
  { title: 'Khách vãng lai', Icon: IconWalk, rows: [
    ['appt.walkin_confirmed', 'Vào thẳng trạng thái "Đã đến"', 'Tắt thì lịch mới ở trạng thái "Đã đặt", lễ tân bấm khi khách đến.'],
    ['appt.walkin_edit_only', 'Lễ tân chỉ đổi giờ được lịch khách vãng lai', 'Lịch do Tele hoặc CSKH đặt thì bộ phận đó tự đổi.'],
  ] },
]
const KEYS = BLOCKS.flatMap(b => b.rows.map(r => r[0]))

export default function QuyDinhPage({ onDirty }) {
  const [clinics, setClinics] = useState([])
  const [clinic, setClinic] = useState(null)
  const f = useSettingsForm(KEYS, clinic, onDirty)
  useEffect(() => { getClinics().then(r => setClinics(r.data.results ?? r.data)) }, [])

  return (
    <>
      <Head title="Quy định lịch hẹn">
        <select className="cd-in" style={{ width: 'auto' }} aria-label="Áp dụng cho" value={clinic ?? ''} disabled={f.dirty}
          title={f.dirty ? 'Lưu hoặc bỏ thay đổi trước khi đổi cơ sở' : undefined} onChange={e => setClinic(e.target.value ? Number(e.target.value) : null)}>
          <option value="">Áp dụng: Toàn hệ</option>
          {clinics.map(c => <option key={c.id} value={c.id}>Riêng: {c.name}</option>)}
        </select>
      </Head>
      {clinic && <div className="cd-note"><IconInfoCircle size={17} style={{ flex: 'none', marginTop: 2 }} />Mục nào sửa ở đây thì chỉ cơ sở này dùng. Mục không sửa thì theo cài đặt chung.</div>}
      {f.failed ? <LoadError onRetry={f.load} /> : !f.info ? <Loading /> : BLOCKS.map(b => (
        <section key={b.title} className="cd-card">
          <div className="cd-ct"><span className="cd-ci"><b.Icon size={17} /></span>{b.title}</div>
          {b.rows.map(([key, label, help]) => {
            const locked = clinic != null && !f.info[key].per_clinic
            return (
              <div key={key} className="cd-row">
                <div><b>{label}</b> {f.info[key].overridden && <>
                  <span className="cd-tag vi">Cài riêng</span> <button className="cd-btn s" disabled={f.busy || f.dirty} onClick={() => f.reset(key)}>Dùng lại cài đặt chung</button></>}
                  <div className="cd-mut cd-sm">{help}{locked && ' Chỉ cài chung toàn hệ.'}</div></div>
                {key === 'appt.session_usable'
                  ? <select className="cd-in" aria-label={label} disabled={locked} value={f.value(key)} onChange={e => f.set(key, e.target.value)}>{USABLE.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
                  : <Switch label={label} checked={f.value(key)} disabled={locked || f.busy} onChange={v => f.set(key, v)} />}
              </div>
            )
          })}
        </section>
      ))}
      <SaveBar form={f} />
    </>
  )
}
