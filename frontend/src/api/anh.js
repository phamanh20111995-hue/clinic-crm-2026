import api from './client'

const B = '/api/photos', multi = { headers: { 'Content-Type': 'multipart/form-data' } }
const form = d => { const f = new FormData(); Object.entries(d).forEach(([k, v]) => v != null && v !== '' && f.append(k, v)); return f }
export const getAnh = (customer, appointment) => api.get(`${B}/`, { params: { customer, appointment } })
export const getThungRac = customer => api.get(`${B}/`, { params: { customer, trash: 1 } })
/** {file, customer, appointment, image_type, angle, zone, notes, source}. Không có customer thì vào Ảnh chưa gắn khách. */
export const taiAnh = (d, onProgress) => api.post(`${B}/`, form(d), { ...multi, onUploadProgress: onProgress })
export const suaAnh = (id, d) => api.patch(`${B}/${id}/`, d)
/** action: delete {reason}, restore, zone {zone}, assign {customer, appointment, image_type}, move {customer, appointment, reason} */
export const nhieuAnh = (ids, action, d = {}) => api.post(`${B}/bulk/`, { ids, action, ...d })
export const taiXuong = id => api.get(`${B}/${id}/download/`, { responseType: 'blob' })
export const getHomNay = date => api.get(`${B}/today/`, { params: { date } })
export const getChuaGan = () => api.get(`${B}/waiting/`)
export const getThieu = appointment => api.get(`${B}/need/${appointment}/`)
export const getBoGoc = () => api.get(`${B}/sets/`)
export const setBoGoc = (ids, set) => api.post(`${B}/sets/`, { ids, set })
export const taoMaChup = appointment => api.post(`${B}/link/`, { appointment })
export const getMaChup = ma => api.get(`${B}/link/${ma}/`)
export const guiAnhChup = (ma, d) => api.post(`${B}/link/${ma}/`, form(d), multi)
/** Khách ký ngay trên điện thoại lúc chụp. */
export const kyTrenMay = (ma, d) => api.post(`${B}/link/${ma}/consent/`, d)
export const getDongY = customer => api.get(`${B}/consent/${customer}/`)
export const kyDongY = (customer, d) => api.post(`${B}/consent/${customer}/`, d)
export const rutDongY = (customer, reason) => api.post(`${B}/consent/${customer}/revoke/`, { reason })
/** Kho ảnh của mọi khách đã mua liệu trình. */
export const getKhoKhach = params => api.get(`${B}/store/`, { params })
export const getAlbum = id => api.get(`${B}/store/${id}/`)
export const dungAnh = (ids, note) => api.post(`${B}/store/use/`, { ids, note })
/** action: check {key, link}, save {key, link, tb}, run, pause, resume, off */
export const getDriveKhach = () => api.get(`${B}/drive/`)
export const actDriveKhach = (action, d) => api.post(`${B}/drive/${action}/`, d)
export const getKhoAnh = () => api.get(`${B}/library/`)
export const xinAnh = d => api.post(`${B}/library/`, d)
export const xuLyXin = (id, action, d = {}) => api.post(`${B}/library/${id}/${action}/`, d)
