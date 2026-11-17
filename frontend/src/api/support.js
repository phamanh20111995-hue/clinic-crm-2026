import api from './client'

// Báo cáo sự cố / góp ý — gộp cả "liên hệ hỗ trợ"
export const createIssue = (data) => api.post('/api/support/issues/', data)
export const listIssues  = (params) => api.get('/api/support/issues/', { params })
export const updateIssue = (id, data) => api.patch(`/api/support/issues/${id}/`, data)
