import { useMemo, useState } from 'react'
import toast from 'react-hot-toast'
import { createTasks } from '../../../api/marketing2'
import { useCatalog } from '../../../store/configStore'
import { Check, Field, Modal } from '../../../components/khung'
import { addDays, today, useMkt } from '../viec/shared'
import { stepMinutes, useWork } from '../viec/gio'

export const EMPTY = { tpl: '', start: today(), time: '19:00', ov: {} }

/** Danh sách việc sẽ tạo từ bộ mẫu đang chọn. dv: tên dịch vụ thay vào chỗ {dv}. */
export function useTemplateTasks(v, dv) {
  const { typeOf, channelOf } = useMkt(), { day } = useWork(), tpls = useCatalog('mkt_template')
  return useMemo(() => {
    const items = tpls.find(t => t.code === v.tpl)?.data.items ?? [], start = v.start || today()
    const lines = items.map((x, n) => {
      const o = v.ov[n] ?? {}, type = typeOf[x.type], days = (type?.data.steps ?? []).filter(s => !s.cond).slice(1).reduce((s, k) => s + stepMinutes(k, day), 0) / day
      const r = { n, on: true, title: x.title.replaceAll('{dv}', dv || 'dịch vụ'), type: x.type, stage: x.stage, pillar: x.pillar, channels: x.channels.filter(c => channelOf[c]?.is_active), ...o, due: o.due || addDays(start, x.days) }
      return { ...r, tight: addDays(r.due, -Math.ceil(days)) < today(), dead: !type?.is_active }
    })
    const picked = lines.filter(l => l.on && !l.dead)
    return { tpls: tpls.filter(t => t.is_active), lines, picked, ok: picked.every(l => l.title.trim() && l.channels.length && l.due >= today()), body: picked.map(l => ({ title: l.title.trim(), type: l.type, stage: l.stage, pillar: l.pillar, channels: l.channels, due: l.due, time: v.time || null })) }
  }, [v, dv, tpls, typeOf, channelOf, day])
}

/** Chọn bộ mẫu, ngày bắt đầu, sửa từng việc trước khi tạo. t: kết quả của useTemplateTasks. */
export function TemplatePick({ v, set, t }) {
  const { typeOf, channels } = useMkt(), stages = useCatalog('mkt_stage'), live = channels.filter(c => c.is_active), edit = (n, o) => set({ ov: { ...v.ov, [n]: { ...v.ov[n], ...o } } })
  return <><div className="kh-g2" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))' }}><Field label="Bộ nội dung mẫu" help="Thêm, sửa bộ mẫu trong Cài đặt, Marketing, Bộ nội dung mẫu."><select className="kh-in" value={v.tpl} onChange={e => set({ tpl: e.target.value, ov: {} })}><option value="">Không tạo sẵn</option>{t.tpls.map(x => <option key={x.code} value={x.code}>{x.name} ({x.data.items.length} việc)</option>)}</select></Field>
    {v.tpl && <><Field label="Bắt đầu từ ngày"><input type="date" className="kh-in" min={today()} value={v.start} onChange={e => set({ start: e.target.value, ov: Object.fromEntries(Object.entries(v.ov).map(([k, o]) => [k, { ...o, due: undefined }])) })} /></Field><Field label="Giờ đăng"><input type="time" className="kh-in" value={v.time} onChange={e => set({ time: e.target.value })} /></Field></>}</div>
  {v.tpl && <div style={{ minWidth: 0, border: '1px solid var(--ln)', borderRadius: 10 }}>{t.lines.map(l => { const off = !l.on || l.dead; return <div key={l.n} className="kh-row" style={{ gap: '7px 10px', alignItems: 'flex-start', borderTopWidth: l.n ? 1 : 0, opacity: off ? .5 : 1 }}>
    <span style={{ paddingTop: 4 }}><Check checked={!off} disabled={l.dead} onChange={on => edit(l.n, { on })}><span className="sr-only">Tạo việc {l.title}</span></Check></span>
    <span className="kh-stk" style={{ flex: '1 1 0', minWidth: 0, gap: 7 }}><input className="kh-in" style={{ height: 30 }} aria-label={`Tên việc ${l.n + 1}`} maxLength={200} disabled={off} value={l.title} onChange={e => edit(l.n, { title: e.target.value })} />
      <span className="kh-fx" style={{ gap: 4 }}><span className="kh-mu kh-sm" style={{ marginRight: 6 }}>{l.dead ? 'Loại việc đã ngưng' : [typeOf[l.type]?.name, stages.find(s => s.code === l.stage)?.name].filter(Boolean).join(', ')}</span>{live.map(c => { const on = l.channels.includes(c.code); return <button type="button" key={c.code} aria-pressed={on} disabled={off} className={`kh-btn s${on ? ' p' : ''}`} style={{ height: 24, padding: '0 7px', fontSize: 12 }} onClick={() => edit(l.n, { channels: on ? l.channels.filter(x => x !== c.code) : [...l.channels, c.code] })}>{c.name}</button> })}{!off && !l.channels.length && <span className="kh-bad kh-sm">Chọn kênh</span>}</span></span>
    <span style={{ width: 145 }}><input type="date" className="kh-in" style={{ height: 30 }} aria-label={`Ngày đăng ${l.n + 1}`} min={today()} disabled={off} value={l.due} onChange={e => edit(l.n, { due: e.target.value })} />{!off && l.tight && <div className="kh-bad kh-sm">Không đủ ngày làm</div>}</span></div> })}</div>}
  {v.tpl && <div className="kh-mu kh-sm">Tạo {t.picked.length} việc, tự giao người và xếp hạn từng bước theo quy trình. Khách phù hợp, điểm mạnh của chương trình điền sẵn vào đề bài; còn thiếu mục nào thì việc nằm ở Chờ đề bài.</div>}</>
}

/** Tạo thêm việc cho chương trình đã có. */
export default function BoMau({ program, onClose }) {
  const { refresh } = useMkt(), tpls = useCatalog('mkt_template'), [v, setV] = useState(() => ({ ...EMPTY, tpl: tpls.find(t => t.is_active)?.code ?? '', start: program.start > today() ? program.start : today() })), t = useTemplateTasks(v, program.service_name || program.name)
  return <Modal title={`Tạo việc theo bộ mẫu: ${program.name}`} width={760} submitText={t.picked.length ? `Tạo ${t.picked.length} việc` : 'Tạo'} ready={t.picked.length > 0 && t.ok} onClose={onClose} onSubmit={async () => { const r = await createTasks(program.id, t.body); toast.success(`Đã tạo ${r.data.n} việc cho ${program.name}`); refresh() }}><TemplatePick v={v} set={x => setV({ ...v, ...x })} t={t} /></Modal>
}
