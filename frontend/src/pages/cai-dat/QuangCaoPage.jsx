import { useState } from 'react'
import DanhMucPage from './DanhMucPage'
import QuyDinhPage from './QuyDinhPage'
import { QUANG_CAO } from './quyDinh'
import { Head } from './ui'
import { useCatalog } from '../../store/configStore'

const TABS = [['mkt_platform', 'Nền tảng quảng cáo'], ['quy-dinh', 'Hạn, khoá sửa, cảnh báo'], ['mkt_other_cost', 'Chi phí ngoài quảng cáo'], ['mkt_program_info', 'Mục thông tin chương trình']]

export default function QuangCaoPage({ onDirty }) {
  const [tab, setTab] = useState(TABS[0][0]), [dirty, setDirty] = useState(false), kinds = useCatalog('expense').filter(k => k.is_active)
  const bar = <div className="cd-tabs" role="tablist">{TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? 'on' : ''} disabled={dirty && tab !== k} onClick={() => setTab(k)}>{l}</button>)}</div>
  if (tab === 'quy-dinh') return <>{bar}<QuyDinhPage title="Nền tảng, kế hoạch, chi phí" blocks={QUANG_CAO(kinds)} onDirty={v => { setDirty(v); onDirty?.(v) }} /></>
  return <><Head title="Nền tảng, kế hoạch, chi phí" />{bar}<DanhMucPage key={tab} kind={tab} embedded /></>
}
