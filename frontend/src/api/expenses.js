import api from './client'

// ===== Đề xuất chi + duyệt nhiều tầng + sổ quỹ chi =====
export const getExpenses    = (params)   => api.get('/api/contracts/expenses/', { params })
export const createExpense  = (data)     => api.post('/api/contracts/expenses/', data)
export const uploadExpenseDoc = (form)   => api.post('/api/contracts/expenses/upload/', form, { headers: { 'Content-Type': 'multipart/form-data' } })
export const approveExpense = (id, data) => api.post(`/api/contracts/expenses/${id}/approve/`, data)
export const rejectExpense  = (id, data) => api.post(`/api/contracts/expenses/${id}/reject/`, data)
export const payExpense     = (id, data) => api.post(`/api/contracts/expenses/${id}/pay/`, data)
export const payPayout      = (payoutId, data) => api.post(`/api/contracts/expense-payouts/${payoutId}/pay/`, data)
export const editExpense    = (id, data) => api.post(`/api/contracts/expenses/${id}/edit/`, data)
export const deleteExpense  = (id, data) => api.post(`/api/contracts/expenses/${id}/delete/`, data)

// ===== Sổ quỹ tiền mặt (số dư đầu + thu − chi − nộp bank = tồn cuối) =====
export const getCashBook      = (params) => api.get('/api/contracts/cash-book/', { params })
export const getCashDeposits  = ()       => api.get('/api/contracts/cash-deposit/')
export const createCashDeposit = (data)  => api.post('/api/contracts/cash-deposit/', data)

