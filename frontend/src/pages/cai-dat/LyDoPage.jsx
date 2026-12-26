import { useState } from 'react'
import DanhMucPage from './DanhMucPage'
import useSettingsForm from './useSettingsForm'
import SaveBar from './SaveBar'
import { Head, Loading, LoadError, Switch } from './ui'

const TABS = [['huy', 'Huỷ lịch'], ['khong_den', 'Không đến'], ['chua_chot', 'Chưa chốt'], ['quy_dinh', 'Quy định']]
const RULES = [['end.require_huy', 'Bắt buộc có lý do khi huỷ lịch'], ['end.require_khong_den', 'Bắt buộc có lý do khi không đến'], ['end.require_chua_chot', 'Bắt buộc có lý do khi chưa chốt']]
const KEYS = RULES.map(r => r[0])

export default function LyDoPage({ onDirty }) {
  const [tab, setTab] = useState('huy')
  const f = useSettingsForm(KEYS, null, onDirty)
  return (
    <>
      <Head title="Lý do kết thúc lượt" />
      <div className="cd-tabs" role="tablist">
        {TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>{l}</button>)}
      </div>
      {tab !== 'quy_dinh' ? <DanhMucPage key={tab} kind={`end_${tab}`} embedded />
        : f.failed ? <LoadError onRetry={f.load} /> : !f.info ? <Loading /> : (
          <section className="cd-card">
            {RULES.map(([k, l]) => <div key={k} className="cd-row"><div><b>{l}</b><div className="cd-mut cd-sm">Chọn trong danh mục hoặc gõ tay đều được.</div></div><Switch label={l} checked={f.value(k)} disabled={f.busy} onChange={v => f.set(k, v)} /></div>)}
          </section>)}
      <SaveBar form={f} />
    </>
  )
}
