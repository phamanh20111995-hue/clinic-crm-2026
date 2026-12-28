import { useCallback, useEffect, useMemo, useState } from 'react'
import { getSeedLeads } from '../../api/marketing2'
import TimeFilter from '../../components/common/TimeFilter'
import useTimeRange from '../../components/common/useTimeRange'
import { Body, DataTable, Failed, Kpis, Loading, Pick, Search, Tag, dm, useUrlState } from '../../components/khung'
import { digits, phoneText, plain } from '../cai-dat/nhansu/chung'
import { nf, pct } from '../marketing/ads'
import { useSeed } from './ctx'

/** Theo dõi tiếp khách mình đã xin được số. Tình trạng do Tele, Lễ tân, Sale, Kế toán cập nhật. */
export default function KhachCoSo() {
  const { base, stamp } = useSeed(), t = useTimeRange('seed-khach', { def: 'mo' }), { from, to } = t.params
  const [f, set] = useUrlState({ q: '', nick: '', ai: '', tt: '', xep: '' }), [d, setD] = useState(null), [failed, setFailed] = useState(false)
  const load = useCallback(() => getSeedLeads({ from, to }).then(r => { setD(r.data); setFailed(false) }).catch(() => setFailed(true)), [from, to])
  useEffect(() => { load() }, [load, stamp])
  const rows = useMemo(() => { const n = digits(f.q); return (d ?? []).filter(x => (!f.nick || x.account === +f.nick) && (!f.ai || x.user === +f.ai) && (!f.q.trim() || plain(x.name).includes(plain(f.q)) || (n && x.phone.includes(n)))) }, [d, f.q, f.nick, f.ai])
  if (!d) return <Body>{failed ? <Failed onRetry={load} /> : <Loading />}</Body>
  const n = k => rows.filter(x => x[k]).length, all = rows.length, sub = k => (all ? `${pct(n(k), all)}% số SĐT` : undefined)
  const columns = [
    { key: 'name', label: 'Khách', lock: true, min: 140, render: x => <><b>{x.name}</b>{!x.is_new && <div className="kh-mu kh-sm">Số cũ nhắn lại</div>}</>, sort: x => x.name },
    { key: 'phone', label: 'SĐT', render: x => <span style={{ whiteSpace: 'nowrap' }}>{phoneText(x.phone)}</span> },
    { key: 'at', label: 'Ngày có số', render: x => dm(x.at), sort: x => x.at },
    { key: 'service', label: 'Dịch vụ', render: x => x.service || '—', sort: x => x.service || null },
    { key: 'nick', label: 'Nick', min: 140, render: x => x.account_name, sort: x => x.account_name },
    { key: 'post', label: 'Từ bài', min: 170, render: x => x.post_title || '—', sort: x => x.post_title || null },
    base.all && { key: 'user', label: 'Người xin số', render: x => x.user_name || '—', sort: x => x.user_name },
    { key: 'tele', label: 'Tele phụ trách', render: x => x.tele || <span className="kh-mu">Chưa giao</span>, sort: x => x.tele || null },
    { key: 'state', label: 'Tình trạng', render: x => <Tag plain tone={x.tone}>{x.label}</Tag>, sort: x => ['goi', 'hen', 'den', 'chot'].indexOf(x.state) },
  ].filter(Boolean)
  return <Body>
    <Kpis items={[{ label: 'SĐT đã xin', value: nf(all), tone: 'bl' }, { label: 'Đã đặt lịch', value: nf(n('booked')), sub: sub('booked') }, { label: 'Khách đến', value: nf(n('arrived')), tone: 'wa', sub: sub('arrived') }, { label: 'Khách chốt', value: nf(n('closed')), tone: 'ok', sub: sub('closed') }]} />
    <div className="kh-fx">
      <Search value={f.q} onChange={q => set({ q })} placeholder="Tìm tên, SĐT" />
      {base.all && <Pick all="Mọi người" value={f.ai} onChange={ai => set({ ai })} options={base.people.map(p => [String(p.id), p.name])} />}
      <Pick all="Mọi nick" value={f.nick} onChange={nick => set({ nick })} options={base.accounts.map(a => [String(a.id), a.name])} />
      <Pick all="Mọi tình trạng" value={f.tt} onChange={tt => set({ tt })} options={[['goi', 'Chưa đặt lịch'], ['hen', 'Đã đặt lịch'], ['den', 'Đã đến'], ['chot', 'Đã chốt']]} />
      <TimeFilter t={t} />
    </div>
    <DataTable columns={columns} rows={f.tt ? rows.filter(x => x.state === f.tt) : rows} sort={f.xep} onSort={xep => set({ xep })} empty={d.length ? 'Không có khách khớp bộ lọc.' : 'Chưa xin được số nào trong khoảng này.'} />
    <div className="kh-mu kh-sm">Tình trạng tự cập nhật khi Tele đặt lịch, Lễ tân đón khách, Kế toán duyệt đơn.</div>
  </Body>
}
