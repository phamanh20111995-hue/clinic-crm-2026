import { useState, useEffect } from 'react'
import { IconInfoCircle } from '@tabler/icons-react'
import { getClinics } from '../../api/clinics'
import useSettingsForm from './useSettingsForm'
import SaveBar from './SaveBar'
import { Head, Loading, LoadError, Switch } from './ui'

/** Khung chung cho trang chỉ gồm các quy tắc bật tắt, chọn, nhập số. blocks khai ở quyDinh.js.
 *  rows: [khoá, tên, giải thích, kiểu?] — kiểu: bỏ trống = công tắc, mảng [giá trị, nhãn] = ô chọn, {min, max, unit} = ô số, 'weekdays' = chọn thứ.
 *  children(f): phần riêng của trang, dùng chung nút Lưu. */
export default function QuyDinhPage({ title, blocks, extraKeys, children, onDirty }) {
  const keys = [...blocks.flatMap(b => b.rows.map(r => r[0])), ...(extraKeys ?? [])]
  const [clinics, setClinics] = useState([])
  const [clinic, setClinic] = useState(null)
  const f = useSettingsForm(keys, clinic, onDirty)
  useEffect(() => { getClinics().then(r => setClinics(r.data.results ?? r.data)) }, [])

  return (
    <>
      <Head title={title}>
        <select className="cd-in" style={{ width: 'auto' }} aria-label="Áp dụng cho" value={clinic ?? ''} disabled={f.dirty}
          title={f.dirty ? 'Lưu hoặc bỏ thay đổi trước khi đổi cơ sở' : undefined} onChange={e => setClinic(e.target.value ? Number(e.target.value) : null)}>
          <option value="">Áp dụng: Toàn hệ</option>
          {clinics.map(c => <option key={c.id} value={c.id}>Riêng: {c.name}</option>)}
        </select>
      </Head>
      {clinic && <div className="cd-note"><IconInfoCircle size={17} style={{ flex: 'none', marginTop: 2 }} />Mục nào sửa ở đây thì chỉ cơ sở này dùng. Mục không sửa thì theo cài đặt chung.</div>}
      {f.failed ? <LoadError onRetry={f.load} /> : !f.info ? <Loading /> : <>{blocks.map(b => (
        <section key={b.title} className="cd-card">
          <div className="cd-ct"><span className="cd-ci"><b.Icon size={17} /></span>{b.title}</div>
          {b.rows.map(([key, label, help, kind]) => {
            const locked = clinic != null && !f.info[key].per_clinic
            return (
              <div key={key} className="cd-row">
                <div><b>{label}</b> {f.info[key].overridden && <>
                  <span className="cd-tag vi">Cài riêng</span> <button className="cd-btn s" disabled={f.busy || f.dirty} onClick={() => f.reset(key)}>Dùng lại cài đặt chung</button></>}
                  <div className="cd-mut cd-sm">{help}{locked && ' Chỉ cài chung toàn hệ.'}</div></div>
                <Control kind={kind} label={label} value={f.value(key)} disabled={locked || f.busy} onChange={v => f.set(key, v)} />
              </div>
            )
          })}
        </section>
      ))}{children?.(f)}</>}
      <SaveBar form={f} />
    </>
  )
}

const DAYS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN']

function Control({ kind, label, value, disabled, onChange }) {
  if (!kind) return <Switch label={label} checked={value} disabled={disabled} onChange={onChange} />
  if (Array.isArray(kind)) return <select className="cd-in" aria-label={label} disabled={disabled} value={value} onChange={e => onChange(e.target.value)}>{kind.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
  if (kind === 'weekdays') return (
    <div className="cd-days" role="group" aria-label={label}>{DAYS.map((d, i) => {
      const on = value.includes(i)
      return <button key={d} type="button" aria-pressed={on} className={on ? 'on' : ''} disabled={disabled} onClick={() => onChange(on ? value.filter(x => x !== i) : [...value, i].sort())}>{d}</button>
    })}</div>
  )
  return <span className="cd-unit"><input type="number" min={kind.min} max={kind.max} className="cd-in num" aria-label={label} disabled={disabled} value={value} onChange={e => onChange(e.target.value === '' ? '' : Number(e.target.value))} />{kind.unit}</span>
}
