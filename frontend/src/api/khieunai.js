import api from './client'

const K = '/api/complaints/'
export const getDsKN = params => api.get(K, { params })
export const getKN = id => api.get(`${K}${id}/`)
export const luuKN = (id, d) => (id ? api.put(`${K}${id}/`, d) : api.post(K, d))
/** Ô sửa tại chỗ trong phiếu: result, cause, remind, remind_text. */
export const suaKN = (id, d) => api.patch(`${K}${id}/`, d)
export const xoaKN = (id, reason) => api.delete(`${K}${id}/`, { data: { reason } })
/** viec: assign {user}, contacted, log {text}, ask-doctor {doctor}, opinion {verdict, opinion}, close, reopen, offer {...} */
export const lamKN = (id, viec, d = {}) => api.post(`${K}${id}/${viec}/`, d)
export const daLamLuuY = id => api.post(`${K}${id}/reminded/`)
export const anhKN = (id, file) => { const f = new FormData(); f.append('image', file); return api.post(`${K}${id}/photo/`, f, { headers: { 'Content-Type': 'multipart/form-data' } }) }
/** {} người phụ trách, bác sĩ. {customer}: buổi, gói, đơn của khách. {q}: tìm khách. */
export const chonKN = params => api.get(`${K}options/`, { params })
export const getChoYKien = () => api.get(`${K}waiting/`)
export const getThongKeKN = month => api.get(`${K}stats/`, { params: { month } })
export const getGiamDenBu = customer => api.get(`${K}discounts/`, { params: { customer } })
export const rutDenBu = id => api.post(`${K}offers/${id}/withdraw/`)
