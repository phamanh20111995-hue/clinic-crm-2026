import api from './client'

const K = '/api/inventory/'
// ===== Hàng hoá, nhà cung cấp =====
export const getProducts   = (params)   => api.get(K + 'products/', { params })
export const saveProduct   = (id, data) => (id ? api.patch(`${K}products/${id}/`, data) : api.post(K + 'products/', data))
export const deleteProduct = (id)       => api.post(`${K}products/${id}/delete/`)
export const getSuppliers  = (params)   => api.get(K + 'suppliers/', { params })
export const saveSupplier  = (id, data) => (id ? api.patch(`${K}suppliers/${id}/`, data) : api.post(K + 'suppliers/', data))
export const getSupplierDebt       = ()       => api.get(K + 'suppliers/debt/')
export const getStockEntries       = (params) => api.get(K + 'stock-entries/', { params })
export const getSupplierPayments   = (params) => api.get(K + 'supplier-payments/', { params })
export const createSupplierPayment = (data)   => api.post(K + 'supplier-payments/', data)

// ===== Tồn, phiếu, kiểm, sổ =====
export const getKhoCuaToi = ()       => api.get(K + 'me/')
export const getTon       = (params) => api.get(K + 'stock/', { params })
export const truyLo       = (params) => api.get(K + 'lots/', { params })
export const getSoKho     = (params) => api.get(K + 'movements/', { params })
export const getPhieu     = (params) => api.get(K + 'docs/', { params })
export const getMotPhieu  = (id)     => api.get(`${K}docs/${id}/`)
export const lapPhieu     = (data)   => api.post(K + 'docs/', data)
/** viec: approve | reject | withdraw | receive | undo | edit */
export const lamPhieu     = (id, viec, data = {}) => api.post(`${K}docs/${id}/${viec}/`, data)
export const kemFile      = (id, files) => { const f = new FormData(); [...files].forEach(x => f.append('files', x)); return api.post(`${K}docs/${id}/file/`, f, { headers: { 'Content-Type': 'multipart/form-data' } }) }
export const getKiem      = (params) => api.get(K + 'counts/', { params })
export const getMotKiem   = (id)     => api.get(`${K}counts/${id}/`)
export const taoKiem      = (data)   => api.post(K + 'counts/', data)
/** viec: line | send | approve | reject | withdraw */
export const lamKiem      = (id, viec, data = {}) => api.post(`${K}counts/${id}/${viec}/`, data)

// ===== Định mức, buổi thiếu vật tư, đề nghị mua =====
export const getDinhMuc = (params)    => api.get(K + 'norms/', { params })
export const luuDinhMuc = (id, lines) => api.put(`${K}norms/${id}/`, { lines })
export const getThieuVatTu = (params) => api.get(K + 'shorts/', { params })
export const xuLyThieu  = (id, data = {}) => api.post(`${K}shorts/${id}/`, data)
export const getDeNghiMua = (params)  => api.get(K + 'buy/', { params })
export const deNghiMua  = (data)      => api.post(K + 'buy/', data)
