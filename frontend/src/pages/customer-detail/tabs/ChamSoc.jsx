/* Hồ sơ khách, Tổng quan: các mốc hỏi thăm sau buổi gần nhất và khiếu nại, góp ý của khách. */
import { useCallback, useEffect, useState } from 'react'
import { getMocChamSoc } from '../../../api/customerDetail'
import { getDsKN } from '../../../api/khieunai'
import { Card, Failed, Loading, Tag } from '../../../components/khung'
import { useCan } from '../../../store/configStore'
import { dmy } from '../../../utils/timeRange'
import { MocHoiTham } from '../../goi/GhiGoi'
import { MUC, TT, conLai } from '../../khieunai/chung'
import Phieu from '../../khieunai/Phieu'
import { ngay } from '../../lich/chung'
import '../../khieunai/khieunai.css'

export default function ChamSoc({ khach, onGhi, onChanged, stamp }) {
  const can = useCan(), xem = can('complaints.read'), [d, setD] = useState(null), [mo, setMo] = useState(null), [het, setHet] = useState(false)
  const tai = useCallback(() => Promise.all([getMocChamSoc(khach.id), ...(xem ? ['khieu_nai', 'gop_y'].map(kind => getDsKN({ customer: khach.id, kind })) : [])])
    .then(([m, ...kn]) => setD({ moc: m.data.timeline, kn: kn.flatMap(r => r.data.results).sort((a, b) => b.received_at.localeCompare(a.received_at)) })).catch(() => setD(o => o || false)), [khach.id, xem])
  useEffect(() => { tai() }, [tai, stamp])
  const kn = d ? (het ? d.kn : d.kn.slice(0, 3)) : []
  return <Card title="Chăm sóc, khiếu nại">{d === null ? <Loading /> : d === false ? <Failed onRetry={tai} /> : <div className="kh-bd kh-stk">
    {d.moc ? <div className="kh-stk" style={{ gap: 9 }}><div><div className="kh-fx"><b>Hỏi thăm sau buổi {dmy(d.moc.date).slice(0, 5)}</b><span className="kh-mu kh-r">{khach.cskh_name ? `CSKH ${khach.cskh_name}` : 'Chưa giao CSKH'}</span></div><div className="kh-mu kh-sm">{d.moc.service}</div></div><MocHoiTham ds={d.moc.touches} /></div> : <span className="kh-mu">Chưa có buổi điều trị nào để hỏi thăm.</span>}
    {xem && <div className="hs-gh kh-stk" style={{ gap: 8 }}><div className="kh-fx"><b>Khiếu nại, góp ý</b><span className="kh-mu">{d.kn.length ? `${d.kn.length} phiếu` : 'chưa có'}</span>{can('complaints.create') && <button type="button" className="kh-lnk kh-r" onClick={onGhi}>Ghi khiếu nại</button>}</div>
      {kn.map(r => <div key={r.id}><div className="kh-fx"><button type="button" className="kh-lnk" onClick={() => setMo(r.id)}>{r.code}</button>{r.kind === 'khieu_nai' ? <Tag tone={MUC[r.level]?.[1]}>{r.level_name}</Tag> : <Tag>Góp ý</Tag>}<Tag tone={r.late ? 'rd' : TT[r.status]?.[1]} plain>{r.late ? conLai(r) : r.status_name}</Tag><span className="kh-mu kh-sm kh-r">{dmy(ngay(r.received_at))}</span></div><div className="kh-sm" style={{ overflowWrap: 'anywhere' }}>{r.content.slice(0, 160)}{r.content.length > 160 && '…'}</div></div>)}
      {d.kn.length > 3 && <button type="button" className="kh-lnk" onClick={() => setHet(!het)}>{het ? 'Thu gọn' : `Xem cả ${d.kn.length} phiếu`}</button>}</div>}
    {mo && <Phieu id={mo} onClose={() => { setMo(null); tai(); onChanged?.() }} />}
  </div>}</Card>
}
