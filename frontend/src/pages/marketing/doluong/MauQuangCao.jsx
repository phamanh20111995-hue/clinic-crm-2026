import { Fragment, useCallback, useEffect, useMemo, useState } from 'react'
import toast from 'react-hot-toast'
import { IconPlus } from '@tabler/icons-react'
import { deleteAdCreative, getAdCreatives, saveAdCreative } from '../../../api/marketing2'
import { useCatalog } from '../../../store/configStore'
import { Body, Btn, Check, Empty, Failed, Field, HeadActions, Loading, Menu, Modal, Pick, Tag, dm, useUrlState } from '../../../components/khung'
import { Month, NumIn, Platform, nf, thisMonth, usePlatforms, vnd } from '../ads'
import { Table } from '../quangcao/theodoi'
import '../quangcao/theodoi.css'
import { PeopleOptions } from '../viec/han'
import { NewTask } from '../viec/TaoViec'
import { ProgramOptions, addDays, today, useMkt } from '../viec/shared'

const pc = v => (v == null ? '—' : `${v}%`), one = v => String(v).replace('.', ',')
const lite = [['Mẫu, góc nội dung'], ['Đã chi', 1], ['Dừng xem 3 giây', 1], ['Xem tiếp', 1], ['Tỷ lệ bấm', 1], ['SĐT', 1], ['Chi phí / SĐT', 1], ['Gặp lại', 1], ['Kết luận']]

/** Bảng mẫu, dùng ở Đo lường và trong chi tiết chương trình (bản gọn, chỉ xem). Nhiều nền tảng thì chia nhóm, vì giá mỗi nơi mỗi khác. */
export function AdTable({ rows, onEdit, onRemake, onOff, onDelete, empty = 'Chưa có mẫu nào.' }) {
  const act = !!onEdit, places = [...new Set(rows.map(a => a.platform))]
  return <Table cols={act ? [...lite, ['']] : lite.filter((_, i) => [0, 1, 5, 6, 8].includes(i))}>{places.map(p => <Fragment key={p}>{places.length > 1 && <tr style={{ background: '#fafbfd' }}><td colSpan={10}><Platform code={p} /></td></tr>}{rows.filter(a => a.platform === p).map(a => { const cpl = a.cost && a.leads ? a.cost / a.leads : null; return <tr key={a.id}>
    <td style={{ minWidth: 200 }}>{act && a.can_edit ? <button type="button" className="kh-lnk" onClick={() => onEdit(a)}>{a.angle}</button> : <b>{a.angle}</b>}<div className="kh-mu kh-sm" style={{ overflowWrap: 'anywhere' }}>{a.name}</div><div className="kh-mu kh-sm">{a.maker_name ? `${a.maker_name} làm` : 'Chưa ghi người làm'}{a.link && <> · <a href={a.link} style={{ whiteSpace: 'nowrap' }} target="_blank" rel="noreferrer">Mở mẫu</a></>}</div></td>
    <td className="n">{a.cost == null ? <span className="kh-mu">Chưa nhập</span> : vnd(a.cost)}{a.counted_at && <div className="kh-mu kh-sm">tới {dm(a.counted_at)}</div>}</td>{act && <><td className="n">{pc(a.hook)}</td><td className="n">{pc(a.hold)}</td>
    <td className="n">{a.view && a.click != null ? `${one((a.click / a.view * 100).toFixed(1))}%` : '—'}</td></>}<td className="n">{nf(a.leads)}</td><td className="n">{cpl ? <b className={a.cap ? (cpl <= a.cap ? 'kh-good' : 'kh-bad') : ''} title={a.cap ? `Tối đa ${vnd(a.cap)}` : undefined}>{vnd(cpl)}</b> : '—'}</td>{act && <td className="n" style={{ whiteSpace: 'nowrap' }}>{a.freq == null ? '—' : `${one(a.freq)} lần`}</td>}
    <td style={{ minWidth: 175, whiteSpace: 'normal' }}><Tag tone={a.verdict[1]} plain={!a.verdict[1]}>{a.verdict[0]}</Tag>{a.is_off && <> <Tag plain>Đã tắt</Tag></>}<div className="kh-mu kh-sm">{a.verdict[2]}</div>{onRemake && !a.verdict[0].startsWith('Chưa') && <div style={{ marginTop: 5 }}><Btn s onClick={() => onRemake(a)}>Làm bản mới</Btn></div>}</td>
    {act && <td className="act">{(a.can_edit || onRemake) && <Menu label={`Thao tác ${a.name}`} items={[a.can_edit && ['Nhập số, sửa', () => onEdit(a)], onRemake && ['Làm bản mới', () => onRemake(a)], a.can_edit && [a.is_off ? 'Bật lại' : 'Đánh dấu đã tắt', () => onOff(a)], a.can_edit && !a.cost && !a.linked && ['Xoá', () => onDelete(a)]]} />}</td>}</tr> })}</Fragment>)}
    {!rows.length && <tr><td colSpan={10} className="kh-mu">{empty}</td></tr>}</Table>
}

