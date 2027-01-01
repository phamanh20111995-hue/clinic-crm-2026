import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { IconCamera, IconPhoto } from '@tabler/icons-react'
import { getBoGoc, setBoGoc } from '../../api/anh'
import { catalogOptions, useCatalog } from '../../store/configStore'
import QuyDinhPage from './QuyDinhPage'
import { ANH_KHACH } from './quyDinh'
import { LoadError, Loading, showErr } from './ui'

export default function AnhKhachPage(p) {
  const sets = useCatalog('photo_set'), visits = useCatalog('visit_type')
  return <QuyDinhPage key="anh" title="Ảnh khách" blocks={ANH_KHACH(sets, visits)} {...p}>{f => <><TheoDichVu sets={sets} chung={f.value('photo.default_set')} />
    <section className="cd-card"><div className="cd-ct"><span className="cd-ci"><IconCamera size={17} /></span>Máy soi da</div><div className="cd-mut">Chưa nối được máy nào. Biết tên, đời máy thì nối ở đây. Trong lúc chờ, xuất ảnh từ máy soi rồi tải lên, chọn loại Máy soi.</div></section></>}</QuyDinhPage>
}

/** Dịch vụ nào chụp theo bộ góc nào. Lưu ngay khi chọn. */
function TheoDichVu({ sets, chung }) {
  const [d, setD] = useState(null), [q, setQ] = useState(''), [ban, setBan] = useState(null), tai = () => getBoGoc().then(r => setD(r.data)).catch(() => setD(false)), plain = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase()
  useEffect(() => { tai() }, [])
  if (d === false) return <LoadError onRetry={tai} />
  if (!d) return <Loading />
  const luu = async (s, set) => { setBan(s.id); try { setD((await setBoGoc([s.id], set)).data); toast.success(`Đã đổi bộ góc của ${s.name}`) } catch (e) { showErr(e) } finally { setBan(null) } }
  const l = d.filter(s => plain(s.name).includes(plain(q.trim()))), ten = sets.find(s => s.code === chung)?.name ?? 'không cần chụp'
  return <section className="cd-card"><div className="cd-ct"><span className="cd-ci"><IconPhoto size={17} /></span>Dịch vụ chụp theo bộ góc nào</div>
    <input className="cd-in" style={{ width: 240, marginBottom: 8 }} placeholder="Tìm dịch vụ" aria-label="Tìm dịch vụ" value={q} onChange={e => setQ(e.target.value)} />
    <div style={{ maxHeight: 420, overflow: 'auto' }}>{l.map(s => <div key={s.id} className="cd-row"><b>{s.name}</b><select className="cd-in" style={{ width: 'auto' }} aria-label={`Bộ góc của ${s.name}`} disabled={ban === s.id} value={s.set} onChange={e => luu(s, e.target.value)}><option value="">Theo bộ chung ({ten})</option>{catalogOptions(sets, ['', '-'].includes(s.set) ? undefined : s.set).map(o => <option key={o.value} value={o.value}>{o.label}</option>)}<option value="-">Không cần chụp</option></select></div>)}{!l.length && <div className="cd-em">Không có dịch vụ khớp.</div>}</div></section>
}
