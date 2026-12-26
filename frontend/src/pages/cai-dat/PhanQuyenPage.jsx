import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useCan } from '../../store/configStore'
import { Head } from './ui'
import VaiTroTab from './VaiTroTab'
import PhanQuyenTab from './PhanQuyenTab'

const TABS = [
  { key: 'vai-tro', label: 'Vai trò, quyền, cột', perm: 'roles.update' },
  { key: 'nguoi-dung', label: 'Người dùng và cơ sở', perm: 'users.manage' },
]

export default function PhanQuyenPage({ onDirty }) {
  const can = useCan()
  const [params, setParams] = useSearchParams()
  const [dirty, setDirty] = useState(false)
  const tabs = TABS.filter(t => can(t.perm))
  const tab = (tabs.find(t => t.key === params.get('tab')) ?? tabs[0])?.key

  return (
    <>
      <Head title="Phân quyền" />
      <div className="cd-tabs" role="tablist">
        {tabs.map(t => (
          <button key={t.key} role="tab" aria-selected={t.key === tab} className={t.key === tab ? 'on' : ''} disabled={dirty && t.key !== tab}
            title={dirty && t.key !== tab ? 'Lưu hoặc bỏ thay đổi trước khi chuyển' : undefined}
            onClick={() => setParams({ trang: 'phan-quyen', tab: t.key })}>{t.label}</button>
        ))}
      </div>
      {tab === 'vai-tro' && <VaiTroTab onDirty={(v) => { setDirty(v); onDirty?.(v) }} />}
      {tab === 'nguoi-dung' && <div className="cd-card"><PhanQuyenTab /></div>}
    </>
  )
}
