import api from './client'

const B = '/api/marketing'
export const getTeam = () => api.get(`${B}/team/`)
export const getTasks = (params) => api.get(`${B}/tasks/`, { params })
export const getTask = (id) => api.get(`${B}/tasks/${id}/`)
const multi = (data) => (data instanceof FormData ? { headers: { 'Content-Type': 'multipart/form-data' } } : undefined)
export const createTask = (data) => api.post(`${B}/tasks/`, data, multi(data))
export const updateTask = (id, data) => api.patch(`${B}/tasks/${id}/`, data)
/** Các bước, hạn, người làm, trùng việc. {type, medical} hoặc {task}, kèm {due, time, who, minutes, pin} */
export const previewSteps = (data) => api.post(`${B}/tasks/preview/`, data)
export const getRescue = (id, need) => api.get(`${B}/tasks/${id}/late/`, { params: { need } })
export const getStepTimes = (type) => api.get(`${B}/step-times/`, { params: { type } })
/** next, back, assign, due, plan, rescue, cancel, reopen, consent, fix, comment, sources, version (FormData khi có file) */
export const actTask = (id, action, data = {}) => api.post(`${B}/tasks/${id}/${action}/`, data, multi(data))
export const getRequests = (params) => api.get(`${B}/requests/`, { params })
export const updateRequest = (id, data) => api.patch(`${B}/requests/${id}/`, data)

export const getPrograms = (month) => api.get(`${B}/programs/`, { params: { month } })
export const getProgram = (id, month) => api.get(`${B}/programs/${id}/`, { params: { month } })
export const createProgram = (data) => api.post(`${B}/programs/`, data)
export const updateProgram = (id, data) => api.patch(`${B}/programs/${id}/`, data)
export const deleteProgram = (id) => api.delete(`${B}/programs/${id}/`)
/** Ô chọn chương trình trong form khách; khách nhắn lại; khách của chương trình (program: id | 'none'). */
export const getProgramChoices = () => api.get(`${B}/choices/`)
export const saveTouch = (data) => api.post(`${B}/touches/`, data)
export const getLeads = (month, program) => api.get(`${B}/leads/`, { params: { month, program } })
export const assignLeads = (items) => api.post(`${B}/leads/assign/`, { items })
export const getPlan = (month) => api.get(`${B}/plans/`, { params: { month } })
export const createPlan = (month) => api.post(`${B}/plans/`, { month })
export const savePlan = (id, data) => api.patch(`${B}/plans/${id}/`, data)
export const deletePlan = (id) => api.delete(`${B}/plans/${id}/`)
/** submit, pull, approve, back {note}, note {key, text} */
export const actPlan = (id, action, data = {}) => api.post(`${B}/plans/${id}/${action}/`, data)
export const getCosts = (month) => api.get(`${B}/costs/`, { params: { month } })
export const saveCosts = (month, cells) => api.put(`${B}/costs/`, { month, cells })
/** Tháng so với kế hoạch: Điều hành, Mục tiêu tháng, Phễu. */
export const getMonth = (month) => api.get(`${B}/month/`, { params: { month } })
export const closeMonth = (month) => api.post(`${B}/month/close/`, { month })
export const openMonth = (month, reason) => api.delete(`${B}/month/close/`, { data: { month, reason } })
export const getAdsReport = (params) => api.get(`${B}/ads-report/`, { params })
export const getMktExpenses = (month, clinic) => api.get(`${B}/expenses/`, { params: { month, clinic: clinic || undefined } })
export const getChannels = (month) => api.get(`${B}/channels/`, { params: { month } })
export const getCapacity = () => api.get(`${B}/capacity/`)
export const getShoots = (past) => api.get(`${B}/shoots/`, { params: past ? { past: 1 } : {} })
export const saveShoot = (id, data) => (id ? api.patch(`${B}/shoots/${id}/`, data) : api.post(`${B}/shoots/`, data))
export const checkShoot = (data) => api.post(`${B}/shoots/check/`, data)
export const cancelShoot = (id, reason) => api.delete(`${B}/shoots/${id}/`, { data: { reason } })

