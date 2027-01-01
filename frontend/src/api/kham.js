import api from './client'

const A = '/api/appointments/', K = id => `/api/customers/${id}/`
export const getBuoi = id => api.get(`${A}${id}/visit/`)
export const suaDong = (id, data) => api.patch(`${A}${id}/lines/`, data)
export const boDong = (id, service) => api.delete(`${A}${id}/lines/`, { params: { service } })
export const suaVatTu = (id, data) => api.patch(`${A}${id}/materials/`, data)
export const getMay = () => api.get(A + 'machines/')
export const getTienSu = id => api.get(K(id) + 'health/')
export const luuTienSu = (id, data) => api.patch(K(id) + 'health/', data)

const S = '/api/charts/'
export const getMauSoDo = () => api.get(S + 'catalog/')
export const getCacSoDo = khach => api.get(`${S}customer/${khach}/`)
export const taoSoDo = (khach, data) => api.post(`${S}customer/${khach}/`, data)
export const getLichSuVung = (khach, map, zone) => api.get(`${S}customer/${khach}/zone-history/`, { params: { map, zone } })
export const getSoDo = id => api.get(`${S}${id}/`)
export const luuSoDo = (id, data) => api.put(`${S}${id}/`, data)
export const getCaiSoDo = () => api.get(S + 'settings/')
export const luuCaiSoDo = data => api.patch(S + 'settings/', data)