const TEXT = ['program', 'platform', 'angle', 'media', 'month', 'maker', 'external_id'], NUM = ['cost', 'view', 'click', 'hook', 'hold']
export function AdForm({ a, only, program, onClose, onDone }) {
  const pf = usePlatforms(), { team } = useMkt(), can = (p, x) => !only || only.includes(`${p}|${x}`)
  const [f, setF] = useState(() => ({ program: program ?? null, platform: pf.active[0]?.code ?? '', angle: '', media: 'video', month: thisMonth(), maker: null, external_id: '', ...Object.fromEntries([...TEXT, ...NUM].filter(k => a && k in a).map(k => [k, a[k]])), leads: a?.typed ?? null, freq: a?.freq ?? '', counted_at: a?.counted_at && a.cost != null ? a.counted_at : today() }))
  const set = v => setF(o => ({ ...o, ...v })), video = f.media === 'video', num = (k, l, max, help, off) => <Field label={l} help={help}><NumIn nullable disabled={off} width="100%" label={l} max={max} value={f[k]} onChange={v => set({ [k]: v })} /></Field>
  const mine = only && f.program && !can(f.program, f.platform), freq = String(f.freq).trim().replace(',', '.'), badFreq = freq !== '' && !(Number(freq) >= 0), has = [...NUM, 'leads'].some(k => f[k] != null) || freq !== ''
  const submit = async () => {
    const r = await saveAdCreative(a?.id, { ...f, freq: freq === '' ? null : Number(freq), hook: video ? f.hook : null, hold: video ? f.hold : null, counted_at: has ? f.counted_at : undefined })
    toast.success(a ? 'Đã lưu' : `Đã thêm ${r.data.name}`); await onDone()
  }
  return <Modal title={a ? `Sửa mẫu: ${a.angle}` : 'Thêm mẫu quảng cáo'} width={720} submitText={a ? 'Lưu' : 'Thêm'} ready={!!(f.program && f.platform && f.angle.trim() && !mine && !badFreq)} onClose={onClose} onSubmit={submit}>
    <div className="kh-g2 w"><Field label="Chương trình" need><select className="kh-in" value={f.program ?? ''} onChange={e => set({ program: e.target.value ? +e.target.value : null })}>{only ? <><option value="">Chọn chương trình bạn chạy</option>{team.programs.filter(p => only.some(o => o.startsWith(`${p.id}|`))).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</> : <ProgramOptions value={a?.program} />}</select></Field>
      <Field label="Nền tảng" need help={mine ? 'Bạn không chạy chương trình này trên nền tảng này.' : undefined}><select className="kh-in" value={f.platform} onChange={e => set({ platform: e.target.value })}>{pf.items.filter(i => i.is_active || i.code === a?.platform).map(i => <option key={i.code} value={i.code}>{i.name}</option>)}</select></Field></div>
    <Field label="Góc nội dung" need help="Mỗi lần chỉ thử khác một thứ: góc nội dung, mở đầu hoặc dạng. Trùng góc với mẫu cũ thì tự thành bản kế tiếp."><input autoFocus={!a} className="kh-in" maxLength={100} placeholder="Ví dụ: Nỗi lo sẹo sâu" value={f.angle} onChange={e => set({ angle: e.target.value })} /></Field>
    <div className="kh-g2 w"><Field label="Dạng"><select className="kh-in" value={f.media} onChange={e => set({ media: e.target.value })}><option value="video">Video</option><option value="anh">Ảnh</option></select></Field>
      <div className="kh-f"><span>Bắt đầu chạy từ</span><Month value={f.month} onChange={month => set({ month })} /></div>
      <Field label={video ? 'Người dựng' : 'Người thiết kế'}><select className="kh-in" value={f.maker ?? ''} onChange={e => set({ maker: e.target.value ? +e.target.value : null })}><PeopleOptions dept={video ? 'video' : 'design'} /></select></Field>
      <Field label="Mã quảng cáo" help="Mã trên trình quản lý quảng cáo. Có mã thì số tự vào đúng mẫu khi nhập từ file hoặc nối Facebook."><input className="kh-in" maxLength={60} value={f.external_id} onChange={e => set({ external_id: e.target.value })} /></Field></div>
    <div style={{ borderTop: '1px solid var(--ln)', paddingTop: 14 }}><h3 style={{ fontWeight: 600, fontSize: 15 }}>Số từ lúc chạy tới nay</h3><div className="kh-mu kh-sm">{a?.auto ? 'Chi phí, hiển thị, bấm tự cộng từ file hoặc kết nối. Các ô còn lại nhập tay.' : 'Chép từ trình quản lý quảng cáo, mỗi lần nhập là số cộng dồn mới nhất. Chưa chạy thì để trống.'}</div></div>
    <div className="kh-g2" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))' }}>{num('cost', 'Đã chi (đ)', undefined, undefined, a?.auto)}{num('view', 'Hiển thị', undefined, undefined, a?.auto)}{num('click', 'Bấm', undefined, undefined, a?.auto)}{video && num('hook', 'Dừng xem 3 giây (%)', 100)}{video && num('hold', 'Xem tiếp (%)', 100)}
      <Field label="Một người gặp lại (lần)" help={badFreq ? 'Nhập số, ví dụ 2,1' : undefined}><input className="kh-in" style={{ height: 30, textAlign: 'right' }} inputMode="decimal" value={String(f.freq ?? '').replace('.', ',')} onChange={e => set({ freq: e.target.value })} /></Field>
      <Field label="Số tính tới ngày"><input type="date" className="kh-in" style={{ height: 30 }} max={today()} disabled={a?.auto} value={f.counted_at ?? ''} onChange={e => set({ counted_at: e.target.value })} /></Field></div>
    {num('leads', 'SĐT ra từ mẫu này', undefined, `Để trống thì phần mềm đếm khách đã chọn mẫu này khi tạo khách${a ? `, đang có ${nf(a.linked)}` : ''}.`)}
  </Modal>
}

