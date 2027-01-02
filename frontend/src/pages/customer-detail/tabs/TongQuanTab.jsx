/* Tổng quan hồ sơ khách: lịch hẹn, gói còn buổi, ghi chú gần nhất, phiếu tự khai, liên hệ, người phụ trách. */
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getCustomerAppts } from '../../../api/customerDetail'
import IntakeQRCard from '../../../components/customer/IntakeQRCard'
import { Btn, Card, Loading, Pick } from '../../../components/khung'
import { dmy, today } from '../../../utils/timeRange'
import { TTTag, gio, maTT, ngay } from '../../lich/chung'
import { DongGhi } from '../../kham/GhiChu'
import GoiCon from '../../kham/GoiCon'
import ChamSoc from './ChamSoc'

const LOC = { all: ['Tất cả', () => true], toi: ['Sắp tới, hôm nay', a => a.status !== 'cancelled' && ngay(a.scheduled_at) >= today()], qua: ['Đã qua', a => a.status !== 'cancelled' && ngay(a.scheduled_at) < today()], huy: ['Huỷ, không đến', a => a.status === 'cancelled'] }
export default function TongQuanTab({ khach, goi, sdt, ghi, sang, stamp, onGhiKN, onChanged }) {
  const nav = useNavigate(), [lich, setLich] = useState(null), [loc, setLoc] = useState('all'), [them, setThem] = useState(10), [trong, setTrong] = useState(false), c = khach
  useEffect(() => { let on = true; getCustomerAppts(c.id).then(r => on && setLich(r.data?.results ?? r.data ?? [])).catch(() => on && setLich(o => o || false)); return () => { on = false } }, [c.id, stamp])
  const l = (lich || []).filter(LOC[loc][1]).sort((a, b) => b.scheduled_at.localeCompare(a.scheduled_at)), den = (lich || []).filter(a => !['pending', 'cancelled'].includes(a.status)).length, vang = (lich || []).filter(a => maTT(a) === 'khong_den').length
  const diaChi = [c.so_nha, c.duong, c.phuong_xa, c.province].filter(Boolean).join(', ') || c.address
  const LH = [...(sdt ? [['Điện thoại', c.phone], ['Email', c.email]] : []), ['Ngày sinh', c.dob && dmy(c.dob)], ['Giới tính', { M: 'Nam', F: 'Nữ' }[c.gender]], ['Địa chỉ', diaChi], ['Nguồn', c.source_display], ['Chương trình', c.program_name], ['Đến từ', c.origin?.name], ['Nhắn lại', c.touches?.length > 0 && `${c.touches.length} lần, gần nhất ${dmy(ngay(c.touches[0].at))}${c.touches[0].program ? `, hỏi ${c.touches[0].program}` : ''}`], ['Ghi chú', c.notes]]
  const CT = [['Số CCCD, hộ chiếu', c.so_giay_to], ['Quốc tịch', c.quoc_tich], ['Dân tộc', c.dan_toc], ['Nghề nghiệp', c.nghe_nghiep], ['Nơi làm việc', c.noi_lam_viec], ['Dịch vụ quan tâm', c.services_interest_names?.join(', ')]], PT = [['Sale', c.sale_name], ['Tele', c.tele_name], ['CSKH', c.cskh_name], ['Ads', c.ads_name], ['BS gần nhất', c.last_bs_name], ['KTV gần nhất', c.last_ktv_name]]
  const bang = r => r.map(([k, v]) => (v || trong) && <div key={k} className="hs-ir"><span>{k}</span><b className={v ? '' : 'kh-mu'}>{v || '—'}</b></div>), rong = [...LH, ...CT, ...PT].filter(x => !x[1]).length
  return <div className="hs-hq">
    <div className="kh-stk"><Card title="Lịch hẹn" extra={<span className="kh-r"><Pick label="Lọc lịch" value={loc} onChange={x => { setLoc(x); setThem(10) }} options={Object.entries(LOC).map(([k, [t, fn]]) => [k, `${t} ${(lich || []).filter(fn).length}`])} /></span>}>
      {lich === null ? <Loading /> : lich === false ? <div className="kh-bd kh-mu">Không tải được lịch hẹn, bấm Tải lại ở trên.</div> : <>{l.slice(0, them).map(a => <button type="button" key={a.id} className={`hs-lr${ngay(a.scheduled_at) === today() ? ' nay' : ''}`} onClick={() => nav(`/kham/${a.id}`)}><span className="hs-ng"><b>{dmy(ngay(a.scheduled_at)).slice(0, 5)}</b><small>{gio(a.scheduled_at)}</small></span><span className="hs-nd"><span className="kh-fx"><b>{a.service_names?.join(', ') || a.service_name || a.visit_type_display}</b><TTTag a={a} /></span><span className="kh-mu kh-sm">{[a.visit_type_display, ngay(a.scheduled_at).slice(0, 4) !== today().slice(0, 4) && ngay(a.scheduled_at).slice(0, 4), a.doctor_name, a.bs_dieu_tri_name, a.ktv_name].filter(Boolean).join(', ')}</span>{a.notes && <span className="kh-sm">{a.notes}</span>}</span></button>)}
        {!l.length && <div className="kh-bd kh-mu">Không có lịch nào.</div>}<div className="kh-bd kh-fx kh-sm kh-mu" style={{ borderTop: '1px solid var(--ln2)' }}>{l.length > them ? <button type="button" className="kh-lnk" onClick={() => setThem(them + 20)}>Xem thêm {l.length - them} lịch</button> : `${l.length}/${lich.length} lịch`}<span className="kh-r">Đến {den} lần, không đến {vang}{den + vang > 0 && ` (${Math.round(vang / (den + vang) * 100)}%)`}</span></div></>}</Card></div>
    <div className="kh-stk"><Card title="Gói còn buổi" extra={<button type="button" className="kh-lnk kh-r" onClick={() => sang('goi')}>Xem tất cả</button>}><div className="kh-bd kh-stk">{goi === null ? <Loading /> : <GoiCon ds={(goi || []).filter(g => g.contract_status !== 'cancelled').map(g => ({ id: g.id, name: g.service_name, left: Number(g.con_lai), total: Number(g.so_buoi), contract: g.contract_no, usable: g.usable, until: g.expires_on, months: g.valid_months }))} />}</div></Card>
      <ChamSoc khach={c} stamp={stamp} onGhi={onGhiKN} onChanged={onChanged} />
      <Card title="Ghi chú gần nhất" extra={<button type="button" className="kh-lnk kh-r" onClick={() => sang('tuongtac')}>Xem, ghi thêm</button>}><div className="kh-bd kh-stk">{ghi ? ghi.slice(0, 3).map(g => <DongGhi key={g.id} g={g} kenh />) : <Loading />}{ghi && !ghi.length && <span className="kh-mu">Chưa có ghi chú.</span>}</div></Card>
      <IntakeQRCard customerId={c.id} onView={() => sang('tiensu')} /></div>
    <div className="kh-stk"><Card title="Liên hệ"><div className="kh-bd">{bang(LH)}</div></Card><Card title="Thông tin thêm"><div className="kh-bd">{bang(CT)}{!CT.some(x => x[1]) && !trong && <span className="kh-mu">Chưa có thông tin. </span>}</div></Card><Card title="Người phụ trách"><div className="kh-bd">{bang(PT)}{!PT.some(x => x[1]) && !trong && <span className="kh-mu">Chưa có ai. </span>}</div></Card>
      {rong > 0 && <div><Btn s onClick={() => setTrong(!trong)}>{trong ? 'Ẩn ô trống' : `Hiện ${rong} ô trống`}</Btn></div>}</div></div>
}
