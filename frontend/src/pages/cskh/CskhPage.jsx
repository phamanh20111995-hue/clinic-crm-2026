import { useState } from 'react'
import useAuthStore from '../../store/authStore'
import AppLayout from '../../components/layout/AppLayout'
import CskhPageView from './views/CskhPageView'
import CustomerFormModal from '../customers/CustomerFormModal'

const ACCENT  = '#be185d'

export default function CskhPage() {
  const user = useAuthStore(s => s.user)
  const [reloadKey, setReloadKey] = useState(0)
  const [showForm, setShowForm]   = useState(false)

  const displayName = user?.display_name || user?.email || ''

  return (
    <AppLayout
      title="CSKH"
      meta={displayName}
      bare
    >
      <CskhPageView reloadKey={reloadKey} />

      {showForm && (
        <CustomerFormModal
          onClose={() => setShowForm(false)}
          onSaved={() => { setReloadKey(k => k + 1); setShowForm(false) }}
        />
      )}
    </AppLayout>
  )
}