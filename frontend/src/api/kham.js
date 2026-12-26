import api from './client'
export const getKham      = (id) => api.get('/api/appointments/' + id + '/')
export const khamCheckin  = (id) => api.post('/api/appointments/' + id + '/checkin/')
export const khamEnqueue  = (id, visitType) => api.post('/api/appointments/' + id + '/enqueue/', { visit_type: visitType })
export const khamSetStatus = (id, status) => api.patch('/api/appointments/' + id + '/', { status })
export const khamToTreat  = (id) => api.post('/api/appointments/' + id + '/to-treatment/')
export const khamCheckout = (id) => api.post('/api/appointments/' + id + '/checkout/')
