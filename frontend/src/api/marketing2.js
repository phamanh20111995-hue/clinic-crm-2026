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

export const getPrograms = (month) => api.get(`${B}/programs/`, { params: { month } })
export const getProgram = (id, month) => api.get(`${B}/programs/${id}/`, { params: { month } })
export const createProgram = (data) => api.post(`${B}/programs/`, data)
export const updateProgram = (id, data) => api.patch(`${B}/programs/${id}/`, data)
export const deleteProgram = (id) => api.delete(`${B}/programs/${id}/`)
/** Ô chọn chương trình trong form khách; khách nhắn lại; khách của chương trình (program: id | 'none'). */
export const getProgramChoices = () => api.get(`${B}/choices/`)
export const saveTouch = (data) => api.post(`${B}/touches/`, data)
export const getLeads = (month, program) => api.get(`${B}/leads/`, { params: { month, program } })
export const assignLeads = (items) => api.post(`${B}/leads/assign/`, { items })
export const getPlan = (month) => api.get(`${B}/plans/`, { params: { month } })
export const createPlan = (month) => api.post(`${B}/plans/`, { month })
export const savePlan = (id, data) => api.patch(`${B}/plans/${id}/`, data)
export const deletePlan = (id) => api.delete(`${B}/plans/${id}/`)
/** submit, pull, approve, back {note}, note {key, text} */
export const actPlan = (id, action, data = {}) => api.post(`${B}/plans/${id}/${action}/`, data)
export const getCosts = (month) => api.get(`${B}/costs/`, { params: { month } })
export const saveCosts = (month, cells) => api.put(`${B}/costs/`, { month, cells })
/** Tháng so với kế hoạch: Điều hành, Mục tiêu tháng, Phễu. */
export const getMonth = (month) => api.get(`${B}/month/`, { params: { month } })
export const closeMonth = (month) => api.post(`${B}/month/close/`, { month })
export const openMonth = (month, reason) => api.delete(`${B}/month/close/`, { data: { month, reason } })
export const getAdsReport = (params) => api.get(`${B}/ads-report/`, { params })
export const getMktExpenses = (month, clinic) => api.get(`${B}/expenses/`, { params: { month, clinic: clinic || undefined } })
