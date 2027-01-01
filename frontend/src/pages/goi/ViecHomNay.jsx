/* Việc hôm nay của Tele, Sale, CSKH: khách phải gọi xếp theo mức gấp, bên phải là khung gọi. */
import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { getNguoi, getViec } from '../../api/calls'
import { Body, Btn, Empty, Failed, Loading, Pick, Tag } from '../../components/khung'
import { useCan, useScope } from '../../store/configStore'
import { lau } from '../lich/chung'
import GhiGoi, { LOAI, lucGi } from './GhiGoi'
import GiaoKhach from './GiaoKhach'
import './goi.css'

export const QUYEN = { tele: 'leads.call', sale: 'sale.call', cskh: 'care.call' }
const nhoTiep = () => { try { return localStorage.getItem('goi_tiep') !== '0' } catch { return true } }

export default function ViecHomNay({ dept, onDem, children }) {
  const can = useCan(), lead = ['team', 'all'].includes(useScope(QUYEN[dept])), [params, setParams] = useSearchParams(), muon = +params.get('kh') || null
  const [d, setD] = useState(null), [nguoi, setNguoi] = useState(''), [ds, setDs] = useState([]), [at, setAt] = useState(muon), [tiep, setTiep0] = useState(nhoTiep), [giao, setGiao] = useState(null), [lan, setLan] = useState(0), luot = useRef(0)
  const setTiep = v => { setTiep0(v); try { localStorage.setItem('goi_tiep', v ? '1' : '0') } catch { /* máy chặn lưu */ } }
  const tai = useCallback(() => { const n = ++luot.current; return getViec(dept, nguoi).then(r => { if (n !== luot.current) return; setD(r.data); if (!nguoi) onDem?.(r.data); return r.data }).catch(() => { if (n === luot.current) setD(o => o || false) }) }, [dept, nguoi])    
  useEffect(() => { setD(null); tai() }, [tai])
  useEffect(() => { const h = setInterval(() => !document.hidden && tai(), 60000); return () => clearInterval(h) }, [tai])
  useEffect(() => { if (lead) getNguoi(dept).then(r => setDs(r.data)).catch(() => {}) }, [dept, lead])
  useEffect(() => { if (muon) setAt(muon) }, [muon])
  if (d === false) return <Body>{children}<Failed onRetry={() => { setD(null); tai() }} /></Body>
  if (!d) return <Body>{children}<Loading /></Body>

  const hang = d.groups.flatMap(g => g.items), dang = hang.find(x => x.id === at), id = at && (dang || at === muon) ? at : hang[0]?.id
  const chon = i => { setAt(i); if (muon) setParams(p => { p.delete('kh'); return p }, { replace: true }) }
  const ke = () => { const i = hang.findIndex(x => x.id === id); return hang[(i + 1) % hang.length]?.id }
  const xong = async () => { const sau = tiep ? ke() : id; await tai(); chon(tiep && sau === id ? null : sau); setLan(n => n + 1) }
  const phu = x => x.due ? `${lucGi(x.due.at)}${x.due.auto ? ', tự hẹn' : ''}` : x.why || (x.minutes != null ? `Để số ${lau(Math.max(0, Math.round((Date.now() - new Date(x.created_at)) / 6e4)))} trước` : '')
  return <Body>{children}
    {lead && ds.length > 0 && <div className="kh-fx"><Pick label="Người phụ trách" all="Việc của mọi người" value={nguoi} onChange={v => { setAt(null); setNguoi(v) }} options={ds.map(p => [String(p.id), p.name])} /></div>}
    {!hang.length && !id ? <section className="kh-card kh-fill" style={{ display: 'flex' }}><Empty title="Hết việc cần gọi">Data mới về hoặc tới giờ hẹn thì khách tự hiện ở đây.</Empty></section>
      : <div className="go-hai">
        <section className="kh-card go-ds" aria-label="Khách cần gọi">{d.groups.map(g => <div key={g.key}><div className={`go-nh ${g.tone}`}><span>{g.label} ({g.count})</span>{can(`assign.${dept}`) && ['qua', 'chua'].includes(g.key) && <Btn s onClick={() => setGiao({ khach: g.items, thuHoi: g.key === 'qua' })}>{g.key === 'qua' ? 'Thu hồi, chia lại' : 'Chia'}</Btn>}</div>
          {g.items.map(x => <button type="button" key={x.id} className={`go-kh${x.id === id ? ' on' : ''}`} aria-current={x.id === id || undefined} onClick={() => chon(x.id)}><span><b>{x.name}</b>{dept !== 'cskh' && x.data_type === 'nong' && <Tag plain tone="rd xs">{LOAI.nong[0]}</Tag>}{x.over && g.key === 'moi' && <Tag plain tone="rd xs">Quá giờ gọi</Tag>}</span>
            <span className="kh-mu kh-sm">{phu(x)}</span><span className="kh-mu kh-sm">{[x.interest.join(', '), lead && (x[dept] || 'chưa giao')].filter(Boolean).join(' · ')}</span></button>)}
          {g.count > g.items.length && <div className="kh-mu kh-sm" style={{ padding: '7px 14px' }}>Đang hiện {g.items.length} trên {g.count} khách.</div>}</div>)}
          {!hang.length && <Empty title="Hết việc cần gọi" />}</section>
        {id && <GhiGoi key={`${id}-${lan}`} dept={dept} id={id} nhom={dang} tiep={tiep} setTiep={setTiep} onXong={xong} onBo={hang.length > 1 ? () => chon(ke()) : undefined} />}
      </div>}
    {giao && <GiaoKhach dept={dept} {...giao} onClose={() => setGiao(null)} onDone={tai} />}
  </Body>
}
