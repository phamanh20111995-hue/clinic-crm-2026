import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { IconPlus } from '@tabler/icons-react'
import { Btn, Page, Popup } from '../../components/khung'
import useAuthStore from '../../store/authStore'
import { useCan } from '../../store/configStore'
import useDonStore, { useDonCount } from '../../store/donStore'
import ChiModal from '../ketoan/modals/ChiModal'
import DonCuaToi from './don/DonCuaToi'
import { CaForm, NghiForm, NhoForm } from './don/Forms'
import Lich from './don/Lich'
import XuLy from './don/XuLy'

const OLD = { nghiphep: 'don', dexuat: 'don', yeucau: 'don', calam: 'lich', lichbophan: 'lich' }          // địa chỉ cũ
const FORM = { leave: NghiForm, shift: CaForm, ask: NhoForm }

export default function SchedulePage() {
  const me = useAuthStore(s => s.user?.id), [params, setParams] = useSearchParams(), can = useCan(), c = useDonCount(), [form, setForm] = useState(null), [stamp, setStamp] = useState(0)
  const work = c.can_approve || c.can_pay || c.can_take, want = OLD[params.get('tab')] ?? params.get('tab'), tab = ['lich', 'don', ...(work ? ['xuly'] : [])].includes(want) ? want : 'lich'
  const groups = [['lich', 'Lịch'], ['don', 'Đơn của tôi'], ...(work ? [['xuly', 'Chờ tôi xử lý', c.count]] : [])].map(([key, label, badge]) => ({ key, label, tabs: [{ key, label, badge }] }))
  const go = (key, more) => setParams({ tab: key, ...more }), done = () => { setStamp(s => s + 1); useDonStore.getState().reload() }
  const kinds = [['Nghỉ phép', 'leave'], ['Đăng ký ca', 'shift'], ['Đề xuất chi', 'expense'], can('mkt.request') && ['Nhờ bộ phận khác', 'ask']].filter(Boolean)
  const sent = () => { done(); if (tab !== 'don') go('don') }, F = form && FORM[form.type], copy = r => setForm({ type: r.type, row: { ...r, id: null, code: '', reject: '' } })
  return <Page title="Lịch & Đề xuất" groups={groups} tab={tab} onTab={go} actions={<Popup width={210} button={open => <Btn p onClick={open}><IconPlus size={16} />Tạo đơn</Btn>}>{close => kinds.map(([l, type]) => <button type="button" role="menuitem" key={type} onClick={() => { close(); setForm({ type }) }}>{l}</button>)}</Popup>}>
    {tab === 'lich' && <Lich stamp={stamp} onOpen={(key, person) => go(person === me || !work ? 'don' : 'xuly', { don: key })} />}
    {tab === 'don' && <DonCuaToi stamp={stamp} onEdit={r => setForm({ type: r.type, row: r })} onCopy={copy} onChanged={done} />}
    {tab === 'xuly' && <XuLy stamp={stamp} onChanged={() => useDonStore.getState().reload()} />}
    {F && <F row={form.row} onClose={() => setForm(null)} onDone={sent} />}
    {form?.type === 'expense' && <ChiModal editing={form.row?.id ? form.row.form : undefined} copy={form.row && !form.row.id ? form.row.form : undefined} onClose={() => setForm(null)} onDone={() => { setForm(null); sent() }} />}
  </Page>
}
