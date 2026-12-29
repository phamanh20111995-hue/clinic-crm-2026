/* Đặt lịch cho một khách đã biết, mở từ hồ sơ khách. Cùng form với màn Lịch hẹn. */
import { Kho, useNguonLuc } from './chung'
import FormLich from './FormLich'
import './lich.css'

export default function DatLichCho({ khach, moi, onClose, onDone }) {
  const kho = useNguonLuc()
  return kho.ready && <Kho.Provider value={kho}><FormLich khach={khach} moi={moi} onClose={onClose} onDone={a => { onDone?.(a); onClose() }} /></Kho.Provider>
}
