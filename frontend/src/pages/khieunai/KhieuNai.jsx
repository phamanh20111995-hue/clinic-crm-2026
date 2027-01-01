/* Danh sách khiếu nại, góp ý: CSKH, Lead CSKH, Quản lý. */
import { useEffect, useState } from 'react'
import { IconPlus } from '@tabler/icons-react'
import { useSearchParams } from 'react-router-dom'
import { chonKN, getDsKN } from '../../api/khieunai'
import { Body, Btn, Failed, HeadActions, Kpis, Loading, Pick, Search, Seg, Tag, useUrlState } from '../../components/khung'
import TimeFilter from '../../components/common/TimeFilter'
import useTimeRange from '../../components/common/useTimeRange'
import { useCan } from '../../store/configStore'
import { Bang, useTai } from '../ketoan/chung'
import { ngayGio } from '../lich/chung'
import GhiKhieuNai from './GhiKhieuNai'
import Phieu from './Phieu'
import { Han, MUC, TT, tenKhach } from './chung'

export default function KhieuNai({ onDem }) {
  const can = useCan(), [f, set] = useUrlState({ loai: 'khieu_nai', tt: '', muc: '', nv: '', q: '' }), [sp, setSp] = useSearchParams(), mo = +sp.get('kn') || null, [ghi, setGhi] = useState(false), [nguoi, setNguoi] = useState([])
  const t = useTimeRange('khieu-nai', { def: 'all' }), { from, to } = t.params, [q, setQ] = useState(f.q), lead = can('complaints.assign')
  const [d, tai, hong] = useTai(() => getDsKN({ kind: f.loai, status: f.tt || undefined, level: f.muc || undefined, who: f.nv || undefined, q: f.q || undefined, from, to }).then(r => r.data), JSON.stringify([f, from, to]))
  useEffect(() => { const h = setTimeout(() => q.trim() !== f.q && set({ q: q.trim() }), 300); return () => clearTimeout(h) }, [q])   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { chonKN().then(r => setNguoi(r.data.people)).catch(() => {}) }, [])
  useEffect(() => { if (d) onDem?.(d.counts) }, [d])   // eslint-disable-line react-hooks/exhaustive-deps
  const moPhieu = id => { const p = new URLSearchParams(window.location.search); id ? p.set('kn', id) : p.delete('kn'); setSp(p, { replace: true }) }
  if (!d) return <Body>{hong ? <Failed onRetry={tai} /> : <Loading />}</Body>
  const c = d.counts, kn = f.loai === 'khieu_nai', loc = tt => () => set({ tt: f.tt === tt ? '' : tt, loai: 'khieu_nai' }), on = k => (f.tt === k ? ' dc' : '')
  const cot = [
    { key: 'ma', label: 'Mã', lock: true, sort: r => r.code, render: r => <button type="button" className="kh-lnk" style={{ whiteSpace: 'nowrap' }} onClick={() => moPhieu(r.id)}>{r.code}</button> },
    { key: 'kh', label: 'Khách hàng', min: 140, sort: tenKhach, render: r => <><b>{tenKhach(r)}</b>{kn && r.nth > 1 && <div className="kh-sm kh-bad">Khiếu nại lần {r.nth}</div>}</> },
    { key: 'nd', label: kn ? 'Khách nói' : 'Góp ý', min: 200, x: r => r.content, render: r => <div className="kn-n"><div>{r.content}</div>{r.visit && <div className="kh-mu kh-sm">{r.visit.services.join(', ')}</div>}</div> },
    kn && { key: 'loai', label: 'Loại', hide: true, x: r => r.types.map(x => x.name).join(', '), render: r => r.types.map(x => x.name).join(', ') || '—' },
    kn && { key: 'md', label: 'Mức độ', sort: r => Object.keys(MUC).indexOf(r.level), x: r => r.level_name, render: r => <Tag plain tone={MUC[r.level][1]}>{MUC[r.level][0]}</Tag> },
    { key: 'tt', label: 'Trạng thái', sort: r => r.status, x: r => r.status_name, render: r => <Tag tone={TT[r.status][1]}>{kn ? TT[r.status][0] : r.status === 'xong' ? 'Đã xem xong' : 'Chưa xem'}</Tag> },
    kn && { key: 'han', label: 'Hạn', sort: r => (r.status === 'xong' ? '9' : '') + r.due_at, x: r => ngayGio(r.due_at), render: r => <Han r={r} /> },
    { key: 'pt', label: 'Phụ trách', sort: r => r.assignee?.name, x: r => r.assignee?.name ?? '', render: r => r.assignee?.name ?? (kn && lead && r.status !== 'xong' ? <Btn s p onClick={() => moPhieu(r.id)}>Giao</Btn> : <span className="kh-mu">Chưa giao</span>) },
    kn && { key: 'thieu', label: 'Còn thiếu', min: 180, x: r => r.missing.join(', '), render: r => (r.status === 'xong' ? '—' : r.missing.length ? <span className="kh-mu kh-sm" style={{ whiteSpace: 'normal' }}>{r.missing.join(', ')}</span> : <span className="kh-good">Đủ, chờ đóng</span>) },
    { key: 'nl', label: 'Người làm', hide: true, x: r => r.visit?.people.join(', ') ?? '', render: r => r.visit?.people.join(', ') || '—' },
    { key: 'kenh', label: 'Kênh', hide: kn, sort: r => r.channel_name, render: r => r.channel_name || '—' }, { key: 'nhan', label: 'Nhận lúc', hide: kn, sort: r => r.received_at, x: r => ngayGio(r.received_at), render: r => ngayGio(r.received_at) },
  ].filter(Boolean)
  return <Body>
    {can('complaints.create') && <HeadActions><Btn p onClick={() => setGhi(true)}><IconPlus size={16} />Ghi khiếu nại</Btn></HeadActions>}
    <Kpis items={[{ label: 'Mới, chưa giao', value: c.moi, sub: 'cần giao người', tone: (c.moi ? 'bl' : '') + on('moi'), onClick: loc('moi') }, { label: 'Đang xử lý', value: c.dang, tone: `vi${on('dang')}`, onClick: loc('dang') }, { label: 'Quá hạn', value: c.late, tone: (c.late ? 'rd' : '') + on('late'), onClick: loc('late') },
      { label: 'Chờ ý kiến bác sĩ', value: c.doctor, tone: (c.doctor ? 'wa' : '') + on('doctor'), onClick: loc('doctor') }, { label: 'Xong tháng này', value: c.xong, sub: c.days != null ? `trung bình ${String(c.days).replace('.', ',')} ngày` : undefined, tone: `ok${on('xong')}`, onClick: loc('xong') }]} />
    <div className="kh-fx"><Seg label="Loại phiếu" value={f.loai} onChange={loai => set({ loai, tt: '', muc: '' })} options={[['khieu_nai', `Khiếu nại ${c.open}`], ['gop_y', `Góp ý ${c.gop_y}`]]} /><Search value={q} onChange={setQ} placeholder="Tìm khách, mã, nội dung" />
      <Pick all="Mọi trạng thái" value={f.tt} onChange={tt => set({ tt })} options={kn ? [...Object.entries(TT).map(([k, x]) => [k, x[0]]), ['late', 'Quá hạn'], ['doctor', 'Chờ ý kiến bác sĩ']] : [['moi', 'Chưa xem'], ['xong', 'Đã xem xong']]} />
      {kn && <Pick all="Mọi mức độ" value={f.muc} onChange={muc => set({ muc })} options={Object.entries(MUC).map(([k, x]) => [k, x[0]])} />}{nguoi.length > 0 && <Pick all="Mọi người phụ trách" value={f.nv} onChange={nv => set({ nv })} options={nguoi.map(u => [String(u.id), u.name])} />}
      <TimeFilter t={t} searching={!!f.q} /></div>
    <Bang key={f.loai} ten={kn ? 'khieu-nai' : 'gop-y'} columns={cot} rows={d.results} empty={kn ? 'Không có khiếu nại nào.' : 'Chưa có góp ý nào.'} actions={r => <Btn s onClick={() => moPhieu(r.id)}>Mở</Btn>} />
    {mo && <Phieu id={mo} onClose={() => moPhieu(null)} onChanged={tai} />}
    {ghi && <GhiKhieuNai onClose={() => setGhi(false)} onDone={r => { tai(); moPhieu(r.id) }} />}
  </Body>
}
