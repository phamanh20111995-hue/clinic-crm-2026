import { Fragment, useState, useEffect } from 'react'
import { IconInfoCircle } from '@tabler/icons-react'
import useAuthStore from '../../store/authStore'
import { getClinics } from '../../api/clinics'
import useSettingsForm from './useSettingsForm'
import SaveBar from './SaveBar'
import Control from './Control'
import { Head, Loading, LoadError } from './ui'

/** Khung chung cho trang chỉ gồm các quy tắc bật tắt, chọn, nhập số. blocks khai ở quyDinh.js.
 *  rows: [khoá, tên, giải thích, kiểu?] — kiểu: xem Control.jsx.
 *  them(cơ sở) trong một khối: phần riêng nằm ngay dưới khối đó.
 *  children(f, cơ sở đang chọn): phần riêng của trang, dùng chung nút Lưu. */
export default function QuyDinhPage({ title, blocks, extraKeys, children, onDirty }) {
  const keys = [...blocks.flatMap(b => b.rows.map(r => r[0])), ...(extraKeys ?? [])]
  const [clinics, setClinics] = useState([])
  const [clinic, setClinic] = useState(null)
  const f = useSettingsForm(keys, clinic, onDirty), isOwner = useAuthStore(s => s.user?.role) === 'CHU_DN'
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
        <Fragment key={b.title}><section className="cd-card">
          <div className="cd-ct"><span className="cd-ci"><b.Icon size={17} /></span>{b.title}</div>
          {b.rows.map(([key, label, help, kind]) => {
            const chu = f.info[key].owner_only && !isOwner, locked = chu || (clinic != null && !f.info[key].per_clinic)
            return (
              <div key={key} className={`cd-row${kind?.many?.length > 7 ? ' col' : ''}`}>
                <div><b>{label}</b> {f.info[key].overridden && <>
                  <span className="cd-tag vi">Cài riêng</span> <button className="cd-btn s" disabled={f.busy || f.dirty || chu} onClick={() => f.reset(key)}>Dùng lại cài đặt chung</button></>}
                  <div className="cd-mut cd-sm">{help}{chu ? ' Chỉ Chủ doanh nghiệp đổi được.' : locked && ' Chỉ cài chung toàn hệ.'}</div></div>
                <Control kind={kind} label={label} value={f.value(key)} disabled={locked || f.busy} onChange={v => f.set(key, v)} />
              </div>
            )
          })}
        </section>{b.them?.(clinic)}</Fragment>
      ))}{children?.(f, clinic)}</>}
      <SaveBar form={f} />
    </>
  )
}

