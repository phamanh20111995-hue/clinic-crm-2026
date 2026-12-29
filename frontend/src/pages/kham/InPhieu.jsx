/* In phiếu buổi khám, phiếu hẹn, hướng dẫn chăm sóc, báo giá: dựng trong khung ẩn rồi mở hộp in của trình duyệt. */
import { useState } from 'react'
import { Check, Modal, Pick } from '../../components/khung'
import { dmy } from '../../utils/timeRange'
import { gio, ngay, vnd } from '../lich/chung'

const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
/** Khổ giấy, nhớ theo từng máy tính vì mỗi quầy một máy in. */
export const KHO = { a4: ['A4', 'A4', '14mm'], a5: ['A5', 'A5', '10mm'], a5n: ['A5 ngang', 'A5 landscape', '10mm'], a6: ['A6', 'A6', '7mm'], k80: ['Giấy cuộn 80 mm', '80mm 220mm', '3mm'], k58: ['Giấy cuộn 58 mm', '58mm 220mm', '2mm'] }
const cuon = k => k[0] === 'k'
export const khoDaChon = () => { try { const k = localStorage.getItem('kho_giay'); return k in KHO ? k : 'a5' } catch { return 'a5' } }
const nhoKho = k => { try { localStorage.setItem('kho_giay', k) } catch { /* trình duyệt chặn lưu thì thôi */ } }
const khoCSS = k => `@page{size:${KHO[k][1]};margin:${KHO[k][2]}}${cuon(k) || k === 'a6' ? 'body{font-size:11px!important}h1{font-size:14px!important}td,th{padding:3px!important}.k{display:block!important}.k div{margin-top:26px}' : ''}`
const CSS = `*{box-sizing:border-box}body{font:13px/1.55 "Be Vietnam Pro",Arial,sans-serif;color:#111;margin:0}section{break-after:page}section:last-child{break-after:auto}h1{font-size:18px;text-align:center;margin:10px 0 2px}.p{text-align:center;margin-bottom:12px}table{width:100%;border-collapse:collapse;margin:8px 0}td,th{border:1px solid #999;padding:5px 7px;text-align:left;vertical-align:top}.n{text-align:right;white-space:nowrap}h2{font-size:14px;margin:12px 0 4px}.k{display:flex;justify-content:space-around;margin-top:22px;text-align:center}pre{font:inherit;white-space:pre-wrap;margin:0}.to{font-size:20px;font-weight:700;text-align:center;margin:14px 0}`
export function inGiay(ten, than, kho = khoDaChon()) {
  document.getElementById('in-phieu')?.remove()
  const f = document.createElement('iframe'); f.id = 'in-phieu'; f.title = ten; f.style.cssText = 'position:fixed;width:0;height:0;border:0;right:0;bottom:0'
  f.onload = () => { f.contentWindow.focus(); f.contentWindow.print() }
  f.srcdoc = `<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>${esc(ten)}</title><style>${CSS}${khoCSS(kho)}</style></head><body>${than}</body></html>`
  document.body.append(f)
}
const dau = (noi, t, p) => `<b>${esc(noi)}</b><h1>${esc(t)}</h1><div class="p">${esc(p)}</div>`
export const inBaoGia = ({ khach, ngay: d, kh }) => inGiay('Báo giá', `<section>${dau('', 'Báo giá theo kế hoạch điều trị', `Khách: ${khach}, ngày ${dmy(d)}`)}<table><tr><th>Dịch vụ</th><th>Vùng</th><th class="n">Đơn giá</th><th class="n">Số lần</th><th class="n">Một buổi</th></tr>${kh.map(k => `<tr><td>${esc(k.name)}</td><td>${esc(k.vung.join(', '))}</td><td class="n">${k.gia ? vnd(k.gia) : 'Liên hệ'}</td><td class="n">${k.lan}</td><td class="n">${k.gia ? vnd(k.tien) : ''}</td></tr>`).join('')}<tr><th colspan="4">Tạm tính một buổi</th><th class="n">${vnd(kh.reduce((a, k) => a + k.tien, 0))}</th></tr></table><div>Giá tạm tính tại ngày in, chưa gồm ưu đãi. Giá chính thức theo đơn hàng.</div></section>`, cuon(khoDaChon()) ? 'a5' : khoDaChon())      // bảng 5 cột không vừa giấy cuộn

