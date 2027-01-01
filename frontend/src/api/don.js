import api from './client'

const A = '/api/attendance', N = '/api/marketing/asks/'
/** Mọi loại đơn gom một chỗ (máy chủ: apps/attendance/don.py). */
export const getMine = (params) => api.get('/api/don/mine/', { params })
export const getTodo = () => api.get('/api/don/todo/')
export const getDone = (params) => api.get('/api/don/done/', { params })
export const getDonCount = () => api.get('/api/don/count/')

export const getSchedule = (params) => api.get(`${A}/schedule/`, { params })
export const getHolidays = () => api.get(`${A}/holidays/`)
export const saveHoliday = (id, data) => (id ? api.put(`${A}/holidays/${id}/`, data) : api.post(`${A}/holidays/`, data))
export const deleteHoliday = (id) => api.delete(`${A}/holidays/${id}/`)
export const previewHoliday = (data) => api.post(`${A}/holidays/preview/`, data)
export const getClosed = (params) => api.get(`${A}/closed/`, { params })

export const saveLeave = (id, data) => (id ? api.post(`${A}/leaves/${id}/resubmit/`, data) : api.post(`${A}/leaves/`, data))
export const previewLeave = (params) => api.get(`${A}/leaves/preview/`, { params })
export const saveShifts = (data) => api.post(`${A}/shift-assignments/batch/`, data)
export const listActiveShifts = () => api.get(`${A}/shifts/`)

const form = (data, files) => { const f = new FormData(); f.append('data', JSON.stringify(data)); files.forEach((x, i) => f.append(`f${i}`, x)); return f }
const send = (method, url, data, files) => (files?.length ? api[method](url, form(data, files), { headers: { 'Content-Type': 'multipart/form-data' } }) : api[method](url, data))
export const saveAsk = (id, data, files) => (id ? send('put', `${N}${id}/`, data, files) : send('post', N, data, files))
export const askWorkers = (id) => api.get(`${N}${id}/`)
export const actAsk = (id, data) => api.post(`${N}${id}/`, data)

const E = '/api/contracts/expenses'
export const previewExpense = (params) => api.get(`${E}/preview/`, { params })

/** Duyệt, từ chối, rút. what: approve | reject | withdraw */
export const answer = (r, what, reason = '') => {
  if (r.type === 'expense') return what === 'withdraw' ? api.post(`${E}/${r.id}/delete/`, { reason: 'Người gửi rút' }) : api.post(`${E}/${r.id}/${what}/`, { reason })
  if (r.type === 'complaint') return api.post(`/api/complaints/offers/${r.id}/${what}/`, { reason })
  if (r.type === 'stock') return api.post(`/api/inventory/docs/${r.id}/${what}/`, { reason })
  if (r.type === 'ask') return actAsk(r.id, { action: what, reason })
  if (r.type === 'leave') return what === 'withdraw' ? api.post(`${A}/leaves/${r.id}/withdraw/`) : api.post(`${A}/leaves/${r.id}/approve/`, { action: what, reason })
  return api.post(r.type === 'cancel' ? `${A}/leave-cancels/${r.id}/` : `${A}/shift-assignments/batch/${r.id}/`, { action: what, reason })
}
export const askCancel = (id, reason) => api.post(`${A}/leaves/${id}/cancel/`, { reason })
