import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { IconPlus, IconSettings } from '@tabler/icons-react'
import { getInboxBase } from '../../api/trucpage'
import CustomerTable from '../../components/customers/CustomerTable'
import { Body, Btn, Failed, Loading, Page } from '../../components/khung'
import { useCan } from '../../store/configStore'
import BaoCao from './BaoCao'
import { ChatForm, LeadForm } from './Forms'
import HoiThoai from './HoiThoai'
import { TrucCtx } from './chung'
import './trucpage.css'

export default function TrucPage() {
  const can = useCan(), navigate = useNavigate(), [params, setParams] = useSearchParams()
  const [base, setBase] = useState(null), [failed, setFailed] = useState(false), [stamp, setStamp] = useState(0), [form, setForm] = useState(null), [count, setCount] = useState(0)
  const load = useCallback(() => getInboxBase().then(r => { setBase(r.data); setCount(r.data.count); setFailed(false) }).catch(() => setFailed(true)), [])
  useEffect(() => { load() }, [load])
  const refresh = useCallback(() => setStamp(n => n + 1), []), go = useCallback(p => setParams(p), [setParams])
  const ctx = useMemo(() => ({ base, stamp, refresh, go }), [base, stamp, refresh, go])
  const tabs = [{ key: 'hd', label: 'Hội thoại', badge: count }, can('customers.read') && { key: 'khach', label: 'Danh sách khách' }, { key: 'bc', label: 'Tốc độ, kết quả' }].filter(Boolean)
  const tab = tabs.some(t => t.key === params.get('tab')) ? params.get('tab') : 'hd'
  const actions = base && <>
    {can('settings.update', 'inbox.settings') && <Btn title="Mở đúng trang trong Cài đặt" onClick={() => navigate('/cai-dat?trang=truc-quy-dinh')}><IconSettings size={16} />Cài đặt</Btn>}
    {base.work && tab !== 'bc' && <Btn p={tab === 'khach'} onClick={() => setForm('khach')}><IconPlus size={16} />{tab === 'khach' ? 'Tạo khách' : 'Tạo khách có số ngay'}</Btn>}
    {base.work && tab === 'hd' && <Btn p onClick={() => setForm('nhan')}><IconPlus size={16} />Thêm khách nhắn</Btn>}
  </>
  return (
    <Page title="Trực page" groups={[{ key: 'tp', label: 'Trực page', tabs }]} tab={tab} onTab={k => go({ tab: k })} actions={actions}>
      {!base ? <Body>{failed ? <Failed onRetry={load} /> : <Loading />}</Body> : <TrucCtx.Provider value={ctx}>
        {tab === 'hd' && <HoiThoai onCount={setCount} onNew={() => setForm('nhan')} />}
        {tab === 'khach' && <div style={{ flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column', padding: '10px 16px 0' }}><CustomerTable baseParams={{}} reloadKey={stamp} hideMoneyColumns fromContext="truc" /></div>}
        {tab === 'bc' && <BaoCao />}
        {form === 'nhan' && <ChatForm onClose={() => setForm(null)} onSaved={c => go({ hd: String(c.id) })} />}
        {form === 'khach' && <LeadForm onClose={() => setForm(null)} />}
      </TrucCtx.Provider>}
    </Page>
  )
}
