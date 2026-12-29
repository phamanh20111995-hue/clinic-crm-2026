import api from './client'

const A = '/api/appointments/'
export const getLich = params => api.get(A + 'today/', { params })
export const getSoLich = params => api.get(A + 'counts/', { params })
export const timKhach = q => api.get(A + 'customers/', { params: { q } })
export const getKhachDat = id => api.get(`${A}customer/${id}/`)
export const xetLich = data => api.post(A + 'check/', data)
export const gioTrong = data => api.post(A + 'slots/', data)
export const datLich = data => api.post(A + 'book/', data)
export const suaLich = (id, data) => api.patch(`${A}${id}/`, data)
export const khachDen = id => api.post(`${A}${id}/checkin/`, { queue: true })
export const sangDieuTri = id => api.post(`${A}${id}/to-treatment/`)
export const khachVe = (id, data) => api.post(`${A}${id}/checkout/`, data)
export const ganSale = (id, sale_id) => api.post(`${A}${id}/assign-sale/`, { sale_id })
export const suaDichVu = (id, data) => api.patch(`/api/services/${id}/booking/`, data)
