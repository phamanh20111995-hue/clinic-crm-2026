import api from './client'

const today = () => new Date().toISOString().slice(0, 10)

export const getTodayAppointments = (params) =>
  api.get('/api/appointments/today/', { params })

export const getAppointments = (params) =>
  api.get('/api/appointments/', { params })

// Lay lich theo KHOANG ngay (cho view Lich: Tuan/Thang)
export const getAppointmentsRange = (dateFrom, dateTo, params = {}) =>
  api.get('/api/appointments/', { params: { date_from: dateFrom, date_to: dateTo, ...params } })

export const checkinAppointment = (id) =>
  api.post(`/api/appointments/${id}/checkin/`)

export const assignRoom = (id, data) =>
  api.post(`/api/appointments/${id}/assign-room/`, data)

export const updateAppointment = (id, data) =>
  api.patch(`/api/appointments/${id}/`, data)

export const confirmTua = (id, data) =>
  api.post(`/api/appointments/${id}/confirm-tua/`, data)

export const createWalkIn = (data) =>
  api.post('/api/appointments/walkin/', data)

export const getRooms = (params) =>
  api.get('/api/rooms/', { params })

export const getMachines = (roomId) =>
  api.get('/api/rooms/machines/', { params: { room_id: roomId } })

export const getUsers = (params) =>
  api.get('/api/auth/users-lite/', { params })

export const getMktUsers = () =>
  api.get('/api/auth/users-lite/', { params: { role: 'MKT' } })

export const getTeleUsers = () =>
  api.get('/api/auth/users-lite/', { params: { role: 'TELE' } })

export const getAvailableStaff = (params) =>
  api.get('/api/appointments/available-staff/', { params }).catch(() => ({ data: [] }))

export const getAllUsers = (params) =>
  api.get('/api/auth/users-lite/', { params })

export const getServices = () =>
  api.get('/api/services/')

export const checkPhone = (phone) =>
  api.get('/api/customers/check-phone/', { params: { phone } })

// Walk-in: tim khach DA CO LIEU TRINH (khong gom lead Tele)
export const letanSearchCustomers = (q) =>
  api.get('/api/customers/letan-search/', { params: { q } })

// Context khi chon khach: lich hom nay (chong trung) + goi dang theo + luu y khieu nai
export const getBookingContext = (id) =>
  api.get(`/api/customers/${id}/booking-context/`)

// Tao khach moi day du (+ Khach moi)
export const createCustomer = (data) =>
  api.post('/api/customers/', data)

export const enqueueAppointment = (id, visitType) =>
  api.post(`/api/appointments/${id}/enqueue/`, { visit_type: visitType })

export const toTreatment = (id) =>
  api.post(`/api/appointments/${id}/to-treatment/`)

export const checkoutAppointment = (id, courseIds = []) =>
  api.post(`/api/appointments/${id}/checkout/`, { course_ids: courseIds })

export const assignSale = (id, saleId) =>
  api.post(`/api/appointments/${id}/assign-sale/`, { sale_id: saleId })

export const getCustomerCourses = (customerId) =>
  api.get(`/api/treatment-courses/`, { params: { customer: customerId } })

export const getSaleUsers = () =>
  api.get('/api/auth/users-lite/', { params: { role: 'SALE' } })

export const getDayNote = (date) =>
  api.get('/api/appointments/day-note/', { params: { date } })

export const saveDayNote = (date, data) =>
  api.put('/api/appointments/day-note/', { date, ...data })

// Tuy chon UI theo tai khoan (vd Bang le tan: cot hien/an + muc tu dong lam moi)
export const getUiPrefs = () =>
  api.get('/api/auth/ui-prefs/')

// partial merge (vd {letan_board: {cols: {chua_chot: true}, refresh_sec: 10}})
export const saveUiPrefs = (partial) =>
  api.patch('/api/auth/ui-prefs/', partial)

// Tao lich hen THUONG (ngay tuong lai, trang thai 'pending'/Da dat) — khong auto check-in nhu walk-in
export const createAppointment = (data) =>
  api.post('/api/appointments/', data)
