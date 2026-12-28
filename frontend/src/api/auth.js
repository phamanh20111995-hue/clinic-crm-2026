import api from './client'

export const login = (email, password) =>
  api.post('/api/auth/login/', { email, password })

export const logout = () =>
  api.post('/api/auth/logout/', { refresh: localStorage.getItem('refresh_token') })

export const getMe = () => api.get('/api/auth/me/')

export const updateMe = (data) => api.patch('/api/auth/me/', data)

export const changePassword = (data) => api.post('/api/auth/change-password/', data)

// Mã khóa màn hình (PIN) — tách biệt mật khẩu đăng nhập
export const getLockPinStatus = () => api.get('/api/auth/lock-pin/')
export const setLockPin = (data) => api.post('/api/auth/lock-pin/', data)       // {pin, current_pin?, account_password?}
export const verifyLockPin = (pin) => api.post('/api/auth/lock-pin/verify/', { pin })

// Quan ly nguoi dung + phan quyen co so (Dot 4)
export const getUsers = (params) => api.get('/api/auth/users/', { params })
export const createUser = (data) => api.post('/api/auth/users/', data)
export const createUsers = (rows) => api.post('/api/auth/users/bulk/', { rows })
export const deleteUser = (id) => api.delete(`/api/auth/users/${id}/`)
export const getUserLink = (id) => api.get(`/api/auth/users/${id}/link/`)
export const newUserLink = (id) => api.post(`/api/auth/users/${id}/link/`)
export const giveSlot = (id, data) => api.post(`/api/auth/users/${id}/give/`, data)
export const getUserLog = (id) => api.get(`/api/auth/users/${id}/log/`)
export const getHoldings = (id) => api.get(`/api/auth/users/${id}/holdings/`)
export const lockUser = (id, moves) => api.post(`/api/auth/users/${id}/lock/`, { moves })
export const unlockUser = (id) => api.post(`/api/auth/users/${id}/unlock/`)
export const getMailbox = () => api.get('/api/auth/email/')
export const testMailbox = () => api.post('/api/auth/email/')

// Công khai, chưa đăng nhập cũng gọi được
export const checkLink = (token) => api.post('/api/auth/link/check/', { token })
export const acceptLink = (token, password) => api.post('/api/auth/link/accept/', { token, password })
export const askCode = (login) => api.post('/api/auth/forgot/', { login })
export const checkCode = (login, code) => api.post('/api/auth/forgot/check/', { login, code })
export const updateUser = (id, data) => api.patch(`/api/auth/users/${id}/`, data)
export const getRoles = () => api.get('/api/auth/roles/')
