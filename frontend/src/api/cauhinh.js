import api from './client'

const B = '/api/cauhinh'
export const getBootstrap = () => api.get(`${B}/bootstrap/`)
export const getSettings = (clinic) => api.get(`${B}/settings/`, { params: { clinic: clinic ?? '' } })
export const saveSettings = (values, clinic = null) => api.patch(`${B}/settings/`, { clinic, values })
export const getCodes = () => api.get(`${B}/codes/`)

export const getCatalog = (kind) => api.get(`${B}/catalog/${kind}/`)
export const createCatalogItem = (kind, data) => api.post(`${B}/catalog/${kind}/`, data)
export const updateCatalogItem = (kind, id, data) => api.patch(`${B}/catalog/${kind}/${id}/`, data)
export const deleteCatalogItem = (kind, id) => api.delete(`${B}/catalog/${kind}/${id}/`)

export const getCareRules = () => api.get(`${B}/care-rules/`)
export const saveCareRule = (data) => api.put(`${B}/care-rules/`, data)
export const deleteCareRule = (service) => api.delete(`${B}/care-rules/`, { params: { service } })

export const getRolePerms = () => api.get('/api/quyen/roles/')
export const saveRolePerms = (role, perms) => api.put(`/api/quyen/roles/${role}/`, { perms })
export const resetRolePerms = (role) => api.delete(`/api/quyen/roles/${role}/`)

export const createRole = (data) => api.post('/api/quyen/custom/', data)
export const renameRole = (role, name) => api.patch(`/api/quyen/custom/${role}/`, { name })
export const deleteRole = (role) => api.delete(`/api/quyen/custom/${role}/`)

export const getEvents = () => api.get(`${B}/events/`)

export const getFlows = () => api.get('/api/duyet/flows/')
export const saveFlow = (code, data) => api.put(`/api/duyet/flows/${code}/`, data)
export const previewFlow = (params) => api.get('/api/duyet/preview/', { params })

export const getSalaryRules = ({ salary, dependents }) => api.get('/api/salary/rules/', { params: { salary, dependents } })

export const getAuditLog = (params) => api.get('/api/audit/', { params })

export const getUsersLite = () => api.get('/api/auth/users-lite/')
