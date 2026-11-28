import axios from 'axios'
import api from './client'
const base = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'
// CÔNG KHAI (không auth):
export const getIntake    = (token)       => axios.get(base + '/api/intake/' + token + '/')
export const submitIntake = (token, data) => axios.post(base + '/api/intake/' + token + '/', data)
// CÓ auth:
export const createIntake    = (customerId, language = 'vi') => api.post('/api/customers/' + customerId + '/intake/', { language })
export const listIntake      = (customerId)                  => api.get('/api/customers/' + customerId + '/intake/')
export const getIntakeDetail = (id)                          => api.get('/api/customers/intake-form/' + id + '/')
