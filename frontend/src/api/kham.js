import api from './client'
export const getKham      = (id) => api.get('/api/appointments/' + id + '/')
export const khamCheckin  = (id) => api.post('/api/appointments/' + id + '/checkin/')
export const khamEnqueue  = (id) => api.post('/api/appointments/' + id + '/enqueue/')
export const khamToTreat  = (id) => api.post('/api/appointments/' + id + '/to-treatment/')
export const khamCheckout = (id) => api.post('/api/appointments/' + id + '/checkout/')
