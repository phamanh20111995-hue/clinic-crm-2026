import api from './client'

const B = '/api/inbox'
const form = d => { const f = new FormData(); Object.entries(d).forEach(([k, v]) => { if (k === 'images') v.forEach(x => f.append('images', x)); else if (v !== null && v !== undefined && v !== '') f.append(k, v) }); return f }
const MULTI = { headers: { 'Content-Type': 'multipart/form-data' } }

export const getInboxBase = () => api.get(`${B}/base/`)
export const getInbox = params => api.get(`${B}/`, { params })
export const getConversation = id => api.get(`${B}/${id}/`)
export const addConversation = d => api.post(`${B}/`, d)
export const saveConversation = (id, d) => api.patch(`${B}/${id}/`, d)
export const deleteConversation = id => api.delete(`${B}/${id}/`)
export const actConversation = (id, action, d = {}) => (d.images ? api.post(`${B}/${id}/${action}/`, form(d), MULTI) : api.post(`${B}/${id}/${action}/`, d))
export const findInboxCustomers = q => api.get(`${B}/customers/`, { params: { q } })
export const checkInboxPhone = phone => api.get(`${B}/phone/`, { params: { phone } })
export const createInboxLead = d => api.post(`${B}/leads/`, form(d), MULTI)
export const getInboxReport = params => api.get(`${B}/report/`, { params })
