import { useState, useEffect, useCallback } from 'react'
import { getRefunds } from '../../../api/contracts'
import RefundTable from '../../../components/orders/RefundTable'
import { money } from '../../../components/orders/orderStatus'
import '../../../components/orders/order.css'
import TimeFilter, { OutsideNote } from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import KetoanListShell from '../components/KetoanListShell'

const FILTERS = [['todo', 'Việc của tôi'], ['pending', 'Chờ duyệt'], ['approved', 'Chờ chi'], ['paid', 'Đã hoàn'], ['closed', 'Từ chối, đã rút'], ['all', 'Tất cả']]
const mine = r => r.can_approve || r.can_pay
const match = { todo: mine, pending: r => r.status === 'pending', approved: r => r.status === 'approved', paid: r => r.status === 'paid', closed: r => r.status === 'rejected' || r.status === 'withdrawn', all: () => true }

const OPEN = ['todo', 'pending', 'approved']

export default function HoanTienTab() {
  const [rows, setRows] = useState(null)
  const [failed, setFailed] = useState(false)
  const [picked, setPicked] = useState('')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const t = useTimeRange('hoantien', { def: 'mo' })
  const load = useCallback(() => {
    setFailed(false)
    getRefunds(t.params).then(r => setRows(r.data)).catch(() => setFailed(true))
  }, [t])
  useEffect(() => { load() }, [load])

  const all = rows ?? []
  const filter = picked || (all.some(mine) ? 'todo' : 'all')          // có việc thì mở sẵn việc của mình
  // Phiếu đang chờ luôn hiện đủ; phiếu đã xong thì theo khoảng thời gian
  const pick = k => all.filter(r => match[k](r) && (OPEN.includes(k) || t.has(r.created_at)))
  const list = pick(filter)
  const box = (label, xs) => <div className="od-card" style={{ margin: 0, padding: '10px 14px' }}><div className="od-mut">{label}</div><b style={{ fontSize: 18 }}>{money(xs.reduce((s, r) => s + r.amount, 0))}</b><div className="od-mut">{xs.length} phiếu</div></div>
  return (
    <KetoanListShell
      stats={<div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(180px,1fr))', gap: 10 }}>
        {box('Chờ duyệt', all.filter(match.pending))}{box('Đã duyệt, chờ chi', all.filter(match.approved))}{box(`Đã hoàn, ${t.name.toLowerCase()}`, pick('paid'))}
      </div>}
      toolbar={<div style={{ display: 'grid', gap: 8 }}><TimeFilter t={t} /><div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
        {FILTERS.map(([k, l]) => <button key={k} className="od-x s" aria-pressed={filter === k} style={filter === k ? { borderColor: '#b45309', color: '#b45309', background: '#fff7ed' } : undefined}
          onClick={() => { setPicked(k); setPage(1) }}>{l} ({pick(k).length})</button>)}
      </div>{filter === 'all' && <OutsideNote n={all.filter(r => !t.has(r.created_at)).length} what="phiếu đang chờ" onShow={t.showAll} />}</div>}
      pagination={{ page, pageSize, count: list.length, onPage: setPage, onPageSize: n => { setPageSize(n); setPage(1) } }}
    >
      {failed ? <div className="od-em">Không tải được phiếu hoàn. <button className="od-link" onClick={load}>Tải lại</button></div>
        : !rows ? <div className="od-em">Đang tải…</div>
          : !list.length ? <div className="od-em">{all.length || !t.all ? 'Không có phiếu nào ở mục này trong khoảng đang xem.' : 'Chưa có phiếu hoàn nào. Lập phiếu bằng nút Hoàn tiền trong đơn của khách.'}</div>
            : <RefundTable rows={list.slice((page - 1) * pageSize, page * pageSize)} onChanged={load} />}
    </KetoanListShell>
  )
}
