/* Hạn dùng của gói: chữ và màu dùng chung cho hồ sơ khách, buổi khám, đặt lịch. c: {expires_on | until, valid_months, con} */
import { dmy, today } from '../../utils/timeRange'
import { useSetting } from '../../store/configStore'

export const conNgay = d => Math.round((new Date(`${d}T00:00`) - new Date(`${today()}T00:00`)) / 864e5)
/** '' còn lâu, 'sap' sắp hết hạn, 'het' đã hết hạn */
export const useHan = () => { const bao = useSetting('pack.warn', 30); return d => { if (!d) return ''; const n = conNgay(d); return n < 0 ? 'het' : n <= bao ? 'sap' : '' } }
export const MAU = { het: 'kh-bad', sap: 'kh-warn', '': '' }
/** Một dòng chữ: "Dùng tới 05/10/2027", "Hết hạn 20/01/2027, còn 18 ngày", "Đã hết hạn 15/12/2026" */
export const chuHan = (d, tt, thang) => (!d ? (thang ? `Dùng ${thang} tháng từ buổi đầu` : 'Không hết hạn') : tt === 'het' ? `Đã hết hạn ${dmy(d)}` : tt === 'sap' ? `Hết hạn ${dmy(d)}, ${conNgay(d) ? `còn ${conNgay(d)} ngày` : 'hôm nay'}` : `Dùng tới ${dmy(d)}`)
