import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { IconPlus, IconSettings } from '@tabler/icons-react'
import { getSeedBase } from '../../api/marketing2'
import { useCan } from '../../store/configStore'
import { Body, Btn, Failed, Loading, Page } from '../../components/khung'
import Seeding from '../marketing/phanphoi/Seeding'
import BaoCao from './BaoCao'
import { SeedCtx } from './ctx'
import KhachCoSo from './KhachCoSo'
import KhachNhan, { ChatForm, LeadForm } from './KhachNhan'
import NhomNick from './NhomNick'

export default function SeedingPage() {
  const can = useCan(), navigate = useNavigate(), [params, setParams] = useSearchParams()
  const [base, setBase] = useState(null), [failed, setFailed] = useState(false), [stamp, setStamp] = useState(0), [form, setForm] = useState(null)
  const load = useCallback(() => getSeedBase().then(r => { setBase(r.data); setFailed(false) }).catch(() => setFailed(true)), [])
  useEffect(() => { load() }, [load, stamp])
  const refresh = useCallback(() => setStamp(n => n + 1), []), go = useCallback(tab => setParams({ tab }), [setParams])
  const ctx = useMemo(() => ({ base, stamp, refresh, go }), [base, stamp, refresh, go])
  const c = base?.counts ?? {}, tabs = [{ key: 'nhan', label: 'Khách nhắn', badge: c.chat }, { key: 'khach', label: 'Khách đã có số' }, { key: 'bai', label: 'Bài seeding', badge: c.review }, { key: 'nick', label: 'Nhóm, nick, trang' }, { key: 'bc', label: 'Báo cáo' }]
  const tab = tabs.some(t => t.key === params.get('tab')) ? params.get('tab') : 'nhan', noNick = base && !base.accounts.some(a => a.is_active)
  const actions = base && <>
    {can('settings.update', 'mkt.settings', 'seed.settings') && <Btn title="Mở đúng trang trong Cài đặt" onClick={() => navigate('/cai-dat?trang=seed-quy-dinh')}><IconSettings size={16} />Cài đặt</Btn>}
    {base.work && ['nhan', 'khach'].includes(tab) && !noNick && <Btn p={tab === 'khach'} onClick={() => setForm('khach')}><IconPlus size={16} />{tab === 'khach' ? 'Tạo khách' : 'Tạo khách có số ngay'}</Btn>}
    {base.work && tab === 'nhan' && !noNick && <Btn p onClick={() => setForm('nhan')}><IconPlus size={16} />Thêm khách nhắn</Btn>}
    {base.work && tab === 'bai' && <Btn p onClick={() => setForm('bai')}><IconPlus size={16} />Tạo bài seeding</Btn>}
  </>
  return (
    <Page title="Seeding" groups={[{ key: 'sd', label: 'Seeding', tabs }]} tab={tab} onTab={go} actions={actions}>
      {!base ? <Body>{failed ? <Failed onRetry={load} /> : <Loading />}</Body> : <SeedCtx.Provider value={ctx}>
        {tab === 'nhan' && <KhachNhan noNick={noNick} onNew={() => setForm('nhan')} />}
        {tab === 'khach' && <KhachCoSo />}
        {tab === 'bai' && <Seeding creating={form === 'bai'} setCreating={v => setForm(v ? 'bai' : null)} />}
        {tab === 'nick' && <NhomNick />}
        {tab === 'bc' && <BaoCao />}
        {form === 'nhan' && <ChatForm onClose={() => setForm(null)} />}
        {form === 'khach' && <LeadForm onClose={() => setForm(null)} />}
      </SeedCtx.Provider>}
    </Page>
  )
}
