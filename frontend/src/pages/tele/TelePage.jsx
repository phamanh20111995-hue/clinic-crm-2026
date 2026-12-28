import { useState } from 'react'
import { Navigate, useSearchParams } from 'react-router-dom'
import AppLayout from '../../components/layout/AppLayout'
import useAuthStore from '../../store/authStore'
import TelePageView from './views/TelePageView'
import CustomerFormModal from '../customers/CustomerFormModal'
import ChotHDModal from '../sale/modals/ChotHDModal'
import { IconPlus } from '@tabler/icons-react'
import { useCan } from '../../store/configStore'

export default function TelePage() {
  const { user } = useAuthStore()
  const can = useCan()

  const canTrucPage = can('screen.truc')
  const canTele     = can('screen.tele')

  const [showNewData, setShowNewData] = useState(false)
  const [reloadKey, setReloadKey]     = useState(0)
  const [showChot, setShowChot]       = useState(false)

  const [searchParams] = useSearchParams()
  const teleAccent = '#0369a1'

  const displayName = user?.display_name || user?.email || ''

  // Trực page đã tách thành màn riêng
  if (canTrucPage && (!canTele || searchParams.get('mode') === 'truc')) return <Navigate to="/truc-page" replace />

  const NewDataBtn = (
    <button
      onClick={() => setShowNewData(true)}
      style={{
        display: 'flex', alignItems: 'center', gap: 5,
        padding: '6px 14px', borderRadius: 7, border: 'none',
        background: teleAccent, color: '#fff',
        fontSize: 12, fontWeight: 600, cursor: 'pointer',
      }}
    >
      <IconPlus size={14} stroke={2.5} />
      Nhập data mới
    </button>
  )

  const topbarActions = (
    <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
      {can('customers.create') && NewDataBtn}
    </div>
  )

  return (
    <AppLayout
      title="Tele"
      meta={displayName}
      actions={topbarActions}
      bare
    >
      {/* Tele */}
      {canTele && (
        <TelePageView
          onNewData={() => setShowNewData(true)}
          reloadKey={reloadKey}
        />
      )}

      {showNewData && (
        <CustomerFormModal
          onClose={() => setShowNewData(false)}
          onSaved={() => { setReloadKey(k => k + 1); setShowNewData(false) }}
        />
      )}
      {showChot && <ChotHDModal onClose={() => setShowChot(false)} onDone={() => setShowChot(false)} />}
    </AppLayout>
  )
}
