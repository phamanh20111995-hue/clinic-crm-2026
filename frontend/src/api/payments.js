import api from './client'

// ===== Thu tiền cho hợp đồng (TM + CK + trả góp) =====
export const getContractPayments = (contractId) => api.get(`/api/contracts/${contractId}/payments/`)
export const createPayment       = (contractId, data) => api.post(`/api/contracts/${contractId}/payments/`, data)

// ===== Công nợ (HĐ còn dư nợ) =====
export const getCongNo = () => api.get('/api/contracts/cong-no/')

// ===== Trả góp =====
export const getInstallments           = (params) => api.get('/api/contracts/installments/', { params })
export const confirmInstallment        = (id, data) => api.post(`/api/contracts/installments/${id}/confirm/`, data)
export const confirmInstallmentsBatch  = (ids, actual_date) => api.post('/api/contracts/installments/confirm-batch/', { ids, actual_date })

// ===== Đối soát (KT/QL) =====
export const getPendingPayments = () => api.get('/api/contracts/payments/pending/')
export const verifyPayment      = (id, data) => api.post(`/api/contracts/payments/${id}/verify/`, data)

// ===== Khoản thu của Sale =====
export const getPaymentsMine = (params) => api.get('/api/contracts/payments/mine/', { params })
export const editPayment     = (id, data) => api.post(`/api/contracts/payments/${id}/edit/`, data)

// ===== Doanh thu chi tiết (quy theo người/vai trò/cơ sở/miền) =====
export const getDoanhThuChiTiet = (params) => api.get('/api/contracts/doanh-thu-chi-tiet/', { params })

// ===== Đối soát tiền về bank (thẻ VNPAY + trả góp) + két TM cuối ngày =====
export const getBankSettlement   = (params)   => api.get('/api/contracts/bank-settlement/', { params })
export const confirmCardSettled  = (id, data) => api.post(`/api/contracts/payments/${id}/card-settled/`, data)
export const getCashRecon        = (params)   => api.get('/api/contracts/cash-recon/', { params })
export const saveCashRecon       = (data)     => api.post('/api/contracts/cash-recon/', data)

// ===== Két từng cơ sở: chốt, mở lại, bàn giao ca, phiếu thu khác =====
const C = '/api/contracts/'
export const reopenCash    = (data)     => api.post(C + 'cash-recon/reopen/', data)
export const handoverCash  = (data)     => api.post(C + 'cash-handover/', data)
export const getCashDays   = (params)   => api.get(C + 'cash-days/', { params })
export const getCashLog    = (params)   => api.get(C + 'cash-log/', { params })
export const addCashEntry  = (data)     => api.post(C + 'cash-entry/', data)
export const voidCashEntry = (id, data) => api.post(C + `cash-entry/${id}/void/`, data)

// ===== Sao kê, công nợ, sổ thu =====
export const getBankTxns    = (params)   => api.get(C + 'bank-txns/', { params })
export const addBankTxn     = (data)     => api.post(C + 'bank-txns/', data)
export const resolveBankTxn = (id, data) => api.post(C + `bank-txns/${id}/resolve/`, data)
export const setDue         = (id, due_date) => api.post(C + `${id}/due/`, { due_date })
export const getDebtSummary = ()         => api.get(C + 'cong-no/summary/')
export const getReceipts    = (params)   => api.get(C + 'receipts/', { params })
export const getUnearned    = ()         => api.get(C + 'deposits/unearned/')

// ===== Thuế, hoá đơn =====
export const getRevenueBook  = (params)   => api.get(C + 'revenue-book/', { params })
export const getTaxGroups    = ()         => api.get(C + 'tax-groups/')
export const setTaxGroups    = (data)     => api.post(C + 'tax-groups/', data)
export const getInvoices     = (params)   => api.get(C + 'invoices/', { params })
export const saveInvoice     = (id, form) => api.post(C + `${id}/invoice/`, form, { headers: { 'Content-Type': 'multipart/form-data' } })
export const voidInvoice     = (id, data) => api.post(C + `invoices/${id}/void/`, data)
export const wantInvoice     = (id, data) => api.post(C + `${id}/invoice-want/`, data)
export const getMedicalFiles = (params)   => api.get(C + 'medical-files/', { params })
