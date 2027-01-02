/* Marketing: cặp ảnh trước sau của khách đã cho dùng quảng cáo. Không có tên, số điện thoại khách. */
import { useState } from 'react'
import toast from 'react-hot-toast'
import { getKhoAnh, xinAnh, xuLyXin } from '../../api/anh'
import { Body, Btn, Card, Empty, Failed, Field, Kpis, Loading, Modal, Pick, Seg, Tag, dm, showErr, useUrlState } from '../../components/khung'
import { useCan, useSetting } from '../../store/configStore'
import { dmy } from '../../utils/timeRange'
import { LyDo, cachNgay, useTai } from '../ketoan/chung'
import { ngay } from '../lich/chung'

const TT = { cho: 'wa', duyet: 'ok', tu_choi: 'rd', go: 'rd' }
export default function KhoMkt({ onDoi, moKho, dau }) {
  const can = useCan(), duyetTruoc = useSetting('photo.need_approve', false), [d, tai, hong] = useTai(() => getKhoAnh().then(r => r.data), ''), [f, set] = useUrlState({ dv: '', mat: '', xem: '' }), [hop, setHop] = useState(null)
  if (!d) return <Body>{dau}{hong ? <Failed onRetry={tai} /> : <Loading />}</Body>
  const l = d.results, xong = t => { if (t) toast.success(t); tai(); onDoi?.() }, cho = l.filter(x => x.request?.status === 'cho'), het = l.filter(x => x.until && cachNgay(x.until) <= 30), xinDuoc = can('photos.library'), dongY = duyetTruoc && !d.can_approve
  const rows = l.filter(x => (!f.dv || x.service === f.dv) && (!f.mat || x.face === f.mat) && (!f.xem || (f.xem === 'chua' ? !x.request || ['tu_choi', 'go'].includes(x.request.status) : x.request?.status === f.xem)))
  const duyet = x => xuLyXin(x.request.id, 'approve').then(() => xong('Đã duyệt, ảnh có trong Kho tư liệu')).catch(e => { showErr(e); tai() })
  return <Body>{dau}
    <div className="kh-note">Chỉ có ảnh của khách đã ký cho dùng quảng cáo. Không hiện tên, số điện thoại, ảnh khác của khách.</div>
    <Kpis items={[{ label: 'Khách cho dùng quảng cáo', value: new Set(l.map(x => x.code)).size, tone: 'ok' }, { label: 'Cặp ảnh trước, sau', value: l.length }, { label: 'Chờ duyệt', value: cho.length, tone: cho.length ? 'wa' : '', onClick: () => set({ xem: 'cho' }) }, { label: 'Sắp hết hạn 30 ngày', value: het.length, tone: het.length ? 'wa' : '' }, { label: 'Khách rút lại 30 ngày qua', value: d.pulled.length, tone: d.pulled.length ? 'rd' : '', sub: d.pulled.length ? 'đã tự gỡ khỏi kho' : '' }]} />
    <div className="kh-fx"><Seg label="Tình trạng" value={f.xem} onChange={xem => set({ xem })} options={[['', 'Tất cả'], ['chua', 'Chưa dùng'], ['cho', 'Chờ duyệt'], ['duyet', 'Đã vào kho']]} /><Pick all="Mọi dịch vụ" label="Dịch vụ" value={f.dv} onChange={dv => set({ dv })} options={[...new Set(l.map(x => x.service).filter(Boolean))].sort().map(s => [s, s])} /><Pick all="Che hoặc để rõ mặt" label="Khuôn mặt" value={f.mat} onChange={mat => set({ mat })} options={[['ro', 'Được để rõ mặt'], ['che', 'Phải che mắt']]} /></div>
    {!rows.length ? <div className="kh-card"><Empty title={l.length ? 'Không có ảnh khớp' : 'Chưa có cặp ảnh nào'}>{!l.length && <span>Cần khách ký đồng ý cho quảng cáo và có đủ ảnh trước, sau cùng góc chụp.</span>}</Empty></div> : <div className="an-kk">{rows.map(x => { const r = x.request, dang = r && ['cho', 'duyet'].includes(r.status); return <section key={x.id} className="kh-card">
      {x.unmasked ? <div className="an-p"><span className="kh-mu">Khách yêu cầu che mắt, ảnh chưa che.<br />Lễ tân, KTV che ở mục Ảnh hôm nay.</span></div> : <button type="button" className="an-p" style={{ border: 0, width: '100%', cursor: 'zoom-in' }} aria-label={`Xem ảnh ${x.code}`} onClick={() => setHop({ k: 'xem', x })}><img src={x.image} alt={`Trước và sau, ${x.service}`} loading="lazy" /></button>}
      <div className="kh-bd kh-stk" style={{ gap: 7 }}><div className="kh-fx"><b>{x.service || 'Chưa rõ dịch vụ'}</b><span className="kh-mu kh-r">{x.code}</span></div><div className="kh-mu">{x.angle}, cách nhau {x.days} ngày</div>
        <div className="kh-fx"><Tag tone={x.face === 'ro' ? 'ok' : ''} plain>{x.face === 'ro' ? 'Được để rõ mặt' : 'Phải che mắt'}</Tag><Tag plain tone={het.includes(x) ? 'wa' : ''}>{x.until ? `Dùng đến ${dmy(x.until)}` : 'Không thời hạn'}</Tag></div>
        {r && <div className="kh-sm"><Tag tone={TT[r.status]}>{r.status_label}</Tag> {r.by} xin {dm(ngay(r.at))}{r.note && `: ${r.note}`}{r.reason && <div className="kh-mu">Lý do: {r.reason}</div>}</div>}
        <div className="kh-fx">{r?.can_approve && <><Btn s p onClick={() => duyet(x)}>Duyệt</Btn><Btn s onClick={() => setHop({ k: 'khong', x })}>Không duyệt</Btn></>}{r?.status === 'duyet' && r.asset && <Btn s onClick={() => moKho(r.asset)}>Mở trong Kho tư liệu</Btn>}{!dang && xinDuoc && <Btn s p disabled={x.unmasked} onClick={() => setHop({ k: 'xin', x })}>{dongY ? 'Xin dùng' : 'Đưa vào Kho tư liệu'}</Btn>}</div></div></section> })}</div>}
    {d.pulled.length > 0 && <Card title="Khách đã rút lại đồng ý">{d.pulled.map(r => <div key={r.id} className="kh-row"><span className="g"><b>{r.name || r.code}</b><div className="kh-mu kh-sm">Gỡ {dmy(ngay(r.at))}. Bài nào còn dùng ảnh này thì phải thay.</div></span></div>)}</Card>}
    {hop?.k === 'xem' && <Modal title={`${hop.x.service || 'Ảnh khách'}, ${hop.x.code}`} width={980} onClose={() => setHop(null)}><img src={hop.x.image} alt="Trước và sau" style={{ width: '100%', maxHeight: '72vh', objectFit: 'contain' }} /></Modal>}
    {hop?.k === 'xin' && <Xin x={hop.x} dongY={dongY} onClose={() => setHop(null)} onDone={xong} />}
    {hop?.k === 'khong' && <LyDo title="Không duyệt ảnh này" submitText="Không duyệt" danger onClose={() => setHop(null)} onSubmit={async reason => { await xuLyXin(hop.x.request.id, 'reject', { reason }); xong('Đã báo người xin') }} />}
  </Body>
}
function Xin({ x, dongY, onClose, onDone }) {
  const [v, setV] = useState('')
  return <Modal title={dongY ? 'Xin dùng ảnh khách' : 'Đưa vào Kho tư liệu'} submitText={dongY ? 'Gửi xin dùng' : 'Đưa vào kho'} width={480} onClose={onClose} onSubmit={async () => { const r = await xinAnh({ before: x.before, after: x.after, note: v.trim() }); onDone(r.data.status === 'duyet' ? 'Ảnh đã vào Kho tư liệu' : 'Đã gửi, chờ duyệt') }}>
    <div>{x.service}, {x.angle}, {x.code}. {x.face === 'che' ? 'Khách chỉ cho dùng khi che mắt, bản trong kho đã che sẵn.' : 'Khách cho để rõ mặt.'}</div><Field label="Dùng để làm gì"><input className="kh-in" autoFocus maxLength={255} value={v} placeholder="Ví dụ: bài đăng trị sẹo tháng 1" onChange={e => setV(e.target.value)} /></Field></Modal>
}
