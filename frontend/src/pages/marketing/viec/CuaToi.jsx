import { useEffect, useMemo, useState } from 'react'
import { IconPaperclip } from '@tabler/icons-react'
import { getTasks } from '../../../api/marketing2'
import { Avatar, Body, Btn, Card, Failed, Kpis, Loading, Tag, dm } from '../../../components/khung'
import { Channels, Clock, NextBtn, StepTag, curStep, today, useMkt } from './shared'

const useTasks = params => {
  const { stamp } = useMkt(), [rows, setRows] = useState(null), [failed, setFailed] = useState(false), [n, setN] = useState(0), key = JSON.stringify(params)
  useEffect(() => { let on = true; getTasks(JSON.parse(key)).then(r => { if (on) { setRows(r.data.results); setFailed(false) } }).catch(() => on && setFailed(true)); return () => { on = false } }, [key, stamp, n])
  return { rows, state: failed && !rows ? <Failed onRetry={() => setN(n + 1)} /> : !rows ? <Loading /> : null }
}
const Title = ({ t, children }) => { const { show, typeOf } = useMkt(); return <span className="g"><button type="button" className="kh-lnk" onClick={() => show(t.id)}>{t.title}</button><div className="kh-fx" style={{ gap: 4, marginTop: 2 }}><span className="kh-mu kh-sm">{typeOf[t.type]?.name}</span><Channels codes={t.channels} />{t.program_name && <span className="kh-mu kh-sm">{t.program_name}</span>}</div>{children}</span> }
const byDue = (a, b) => b.late - a.late || curStep(a).due.localeCompare(curStep(b).due)

export default function CuaToi() {
  const { show, team, manage } = useMkt(), m0 = `${today().slice(0, 8)}01`, { rows, state } = useTasks({ from: m0, to: '2999-12-31' })
  const { now, next, did } = useMemo(() => ({ now: (rows ?? []).filter(t => t.mine === 'now').sort(byDue), next: (rows ?? []).filter(t => t.mine === 'next').sort(byDue), did: (rows ?? []).filter(t => t.status === 'xong' && t.i_did) }), [rows])
  if (state) return <Body>{state}</Body>
  return <Body>
    <Kpis items={[{ label: 'Đến lượt tôi', value: now.length, tone: now.length ? 'bl' : '' }, { label: 'Đang trễ', value: now.filter(t => t.late).length, tone: now.some(t => t.late) ? 'rd' : '' }, { label: 'Sắp tới lượt', value: next.length }, { label: 'Tôi tham gia, đã đăng tháng này', value: did.length, tone: 'ok' }]} />
    {!manage && !team.mine.length && team.depts.length > 0 && <div className="kh-note wa">Bạn chưa thuộc bộ phận nào của Marketing nên chưa được giao việc. Lead thêm bạn ở Cài đặt, Marketing, Bộ phận và kênh.</div>}
    <div className="kh-two">
      <Card title="Đến lượt tôi">{now.map(t => { const s = curStep(t), review = t.status === 'lam' && s.kind === 'duyet'; return <div key={t.id} className="kh-row"><Clock t={t} /><Title t={t} /><span className="kh-sm"><b>{t.status === 'cho' ? 'Chờ đề bài' : s.name}</b><br />hạn {dm(s.due)}</span>{review ? <Btn s p onClick={() => show(t.id)}>Xem và duyệt</Btn> : t.status === 'cho' && t.brief_missing ? <Btn s p onClick={() => show(t.id)}>Bổ sung đề bài</Btn> : <NextBtn t={t} p />}</div> })}{!now.length && <div className="kh-bd kh-mu">Không có việc nào đang chờ bạn.</div>}</Card>
      <Card title="Sắp tới lượt" extra={<span className="kh-mu kh-sm">Đang ở người trước</span>}>{next.map(t => { const s = curStep(t); return <div key={t.id} className="kh-row"><Avatar name={s.assignee_name} /><Title t={t} /><span className="kh-sm">Đang ở: <b>{t.status === 'cho' ? 'Chờ đề bài' : s.name}</b><br />{t.my_step ? `Bạn làm: ${t.my_step.name}, hạn ${dm(t.my_step.due)}` : `hạn ${dm(s.due)}`}</span></div> })}{!next.length && <div className="kh-bd kh-mu">Chưa có việc nào sắp tới.</div>}</Card>
    </div>
  </Body>
}

export function VongDuyet() {
  const { show, back } = useMkt(), { rows, state } = useTasks({ from: '2999-12-31', to: '2999-12-31' })      // chỉ cần việc đang chạy
  const list = useMemo(() => (rows ?? []).filter(t => t.can_act && t.status === 'lam' && curStep(t).kind === 'duyet').sort(byDue), [rows])
  if (state) return <Body>{state}</Body>
  return <Body><Card title="Nội dung chờ bạn duyệt" extra={<Tag plain tone={list.length ? 'wa' : ''}>{list.length}</Tag>}>
    {list.map(t => <div key={t.id} className="kh-row"><Title t={t}><div className="kh-sm" style={{ marginTop: 3 }}>{t.file ? <><IconPaperclip size={13} style={{ display: 'inline', verticalAlign: -2 }} /> Bản {t.file_no}: {t.file}</> : <span className="kh-mu">Chưa nộp bản nào</span>}</div></Title><span className="kh-sm"><StepTag t={t} /><div className="kh-mu">Nộp bởi {t.steps[t.current - 1]?.assignee_name || '—'}, đăng {dm(t.due)}</div></span>
      {t.has_customer && <Tag tone={t.consent ? 'ok' : 'rd'}>{t.consent ? 'Khách đã đồng ý dùng ảnh' : 'Thiếu đồng ý dùng ảnh'}</Tag>}<Clock t={t} />
      <span className="kh-fx" style={{ gap: 6 }}><Btn s onClick={() => show(t.id)}>Xem</Btn><Btn s d onClick={() => back(t)}>Trả lại</Btn><NextBtn t={t} p /></span></div>)}
    {!list.length && <div className="kh-bd kh-mu">Không còn gì chờ duyệt.</div>}</Card></Body>
}
