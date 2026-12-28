import { Fragment, useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { createProgram, deleteProgram, getPrograms, updateProgram } from '../../../api/marketing2'
import { getServices } from '../../../api/letan'
import { useCan, useSetting } from '../../../store/configStore'
import { Bar, Body, Btn, Check, Empty, Failed, Field, Loading, Menu, Modal, Tag, showErr, useUrlState } from '../../../components/khung'
import { useMkt } from '../viec/shared'
import { Month, Platform, monthName, thisMonth, vnd } from '../ads'

export function ProgramForm({ row, onClose, onDone }) {
  const { depts, people } = useMkt(), [services, setServices] = useState([])
  const [f, setF] = useState(row ? { name: row.name, service: row.service, doctor: row.doctor, long_term: row.long_term } : { name: '', service: null, doctor: null, long_term: true }), set = v => setF({ ...f, ...v })
  useEffect(() => { getServices().then(r => setServices(r.data.results ?? r.data)).catch(() => {}) }, [])
  const doctors = depts.bs?.people ?? [], list = row?.doctor && !doctors.some(d => d.id === row.doctor) ? [...doctors, people.find(p => p.id === row.doctor) ?? { id: row.doctor, name: row.doctor_name }] : doctors
  return <Modal title={row ? 'Sửa chương trình' : 'Thêm chương trình'} submitText={row ? 'Lưu' : 'Thêm'} ready={!!f.name.trim()} onClose={onClose} onSubmit={async () => { const r = await (row ? updateProgram(row.id, f) : createProgram(f)); toast.success(row ? 'Đã lưu' : `Đã thêm "${r.data.name}"`); await onDone(r.data) }}>
    <Field label="Tên chương trình" need help="Dòng quảng cáo ít thay đổi của một dịch vụ lớn. Các chiến dịch nhỏ trên nền tảng gom vào đây."><input autoFocus className="kh-in" maxLength={100} placeholder="Ví dụ: Sẹo BS Kiên" value={f.name} onChange={e => set({ name: e.target.value })} /></Field>
    <div className="kh-g2">
      <Field label="Dịch vụ"><select className="kh-in" value={f.service ?? ''} onChange={e => set({ service: e.target.value ? +e.target.value : null })}><option value="">Không gắn</option>{services.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>
      <Field label="Bác sĩ"><select className="kh-in" value={f.doctor ?? ''} onChange={e => set({ doctor: e.target.value ? +e.target.value : null })}><option value="">Không gắn</option>{list.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}</select></Field>
    </div>
    <Check checked={f.long_term} onChange={long_term => set({ long_term })}>Chạy lâu dài, tháng sau tự chép sang kế hoạch mới. Bỏ chọn nếu chỉ chạy theo mùa.</Check>
  </Modal>
}

export default function ChuongTrinh({ adding, setAdding, goPlan }) {
  const can = useCan(), manage = can('mkt.manage'), over = useSetting('mkt.over_pct', 100)
  const [f, set] = useUrlState({ thang: thisMonth(), het: '' })
  const [d, setD] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null)
  const load = useCallback(() => getPrograms(f.thang).then(r => { setD(r.data); setFailed(false) }).catch(() => setFailed(true)), [f.thang])
  useEffect(() => { load() }, [load])
  const act = (fn, msg) => fn().then(() => { toast.success(msg); load() }).catch(showErr)
  const rows = (d?.results ?? []).filter(p => p.lines.length || f.het || p.is_active)
  const sum = (p, k) => p.lines.reduce((s, x) => s + (x[k] || 0), 0), all = rows.reduce((s, p) => ({ budget: s.budget + sum(p, 'budget'), cost: s.cost + sum(p, 'cost'), leads: s.leads + sum(p, 'leads') }), { budget: 0, cost: 0, leads: 0 })
  const Money = ({ cost, budget }) => { const bad = budget > 0 && cost > budget * over / 100; return <div style={{ minWidth: 170 }}><span className={bad ? 'kh-bad' : ''}>{vnd(cost)}</span> <span className="kh-mu">/ {vnd(budget)}</span>{budget > 0 && <Bar done={cost} total={budget} />}</div> }
  return <Body>
    <div className="kh-fx"><Month value={f.thang} onChange={thang => set({ thang })} /><Check checked={f.het} onChange={v => set({ het: v ? '1' : '' })}>Hiện chương trình đã ngưng</Check></div>
    <div className="kh-note"><b>Chương trình</b> là dòng quảng cáo lâu dài của một dịch vụ lớn. Quà, ngân sách, người chạy từng tháng đặt ở Kế hoạch tháng.</div>
    {d?.borrowed && <div className="kh-note wa">{monthName(f.thang)[0].toUpperCase() + monthName(f.thang).slice(1)} chưa có kế hoạch được duyệt. Chương trình lâu dài đang chạy tiếp ngân sách {monthName(d.from)}, không có quà. {can('mkt.plan') && <button type="button" className="kh-lnk" onClick={() => goPlan(f.thang)}>Mở kế hoạch</button>}</div>}
    {failed && !d ? <Failed onRetry={load} /> : !d ? <Loading /> : !rows.length ? <Empty title="Chưa có chương trình nào">{manage && <Btn p onClick={() => setAdding(true)}>Thêm chương trình đầu tiên</Btn>}</Empty> :
      <div className="kh-lst" style={{ flex: 'none' }}><div className="kh-tw"><table><thead><tr><th>Chương trình</th><th>Ưu đãi {monthName(f.thang)}</th><th>Người chạy</th><th className="n">Mục tiêu SĐT</th><th>Đã chi / ngân sách</th><th>Trạng thái</th>{manage && <th className="act" aria-label="Thao tác" />}</tr></thead>
        <tbody>{rows.map(p => { const on = p.lines.some(x => x.on); return <Fragment key={p.id}>
          <tr style={{ background: '#fafbfd' }}><td style={{ minWidth: 190 }}><b>{p.name}</b><div className="kh-mu kh-sm">{[p.long_term ? 'Lâu dài' : 'Theo mùa', p.service_name, p.doctor_name].filter(Boolean).join(', ')}</div></td><td style={{ minWidth: 180 }}>{p.offer || '—'}{p.condition && <div className="kh-mu kh-sm">{p.condition}</div>}</td><td /><td className="n"><b>{sum(p, 'leads') || '—'}</b></td><td>{p.lines.length ? <Money cost={sum(p, 'cost')} budget={sum(p, 'budget')} /> : '—'}</td>
            <td>{!p.is_active ? <Tag plain>Đã ngưng</Tag> : on ? <Tag tone="bl">Đang chạy</Tag> : <Tag plain>Không chạy tháng này</Tag>}</td>
            {manage && <td className="act"><Menu label={`Thao tác ${p.name}`} items={[['Sửa', () => setAsk(p)], [p.is_active ? 'Ngưng dùng' : 'Dùng lại', () => act(() => updateProgram(p.id, { is_active: !p.is_active }), p.is_active ? 'Đã ngưng, số cũ vẫn còn' : 'Đã dùng lại')], !p.used && ['Xoá', () => act(() => deleteProgram(p.id), 'Đã xoá')]]} /></td>}</tr>
          {p.lines.map(x => <tr key={x.platform}><td style={{ paddingLeft: 28 }}><Platform code={x.platform} /></td><td>{!x.on && <span className="kh-mu">Đã bỏ khỏi kế hoạch</span>}</td><td>{x.runner_name || (x.on ? <span className="kh-bad">Chưa giao</span> : '—')}</td><td className="n">{x.leads || '—'}</td><td><Money cost={x.cost} budget={x.budget} /></td><td />{manage && <td className="act" />}</tr>)}
        </Fragment> })}</tbody>
        <tfoot><tr><td><b>Cộng</b></td><td /><td /><td className="n"><b>{all.leads}</b></td><td><Money cost={all.cost} budget={all.budget} /></td><td />{manage && <td className="act" />}</tr></tfoot></table></div></div>}
    {(adding || ask) && <ProgramForm row={ask ?? undefined} onClose={() => { setAsk(null); setAdding(false) }} onDone={load} />}
  </Body>
}
