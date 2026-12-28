import api from './client'

const B = '/api/marketing'
export const getTeam = () => api.get(`${B}/team/`)
export const getTasks = (params) => api.get(`${B}/tasks/`, { params })
export const getTask = (id) => api.get(`${B}/tasks/${id}/`)
export const createTask = (data) => api.post(`${B}/tasks/`, data)
export const updateTask = (id, data) => api.patch(`${B}/tasks/${id}/`, data)
export const previewSteps = (params) => api.get(`${B}/tasks/preview/`, { params })
/** next, back, assign, due, cancel, reopen, consent, fix, comment, version (FormData khi có file) */
export const actTask = (id, action, data = {}) => api.post(`${B}/tasks/${id}/${action}/`, data, data instanceof FormData ? { headers: { 'Content-Type': 'multipart/form-data' } } : undefined)
export const getRequests = (params) => api.get(`${B}/requests/`, { params })
export const createRequest = (data) => api.post(`${B}/requests/`, data)
export const updateRequest = (id, data) => api.patch(`${B}/requests/${id}/`, data)
