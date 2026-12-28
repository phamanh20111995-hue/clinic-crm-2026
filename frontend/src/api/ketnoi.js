import api from './client'

const B = '/api/integrations/connections'
export const getConnections = () => api.get(`${B}/`)
/** check {token} · save {token, accounts, times, back, since, expires_on} · run · pause · resume · off */
export const actConnection = (kind, action, data = {}) => api.post(`${B}/${kind}/${action}/`, data, { timeout: 120000 })