/** v: dữ liệu Buổi khám. ghi: ghi chú điều trị của buổi này. */
export function InPhieu({ v, ghi, onClose }) {
  const [c, setC] = useState({ kham: true, hen: false, cs: false }), [kho, setKho] = useState(khoDaChon), lam = v.lines.filter(x => x.done || v.status !== 'done'), cs = lam.filter(x => x.aftercare)
  const LOAI = [['kham', 'Phiếu buổi khám', 'Dịch vụ, người làm, thông số, dặn dò', true], ['hen', 'Phiếu hẹn buổi sau', v.next ? `${gio(v.next.at)} ngày ${dmy(ngay(v.next.at))}` : 'Khách chưa có lịch hẹn sau', !!v.next], ['cs', 'Hướng dẫn chăm sóc tại nhà', cs.length ? cs.map(x => x.name).join(', ') : 'Chưa soạn cho dịch vụ này. Soạn ở Cài đặt, mục Buổi khám, tiền sử, sơ đồ.', cs.length > 0]]
  const kh = `Khách: ${v.customer_name}${v.dob ? `, sinh ${dmy(v.dob)}` : ''}`, noi = v.clinic_name || ''
  const lamIn = async () => inGiay(`${v.code} ${v.customer_name}`, [
    c.kham && `<section>${dau(noi, 'Phiếu buổi khám', `${v.code}, ${gio(v.scheduled_at)} ngày ${dmy(ngay(v.scheduled_at))}`)}<div>${esc(kh)}</div>${v.alerts.length ? `<div><b>Lưu ý y tế:</b> ${esc(v.alerts.join(', '))}</div>` : ''}<table><tr><th>Dịch vụ</th><th>Người làm</th><th>Thông số</th></tr>${lam.map(x => `<tr><td>${esc(x.name)}</td><td>${esc(x.worker_name)}</td><td>${Object.entries(x.params).map(([a, b]) => `${esc(a)}: ${esc(b)}`).join('<br>')}</td></tr>`).join('')}</table>${ghi.length ? `<h2>Ghi chú của bác sĩ</h2>${ghi.map(g => `<div>${esc(g.content)}</div>`).join('')}` : ''}<div class="k"><div>Người làm</div><div>Khách hàng</div></div></section>`,
    c.hen && v.next && `<section>${dau(noi, 'Phiếu hẹn', kh)}<div class="to">${gio(v.next.at)} ngày ${dmy(ngay(v.next.at))}</div><div>Vui lòng đến trước giờ hẹn 10 phút. Cần đổi giờ, gọi giúp phòng khám trước.</div></section>`,
    c.cs && cs.length && `<section>${dau(noi, 'Hướng dẫn chăm sóc tại nhà', kh)}${cs.map(x => `<h2>${esc(x.name)}</h2><pre>${esc(x.aftercare)}</pre>`).join('')}</section>`,
  ].filter(Boolean).join(''), kho)
  return <Modal title="In phiếu" width={520} submitText="In" ready={LOAI.some(([k, , , ok]) => ok && c[k])} onClose={onClose} onSubmit={lamIn}>
    <div className="kh-f">{LOAI.map(([k, t, p, ok]) => <div key={k} className="hs-ck2"><Check checked={ok && c[k]} disabled={!ok} onChange={x => setC({ ...c, [k]: x })}><b>{t}</b><br /><span className="kh-mu">{p}</span></Check></div>)}</div>
    <div className="kh-fx"><span>Khổ giấy</span><Pick label="Khổ giấy" value={kho} onChange={k => { setKho(k); nhoKho(k) }} options={Object.entries(KHO).map(([k, [t]]) => [k, t])} /><span className="kh-mu kh-sm">Nhớ cho máy tính này</span></div></Modal>
}
