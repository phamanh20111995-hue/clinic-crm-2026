import { useState } from 'react'
import DanhMucPage from './DanhMucPage'
import { Head } from './ui'

/** Một trang gom vài danh mục cùng nhóm. tabs: [[loại, tên]] */
export default function NhieuDanhMuc({ title, tabs }) {
  const [tab, setTab] = useState(tabs[0][0])
  return <>
    <Head title={title} />
    <div className="cd-tabs" role="tablist">{tabs.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>{l}</button>)}</div>
    <DanhMucPage key={tab} kind={tab} embedded />
  </>
}
