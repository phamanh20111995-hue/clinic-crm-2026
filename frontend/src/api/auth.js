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
