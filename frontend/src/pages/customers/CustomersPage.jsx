import { useCallback, useEffect, useState } from 'react'
import { getCustomersStats } from '../../api/customers'
import { Body, Page } from '../../components/khung'
import BangKhach from '../goi/BangKhach'
import { vnd } from '../lich/chung'

const BASE = { is_customer: true }
export default function CustomersPage() {
  const [s, setS] = useState(null), tai = useCallback(() => { getCustomersStats().then(r => setS(r.data)).catch(() => {}) }, [])
  useEffect(() => { tai() }, [tai])
  const so = s && [{ k: '', label: 'Tổng khách', value: s.total }, { k: 'moi', label: 'Khách mới tháng này', value: s.new_month, tone: 'bl' }, { k: 'can', label: 'Cần liên hệ', value: s.can, tone: 'wa' },
    ...(s.revenue == null ? [] : [{ label: 'Tổng doanh thu', value: vnd(s.revenue), tien: true }, { label: 'Đã thu', value: vnd(s.paid), tone: 'ok', tien: true }, { k: 'no', label: 'Còn nợ', value: vnd(s.debt), tone: s.debt > 0 ? 'wa' : '', tien: true }])]
  return <Page title="Khách hàng"><Body><BangKhach bp="kh" base={BASE} so={so} onDoi={tai} /></Body></Page>
}
