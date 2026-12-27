import { useState, useEffect, useCallback } from 'react'
import { getRefunds } from '../../../api/contracts'
import RefundTable from '../../../components/orders/RefundTable'
import { money } from '../../../components/orders/orderStatus'
import '../../../components/orders/order.css'
import KetoanListShell from '../components/KetoanListShell'

const FILTERS = [['todo', 'Việc của tôi'], ['pending', 'Chờ duyệt'], ['approved', 'Chờ chi'], ['paid', 'Đã hoàn'], ['closed', 'Từ chối, đã rút'], ['all', 'Tất cả']]
const mine = r => r.can_approve || r.can_pay
const match = { todo: mine, pending: r => r.status === 'pending', approved: r => r.status === 'approved', paid: r => r.status === 'paid', closed: r => r.status === 'rejected' || r.status === 'withdrawn', all: () => true }

export default function HoanTienTab() {
  const [rows, setRows] = useState(null)
  const [failed, setFailed] = useState(false)
  const [picked, setPicked] = useState('')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const load = useCallback(() => {
    setFailed(false)
    getRefunds().then(r => setRows(r.data)).catch(() => setFailed(true))
  }, [])
  useEffect(() => { load() }, [load])

  const all = rows ?? []
  const filter = picked || (all.some(mine) ? 'todo' : 'all')          // có việc thì mở sẵn việc của mình
  const list = all.filter(match[filter])
  const month = new Date().toLocaleDateString('sv').slice(0, 7)
  const box = (label, xs) => <div className="od-card" style={{ margin: 0, padding: '10px 14px' }}><div className="od-mut">{label}</div><b style={{ fontSize: 18 }}>{money(xs.reduce((s, r) => s + r.amount, 0))}</b><div className="od-mut">{xs.length} phiếu</div></div>
  return (
    <KetoanListShell
      stats={<div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(180px,1fr))', gap: 10 }}>
        {box('Chờ duyệt', all.filter(match.pending))}{box('Đã duyệt, chờ chi', all.filter(match.approved))}{box('Đã hoàn tháng này', all.filter(r => r.status === 'paid' && r.paid_at.startsWith(month)))}
      </div>}
      toolbar={<div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
        {FILTERS.map(([k, l]) => <button key={k} className="od-x s" aria-pressed={filter === k} style={filter === k ? { borderColor: '#b45309', color: '#b45309', background: '#fff7ed' } : undefined}
          onClick={() => { setPicked(k); setPage(1) }}>{l} ({all.filter(match[k]).length})</button>)}
      </div>}
      pagination={{ page, pageSize, count: list.length, onPage: setPage, onPageSize: n => { setPageSize(n); setPage(1) } }}
    >
      {failed ? <div className="od-em">Không tải được phiếu hoàn. <button className="od-link" onClick={load}>Tải lại</button></div>
        : !rows ? <div className="od-em">Đang tải…</div>
          : !list.length ? <div className="od-em">{all.length ? 'Không có phiếu nào ở mục này.' : 'Chưa có phiếu hoàn nào. Lập phiếu bằng nút Hoàn tiền trong đơn của khách.'}</div>
            : <RefundTable rows={list.slice((page - 1) * pageSize, page * pageSize)} onChanged={load} />}
    </KetoanListShell>
  )
}
