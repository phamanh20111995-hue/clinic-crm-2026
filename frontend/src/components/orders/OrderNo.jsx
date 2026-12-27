import { useState, useCallback } from 'react'
import './order.css'
import OrderDrawer from './OrderDrawer'

/** Mã đơn bấm được, mở khung chi tiết. Dùng ở mọi bảng có mã đơn. */
export default function OrderNo({ id, no, onChanged }) {
  const [open, setOpen] = useState(false)
  const close = useCallback(() => setOpen(false), [])
  return <>
    <button type="button" className="od-link" onClick={e => { e.stopPropagation(); setOpen(true) }}>{no}</button>
    {open && <OrderDrawer id={id} onClose={close} onChanged={onChanged} />}
  </>
}
