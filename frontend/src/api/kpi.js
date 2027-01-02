import api from './client'
const get = (url, params) => api.get(`/api/kpi/${url}`, { params }).then(r => r.data)
export const getHome = clinic => get('home/', { clinic: clinic || 'all' })
export const getReportBase = () => get('base/')
export const getReport = (tab, params) => get(`report/${tab}/`, params)
export const getPerson = (dept, id, params) => get(`person/${dept}/${id}/`, params)
export const getRows = (key, params) => get(`rows/${key}/`, params)
export const getGoals = params => get('goals/', params)
export const saveGoals = body => api.post('/api/kpi/goals/', body).then(r => r.data)
