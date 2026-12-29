/* Tiền sử: câu hỏi sức khoẻ, dị ứng, thuốc, tuýp da. Nguồn là phiếu khách tự khai và nhân viên hỏi. */
import { useEffect, useMemo, useState } from 'react'
import toast from 'react-hot-toast'
import { getTienSu, luuTienSu } from '../../../api/kham'
import { Btn, Card, Failed, Loading, Seg, Tag, showErr } from '../../../components/khung'
import { luc } from '../../kham/GhiChu'

const O = [['allergy', 'Dị ứng thuốc, thức ăn, mỹ phẩm'], ['drugs', 'Thuốc đang dùng'], ['other', 'Bệnh khác']], TL = { co: 'Có', khong: 'Không', '': 'Chưa hỏi' }
export default function TienSuTab({ khach, onChanged }) {
  const [d, setD] = useState(null), [f, setF] = useState(null), [busy, setBusy] = useState(false)
  const nhan = x => { setD(x); setF({ answers: x.answers, allergy: x.allergy, drugs: x.drugs, other: x.other, skin_type: x.skin_type }) }
  const tai = () => { setD(null); getTienSu(khach).then(r => nhan(r.data)).catch(() => setD(false)) }
  useEffect(tai, [khach])
  const doi = useMemo(() => {
    if (!d || !f) return null
    const a = Object.fromEntries(d.questions.map(q => q.code).filter(c => (f.answers[c] ?? '') !== (d.answers[c] ?? '')).map(c => [c, f.answers[c] ?? ''])), t = Object.fromEntries(['allergy', 'drugs', 'other', 'skin_type'].filter(k => f[k] !== d[k]).map(k => [k, f[k]]))
    return Object.keys(a).length || Object.keys(t).length ? { ...t, ...(Object.keys(a).length && { answers: a }) } : null
  }, [d, f])
  if (d === false) return <Failed onRetry={tai} />
  if (!d) return <Loading />
  const sua = d.can_edit, tl = (c, v) => setF(o => ({ ...o, answers: { ...o.answers, [c]: v } })), chua = d.questions.filter(q => !f.answers[q.code])
  const luu = async () => { setBusy(true); try { const r = await luuTienSu(khach, doi); nhan(r.data); toast.success('Đã lưu tiền sử'); onChanged?.() } catch (e) { showErr(e) } finally { setBusy(false) } }
  return <div className="hs-hq2"><Card title="Câu hỏi sức khoẻ" extra={<span className="kh-r kh-fx"><span className="kh-mu">{d.questions.length - chua.length}/{d.questions.length} đã hỏi</span>{sua && chua.length > 0 && <Btn s onClick={() => setF(o => ({ ...o, answers: { ...o.answers, ...Object.fromEntries(chua.map(q => [q.code, 'khong'])) } }))}>Còn lại: Không</Btn>}</span>}>
    {d.questions.map(q => { const v = f.answers[q.code] ?? ''; return <div key={q.code} className="kh-row"><span className="g">{q.name} {q.alert && v === 'co' && <Tag tone="rd">Cảnh báo</Tag>}</span>{sua ? <Seg label={q.name} value={v} onChange={x => tl(q.code, x)} options={[['khong', 'Không'], ['co', 'Có'], ['', 'Chưa hỏi']]} /> : <Tag plain tone={{ co: 'rd', '': 'wa' }[v] ?? ''}>{TL[v]}</Tag>}</div> })}
    {!d.questions.length && <div className="kh-bd kh-mu">Chưa có câu hỏi nào. Thêm ở Cài đặt, mục Buổi khám, tiền sử, sơ đồ.</div>}</Card>
    <div className="kh-stk"><Card title="Dị ứng, thuốc, bệnh khác"><div className="kh-bd kh-stk" style={{ gap: 12 }}>{O.map(([k, l]) => <label key={k} className="kh-f"><span>{l}</span><textarea className="kh-in" rows={2} maxLength={500} disabled={!sua} placeholder="Để trống là chưa hỏi" value={f[k]} onChange={e => setF({ ...f, [k]: e.target.value })} /></label>)}
      <div className="kh-f"><span>Tuýp da (Fitzpatrick)</span>{sua ? <Seg label="Tuýp da" value={f.skin_type} onChange={k => setF({ ...f, skin_type: f.skin_type === k ? '' : k })} options={['I', 'II', 'III', 'IV', 'V', 'VI'].map(k => [k, k])} /> : <b>{f.skin_type || 'chưa ghi'}</b>}<small>Dùng để chọn năng lượng laser.</small></div>
      {sua && <div><Btn p disabled={!doi || busy} onClick={luu}>{busy ? 'Đang lưu…' : 'Lưu tiền sử'}</Btn></div>}</div></Card>
      <Card title="Nguồn và lần sửa"><div className="kh-bd kh-stk kh-sm">{d.log.map(l => <div key={l.id}><b>{l.actor_name || 'Khách tự khai'}</b> <span className="kh-mu">{luc(l.created_at)}</span>{Object.entries(l.changes ?? {}).map(([k, [a, b]]) => <div key={k}>{k}: {a || 'trống'} → {b || 'trống'}</div>)}</div>)}{d.declared_at && <div><b>Khách tự khai qua mã QR</b><div className="kh-mu">{luc(d.declared_at)}, đã đồng ý xử lý dữ liệu</div></div>}{!d.log.length && !d.declared_at && <span className="kh-mu">Chưa có ai khai hoặc sửa.</span>}</div></Card></div></div>
}
