import { useState, useEffect, useCallback } from 'react'
import OrderNo from '../../../components/orders/OrderNo'
import { IconCheck, IconX, IconRefresh, IconInfoCircle, IconGitBranch, IconFileInvoice, IconCoin, IconAlertTriangle, IconPigMoney } from '@tabler/icons-react'
import { getContracts } from '../../../api/ketoan'
import { getPendingPayments, verifyPayment } from '../../../api/payments'
import { getDeposits, verifyDeposit } from '../../../api/deposits'
import toast from 'react-hot-toast'
import { useCan } from '../../../store/configStore'
import { getAdjustments, getRefunds } from '../../../api/contracts'
import { AdjustmentTable } from '../../../components/orders/Adjustments'
import OrderDialog from '../../../components/orders/OrderDialog'
import RefundTable from '../../../components/orders/RefundTable'
import DuyetModal from '../modals/DuyetModal'
import TuChoiModal from '../modals/TuChoiModal'

const fmt = n => Number(n ?? 0).toLocaleString('vi-VN')
const ACCENT = '#b45309'

export default function DuyetHDTab() {
  const [contracts, setContracts] = useState([])
  const [payments, setPayments] = useState([])
  const [deposits, setDeposits] = useState([])
  const [adjusts, setAdjusts] = useState([])
  const [refunds, setRefunds] = useState([])
  const [flag, setFlag] = useState(null)             // phiếu đang báo lệch
  const [loading, setLoading] = useState(false)
  const [filter, setFilter] = useState('all')
  const [duyetTarget, setDuyetTarget] = useState(null)
  const [tuChoiTarget, setTuChoiTarget] = useState(null)

  const can = useCan()
  const canHd = can('contracts.approve'), canThu = can('payments.verify'), canCoc = can('deposits.confirm')   // chỉ kéo việc mình xử lý được

  const load = useCallback(async () => {
    const none = { data: [] }
    setLoading(true)
    getRefunds({ to_approve: 1 }).then(r => setRefunds(r.data)).catch(() => {})
    getAdjustments({ to_approve: 1 }).then(r => setAdjusts(r.data)).catch(() => {})
    try {
      const [rc, rp, rd] = await Promise.all([
        canHd ? getContracts({ approval_status: 'pending_kt' }) : none,
        canThu ? getPendingPayments() : none,
        canCoc ? getDeposits({ verify_status: 'cho_xac_nhan' }).catch(() => none) : none,
      ])
      setContracts(rc.data?.results ?? rc.data ?? [])
      setPayments(rp.data ?? [])
      // lấy cả cọc chờ xác nhận + cọc lệch (2 lần gọi gộp: load thêm lệch)
      const [waiting, lech] = await Promise.all([
        Promise.resolve(rd.data ?? []),
        canCoc ? getDeposits({ verify_status: 'lech' }).then(r => r.data ?? []).catch(() => []) : [],
      ])
      setDeposits([...(Array.isArray(waiting) ? waiting : []), ...(Array.isArray(lech) ? lech : [])])
    } catch { } finally { setLoading(false) }
  }, [canHd, canThu, canCoc])

  useEffect(() => { load() }, [load])

  const doVerify = async (p) => {
    try {
      await verifyPayment(p.id, { action: 'confirm' })
      toast.success('Đã xác nhận')
      load()
    } catch (e) { toast.error(e.response?.data?.detail ?? 'Lỗi xử lý') }
  }
  const doVerifyCoc = async (d) => {
    try {
      await verifyDeposit(d.id, { action: 'xac_nhan' })
      toast.success('Đã xác nhận cọc')
      load()
    } catch (e) { toast.error(e.response?.data?.detail ?? 'Lỗi xử lý') }
  }

  const isCskh = c => c.created_by_role === 'CSKH' || c.created_by_role === 'LEAD_CSKH'
  const isLan2 = c => c.reject_count > 0

  const hdItems = contracts.map(c => ({ kind: 'hd', time: c.created_at, c }))
  const thuWaiting = payments.filter(p => p.verify_status === 'cho_xac_nhan')
  const thuLech = payments.filter(p => p.verify_status === 'lech')
  const cocWaiting = deposits.filter(d => d.verify_status === 'cho_xac_nhan')
  const cocLech = deposits.filter(d => d.verify_status === 'lech')

  const sortDesc = arr => arr.slice().sort((a, b) => new Date(b.time) - new Date(a.time))

  const _thu = p => ({ kind: 'thu', time: p.received_at || p.created_at, p })
  const _coc = d => ({ kind: 'coc', time: d.received_at || d.created_at, d })
  const filtered =
    filter === 'hd'   ? sortDesc(hdItems)
    : filter === 'thu'  ? sortDesc(thuWaiting.map(_thu))
    : filter === 'coc'  ? sortDesc([...cocWaiting, ...cocLech].map(_coc))
    : filter === 'lech' ? sortDesc([...thuLech.map(_thu), ...cocLech.map(_coc)])
    : sortDesc([...hdItems, ...payments.map(_thu), ...deposits.map(_coc)])            // "Tất cả" (mặc định) = mọi mục

  const hdCount = contracts.length
  const thuWaitingCount = thuWaiting.length
  const cocWaitingCount = cocWaiting.length
  const lechCount = thuLech.length + cocLech.length
  const allCount = hdCount + payments.length + deposits.length
  const hdSum = contracts.reduce((s, c) => s + Number(c.final_amount || 0), 0)
  const thuSum = thuWaiting.reduce((s, p) => s + Number(p.total || 0), 0)
  const cocSum = cocWaiting.reduce((s, d) => s + Number(d.amount || 0), 0)

  const segBtn = (key, label) => (
    <button
      key={key}
      onClick={() => setFilter(key)}
      style={{
        padding: '4px 10px',
        border: `1px solid ${filter === key ? ACCENT : '#dde3ef'}`,
        borderRadius: 7,
        background: filter === key ? ACCENT : '#fff',
        color: filter === key ? '#fff' : '#64748b',
        fontSize: 10,
        fontWeight: filter === key ? 700 : 400,
        cursor: 'pointer',
        fontFamily: 'inherit',
        whiteSpace: 'nowrap',
      }}
    >{label}</button>
  )

  return (
    <div style={{ padding: '14px 16px', display: 'flex', flexDirection: 'column', gap: 12 }}>
      {/* Thẻ tổng quan */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4,1fr)', gap: 10 }}>
        {[
          { icon: <IconFileInvoice size={13} color="#15803d" />, label: 'HĐ chờ duyệt', val: String(hdCount), sub: hdCount > 0 ? fmt(hdSum) + 'đ chờ ghi DT' : 'Hết HĐ chờ', c: '#15803d', bc: hdCount > 0 ? '#15803d' : undefined },
          { icon: <IconCoin size={13} color="#b45309" />, label: 'Thu chờ xác nhận', val: String(thuWaitingCount), sub: thuWaitingCount > 0 ? fmt(thuSum) + 'đ' : 'Đã xác nhận hết', c: '#b45309', bc: thuWaitingCount > 0 ? '#b45309' : undefined },
          { icon: <IconPigMoney size={13} color="#0891b2" />, label: 'Cọc chờ xác nhận', val: String(cocWaitingCount), sub: cocWaitingCount > 0 ? fmt(cocSum) + 'đ' : 'Đã xác nhận hết', c: '#0891b2', bc: cocWaitingCount > 0 ? '#0891b2' : undefined },
          { icon: <IconAlertTriangle size={13} color="#dc2626" />, label: 'Lệch cần sửa', val: String(lechCount), sub: lechCount > 0 ? 'Chờ người ghi sửa' : 'Không có lệch', c: lechCount > 0 ? '#dc2626' : '#15803d', bc: lechCount > 0 ? '#dc2626' : undefined },
        ].map(s => (
          <div key={s.label} style={{ background: '#fff', border: `1px solid ${s.bc ?? '#dde3ef'}`, borderRadius: 9, padding: '11px 13px' }}>
            <div style={{ fontSize: 10, color: '#94a3b8', marginBottom: 4, display: 'flex', alignItems: 'center', gap: 4 }}>{s.icon}{s.label}</div>
            <div style={{ fontSize: 19, fontWeight: 700, color: s.c }}>{s.val}</div>
            <div style={{ fontSize: 10, color: '#94a3b8', marginTop: 2 }}>{s.sub}</div>
          </div>
        ))}
      </div>

      {refunds.length > 0 && (
        <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, overflow: 'hidden' }}>
          <div style={{ padding: '10px 14px', borderBottom: '1px solid #f1f5f9', fontSize: 12, fontWeight: 700, color: '#0f2044' }}>Hoàn tiền chờ bạn duyệt ({refunds.length})</div>
          <RefundTable rows={refunds} onChanged={load} />
        </div>
      )}
      {adjusts.length > 0 && (
        <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, overflow: 'hidden' }}>
          <div style={{ padding: '10px 14px', borderBottom: '1px solid #f1f5f9', fontSize: 12, fontWeight: 700, color: '#0f2044' }}>Điều chỉnh buổi chờ bạn duyệt ({adjusts.length})</div>
          <AdjustmentTable rows={adjusts} onChanged={load} showCustomer />
        </div>
      )}
      <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, overflow: 'hidden' }}>
        {/* Header + filter */}
        <div style={{ padding: '10px 14px', borderBottom: '1px solid #f1f5f9', background: '#f8fafc', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
          <span style={{ fontSize: 12, fontWeight: 700, color: '#0f2044' }}>
            Việc cần xử lý{filtered.length > 0 ? ` (${filtered.length})` : ''}
          </span>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
            <div style={{ display: 'flex', gap: 4 }}>
              {segBtn('all',  `Tất cả (${allCount})`)}
              {segBtn('hd',   `Hóa đơn mới (${hdCount})`)}
              {segBtn('thu',  `Thu nợ (${thuWaitingCount})`)}
              {segBtn('coc',  `Cọc mới (${cocWaitingCount})`)}
              {segBtn('lech', `Lệch (${lechCount})`)}
            </div>
            <button onClick={load} style={{ border: '1px solid #dde3ef', borderRadius: 6, background: '#fff', padding: '4px 8px', cursor: 'pointer', color: '#64748b' }}>
              <IconRefresh size={13} />
            </button>
          </div>
        </div>

        {loading ? (
          <div style={{ padding: 32, textAlign: 'center', color: '#9ca3af', fontSize: 12 }}>Đang tải...</div>
        ) : filtered.length === 0 ? (
          <div style={{ padding: 32, textAlign: 'center', color: '#15803d', fontSize: 12 }}>
            ✅ Không có việc cần xử lý
          </div>
        ) : filtered.map(item => {
          if (item.kind === 'hd') {
            const c = item.c
            return (
              <div key={`hd-${c.id}`} style={{ padding: '12px 14px', borderBottom: '1px solid #f1f5f9', background: isCskh(c) ? '#fdf2f8' : undefined }}>
                <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10 }}>
                  <div style={{ flex: 1 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 7, flexWrap: 'wrap', marginBottom: 6 }}>
                      <span style={{ background: '#dbeafe', color: '#1e40af', padding: '1px 7px', borderRadius: 5, fontSize: 9, fontWeight: 600 }}>Hóa đơn khách mới</span>
                      <OrderNo id={c.id} no={c.contract_no} />
                      {isLan2(c) ? (
                        <>
                          <span style={{ background: '#fef9c3', color: '#854d0e', padding: '1px 7px', borderRadius: 10, fontSize: 9, fontWeight: 700 }}>Chờ duyệt lần 2</span>
                          <span style={{ background: '#ede9fe', color: '#5b21b6', padding: '1px 7px', borderRadius: 10, fontSize: 8, fontWeight: 700 }}>Đã từ chối {c.reject_count} lần</span>
                        </>
                      ) : (
                        <span style={{ background: '#fef9c3', color: '#854d0e', padding: '1px 7px', borderRadius: 10, fontSize: 9, fontWeight: 700 }}>Chờ duyệt</span>
                      )}
                      {isCskh(c) ? (
                        <span style={{ background: '#fce7f3', color: '#be185d', padding: '1px 7px', borderRadius: 5, fontSize: 9, fontWeight: 600 }}>CSKH nhập — tái khám</span>
                      ) : (
                        <span style={{ background: '#dcfce7', color: '#15803d', padding: '1px 7px', borderRadius: 5, fontSize: 9, fontWeight: 600 }}>Sale nhập</span>
                      )}
                      <span style={{ fontSize: 10, color: '#94a3b8' }}>{c.created_at?.slice(0, 10)}</span>
                    </div>

                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 8, fontSize: 11 }}>
                      <div><span style={{ color: '#94a3b8' }}>KH:</span> <b>{c.customer_name}</b></div>
                      <div><span style={{ color: '#94a3b8' }}>DV:</span> {c.item_names || '—'}</div>
                      <div><span style={{ color: '#94a3b8' }}>Loại:</span> <span style={{ color: '#854d0e', fontWeight: 500 }}>{c.loai_dv === 'benh_ly' ? 'Bệnh lý · Miễn VAT' : 'Thẩm mỹ · VAT 10%'}</span></div>
                      <div><span style={{ color: '#94a3b8' }}>Sale nhập:</span> <b>{fmt(c.final_amount)}đ</b></div>
                      <div><span style={{ color: '#94a3b8' }}>Người gửi:</span> {c.created_by_name}</div>
                    </div>

                    {c.reject_reason && (
                      <div style={{ marginTop: 6, fontSize: 11, color: '#7c3aed', background: '#f5f3ff', padding: '4px 8px', borderRadius: 5, display: 'inline-block' }}>
                        Từ chối trước: "{c.reject_reason}" → Sale đã sửa
                      </div>
                    )}
                  </div>

                  <div style={{ display: 'flex', flexDirection: 'column', gap: 5, flexShrink: 0 }}>
                    <button onClick={() => setDuyetTarget(c)}
                      style={{ display: 'flex', alignItems: 'center', gap: 4, padding: '5px 10px', border: 'none', borderRadius: 6, background: '#15803d', color: '#fff', fontSize: 11, fontWeight: 600, cursor: 'pointer' }}>
                      <IconCheck size={12} /> Duyệt
                    </button>
                    <button onClick={() => setTuChoiTarget(c)}
                      style={{ display: 'flex', alignItems: 'center', gap: 4, padding: '5px 10px', border: 'none', borderRadius: 6, background: '#dc2626', color: '#fff', fontSize: 11, fontWeight: 600, cursor: 'pointer' }}>
                      <IconX size={12} /> Từ chối
                    </button>
                  </div>
                </div>
              </div>
            )
          }

          if (item.kind === 'coc') {
            const d = item.d
            const dLech = d.verify_status === 'lech'
            return (
              <div key={`coc-${d.id}`} style={{ padding: '12px 14px', borderBottom: '1px solid #f1f5f9', background: dLech ? '#fff8f8' : '#f0fdff' }}>
                <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10 }}>
                  <div style={{ flex: 1 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 7, flexWrap: 'wrap', marginBottom: 6 }}>
                      <span style={{ background: '#cffafe', color: '#0e7490', padding: '1px 7px', borderRadius: 5, fontSize: 9, fontWeight: 600 }}>Đặt cọc</span>
                      <span style={{ fontSize: 13, fontWeight: 700, color: '#0f2044' }}>{d.code}</span>
                      {dLech ? (
                        <span style={{ background: '#fee2e2', color: '#991b1b', padding: '1px 7px', borderRadius: 10, fontSize: 9, fontWeight: 700 }}>Lệch - cần sửa</span>
                      ) : (
                        <span style={{ background: '#fef9c3', color: '#854d0e', padding: '1px 7px', borderRadius: 10, fontSize: 9, fontWeight: 700 }}>Chờ xác nhận</span>
                      )}
                      <span style={{ fontSize: 10, color: '#94a3b8' }}>{(d.received_at || '').slice(0, 10)}</span>
                    </div>
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 8, fontSize: 11 }}>
                      <div><span style={{ color: '#94a3b8' }}>KH:</span> <b>{d.customer_name}</b></div>
                      <div><span style={{ color: '#94a3b8' }}>Người nhận:</span> {d.nguoi_nhan_name || d.received_by_name}</div>
                      <div><span style={{ color: '#94a3b8' }}>Số cọc:</span> <b style={{ color: '#0f2044' }}>{fmt(d.amount)}đ</b></div>
                      <div><span style={{ color: '#94a3b8' }}>HTTT:</span> {d.method === 'cash' ? 'Tiền mặt' : d.method === 'transfer' ? 'Chuyển khoản' : `TM ${fmt(d.cash_amount)} + CK ${fmt(d.transfer_amount)}`}</div>
                      {d.so_phieu && <div><span style={{ color: '#94a3b8' }}>Số phiếu:</span> {d.so_phieu}</div>}
                      {d.reason && <div><span style={{ color: '#94a3b8' }}>Giữ chỗ:</span> {d.reason}</div>}
                    </div>
                    {dLech && d.verify_note && (
                      <div style={{ marginTop: 4, fontSize: 10, color: '#991b1b', fontWeight: 600 }}>Lý do lệch: {d.verify_note}</div>
                    )}
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 5, flexShrink: 0, alignItems: 'flex-end' }}>
                    {dLech ? (
                      <span style={{ fontSize: 10, color: '#94a3b8', fontStyle: 'italic', whiteSpace: 'nowrap' }}>⏳ Chờ người ghi sửa</span>
                    ) : !d.can_i_verify ? (
                      <span style={{ fontSize: 10, color: '#94a3b8', fontStyle: 'italic', whiteSpace: 'nowrap', textAlign: 'right' }}>⏳ Chờ người khác xác nhận<br />(không tự xác nhận phiếu mình ghi)</span>
                    ) : (
                      <>
                        <button onClick={() => doVerifyCoc(d)}
                          style={{ display: 'flex', alignItems: 'center', gap: 4, padding: '5px 10px', border: 'none', borderRadius: 6, background: '#15803d', color: '#fff', fontSize: 11, fontWeight: 600, cursor: 'pointer' }}>
                          <IconCheck size={12} /> Xác nhận
                        </button>
                        <button
                          onClick={() => setFlag({ code: d.code, who: d.customer_name, amount: d.amount, run: r => verifyDeposit(d.id, { action: 'lech', note: r }) })}
                          style={{ display: 'flex', alignItems: 'center', gap: 4, padding: '5px 10px', border: 'none', borderRadius: 6, background: '#dc2626', color: '#fff', fontSize: 11, fontWeight: 600, cursor: 'pointer' }}>
                          <IconX size={12} /> Báo lệch
                        </button>
                      </>
                    )}
                  </div>
                </div>
              </div>
            )
          }

          // kind === 'thu'
          const p = item.p
          const isLech = p.verify_status === 'lech'
          const breakdowns = [
            Number(p.cash_amount) > 0 && `TM ${fmt(p.cash_amount)}đ`,
            Number(p.transfer_amount) > 0 && `CK ${fmt(p.transfer_amount)}đ`,
            Number(p.installment_amount) > 0 && `Trả góp ${fmt(p.installment_amount)}đ`,
          ].filter(Boolean)
          return (
            <div key={`thu-${p.id}`} style={{ padding: '12px 14px', borderBottom: '1px solid #f1f5f9', background: isLech ? '#fff8f8' : undefined }}>
              <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10 }}>
                <div style={{ flex: 1 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 7, flexWrap: 'wrap', marginBottom: 6 }}>
                    <span style={{ background: '#dcfce7', color: '#15803d', padding: '1px 7px', borderRadius: 5, fontSize: 9, fontWeight: 600 }}>Thu nợ khách cũ</span>
                    <span style={{ fontSize: 13, fontWeight: 700, color: '#0f2044' }}>{p.contract_no}</span>
                    {isLech ? (
                      <span style={{ background: '#fee2e2', color: '#991b1b', padding: '1px 7px', borderRadius: 10, fontSize: 9, fontWeight: 700 }}>Lệch - cần sửa</span>
                    ) : (
                      <span style={{ background: '#fef9c3', color: '#854d0e', padding: '1px 7px', borderRadius: 10, fontSize: 9, fontWeight: 700 }}>Chờ xác nhận</span>
                    )}
                    <span style={{ fontSize: 10, color: '#94a3b8' }}>{(p.received_at || '').slice(0, 10)}</span>
                  </div>

                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 8, fontSize: 11 }}>
                    <div><span style={{ color: '#94a3b8' }}>KH:</span> <b>{p.customer_name}</b></div>
                    <div><span style={{ color: '#94a3b8' }}>Người ghi:</span> {p.received_by_name}</div>
                    <div><span style={{ color: '#94a3b8' }}>Tổng thu:</span> <b style={{ color: '#0f2044' }}>{fmt(p.total)}đ</b></div>
                  </div>
                  {breakdowns.length > 0 && (
                    <div style={{ marginTop: 4, fontSize: 10, color: '#64748b' }}>
                      {breakdowns.join(' · ')}
                    </div>
                  )}
                  {isLech && p.verify_note && (
                    <div style={{ marginTop: 4, fontSize: 10, color: '#991b1b', fontWeight: 600 }}>Lý do lệch: {p.verify_note}</div>
                  )}
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: 5, flexShrink: 0, alignItems: 'flex-end' }}>
                  {isLech ? (
                    <span style={{ fontSize: 10, color: '#94a3b8', fontStyle: 'italic', whiteSpace: 'nowrap' }}>⏳ Chờ người ghi sửa</span>
                  ) : !p.can_i_verify ? (
                    <span style={{ fontSize: 10, color: '#94a3b8', fontStyle: 'italic', textAlign: 'right' }}>⏳ Chờ người khác xác nhận<br />(không tự xác nhận phiếu mình ghi)</span>
                  ) : (
                    <>
                      <button onClick={() => doVerify(p)}
                        style={{ display: 'flex', alignItems: 'center', gap: 4, padding: '5px 10px', border: 'none', borderRadius: 6, background: '#15803d', color: '#fff', fontSize: 11, fontWeight: 600, cursor: 'pointer' }}>
                        <IconCheck size={12} /> Xác nhận
                      </button>
                      <button
                        onClick={() => setFlag({ code: p.contract_no, who: p.customer_name, amount: p.total, run: r => verifyPayment(p.id, { action: 'flag', note: r }) })}
                        style={{ display: 'flex', alignItems: 'center', gap: 4, padding: '5px 10px', border: 'none', borderRadius: 6, background: '#dc2626', color: '#fff', fontSize: 11, fontWeight: 600, cursor: 'pointer' }}>
                        <IconX size={12} /> Báo lệch
                      </button>
                    </>
                  )}
                </div>
              </div>
            </div>
          )
        })}
      </div>

      {flag && <OrderDialog title={`Báo lệch ${flag.code}`} submitText="Báo lệch" danger reasonLabel="Lệch thế nào" onClose={() => setFlag(null)}
        onSubmit={r => flag.run(r).then(() => { toast.success('Đã báo lệch'); load() })}>
        <div>{flag.who}, {fmt(flag.amount)}đ. Phiếu quay về cho người ghi sửa.</div></OrderDialog>}
      {duyetTarget && <DuyetModal contract={duyetTarget} onClose={() => setDuyetTarget(null)} onDone={() => { setDuyetTarget(null); load() }} />}
      {tuChoiTarget && <TuChoiModal contract={tuChoiTarget} onClose={() => setTuChoiTarget(null)} onDone={() => { setTuChoiTarget(null); load() }} />}
    </div>
  )
}