/** Việc mới điền sẵn để làm bản kế tiếp của một mẫu. */
export function useRemake() {
  const m = useMkt(), stages = useCatalog('mkt_stage'), [preset, setPreset] = useState(null)
  const type = m.types.find(t => t.is_active && t.data.out === 'qc')?.code
  const go = a => setPreset({ note: `Bản mới của "${a.angle}", bản ${a.version}: ${a.verdict[0].toLowerCase()}. ${a.verdict[2]}. Làm xong tự vào Mẫu quảng cáo thành bản kế tiếp.`, values: {
    title: `${a.angle}, bản ${a.version + 1}`, type, program: a.program, ad_parent: a.id, due: addDays(today(), 8), channels: m.channels.some(c => c.is_active && c.code === a.platform) ? [a.platform] : [], stage: stages.find(s => s.is_active && s.data.by === 'msg')?.code ?? '',
    need: `Làm bản mới của mẫu "${a.angle}", bản ${a.version}. ${a.verdict[2]}.`,
    brief: { proof: `Bản ${a.version}: ${a.cost && a.leads ? `${vnd(a.cost / a.leads)} mỗi SĐT` : 'chưa ra khách'}. ${a.verdict[0]}, ${a.verdict[2][0].toLowerCase()}${a.verdict[2].slice(1)}` } } })
  return { remake: type && m.can('mkt.create') ? go : undefined, box: preset && <NewTask preset={preset} onClose={() => setPreset(null)} /> }
}

