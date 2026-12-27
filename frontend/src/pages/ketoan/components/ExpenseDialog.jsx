import toast from 'react-hot-toast'
import { rejectExpense, payExpense, payPayout, deleteExpense } from '../../../api/expenses'
import OrderDialog from '../../../components/orders/OrderDialog'
import { money } from '../../../components/orders/orderStatus'

const how = m => (m === 'cash' ? 'tiền mặt' : 'chuyển khoản')
const today = () => new Date().toLocaleDateString('sv')

/** Hộp xác nhận cho đề xuất chi. ask = {what: 'reject'|'pay'|'ky'|'del', e, ky} */
export default function ExpenseDialog({ ask: { what, e, ky }, onClose, onDone }) {
  const done = text => { toast.success(text); onDone() }
  const map = {
    reject: [`Từ chối ${e.code}`, 'Từ chối', reason => rejectExpense(e.id, { reason }).then(() => done('Đã từ chối')), `${e.title}, ${money(e.amount)}. Người đề xuất sửa rồi gửi lại được.`],
    del: [`Xoá ${e.code}`, 'Xoá', reason => deleteExpense(e.id, { reason }).then(() => done('Đã xoá')), `${e.title}, ${money(e.amount)}. Lần xoá được ghi vào nhật ký.`],
    pay: [`Ghi đã chi ${e.code}`, 'Ghi đã chi', () => payExpense(e.id, { paid_method: e.payment_method, paid_at: today() }).then(() => done('Đã ghi chi')), `${e.title}: ${money(e.amount)}, bằng ${how(e.payment_method)}, ngày hôm nay.`],
    ky: [`Ghi đã chi ${e.code}`, 'Ghi đã chi', () => payPayout(ky.id, { paid_at: today() }).then(() => done(`Đã ghi chi kỳ ${ky.ky_no}`)), ky && `Kỳ ${ky.ky_no}/${e.so_ky}: ${money(ky.amount)}, bằng ${how(ky.method)}, ngày hôm nay.`],
  }
  const [title, submitText, onSubmit, text] = map[what]
  const danger = what === 'reject' || what === 'del'
  return <OrderDialog {...{ title, submitText, danger, onClose, onSubmit }} needReason={danger}><div>{text}</div></OrderDialog>
}