/* Kho tư liệu */
const form = (d) => (d instanceof FormData ? { headers: { 'Content-Type': 'multipart/form-data' } } : undefined)
/** Một trang tư liệu: {q, kind, service, place, loc, pick, page} */
export const getAssets = (params) => api.get(`${B}/assets/`, { params })
export const getAsset = (id) => api.get(`${B}/assets/${id}/`)
export const createAsset = (data) => api.post(`${B}/assets/`, data, multi(data))
export const updateAsset = (id, data) => api.patch(`${B}/assets/${id}/`, data)
export const deleteAsset = (id) => api.delete(`${B}/assets/${id}/`)
/** version (FormData), approve {no}, off, on */
export const actAsset = (id, action, data = {}) => api.post(`${B}/assets/${id}/${action}/`, data, multi(data))
export const getReplies = () => api.get(`${B}/replies/`)

/* Seeding */
export const getSeeding = (params) => api.get(`${B}/seeding/`, { params })
export const saveSeed = (id, data) => (id ? api.patch(`${B}/seeding/posts/${id}/`, data) : api.post(`${B}/seeding/posts/`, data))
export const deleteSeed = (id) => api.delete(`${B}/seeding/posts/${id}/`)
/** send, approve, back {note}, live {link, date}, result, end, gone {note}, reopen, expense {amount} */
export const actSeed = (id, action, data = {}) => api.post(`${B}/seeding/posts/${id}/${action}/`, data)
/** kind: groups | accounts */
export const saveSeedItem = (kind, id, data) => (id ? api.patch(`${B}/seeding/${kind}/${id}/`, data) : api.post(`${B}/seeding/${kind}/`, data))
export const deleteSeedItem = (kind, id) => api.delete(`${B}/seeding/${kind}/${id}/`)
export const getSeedBase = () => api.get(`${B}/seeding/base/`)
export const getSeedChats = (params) => api.get(`${B}/seeding/chats/`, { params })
export const saveSeedChat = (id, data) => (id ? api.patch(`${B}/seeding/chats/${id}/`, data) : api.post(`${B}/seeding/chats/`, data))
export const deleteSeedChat = (id) => api.delete(`${B}/seeding/chats/${id}/`)
/** reply, asked {at}, remind {at}, drop {reason}, reopen, assign {user}, ask {doctor, text} */
export const actSeedChat = (id, action, data = {}) => api.post(`${B}/seeding/chats/${id}/${action}/`, data)
export const checkSeedPhone = (phone) => api.get(`${B}/seeding/phone/`, { params: { phone } })
export const getSeedLeads = (params) => api.get(`${B}/seeding/leads/`, { params })
export const createSeedLead = (data) => api.post(`${B}/seeding/leads/`, data, multi(data))
export const getSeedReport = (month, by) => api.get(`${B}/seeding/report/`, { params: { month, by } })
export const getSeedAsks = () => api.get(`${B}/seeding/asks/`)
export const answerSeedAsk = (id, answer) => api.post(`${B}/seeding/asks/${id}/`, { answer })

/* Cộng tác viên */
export const getFreelancers = () => api.get(`${B}/freelancers/`)
export const saveFreelancer = (id, data) => (id ? api.patch(`${B}/freelancers/${id}/`, data) : api.post(`${B}/freelancers/`, data))
export const deleteFreelancer = (id) => api.delete(`${B}/freelancers/${id}/`)
export const saveHire = (id, data) => (id ? api.patch(`${B}/hires/${id}/`, data) : api.post(`${B}/hires/`, data))
/** sent {link}, redo {note}, accept {amount, note}, expense, cancel {note} */
export const actHire = (id, action, data = {}) => api.post(`${B}/hires/${id}/${action}/`, data)