export default function MauQuangCao() {
  const { stamp, refresh, team } = useMkt(), pf = usePlatforms(), [f, set] = useUrlState({ ct: '', nt: '', kl: '', tat: '' }), [d, setD] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null), [del, setDel] = useState(null)
  const { remake, box } = useRemake()
  const load = useCallback(() => getAdCreatives().then(r => { setD(r.data); setFailed(false) }).catch(() => setFailed(true)), [])
  useEffect(() => { load() }, [load, stamp])
  const rows = useMemo(() => (d?.results ?? []).filter(a => (!f.ct || String(a.program) === f.ct) && (!f.nt || a.platform === f.nt) && (!f.kl || a.verdict[0] === f.kl) && (f.tat || !a.is_off)), [d, f])
  if (!d) return <Body>{failed ? <Failed onRetry={load} /> : <Loading />}</Body>
  const uniq = (k, name) => [...new Map(d.results.map(a => [String(a[k]), name(a)])).entries()], off = d.results.filter(a => a.is_off).length
  const turn = async a => { await saveAdCreative(a.id, { is_off: !a.is_off }).then(() => toast.success(a.is_off ? 'Đã bật lại' : 'Đã đánh dấu tắt, số cũ vẫn còn')); refresh() }
  return <Body>
    <HeadActions>{d.can_add && <Btn p onClick={() => setAsk({})}><IconPlus size={16} />Thêm mẫu</Btn>}</HeadActions>
    {d.results.length > 0 && <div className="kh-fx"><Pick all="Mọi chương trình" value={f.ct} onChange={ct => set({ ct })} options={uniq('program', a => a.program_name)} /><Pick all="Mọi nền tảng" value={f.nt} onChange={nt => set({ nt })} options={uniq('platform', a => pf.name(a.platform))} /><Pick all="Mọi kết luận" value={f.kl} onChange={kl => set({ kl })} options={[...new Set(d.results.map(a => a.verdict[0]))].map(k => [k, k])} />{off > 0 && <Check checked={f.tat} onChange={v => set({ tat: v ? '1' : '' })}>Hiện {off} mẫu đã tắt</Check>}</div>}
    {!d.results.length ? <Empty title="Chưa có mẫu quảng cáo nào"><span className="kh-mu">Việc loại Mẫu quảng cáo làm xong thì tự vào đây. Mẫu đang chạy sẵn thì bấm Thêm mẫu.</span>{d.can_add && <Btn p onClick={() => setAsk({})}>Thêm mẫu đầu tiên</Btn>}</Empty> :
      <section className="kh-card"><div className="kh-hd"><h3>So sánh từng mẫu quảng cáo</h3><span className="kh-mu kh-sm">Mỗi lần chỉ thử khác một thứ: góc nội dung, mở đầu hoặc dạng</span></div>
        <AdTable rows={rows} onEdit={setAsk} onRemake={remake} onOff={turn} onDelete={setDel} empty="Không có mẫu nào khớp bộ lọc." />
        <div className="kh-pag kh-mu kh-sm">Tên mẫu tự đặt theo quy tắc: tháng, dịch vụ, góc nội dung, dạng, phiên bản. Đắt hay rẻ so với kế hoạch tháng của chương trình. Mức chấm đổi được trong Cài đặt.</div></section>}
    {ask && <AdForm a={ask.id ? ask : undefined} only={d.only} program={f.ct && team.programs.some(p => p.is_active && p.id === +f.ct) ? +f.ct : undefined} onClose={() => setAsk(null)} onDone={async () => refresh()} />}
    {del && <Modal title="Xoá mẫu quảng cáo?" danger submitText="Xoá" onClose={() => setDel(null)} onSubmit={async () => { await deleteAdCreative(del.id); toast.success('Đã xoá'); refresh() }}><div>Xoá hẳn {del.name}. Mẫu này chưa có số và chưa có khách nào.</div></Modal>}
    {box}
  </Body>
}
