import { useCallback, useEffect, useState } from 'react'
import { getTasks } from '../../../api/marketing2'
import { Body, Btn, Empty, Failed, Loading, Pick, dm, useUrlState } from '../../../components/khung'
import { useSetting } from '../../../store/configStore'
import { addDays, groupOf, today, useMkt } from './shared'
import './lich.css'

const DOW = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'], hh = n => `${String(n).padStart(2, '0')}:00`
const monday = d => { const [y, m, k] = d.split('-').map(Number); return addDays(d, -((new Date(y, m - 1, k).getDay() + 6) % 7)) }

/** Lịch đăng theo tuần: mỗi kênh của một bài là một ô, giờ riêng của kênh nếu có. */
export default function LichDang({ onNew }) {
  const m = useMkt(), hours = useSetting('mkt.post_hours', [8, 12, 19, 20])
  const [f, set] = useUrlState({ tuan: '', kenh: '' }), wk = monday(f.tuan || today()), days = Array.from({ length: 7 }, (_, i) => addDays(wk, i)), end = days[6]
  const [rows, setRows] = useState(null), [failed, setFailed] = useState(false)
  const load = useCallback(() => getTasks({ from: wk, to: end }), [wk, end])
  useEffect(() => { let on = true; load().then(r => { if (on) { setRows(r.data.results); setFailed(false) } }).catch(() => on && setFailed(true)); return () => { on = false } }, [load, m.stamp])
  const ev = (rows ?? []).filter(t => t.due >= wk && t.due <= end).flatMap(t => t.channels.filter(c => !f.kenh || c === f.kenh).map(c => ({ t, c, time: t.times[c] || t.time })))
  const slot = x => hours.filter(h => x.time && hh(h) <= x.time).at(-1) ?? hours[0]
  const go = n => set({ tuan: monday(addDays(wk, n * 7)) })
  return <Body>
    <div className="kh-fx"><Btn s onClick={() => go(-1)}>Tuần trước</Btn><b>{dm(wk)} đến {dm(end)}</b><Btn s onClick={() => go(1)}>Tuần sau</Btn>{wk !== monday(today()) && <Btn s onClick={() => set({ tuan: '' })}>Tuần này</Btn>}
      <Pick all="Mọi kênh" value={f.kenh} onChange={kenh => set({ kenh })} options={m.channels.filter(c => c.is_active).map(c => [c.code, c.name])} /><span className="kh-r kh-mu kh-sm">Viền vàng: chưa duyệt xong</span></div>
    {failed && !rows ? <Failed onRetry={() => load().then(r => { setRows(r.data.results); setFailed(false) }).catch(() => {})} /> : !rows ? <Loading /> : <>
      <div className="ld"><div className="ld-g"><div className="h" />{days.map((d, i) => <div key={d} className={`h${d === today() ? ' td' : ''}`}>{DOW[i]}<br />{dm(d)}</div>)}
        {hours.map(h => [<div key={h} className="h">{hh(h)}</div>, ...days.map(d => <div key={d + h} className={d === today() ? 'td' : ''}>{ev.filter(x => x.t.due === d && slot(x) === h).sort((a, b) => (a.time || '').localeCompare(b.time || '')).map(({ t, c, time }) => { const color = m.channelOf[c]?.color ?? '#475569', ok = ['dang', 'xong'].includes(groupOf(t)); return <button type="button" key={t.id + c} className="ev" style={{ background: `color-mix(in srgb, ${color} 14%, #fff)`, color, ...(!ok && { boxShadow: 'inset 3px 0 #f59e0b' }) }} title={`${t.title}, ${t.status === 'xong' ? 'đã đăng' : ok ? 'đã duyệt, chờ đăng' : 'chưa duyệt xong'}`} onClick={() => m.show(t.id)}><b>{m.channelOf[c]?.name ?? c}</b>{time && time !== hh(h) && ` ${time}`} {t.title}</button> })}</div>)])}</div></div>
      {!ev.length && <Empty title="Tuần này chưa có bài nào">{onNew && <Btn p onClick={onNew}>Tạo việc</Btn>}</Empty>}</>}
  </Body>
}
