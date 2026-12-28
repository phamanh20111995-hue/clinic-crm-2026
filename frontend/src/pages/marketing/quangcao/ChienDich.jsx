import { useCallback, useEffect, useMemo, useState } from 'react'
import toast from 'react-hot-toast'
import { IconFileUpload } from '@tabler/icons-react'
import TimeFilter from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { assignCampaigns, deleteNameRule, getCampaigns, getNameRules, saveNameRule } from '../../../api/marketing2'
import { Body, Btn, Card, Empty, Failed, Field, HeadActions, Loading, Menu, Modal, Pick, Search, Tag, dm, showErr, useUrlState } from '../../../components/khung'
import { useSetting } from '../../../store/configStore'
import { Platform, nf, usePlatforms, vnd } from '../ads'
import { ProgramOptions, dmt, useMkt } from '../viec/shared'
import { Table } from './theodoi'
import './theodoi.css'
import NhapFile, { LanNhap } from './NhapFile'

const no = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase()

/** Các chiến dịch lấy từ file hoặc kết nối, gom vào chương trình. tabs: thanh chuyển phần của màn Chương trình. */
export default function ChienDich({ tabs, onCount }) {
  const { refresh, stamp, team } = useMkt(), pf = usePlatforms(), t = useTimeRange('mktcamp', { def: 'mo' }), [f, set] = useUrlState({ q: '', gom: '', nt: '' })
  const [d, setD] = useState(null), [failed, setFailed] = useState(false), [on, setOn] = useState(new Set()), [ask, setAsk] = useState(null), { from, to } = t.params
  const load = useCallback(() => getCampaigns({ from, to }).then(r => { setD(r.data); setFailed(false); onCount?.(r.data.loose) }).catch(() => setFailed(true)), [from, to, onCount])
  useEffect(() => { load() }, [load, stamp])
  const rows = useMemo(() => (d?.results ?? []).filter(c => (!f.q || no(c.name).includes(no(f.q.trim()))) && (!f.nt || c.platform === f.nt) && (!f.gom || (f.gom === '0' ? !c.program && !c.skip : f.gom === 'x' ? c.skip : String(c.program) === f.gom))), [d, f])
  const head = <div className="kh-fx">{tabs}<TimeFilter t={t} /></div>
  if (!d) return <Body>{head}{failed ? <Failed onRetry={load} /> : <Loading />}</Body>
  const act = async (ids, program, skip) => { try { await assignCampaigns(ids, program, skip); const p = team.programs.find(x => x.id === program); toast.success(p ? `Đã gom ${ids.length} chiến dịch vào ${p.name}, chi phí đã cộng` : skip ? `${ids.length} chiến dịch không tính nữa` : 'Đã bỏ gom'); setOn(new Set()); refresh() } catch (e) { showErr(e) } }
  const programs = [...new Map(d.results.filter(c => c.program).map(c => [String(c.program), c.program_name])).entries()], places = [...new Set(d.results.map(c => c.platform))], edit = d.can_edit
  const picked = rows.filter(c => on.has(c.id)), sum = k => rows.reduce((s, c) => s + c[k], 0), flip = id => setOn(s => { const n = new Set(s); if (!n.delete(id)) n.add(id); return n }), everyOn = rows.length > 0 && rows.every(c => on.has(c.id))
  const src = d.live ? (d.live.status === 'on' ? `Tự lấy số, lần cuối ${d.live.last_ok ? dmt(d.live.last_ok) : 'chưa xong lần nào'}` : d.live.status === 'lost' ? 'Mất kết nối, nhập từ file trong lúc chờ' : 'Kết nối đang tạm dừng') : d.last_file ? `File gần nhất ${dmt(d.last_file.at)}, ${d.last_file.by}` : 'Chưa nối, số lấy từ file'
  return <Body>
    {edit && <HeadActions><Btn p onClick={() => setAsk({ t: 'file' })}><IconFileUpload size={16} />Nhập từ file</Btn></HeadActions>}
    {head}
    {d.loose.n > 0 && <div className="kh-note wa kh-fx"><span><b>{d.loose.n} chiến dịch chưa biết thuộc chương trình nào</b>, đã tiêu {vnd(d.loose.cost)}. Chưa gom thì số này chưa tính vào đâu cả.</span>{f.gom !== '0' && <span className="kh-r"><Btn s onClick={() => set({ gom: '0', q: '', nt: '' })}>Xem các chiến dịch này</Btn></span>}</div>}
    {!d.results.length ? <Empty title="Chưa có chiến dịch nào trong khoảng này"><span className="kh-mu">Xuất báo cáo chia theo ngày từ trình quản lý quảng cáo rồi nhập vào đây. Nối Facebook Ads ở Cài đặt thì số tự về.</span>{edit && <Btn p onClick={() => setAsk({ t: 'file' })}>Nhập từ file</Btn>}</Empty> :
      <section className="kh-card"><div className="kh-hd kh-fx"><Search value={f.q} onChange={q => set({ q })} placeholder="Tìm tên chiến dịch" /><Pick all="Mọi chương trình" value={f.gom} onChange={gom => set({ gom })} options={[['0', 'Chưa gom'], ['x', 'Không tính'], ...programs]} />{places.length > 1 && <Pick all="Mọi nền tảng" value={f.nt} onChange={nt => set({ nt })} options={places.map(c => [c, pf.name(c)])} />}<span className="kh-r kh-mu kh-sm">{src}</span></div>
        {picked.length > 0 && <div className="kh-bd kh-fx" style={{ background: 'var(--c1s)' }}><b>Đã chọn {picked.length}</b><select className="kh-in w0" aria-label="Gom các chiến dịch đã chọn" value="" onChange={e => act(picked.map(c => c.id), +e.target.value)}><option value="">Gom vào chương trình</option>{team.programs.filter(p => p.is_active).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select><Btn s onClick={() => act(picked.map(c => c.id), null, true)}>Không tính</Btn><Btn s onClick={() => setOn(new Set())}>Bỏ chọn</Btn></div>}
        <Table cols={[edit && [<input key="a" type="checkbox" aria-label="Chọn tất cả" checked={everyOn} onChange={() => setOn(everyOn ? new Set() : new Set(rows.map(c => c.id)))} />], ['Chiến dịch'], ['Đã chi', 1], ['Hiển thị', 1], ['Bấm', 1], ['Tin nhắn', 1], ['SĐT', 1], ['Chi phí / SĐT', 1], ['Thuộc chương trình'], edit && ['']]} foot={rows.length > 1 && <tr>{edit && <td />}<td>{nf(rows.length)} chiến dịch</td><td className="n">{vnd(sum('cost'))}</td><td className="n">{nf(sum('view'))}</td><td className="n">{nf(sum('click'))}</td><td className="n">{nf(sum('msg'))}</td><td className="n">{nf(sum('leads'))}</td><td className="n">{sum('leads') ? vnd(sum('cost') / sum('leads')) : '—'}</td><td />{edit && <td />}</tr>}>
          {rows.slice(0, 300).map(c => <tr key={c.id}>{edit && <td style={{ width: 34 }}><input type="checkbox" aria-label={`Chọn ${c.name}`} checked={on.has(c.id)} onChange={() => flip(c.id)} /></td>}
            <td style={{ minWidth: 220, whiteSpace: 'normal', overflowWrap: 'anywhere' }}><b>{c.name}</b><div className="kh-fx kh-mu kh-sm" style={{ gap: 7 }}><Platform code={c.platform} />{c.on != null && <Tag tone={c.on ? 'ok' : ''} plain>{c.on ? 'Đang chạy' : 'Đã tắt'}</Tag>}{c.last ? `Có số ${c.first === c.last ? dm(c.first) : `${dm(c.first)} đến ${dm(c.last)}`}` : 'Không có số trong khoảng này'}</div></td>
            <td className="n"><b>{vnd(c.cost)}</b></td><td className="n">{nf(c.view)}</td><td className="n">{nf(c.click)}</td><td className="n">{nf(c.msg)}</td><td className="n">{c.leads || '—'}</td><td className="n">{c.leads && c.cost ? vnd(c.cost / c.leads) : '—'}</td>
            <td style={{ minWidth: 190, whiteSpace: 'normal' }}>{c.skip ? <Tag plain>Không tính</Tag> : c.program ? <>{c.program_name}<div className="kh-mu kh-sm">{c.how ? `Tự gom vì tên có "${c.how}"` : 'Gom tay'}</div></> : edit ? <select className="kh-in" style={{ height: 30 }} aria-label={`Gom ${c.name}`} value="" onChange={e => act([c.id], +e.target.value)}><option value="">Chọn để gom</option>{team.programs.filter(p => p.is_active).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select> : <Tag tone="wa">Chưa gom</Tag>}</td>
            {edit && <td className="act"><Menu label={`Thao tác ${c.name}`} items={[['Đổi chương trình', () => setAsk({ t: 'doi', c })], ['Tạo quy tắc từ tên này', () => setAsk({ t: 'rule', text: c.name.split(/[_\s-]/)[0], program: c.program })], (c.program || c.skip) && ['Bỏ gom', () => act([c.id], null)], !c.skip && ['Không tính', () => act([c.id], null, true)]]} /></td>}</tr>)}
          {!rows.length && <tr><td colSpan={10} className="kh-mu">Không có chiến dịch nào khớp bộ lọc.</td></tr>}</Table>
        <div className="kh-pag kh-mu kh-sm">{rows.length > 300 && `Hiện 300 trên ${nf(rows.length)} chiến dịch, lọc thêm để thấy phần còn lại. `}Chi phí gom xong thì cộng vào chương trình, Nhập chi phí và mọi báo cáo. SĐT đếm khách được chọn đến từ mẫu quảng cáo của chiến dịch.</div></section>}
    {edit && <LanNhap stamp={stamp} onDone={refresh} />}
    {ask?.t === 'file' && <NhapFile onClose={() => setAsk(null)} onDone={r => { refresh(); if (r.loose.rows) set({ gom: '0', q: '', nt: '' }) }} />}
    {ask?.t === 'doi' && <DoiCt c={ask.c} onClose={() => setAsk(null)} onSave={p => act([ask.c.id], p)} />}
    {ask?.t === 'rule' && <RuleForm r={ask} onClose={() => setAsk(null)} onDone={refresh} />}
  </Body>
}

function DoiCt({ c, onClose, onSave }) {
  const [p, setP] = useState(c.program ?? '')
  return <Modal title={`Đổi chương trình: ${c.name}`} ready={!!p && p !== c.program} onClose={onClose} onSubmit={() => onSave(p)}><Field label="Thuộc chương trình" need help="Chi phí mọi ngày của chiến dịch này chuyển theo, trừ tháng đã chốt."><select autoFocus className="kh-in" value={p} onChange={e => setP(e.target.value ? +e.target.value : '')}><ProgramOptions value={c.program} /></select></Field></Modal>
}

/** r: {id?, text, program} */
function RuleForm({ r, onClose, onDone }) {
  const [f, setF] = useState({ text: r.text ?? '', program: r.program ?? '' })
  return <Modal title={r.id ? 'Sửa quy tắc gom' : 'Thêm quy tắc gom'} submitText={r.id ? 'Lưu' : 'Thêm'} ready={f.text.trim().length > 2 && !!f.program} onClose={onClose} onSubmit={async () => { const x = await saveNameRule(r.id, f); toast.success(x.data.n ? `Đã lưu, gom thêm ${x.data.n} chiến dịch` : 'Đã lưu quy tắc'); await onDone() }}>
    <Field label="Tên chiến dịch có chữ" need help="Không phân biệt hoa thường, có dấu hay không. Hai quy tắc cùng khớp thì lấy chữ dài hơn."><input autoFocus className="kh-in" maxLength={60} placeholder="Ví dụ: SEORO" value={f.text} onChange={e => setF({ ...f, text: e.target.value })} /></Field>
    <Field label="Thì thuộc chương trình" need><select className="kh-in" value={f.program} onChange={e => setF({ ...f, program: e.target.value ? +e.target.value : '' })}><ProgramOptions value={r.program} /></select></Field>
    {r.id && <div className="kh-mu kh-sm">Chiến dịch do quy tắc này đã gom sẽ theo quy tắc mới. Chiến dịch gom tay giữ nguyên.</div>}</Modal>
}

export function QuyTacGom({ tabs }) {
  const { refresh, stamp } = useMkt(), minCost = useSetting('mkt.ad_min_cost', 0), [d, setD] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null), [del, setDel] = useState(null)
  const load = useCallback(() => getNameRules().then(r => { setD(r.data); setFailed(false) }).catch(() => setFailed(true)), [])
  useEffect(() => { load() }, [load, stamp])
  if (!d) return <Body><div className="kh-fx">{tabs}</div>{failed ? <Failed onRetry={load} /> : <Loading />}</Body>
  return <Body>
    {d.can_edit && <HeadActions><Btn p onClick={() => setAsk({})}>Thêm quy tắc</Btn></HeadActions>}
    <div className="kh-fx">{tabs}</div>
    <Card title="Tên chiến dịch có chữ này thì thuộc chương trình nào"><Table cols={[['Tên có chữ'], ['Thuộc chương trình'], ['Đang gom được', 1], d.can_edit && ['']]}>{d.results.map(r => <tr key={r.id}><td><b>{r.text}</b></td><td>{r.program_name}</td><td className="n">{r.n} chiến dịch</td>{d.can_edit && <td className="act"><Menu label={`Thao tác quy tắc ${r.text}`} items={[['Sửa', () => setAsk(r)], ['Xoá', () => setDel(r)]]} /></td>}</tr>)}{!d.results.length && <tr><td colSpan={4} className="kh-mu">Chưa có quy tắc nào. Thêm một chữ có trong tên chiến dịch, máy tự gom từ lần lấy số sau.</td></tr>}</Table></Card>
    <Card title="Cách đặt tên trên trình quản lý quảng cáo"><div className="kh-bd"><b>MÃDỊCHVỤ_Dạng_GócNộiDung_ĐốiTượng_PhiênBản</b><div className="kh-mu">Ví dụ SEORO_Video_NoiLo_25-34_V1. Đặt đúng mã dịch vụ ở đầu thì máy tự gom, không ai phải làm gì.{minCost > 0 && ' Từng mẫu quảng cáo thì đặt theo tên ở màn Mẫu quảng cáo, hoặc điền mã quảng cáo, để số tự vào đúng mẫu.'}</div></div></Card>
    {ask && <RuleForm r={ask} onClose={() => setAsk(null)} onDone={async () => { refresh(); await load() }} />}
    {del && <Modal title={`Xoá quy tắc "${del.text}"?`} danger submitText="Xoá" onClose={() => setDel(null)} onSubmit={async () => { await deleteNameRule(del.id); toast.success('Đã xoá quy tắc'); refresh(); await load() }}><div>{del.n} chiến dịch đã gom vẫn thuộc {del.program_name}. Chiến dịch mới sẽ không tự gom theo chữ này nữa.</div></Modal>}
  </Body>
}
