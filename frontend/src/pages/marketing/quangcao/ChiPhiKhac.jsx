import { useCallback, useEffect, useState } from 'react'
import ChiModal from '../../ketoan/modals/ChiModal'
import { getClinics } from '../../../api/clinics'
import { getMktExpenses, getPrograms } from '../../../api/marketing2'
import { Body, Btn, Card, Failed, HeadActions, Kpis, Loading, Pick, Tag, dm, useUrlState } from '../../../components/khung'
import { Month, thisMonth, vnd } from '../ads'
import { Table } from './theodoi'
import './theodoi.css'

const TONE = { da_chi: 'ok', da_duyet: 'bl' }
/** Tiền kế toán đã chi để nạp quảng cáo so với chi phí đã nhập. */
export function Recon({ d }) {
  const rows = d.rows.filter(x => x.kind === 'ads'), left = d.topup - d.ads, n = rows.filter(x => x.paid).length
  return <Card title="Đối chiếu với kế toán" extra={<span className="kh-mu kh-sm">Đề xuất loại nạp tài khoản quảng cáo, đã chi</span>}>
    <div className="kh-bd"><div className="td-kv" style={{ maxWidth: 460 }}><span>Kế toán đã chi, {n} phiếu</span><b>{vnd(d.topup)}</b><span>Chi phí quảng cáo đã nhập</span><b>{vnd(d.ads)}</b><span className="big">{left >= 0 ? 'Còn trong tài khoản quảng cáo' : 'Nhập nhiều hơn số đã chi'}</span><b className={`big${left < 0 ? ' kh-bad' : ''}`}>{vnd(Math.abs(left))}</b></div>
      {left < 0 && <div className="kh-note wa" style={{ marginTop: 10 }}>Có thể thiếu đề xuất chi, tiền nạp từ tháng trước còn lại, hoặc nhập sai chi phí. Kiểm tra lại với kế toán.</div>}</div>
    <Table cols={[['Mã'], ['Ngày chi'], ['Nội dung'], ['Số tiền', 1], ['Trạng thái']]}>{rows.map((x, i) => <tr key={`${x.id}-${i}`}><td><b>{x.code}</b></td><td>{x.paid ? dm(x.day) : '—'}</td><td>{x.title}<div className="kh-mu kh-sm">{[x.program, x.by].filter(Boolean).join(', ')}</div></td><td className="n">{vnd(x.amount)}</td><td><Tag tone={x.paid ? 'ok' : TONE[x.status] ?? 'wa'}>{x.status_label}</Tag></td></tr>)}{!rows.length && <tr><td colSpan={5} className="kh-mu">Chưa có phiếu nạp tiền nào trong tháng. Khi xin tiền nạp quảng cáo, chọn loại chi Nạp tài khoản quảng cáo.</td></tr>}</Table></Card>
}

/** Hai tab con của Nhập chi phí. part: khac = chi phí khác, dc = đối chiếu kế toán. */
export default function ChiPhiKhac({ part, tabs }) {
  const [f, set] = useUrlState({ thang: thisMonth(), cs: '' }), [d, setD] = useState(null), [failed, setFailed] = useState(false), [clinics, setClinics] = useState([]), [form, setForm] = useState(null), other = part === 'khac', cs = other ? f.cs : ''
  const load = useCallback(() => getMktExpenses(f.thang, cs).then(r => { setD(r.data); setFailed(false) }).catch(() => setFailed(true)), [f.thang, cs])
  useEffect(() => { let on = true; setD(null); getMktExpenses(f.thang, cs).then(r => { if (on) { setD(r.data); setFailed(false) } }).catch(() => on && setFailed(true)); return () => { on = false } }, [f.thang, cs])
  useEffect(() => { getClinics().then(r => setClinics(r.data.results ?? r.data)).catch(() => {}) }, [])
  const create = async () => { const r = await getPrograms(f.thang).catch(() => null); setForm({ programs: (r?.data.results ?? []).filter(p => p.is_active) }) }
  const kinds = d?.categories[other ? 'other' : 'ads'] ?? []
  const head = <div className="kh-fx">{tabs}<Month value={f.thang} onChange={thang => set({ thang })} />{other && clinics.length > 1 && <Pick all="Tất cả cơ sở" value={f.cs} onChange={v => set({ cs: v })} options={clinics.map(c => [String(c.id), c.name])} />}
    {kinds.length > 0 && <HeadActions><Btn p onClick={create}>{other ? 'Tạo đề xuất chi' : 'Tạo đề xuất nạp tiền'}</Btn></HeadActions>}</div>
  const modal = form && <ChiModal only={kinds} programs={form.programs} onClose={() => setForm(null)} onDone={() => { setForm(null); load() }} />
  if (!d) return <Body>{head}{failed ? <Failed onRetry={load} /> : <Loading />}</Body>
  const rows = d.rows.filter(x => x.kind === (other ? 'other' : 'ads'))
  if (other) return <Body>{head}
    <Kpis items={[{ label: 'Quảng cáo', value: vnd(d.ads) }, { label: 'Chi phí khác, đã chi', value: vnd(d.other_paid) }, { label: 'Tổng chi phí Marketing', value: vnd(d.ads + d.other_paid) }, { label: 'Đang chờ duyệt, chờ chi', value: vnd(d.other_wait), tone: d.other_wait ? 'wa' : '' }]} />
    <Card title="Chi phí ngoài quảng cáo"><Table cols={[['Ngày'], ['Khoản'], ['Thuộc'], ['Số tiền', 1], ['Chứng từ'], ['Trạng thái']]}>{rows.map((x, i) => <tr key={`${x.id}-${i}`}><td>{dm(x.day)}</td><td><b>{x.title}</b><div className="kh-mu kh-sm">{x.by}</div></td><td>{x.program || x.clinic || 'Dùng chung'}</td><td className="n">{vnd(x.amount)}</td><td>{x.code}</td><td><Tag tone={x.paid ? 'ok' : TONE[x.status] ?? 'wa'}>{x.status_label}</Tag></td></tr>)}{!rows.length && <tr><td colSpan={6} className="kh-mu">Chưa có khoản nào trong tháng.</td></tr>}</Table>
      <div className="kh-pag kh-mu kh-sm">Không nhập tay số đã chi. Khoản nào cũng đi qua đề xuất chi, kế toán chi xong mới tính, nên không bị cộng hai lần.</div></Card>{modal}</Body>
  return <Body>{head}<Recon d={d} />{modal}</Body>
}
