import { useState, useMemo, useCallback, useRef } from 'react'
import { useSearchParams } from 'react-router-dom'
import { IconChevronRight, IconLayoutGrid, IconSearch } from '@tabler/icons-react'
import AppLayout from '../../components/layout/AppLayout'
import useAuthStore from '../../store/authStore'
import { getUserRole } from '../../utils/rolesV2'
import { GROUPS, ALL_PAGES } from './trang'
import { Dialog, Head } from './ui'
import CoSoTab from './CoSoTab'
import PhanQuyenTab from './PhanQuyenTab'
import DanhMucPage from './DanhMucPage'
import QuyDinhPage from './QuyDinhPage'
import LyDoPage from './LyDoPage'
import DanhMaPage from './DanhMaPage'
import ChamSocPage from './ChamSocPage'
import NhatKyPage from './NhatKyPage'
import './caidat.css'

const plain = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase()

const VIEWS = {
  'co-so': () => <div className="cd-card"><CoSoTab /></div>,
  'tai-khoan': () => <div className="cd-card"><PhanQuyenTab /></div>,
  'danh-ma': () => <DanhMaPage />,
  'quy-dinh-lich': (p) => <QuyDinhPage {...p} />,
  'cho-doi': () => <DanhMucPage kind="wait_rule" />,
  'ly-do': (p) => <LyDoPage {...p} />,
  nguon: () => <DanhMucPage kind="source" />,
  nhom: () => <DanhMucPage kind="group" />,
  'cham-soc': (p) => <ChamSocPage {...p} />,
  'nhat-ky': () => <NhatKyPage />,
}

export default function CaiDatPage() {
  const role = getUserRole(useAuthStore(s => s.user))
  const [params, setParams] = useSearchParams()
  const key = VIEWS[params.get('trang')] ? params.get('trang') : null
  const page = ALL_PAGES.find(p => p.key === key)
  const [open, setOpen] = useState(() => new Set())
  const [q, setQ] = useState('')
  const [askLeave, setAskLeave] = useState(null)       // trang định sang khi còn thay đổi chưa lưu
  const dirty = useRef(false)
  const onDirty = useCallback((v) => { dirty.current = v }, [])

  const found = useMemo(() => {
    const words = plain(q.trim()).split(/\s+/).filter(Boolean)
    return words.length ? ALL_PAGES.filter(p => words.every(w => plain(`${p.label} ${p.find}`).includes(w))) : null
  }, [q])

  if (role && !['QUAN_LY', 'CHU_DN'].includes(role)) {
    return <AppLayout title="Cài đặt"><div style={{ padding: 40, textAlign: 'center', color: '#64708a' }}>Bạn không có quyền vào Cài đặt.</div></AppLayout>
  }

  const go = (k, force) => {
    if (k === key) return
    if (dirty.current && !force) { setAskLeave({ k }); return }
    dirty.current = false
    setAskLeave(null)
    setParams(k ? { trang: k } : {})
  }
  const toggle = (label) => setOpen(prev => { const n = new Set(prev); if (!n.delete(label)) n.add(label); return n })

  const item = (p) => (
    <button key={p.key} className={`cd-p${p.key === key ? ' on' : ''}`} aria-current={p.key === key ? 'page' : undefined} onClick={() => go(p.key)}>
      <p.Icon size={16} /> {p.label}
    </button>
  )

  return (
    <AppLayout title="Cài đặt" meta={page?.label} noPadding>
      <div className="cd">
        <nav className="cd-nav" aria-label="Các trang cài đặt">
          <h2>Cài đặt</h2>
          <div className="cd-find"><IconSearch size={16} /><input value={q} onChange={e => setQ(e.target.value)} placeholder="Tìm cài đặt" aria-label="Tìm cài đặt" /></div>
          <div className="cd-list">
            {found ? (found.length ? found.map(item) : <div className="cd-mut" style={{ padding: 10 }}>Không có cài đặt nào khớp.</div>) : <>
              <button className={`cd-g${key ? '' : ' on'}`} onClick={() => go(null)}><IconLayoutGrid size={16} /> Tổng quan</button>
              {GROUPS.map(g => {
                const isOpen = open.has(g.label) || g.pages.some(p => p.key === key)
                return (
                  <div key={g.label}>
                    <button className={`cd-g${isOpen ? ' open' : ''}`} aria-expanded={isOpen} onClick={() => toggle(g.label)}>
                      <g.Icon size={16} /> {g.label}<IconChevronRight size={15} className="ch" />
                    </button>
                    {isOpen && <div className="cd-sub">{g.pages.map(item)}</div>}
                  </div>
                )
              })}
            </>}
          </div>
        </nav>

        <main className="cd-main">
          {key ? VIEWS[key]({ onDirty }) : <>
            <Head title="Cài đặt" />
            <div className="cd-card">
              {GROUPS.map(g => (
                <div key={g.label} className="cd-og">
                  <div className="cd-ct" style={{ margin: 0 }}><span className="cd-ci"><g.Icon size={17} /></span>{g.label}</div>
                  <div className="cd-chips">{g.pages.map(p => <button key={p.key} className="cd-chip" onClick={() => go(p.key)}><p.Icon size={15} />{p.label}</button>)}</div>
                </div>
              ))}
            </div>
          </>}
        </main>

        {askLeave && (
          <Dialog title="Bỏ thay đổi chưa lưu?" submitText="Bỏ thay đổi" danger onClose={() => setAskLeave(null)} onSubmit={() => go(askLeave.k, true)}>
            <div>Trang này có thay đổi chưa lưu. Sang trang khác thì các thay đổi đó mất.</div>
          </Dialog>
        )}
      </div>
    </AppLayout>
  )
}
