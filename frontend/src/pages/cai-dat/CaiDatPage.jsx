import { useState } from 'react'
import AppLayout from '../../components/layout/AppLayout'
import CoSoTab from './CoSoTab'
import PhanQuyenTab from './PhanQuyenTab'

// Dot 4B — man Cai dat (khung + 2 man loi). Cac muc khac (danh muc, ket noi, EMR...) them sau.
const TABS = [
  { key: 'coso', label: 'Thương hiệu & Cơ sở' },
  { key: 'phanquyen', label: 'Phân quyền & Phạm vi' },
]

export default function CaiDatPage() {
  const [tab, setTab] = useState('coso')
  return (
    <AppLayout title="Cài đặt hệ thống" tabs={TABS} activeTab={tab} onTabChange={setTab}>
      {tab === 'coso' && <CoSoTab />}
      {tab === 'phanquyen' && <PhanQuyenTab />}
    </AppLayout>
  )
}