/* Đo lường */
/** items: [{title, type, channels, due, time, stage, pillar}] */
export const createTasks = (program, items) => api.post(`${B}/tasks/batch/`, { program, items })
export const getAdCreatives = (program) => api.get(`${B}/ads/`, { params: { program } })
export const saveAdCreative = (id, data) => (id ? api.patch(`${B}/ads/${id}/`, data) : api.post(`${B}/ads/`, data))
export const deleteAdCreative = (id) => api.delete(`${B}/ads/${id}/`)
export const getPosts = (params) => api.get(`${B}/posts/`, { params })
export const getMedia = (params) => api.get(`${B}/media/`, { params })
export const getMeeting = (week) => api.get(`${B}/meeting/`, { params: { week: week || undefined } })
export const saveDecision = (id, data) => (id ? api.patch(`${B}/decisions/${id}/`, data) : api.post(`${B}/decisions/`, data))
export const deleteDecision = (id) => api.delete(`${B}/decisions/${id}/`)
export const saveLesson = (id, data) => (id ? api.patch(`${B}/lessons/${id}/`, data) : api.post(`${B}/lessons/`, data))
export const deleteLesson = (id) => api.delete(`${B}/lessons/${id}/`)

/* Chiến dịch trên nền tảng quảng cáo */
export const getCampaigns = (params) => api.get(`${B}/campaigns/`, { params })
/** program: id hoặc null (bỏ gom); skip: không tính */
export const assignCampaigns = (ids, program, skip) => api.post(`${B}/campaigns/assign/`, { ids, program, skip })
export const getNameRules = () => api.get(`${B}/campaigns/rules/`)
export const saveNameRule = (id, data) => (id ? api.patch(`${B}/campaigns/rules/${id}/`, data) : api.post(`${B}/campaigns/rules/`, data))
export const deleteNameRule = (id) => api.delete(`${B}/campaigns/rules/${id}/`)
/** FormData: file, platform, columns (JSON), save=1 mới ghi */
export const importAds = (data) => api.post(`${B}/campaigns/import/`, data, multi(data))
export const getImports = () => api.get(`${B}/campaigns/import/`)
export const undoImport = (id) => api.delete(`${B}/campaigns/import/${id}/`)

/* Số bài đăng, bảng riêng từng kênh */
/** FormData: file, channel, as_of, columns?, picks?, save=1 mới ghi */
export const importPosts = (data) => api.post(`${B}/posts/import/`, data, multi(data))
export const getPostImports = (channel) => api.get(`${B}/posts/import/`, { params: { channel } })
export const undoPostImport = (id) => api.delete(`${B}/posts/import/${id}/`)
/** id có thì sửa dòng, không có thì thêm {month, board, name | clinic | task, day, data} */
export const saveChannelRow = (code, id, data) => (id ? api.patch(`${B}/channels/rows/${id}/`, data) : api.post(`${B}/channels/${code}/rows/`, data))
export const deleteChannelRow = (id) => api.delete(`${B}/channels/rows/${id}/`)
export const stopWord = (code, name) => api.post(`${B}/channels/${code}/stop/`, { name })
export const saveFans = (code, month, n) => api.post(`${B}/channels/${code}/fans/`, { month, n })
export const importWords = (code, data) => api.post(`${B}/channels/${code}/words/`, data, multi(data))

/* Kho tư liệu nối Google Drive */

/** {ids, name, service, consent_until | consent_open} */
export const arrangeAssets = (data) => api.post(`${B}/assets/arrange/`, data)
export const pullDrive = () => api.post(`${B}/drive/pull/`)
export const createRequest = (data) => api.post(`${B}/requests/`, data)
export const getDriveKho = () => api.get(`${B}/drive/`)
/** key {key} · run · pause · resume · off */
export const actDriveKho = (action, data = {}) => api.post(`${B}/drive/${action}/`, data, { timeout: 120000 })
export const saveDriveMail = (id, data) => (id ? api.patch(`${B}/drive/mails/${id}/`, data, { timeout: 120000 }) : api.post(`${B}/drive/mails/`, data, { timeout: 120000 }))
export const deleteDriveMail = (id) => api.delete(`${B}/drive/mails/${id}/`)
export const saveDriveFolder = (id, data) => api.patch(`${B}/drive/folders/${id}/`, data)
