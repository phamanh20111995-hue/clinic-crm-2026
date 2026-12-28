import { useCallback, useEffect, useState } from 'react'
import { getLeads, getProgram } from '../../../api/marketing2'
import { useCatalog } from '../../../store/configStore'
import { Btn, Card, Drawer, Empty, Failed, Loading, Tag, dm } from '../../../components/khung'
import BoMau from '../doluong/BoMau'
import { AdTable } from '../doluong/MauQuangCao'
import { dmt, useMkt } from '../viec/shared'
import { Per, Platform, monthName, nf, vnd } from '../ads'

const day = d => d.split('-').reverse().join('/'), cap = s => s[0].toUpperCase() + s.slice(1)
const FIELD = { name: 'tên', clinic_id: 'cơ sở', service_id: 'dịch vụ', doctor_id: 'bác sĩ', long_term: 'kiểu chạy', start: 'từ ngày', end: 'đến ngày', is_active: 'đang dùng' }
const PLAN = { draft: ['Đang soạn', ''], returned: ['Bị trả lại, cần sửa', 'rd'], pending: ['Chờ duyệt', 'wa'] }
const Rows = ({ rows }) => <div style={{ display: 'grid', gridTemplateColumns: '150px minmax(0, 1fr)', gap: '9px 14px' }}>{rows.map(([l, v]) => [<span key={l} className="kh-mu">{l}</span>, <span key={`${l}v`} style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{v || <span className="kh-mu">Chưa có</span>}</span>])}</div>

const Mark = ({ on }) => (on ? <span className="kh-good" aria-label="Có">✓</span> : <span className="kh-mu" aria-label="Chưa">—</span>)
/** Kết quả một tháng: mỗi ô là một bước, dưới ghi phần trăm so với SĐT. */
function Result({ r, target }) {
  const pc = n => (r.got ? `${Math.round(n / r.got * 100)}% số SĐT` : '')
  return <div className="kh-bd kh-stk"><div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(70px, 1fr))', gap: 8 }}>{[['Tin nhắn', r.msg, ''], ['SĐT', r.got, target ? `mục tiêu ${nf(target)}` : ''], ['Đặt lịch', r.booked, pc(r.booked)], ['Khách đến', r.arrived, pc(r.arrived)], ['Khách chốt', r.closed, pc(r.closed)]].map(([l, v, s]) => <div key={l}><span className="kh-mu kh-sm">{l}</span><div style={{ fontSize: 19, fontWeight: 600 }}>{v == null ? '—' : nf(v)}</div><span className="kh-mu kh-sm">{s}</span></div>)}</div>
    <Rows rows={[['Đã chi', vnd(r.cost)], ['Chi phí / SĐT', <Per key="a" cost={r.cost} n={r.got} />], ['Chi phí / khách đến', <Per key="b" cost={r.cost} n={r.arrived} />], ['Chi phí / khách chốt', <Per key="c" cost={r.cost} n={r.closed} />]]} /></div>
}
function Leads({ id, month, stamp }) {
  const [d, setD] = useState(null), [all, setAll] = useState(false)
  useEffect(() => { let on = true; getLeads(month, id).then(r => on && setD(r.data)).catch(() => on && setD({ results: [], failed: true })); return () => { on = false } }, [id, month, stamp])
  const rows = d?.results ?? [], show = all ? rows : rows.slice(0, 8)
  return <Card title="Khách" extra={<><Tag plain>{rows.length}{d?.more && '+'}</Tag><span className="kh-mu kh-sm">Không hiện tiền của từng khách</span></>}>
    {!d ? <div className="kh-bd kh-mu">Đang tải…</div> : !rows.length ? <div className="kh-bd kh-mu">{d.failed ? 'Không tải được danh sách khách.' : 'Chưa có khách nào trong tháng này.'}</div> : <div style={{ overflowX: 'auto' }}><table style={{ width: '100%', minWidth: 400 }}><thead><tr>{['Khách', 'Để số', 'Đặt lịch', 'Đến', 'Chốt'].map((h, i) => <th key={h} style={{ textAlign: i ? 'center' : 'left', fontWeight: 500, padding: '7px 16px', background: '#f6f8fb', color: '#4a566e' }}>{h}</th>)}</tr></thead><tbody>{show.map(k => <tr key={k.id} style={{ borderTop: '1px solid var(--ln2)' }}><td style={{ padding: '7px 16px' }}><b>{k.name}</b><div className="kh-mu kh-sm">{k.phone}, {k.source_name}</div></td><td style={{ textAlign: 'center' }}>{dm(k.day)}</td>{['booked', 'arrived', 'closed'].map(x => <td key={x} style={{ textAlign: 'center' }}><Mark on={k[x]} /></td>)}</tr>)}</tbody></table></div>}
    {rows.length > show.length && <div className="kh-bd"><button type="button" className="kh-lnk" onClick={() => setAll(true)}>Xem cả {rows.length} khách</button></div>}</Card>
}

