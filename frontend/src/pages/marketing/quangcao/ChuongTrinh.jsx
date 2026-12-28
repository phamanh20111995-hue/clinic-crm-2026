import { Fragment, useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { IconPlus } from '@tabler/icons-react'
import { deleteProgram, getPrograms, updateProgram } from '../../../api/marketing2'
import { useCan, useSetting } from '../../../store/configStore'
import { Bar, Body, Btn, HeadActions, Check, Empty, Failed, Loading, Menu, Modal, Tag, showErr, useUrlState } from '../../../components/khung'
import { Month, Platform, monthName, thisMonth, vnd } from '../ads'
import { useMkt } from '../viec/shared'
import { ProgramForm } from './ProgramForm'
import ProgramDrawer from './ProgramDrawer'

export default function ChuongTrinh({ adding, setAdding, goPlan }) {
  const can = useCan(), { refresh } = useMkt(), manage = can('mkt.manage'), over = useSetting('mkt.over_pct', 100)
  const [f, set] = useUrlState({ thang: thisMonth(), het: '', ct: '' })
  const [d, setD] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null), [del, setDel] = useState(null), [stamp, setStamp] = useState(0)
  const load = useCallback(() => getPrograms(f.thang).then(r => { setD(r.data); setFailed(false) }).catch(() => setFailed(true)), [f.thang])
  useEffect(() => { load() }, [load])
  const done = () => { setStamp(n => n + 1); refresh(); return load() }
  const act = (fn, msg) => fn().then(() => { toast.success(msg); done() }).catch(showErr)
  const rows = (d?.results ?? []).filter(p => p.lines.length || f.het || p.is_active)
  const sum = (p, k) => p.lines.reduce((s, x) => s + (x[k] || 0), 0), all = rows.reduce((s, p) => ({ budget: s.budget + sum(p, 'budget'), cost: s.cost + sum(p, 'cost'), leads: s.leads + sum(p, 'leads') }), { budget: 0, cost: 0, leads: 0 })
  const Money = ({ cost, budget }) => { const bad = budget > 0 && cost > budget * over / 100; return <div style={{ minWidth: 170 }}><span className={bad ? 'kh-bad' : ''}>{vnd(cost)}</span> <span className="kh-mu">/ {vnd(budget)}</span>{budget > 0 && <Bar done={cost} total={budget} />}</div> }
  return <Body>
    <HeadActions>{manage && <Btn p={!can('mkt.plan')} onClick={() => setAdding(true)}><IconPlus size={16} />Thêm chương trình</Btn>}{can('mkt.plan') && <Btn p onClick={() => goPlan(f.thang)}>Kế hoạch {monthName(f.thang)}</Btn>}</HeadActions>
    <div className="kh-fx"><Month value={f.thang} onChange={thang => set({ thang })} /><Check checked={f.het} onChange={v => set({ het: v ? '1' : '' })}>Hiện chương trình đã ngưng</Check></div>
    <div className="kh-note"><b>Chương trình</b> là dòng quảng cáo lâu dài của một dịch vụ lớn. Bấm tên để xem chi tiết. Ưu đãi, ngân sách, người chạy đặt theo từng tháng, ngay trong ô Sửa hoặc ở Kế hoạch tháng.</div>
    {d?.borrowed && <div className="kh-note wa">{monthName(f.thang)[0].toUpperCase() + monthName(f.thang).slice(1)} chưa có kế hoạch được duyệt. Chương trình lâu dài đang chạy tiếp ngân sách {monthName(d.from)}, không có quà. {can('mkt.plan') && <button type="button" className="kh-lnk" onClick={() => goPlan(f.thang)}>Mở kế hoạch</button>}</div>}
    {failed && !d ? <Failed onRetry={load} /> : !d ? <Loading /> : !rows.length ? <Empty title="Chưa có chương trình nào">{manage && <Btn p onClick={() => setAdding(true)}>Thêm chương trình đầu tiên</Btn>}</Empty> :
      <div className="kh-lst" style={{ flex: 'none' }}><div className="kh-tw"><table><thead><tr><th>Chương trình</th><th>Ưu đãi {monthName(f.thang)}</th><th className="n">Mục tiêu SĐT</th><th>Đã chi trên ngân sách</th><th>Nội dung</th><th>Trạng thái</th>{manage && <th className="act" aria-label="Thao tác" />}</tr></thead>
        <tbody>{rows.map(p => { const on = p.lines.some(x => x.on); return <Fragment key={p.id}>
          <tr style={{ background: '#fafbfd' }}><td style={{ minWidth: 190 }}><button type="button" className="kh-lnk" onClick={() => set({ ct: String(p.id) })}>{p.name}</button><div className="kh-mu kh-sm">{[p.long_term ? 'Lâu dài' : 'Theo mùa', p.service_name, p.doctor_name, p.clinic_name].filter(Boolean).join(', ')}</div></td><td style={{ minWidth: 180 }}>{p.offer || '—'}{p.condition && <div className="kh-mu kh-sm">{p.condition}</div>}</td><td className="n"><b>{sum(p, 'leads') || '—'}</b></td><td>{p.lines.length ? <Money cost={sum(p, 'cost')} budget={sum(p, 'budget')} /> : '—'}</td><td style={{ whiteSpace: 'nowrap' }}>{p.tasks.n ? `${p.tasks.done}/${p.tasks.n} đã đăng` : '—'}</td>
            <td>{!p.is_active ? <Tag plain>Đã ngưng</Tag> : on ? <Tag tone="bl">Đang chạy</Tag> : !p.draft && <Tag plain>Chưa có trong kế hoạch tháng</Tag>} {p.is_active && p.draft && <Tag tone="wa">{p.draft === 'pending' ? 'Kế hoạch chờ duyệt' : 'Có trong bản nháp'}</Tag>}</td>
            {manage && <td className="act"><Menu label={`Thao tác ${p.name}`} items={[['Sửa', () => setAsk(p)], [p.is_active ? 'Ngưng dùng' : 'Dùng lại', () => act(() => updateProgram(p.id, { is_active: !p.is_active }), p.is_active ? 'Đã ngưng, số cũ vẫn còn' : 'Đã dùng lại')], !p.used && ['Xoá', () => setDel(p)]]} /></td>}</tr>
          {p.lines.map(x => <tr key={x.platform}><td style={{ paddingLeft: 28 }}><Platform code={x.platform} /> {x.on && (x.runner_name ? <span className="kh-mu kh-sm">{x.runner_name}</span> : <span className="kh-bad kh-sm">Chưa giao người chạy</span>)}</td><td>{!x.on && <span className="kh-mu">Đã bỏ khỏi kế hoạch</span>}</td><td className="n">{x.leads || '—'}</td><td><Money cost={x.cost} budget={x.budget} /></td><td /><td />{manage && <td className="act" />}</tr>)}
        </Fragment> })}</tbody>
        <tfoot><tr><td><b>Cộng</b></td><td /><td className="n"><b>{all.leads}</b></td><td><Money cost={all.cost} budget={all.budget} /></td><td /><td />{manage && <td className="act" />}</tr></tfoot></table></div></div>}
    {(adding || ask) && <ProgramForm row={ask ?? undefined} month={f.thang} onClose={() => { setAsk(null); setAdding(false) }} onDone={done} />}
    {f.ct && <ProgramDrawer id={+f.ct} month={f.thang} stamp={stamp} onEdit={manage ? setAsk : undefined} goPlan={can('mkt.plan') ? goPlan : undefined} onClose={() => set({ ct: '' })} />}
    {del && <Modal title="Xoá chương trình?" submitText="Xoá" danger onClose={() => setDel(null)} onSubmit={async () => { await deleteProgram(del.id); toast.success('Đã xoá'); done() }}><div>Xoá hẳn "{del.name}". Chương trình này chưa có trong kế hoạch nào và chưa có chi phí.</div></Modal>}
  </Body>
}
