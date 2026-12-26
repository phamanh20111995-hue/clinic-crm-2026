import api from './client'
export const listConsents  = (cid, apptId) => api.get('/api/customers/' + cid + '/consents/', { params: apptId ? { appointment: apptId } : {} })
export const createConsent = (cid, data)   => api.post('/api/customers/' + cid + '/consents/', data)
export const getConsent    = (id)          => api.get('/api/customers/consents/' + id + '/')
export const saveConsent   = (id, data)    => api.patch('/api/customers/consents/' + id + '/', data)
export const signConsent   = (id, data)    => api.post('/api/customers/consents/' + id + '/sign/', data)
