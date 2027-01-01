import api from './client'

const C = '/api/calls/'
export const getViec = (dept, nguoi) => api.get(C + 'viec/', { params: { dept, nguoi: nguoi || undefined } })
export const getNguoi = dept => api.get(C + 'nguoi/', { params: { dept } })
export const getKhachGoi = (id, dept) => api.get(`${C}khach/${id}/`, { params: { dept } })
export const ghiGoi = data => api.post(C, data)
export const getLichSuGoi = params => api.get(C, { params })
export const giaoKhach = data => api.post(C + 'giao/', data)
export const nhacGoi = () => api.get(C + 'nhac/')
export const xinHoanSo = form => api.post(C + 'return-request/', form, { headers: { 'Content-Type': 'multipart/form-data' } })
export const getHoanSo = params => api.get(C + 'return-requests/', { params })
export const duyetHoanSo = (id, data) => api.post(`${C}return-request/${id}/approve/`, data)
