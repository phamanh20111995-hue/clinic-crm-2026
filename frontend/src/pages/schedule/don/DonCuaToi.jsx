import { useCallback, useEffect, useMemo, useState } from 'react'
import toast from 'react-hot-toast'
import { actAsk, answer, askCancel, getMine } from '../../../api/don'
import { Body, Btn, Empty, Failed, Kpis, Loading, Menu, Pick, Search, Seg, Tag, dm, useUrlState } from '../../../components/khung'
import TimeFilter from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { ChiTiet, Hoi, LOAI, Steps, day } from './chung'
import './don.css'

const TT = [['cho', 'Đang chờ, đang làm'], ['chi', 'Đã duyệt, chờ chi'], ['sua', 'Bị từ chối'], ['xong', 'Đã xong'], ['bo', 'Đã rút, đã huỷ']]
const nhom = r => (['rejected', 'tu_choi'].includes(r.state) ? 'sua' : r.state === 'da_duyet' ? 'chi' : ['withdrawn', 'cancelled', 'rut'].includes(r.state) ? 'bo' : ['approved', 'da_chi', 'xong'].includes(r.state) ? 'xong' : 'cho')

/** stamp đổi thì tải lại. onEdit(row): mở form sửa; onCopy(row): mở form chép. */
export default function DonCuaToi({ stamp, onEdit, onCopy, onChanged }) {
  const [f, set] = useUrlState({ loai: '', tt: '', q: '', don: '' }), t = useTimeRange('don-toi', { def: 'all' }), { from, to } = t.params
  const [rows, setRows] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null)
  const load = useCallback(() => getMine({ from, to }).then(r => { setRows(r.data); setFailed(false) }).catch(() => setFailed(true)), [from, to])
  useEffect(() => { load() }, [load, stamp])
  const list = useMemo(() => (rows ?? []).filter(r => (!f.loai || r.type === f.loai || (f.loai === 'leave' && r.type === 'cancel')) && (!f.tt || nhom(r) === f.tt) && `${r.code} ${r.title} ${r.sub}`.toLowerCase().includes(f.q.trim().toLowerCase())), [rows, f.loai, f.tt, f.q])
  const done = msg => () => { toast.success(msg); load(); onChanged?.() }
  const act = r => ({
    edit: [r.reject ? 'Sửa và gửi lại' : 'Sửa', () => onEdit(r)], copy: ['Chép thành đơn mới', () => onCopy(r)],
    withdraw: ['Rút đơn', () => setAsk({ title: `Rút đơn ${r.code}?`, text: 'Người duyệt không thấy đơn này nữa.', submitText: 'Rút đơn', onSubmit: () => answer(r, 'withdraw').then(done('Đã rút đơn')) })],
    cancel: ['Xin huỷ nghỉ', () => setAsk({ title: `Xin huỷ nghỉ ${r.code}`, text: `${r.title}. Người duyệt xác nhận xong mới tính là đi làm lại. Ca đã bị bỏ khi duyệt nghỉ phải đăng ký lại.`, label: 'Lý do', submitText: 'Gửi', onSubmit: v => askCancel(r.id, v).then(done('Đã gửi, chờ xác nhận')) })],
    reopen: ['Chưa xong, mở lại', () => setAsk({ title: `Mở lại ${r.code}`, text: r.title, label: 'Còn thiếu gì', submitText: 'Mở lại', onSubmit: v => actAsk(r.id, { action: 'reopen', reason: v }).then(done('Đã mở lại, báo người làm')) })],
  })
  const items = r => r.acts.map(a => act(r)[a]).filter(Boolean), open = rows?.find(r => r.key === f.don), count = k => (rows ?? []).filter(r => nhom(r) === k).length
  return <Body>
    {rows && <Kpis items={TT.slice(0, 4).map(([k, label], i) => ({ label, value: count(k), tone: count(k) ? ['wa', 'bl', 'rd', ''][i] : '', onClick: () => set({ tt: f.tt === k ? '' : k }) }))} />}
    <div className="kh-fx"><Seg label="Loại đơn" value={f.loai} onChange={loai => set({ loai })} options={[['', 'Tất cả'], ...['leave', 'shift', 'expense', 'ask'].map(k => [k, LOAI[k]])]} />
      <Pick all="Mọi trạng thái" value={f.tt} onChange={tt => set({ tt })} options={TT} /><Search value={f.q} onChange={q => set({ q })} placeholder="Tìm mã, nội dung" /><TimeFilter t={t} /></div>
    {failed && !rows ? <Failed onRetry={load} /> : !rows ? <Loading /> : <div className="kh-lst kh-fill"><div className="kh-tw"><table className="d-the">
      <thead><tr><th>Mã</th><th>Loại</th><th>Nội dung</th><th className="n">Số lượng, số tiền</th><th>Người duyệt, người làm</th><th>Trạng thái</th><th className="act" aria-label="Thao tác" /></tr></thead>
      <tbody>{list.map(r => <tr key={r.key}><td><button type="button" className="kh-lnk" style={{ whiteSpace: 'nowrap' }} onClick={() => set({ don: r.key })}>{r.code}</button><div className="kh-mu kh-sm">{dm(day(r.at))}</div></td><td><b>{LOAI[r.type]}</b>{r.sub && <div className="kh-mu kh-sm">{r.sub}</div>}</td>
        <td style={{ minWidth: 200 }}>{r.title} {r.urgent && <Tag tone="rd">Gấp</Tag>}{r.reject && <div className="kh-bad kh-sm">Lý do từ chối: {r.reject}</div>}</td><td className="n">{r.qty}</td><td><Steps r={r} /></td><td><Tag tone={r.status[1]}>{r.status[0]}</Tag></td>
        <td className="act">{r.reject && r.acts.includes('edit') && <Btn s p onClick={() => onEdit(r)}>Sửa và gửi lại</Btn>} <Menu label={`Thao tác ${r.code}`} items={[['Xem chi tiết', () => set({ don: r.key })], ...items(r)]} /></td></tr>)}</tbody></table>
      {!list.length && <Empty title={rows.length ? 'Không có đơn nào khớp' : 'Chưa có đơn nào'}>{!rows.length && <span>Bấm Tạo đơn để xin nghỉ, đăng ký ca, đề xuất chi hoặc nhờ bộ phận khác.</span>}</Empty>}</div></div>}
    {open && <ChiTiet r={open} onClose={() => set({ don: '' })} buttons={items(open).filter(x => !x[0].startsWith('Chép')).map(([l, fn]) => [l, () => { set({ don: '' }); fn() }])} />}
    {ask && <Hoi {...ask} onClose={() => setAsk(null)} />}
  </Body>
}