export default function ProgramDrawer({ id, month, stamp, onEdit, goPlan, onClose }) {
  const [p, setP] = useState(null), [failed, setFailed] = useState(false), items = useCatalog('mkt_program_info'), stages = useCatalog('mkt_stage').filter(s => s.is_active), m = useMkt(), [mau, setMau] = useState(false)
  const load = useCallback(() => getProgram(id, month).then(r => { setP(r.data); setFailed(false) }).catch(() => setFailed(true)), [id, month])
  useEffect(() => { load() }, [load, stamp, m.stamp])
  if (!p || p.id !== id) return <Drawer label="Chi tiết chương trình" onClose={onClose} head={<h2 style={{ flex: 1 }}>Chi tiết chương trình</h2>}>{failed ? <Failed onRetry={load} /> : <Loading />}</Drawer>
  const sum = k => p.run.lines.reduce((s, x) => s + x[k], 0), link = v => (/^https?:\/\/\S+$/.test(v ?? '') ? <a className="kh-lnk" style={{ color: 'var(--c1)' }} href={v} target="_blank" rel="noreferrer">{v}</a> : v)
  return <Drawer label={`Chi tiết ${p.name}`} onClose={onClose} head={<><h2>{p.name}</h2><Tag plain>{p.long_term ? 'Lâu dài' : 'Theo mùa'}</Tag>{!p.is_active && <Tag plain>Đã ngưng</Tag>}<span className="kh-r kh-fx">{onEdit && <Btn p onClick={() => onEdit(p)}>Sửa</Btn>}</span></>}>
    <div className="kh-two">
      <div className="kh-stk"><Card title="Thông tin chương trình"><div className="kh-bd"><Rows rows={[['Dịch vụ', p.service_name && `${p.service_name}, giá ${vnd(p.price)}`], ['Bác sĩ', p.doctor_name], ['Cơ sở', p.clinic_name || 'Mọi cơ sở'], ['Thời gian', p.long_term ? (p.start ? `Từ ${day(p.start)}, chạy lâu dài` : 'Chạy lâu dài') : p.start && p.end && `${day(p.start)} đến ${day(p.end)}`], ...items.filter(i => i.is_active || p.info[i.code]).map(i => [i.name, link(p.info[i.code])])]} /></div></Card>
        <Leads id={id} month={month} stamp={stamp} /></div>
      <div className="kh-stk">
        <Card title={cap(monthName(month))} extra={<>{p.run && (p.plan ? <Tag tone={PLAN[p.plan][1]} plain={!PLAN[p.plan][1]}>{PLAN[p.plan][0]}</Tag> : <Tag tone="ok">Đang áp dụng</Tag>)}{goPlan && <button type="button" className="kh-lnk kh-r" onClick={() => goPlan(month)}>Mở kế hoạch tháng</button>}</>}>
          {!p.run ? <Empty title={`Chưa đặt gì cho ${monthName(month)}`}>{onEdit && p.can_set && <Btn onClick={() => onEdit(p)}>Đặt ưu đãi, ngân sách</Btn>}</Empty> : <>
            <div className="kh-bd kh-stk"><Rows rows={[['Ưu đãi, quà tặng', p.run.offer || 'Không có'], ['Điều kiện', p.run.condition || 'Không có']]} />
              {p.borrowed && <div className="kh-note wa">Tháng này chưa có kế hoạch được duyệt, đang chạy tiếp ngân sách cũ, không có quà.</div>}{p.plan && p.live && <div className="kh-note">Đây là bản đang đề xuất. Kế hoạch cũ vẫn chạy tới khi bản này được duyệt.</div>}</div>
            {p.run.lines.map(l => <div key={l.platform} className="kh-row"><Platform code={l.platform} /><span style={{ flex: '1 1 0', minWidth: 0 }}>{l.runner_name || <span className="kh-bad">Chưa giao người chạy</span>}</span><span>{vnd(l.budget)}, {nf(l.leads)} SĐT</span></div>)}
            <div className="kh-row"><b className="g">Cộng</b><b>{vnd(sum('budget'))}, {nf(sum('leads'))} SĐT</b></div></>}
        </Card>
        <Card title={`Kết quả ${monthName(month)}`}><Result r={p.result} target={p.months.find(x => x.month === month)?.leads} /></Card>
        <Card title="Nội dung" extra={<><Tag plain>{p.tasks.length}</Tag>{p.is_active && m.can('mkt.create') && <span className="kh-r"><Btn s onClick={() => setMau(true)}>Tạo việc theo bộ mẫu</Btn></span>}</>}>{p.tasks.map(t => <div key={t.id} className="kh-row"><span style={{ flex: '1 1 0', minWidth: 0 }}><button type="button" className="kh-lnk" onClick={() => { onClose(); m.show(t.id) }}>{t.title}</button><div className="kh-mu kh-sm">{m.typeOf[t.type]?.name ?? t.type}</div></span><Tag plain tone={t.status === 'xong' ? 'ok' : ''}>{t.step}</Tag><span className="kh-mu kh-sm">đăng {dm(t.due)}</span></div>)}{!p.tasks.length && <div className="kh-bd kh-mu">Chưa có việc nào gắn chương trình này. Chọn chương trình khi tạo việc hoặc sửa việc.</div>}
          {Object.keys(p.stages).length > 0 && <div className="kh-bd kh-sm" style={{ borderTop: '1px solid var(--ln2)' }}>Từ trước tới nay: {stages.map((s, i) => <span key={s.code}>{i > 0 && ', '}{s.name.toLowerCase()} {p.stages[s.code] ? <b>{p.stages[s.code]}</b> : <span className="kh-bad">chưa có</span>}</span>)}.</div>}</Card>
        {p.campaigns.length > 0 && <Card title={`Chiến dịch quảng cáo ${monthName(month)}`} extra={<Tag plain>{p.campaigns.length}</Tag>}>{p.campaigns.slice(0, 8).map(c => <div key={c.id} className="kh-row"><Platform code={c.platform} /><span className="g" style={{ overflowWrap: 'anywhere' }}>{c.name}</span><b>{vnd(c.cost)}</b></div>)}{p.campaigns.length > 8 && <div className="kh-bd kh-mu kh-sm">Và {p.campaigns.length - 8} chiến dịch khác, xem ở phần Chiến dịch quảng cáo.</div>}</Card>}
        <Card title="Các tháng đã chạy">{!p.months.length ? <div className="kh-bd kh-mu">Chưa có tháng nào chạy.</div> : p.months.map(x => <div key={x.month} className="kh-row" style={{ alignItems: 'flex-start' }}><b style={{ width: 66 }}>{x.month.slice(5)}/{x.month.slice(0, 4)}</b><span style={{ flex: '1 1 0', minWidth: 0 }}>{x.offer || <span className="kh-mu">Không có ưu đãi</span>}{x.condition && <div className="kh-mu kh-sm">{x.condition}</div>}</span><span style={{ textAlign: 'right' }}>{nf(x.got)} SĐT, {nf(x.arrived)} đến, {nf(x.closed)} chốt<div className="kh-mu kh-sm">Chi {vnd(x.cost)}{x.got > 0 && x.cost > 0 && `, ${vnd(x.cost / x.got)} mỗi SĐT`}</div>{x.budget > 0 && <div className="kh-mu kh-sm">Kế hoạch {vnd(x.budget)}, {nf(x.leads)} SĐT</div>}</span></div>)}</Card>
        <Card title="Bài học">{p.lessons.map(x => <div key={x.id} className="kh-row"><span className="td-g" style={{ whiteSpace: 'pre-wrap' }}>{x.text}<div className="kh-mu kh-sm">{x.by}, {day(x.at.slice(0, 10))}</div></span></div>)}{!p.lessons.length && <div className="kh-bd kh-mu">Ghi khi ngưng chương trình, hoặc ở Đo lường, Họp tuần.</div>}</Card>
        <Card title="Lịch sử sửa">{p.log.map(l => <div key={l.id} className="kh-row" style={{ alignItems: 'flex-start' }}><span className="kh-mu kh-sm" style={{ width: 82 }}>{dmt(l.at)}</span><span className="g"><b>{l.by}</b> {l.fields.length && l.action !== 'mkt.program.stop' ? `sửa ${l.fields.map(k => FIELD[k] ?? k.replace('Thông tin: ', '').toLowerCase()).join(', ')}` : l.action === 'mkt.program.stop' ? `ngưng chương trình. ${l.reason}` : 'thêm chương trình'}</span></div>)}{!p.log.length && <div className="kh-bd kh-mu">Chưa sửa lần nào.</div>}</Card>
      </div>
    </div>
    {p.ads.length > 0 && <div style={{ marginTop: 9 }}><Card title="Mẫu quảng cáo" extra={<Tag plain>{p.ads.length}</Tag>}><AdTable rows={p.ads} /></Card></div>}
    {mau && <BoMau program={p} onClose={() => setMau(false)} />}</Drawer>
}
