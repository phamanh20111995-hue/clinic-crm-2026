import api from './client'

// Tang
export const getFloors = (clinicId) => api.get('/api/rooms/floors/', { params: { clinic_id: clinicId } })
export const createFloor = (data) => api.post('/api/rooms/floors/', data)
export const updateFloor = (id, data) => api.patch(`/api/rooms/floors/${id}/`, data)

// Phong (quan ly - gom ca ngung)
export const getRoomsManage = (clinicId) => api.get('/api/rooms/manage/', { params: { clinic_id: clinicId } })
export const createRoom = (data) => api.post('/api/rooms/manage/', data)
export const updateRoom = (id, data) => api.patch(`/api/rooms/manage/${id}/`, data)

// May
export const getMachines = (clinicId) => api.get('/api/rooms/machines/', { params: { clinic_id: clinicId } })
export const createMachine = (data) => api.post('/api/rooms/machines/', data)
export const updateMachine = (id, data) => api.patch(`/api/rooms/machines/${id}/`, data)
