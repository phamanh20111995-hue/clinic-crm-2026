import { useMemo } from 'react'
import ChotHDModal from '../../pages/sale/modals/ChotHDModal'

/** Sửa đơn nháp hoặc đơn bị từ chối. `order` là dữ liệu đầy đủ từ getOrder (danh sách không có dòng dịch vụ). */
export default function EditOrder({ order, onClose, onDone }) {
  const initial = useMemo(() => ({ ...order, items: order.items_detail, gifts: order.gifts_detail }), [order])
  const customer = useMemo(() => ({ id: order.customer, customer_name: order.customer_name, customer_phone: order.customer_phone }), [order])
  return <ChotHDModal initialData={initial} defaultCustomer={customer} onClose={onClose} onDone={onDone} />
}
