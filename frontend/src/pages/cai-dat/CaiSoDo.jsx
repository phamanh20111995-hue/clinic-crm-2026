/* Cài đặt sơ đồ: dùng loại nào, tính tiền thế nào, danh sách tình trạng, câu ghi chú mẫu. */
import { useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { IconPencil, IconPhotoCircle, IconPlus, IconTrash } from '@tabler/icons-react'
import api from '../../api/client'
import { getCaiSoDo, getMauSoDo, luuCaiSoDo } from '../../api/kham'
import { Dialog, Field, Loading, LoadError, Switch, errText, showErr } from './ui'

const C = '/api/charts/catalog/', MAU = ['#dc2626', '#ea580c', '#ca8a04', '#15803d', '#0f766e', '#1d4ed8', '#7c3aed', '#be185d', '#92400e', '#475569']
const ma = s => `${s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 26)}_${Date.now().toString(36)}`
export default function CaiSoDo() {
  const TT = { hien_tai: 'Hiện tại', ke_hoach: 'Kế hoạch', da_lam: 'Đã hết' }, MD = { '': 'Không ghi mức', nhe: 'Nhẹ', vua: 'Vừa', nang: 'Nặng' }
  const [d, setD] = useState(null), [m, setM] = useState(null), [hong, setHong] = useState(false), [f, setF] = useState(null), [busy, setBusy] = useState(false), [err, setErr] = useState('')
  const tai = useCallback(() => { setHong(false); return Promise.all([getCaiSoDo(), getMauSoDo()]).then(([a, b]) => { setD(a.data); setM(b.data) }).catch(() => setHong(true)) }, [])
  useEffect(() => { tai() }, [tai])
  if (hong) return <LoadError onRetry={tai} />
  if (!d || !m) return <Loading />
  const doi = async x => { setBusy(true); try { const r = await luuCaiSoDo(x); setD(r.data); toast.success('Đã lưu') } catch (e) { showErr(e) } finally { setBusy(false) } }
  const luu = async () => {
    const t = f.ten.trim(), nhanh = f.k === 'templates'; if (!nhanh && !t) return setErr('Nhập tên.')
    if (nhanh && !f.xoa && !f.condition) return setErr('Chọn tình trạng.')
    const cau = f.k === 'notes', body = f.xoa ? null : nhanh ? { condition: +f.condition, state: f.state, severity: f.severity } : cau ? { text: t } : { name: t, color: f.mau, ...(!f.id && { group: f.group, code: ma(t) }) }
    setBusy(true); setErr('')
    try { await (f.xoa ? api.delete(`${C}${f.k}/${f.id}/`) : f.id ? api.patch(`${C}${f.k}/${f.id}/`, body) : api.post(`${C}${f.k}/`, body)); await tai(); setF(null); toast.success(f.xoa ? 'Đã bỏ' : 'Đã lưu') } catch (e) { setErr(errText(e)) } finally { setBusy(false) }
  }
  const mo = x => { setErr(''); setF({ ten: '', mau: MAU[0], ...x }) }
  const dong = (x, k, ten, them) => <span key={x.id} className="cd-chip" style={{ cursor: 'default' }}>{x.color && <i className="cd-dot" style={{ background: x.color }} />}{ten}<button className="cd-ib" aria-label={`Sửa ${ten}`} onClick={() => mo({ k, id: x.id, ten, mau: x.color, ...them })}><IconPencil size={14} /></button><button className="cd-ib" aria-label={`Bỏ ${ten}`} onClick={() => mo({ k, id: x.id, ten, xoa: true })}><IconTrash size={14} /></button></span>
  return <>
    <section className="cd-card"><div className="cd-ct"><span className="cd-ci"><IconPhotoCircle size={17} /></span>Sơ đồ vùng điều trị</div>
      {d.maps.map(x => <div key={x.map} className="cd-row"><div><b>{x.name}</b><div className="cd-mut cd-sm">{x.billing === 'mot_lan' ? 'Đánh dấu nhiều vùng vẫn tính tiền một lần.' : x.map === 'rang' ? 'Tính tiền theo từng chiếc răng.' : 'Tính tiền theo từng vùng.'}</div>
        {x.map === 'cothe' && x.billing === 'theo_vung' && [['merge_sides', 'Bên trái và bên phải tính một lần'], ['merge_front_back', 'Mặt trước và mặt sau tính một lần']].map(([k, l]) => <label key={k} style={{ display: 'flex', gap: 8, paddingTop: 4 }}><input type="checkbox" disabled={busy} checked={x[k]} onChange={e => doi({ maps: { [x.map]: { [k]: e.target.checked } } })} />{l}</label>)}</div>
        <span style={{ display: 'flex', gap: 12, alignItems: 'center' }}><select className="cd-in" style={{ width: 'auto' }} aria-label={`Cách tính tiền ${x.name}`} disabled={busy} value={x.billing} onChange={e => doi({ maps: { [x.map]: { billing: e.target.value } } })}><option value="mot_lan">Tính một lần</option><option value="theo_vung">{x.map === 'rang' ? 'Từng chiếc' : 'Theo vùng'}</option></select><Switch checked={x.is_active} disabled={busy} label={`Dùng sơ đồ ${x.name}`} onChange={v => doi({ maps: { [x.map]: { is_active: v } } })} /></span></div>)}
      <div className="cd-tw"><table><thead><tr><th>Dịch vụ</th><th>Cách tính tiền trên sơ đồ</th></tr></thead><tbody>{d.services.map(s => <tr key={s.id}><td>{s.name}</td><td><select className="cd-in" style={{ width: 'auto' }} aria-label={`Cách tính của ${s.name}`} disabled={busy} value={s.billing} onChange={e => doi({ services: { [s.id]: e.target.value } })}><option value="">Theo loại sơ đồ</option><option value="mot_lan">Luôn tính một lần</option><option value="theo_vung">Luôn tính theo vùng</option></select></td></tr>)}</tbody></table></div></section>
    <section className="cd-card"><div className="cd-ct"><span className="cd-ci"><IconPhotoCircle size={17} /></span>Tình trạng ghi trên sơ đồ</div>
      {[['da', 'Da'], ['rang', 'Răng']].map(([g, l]) => <div key={g} className="cd-og"><div style={{ marginBottom: 8 }}><b>{l}</b> <button className="cd-btn s" onClick={() => mo({ k: 'conditions', group: g })}><IconPlus size={14} />Thêm</button></div><div className="cd-chips">{m.conditions[g].map(x => dong(x, 'conditions', x.name))}</div></div>)}
      {[['da', 'Da'], ['rang', 'Răng']].map(([g, l]) => <div key={g} className="cd-og"><div style={{ marginBottom: 8 }}><b>Hay dùng, {l.toLowerCase()}</b> <button className="cd-btn s" onClick={() => mo({ k: 'templates', group: g, condition: '', state: 'hien_tai', severity: '' })}><IconPlus size={14} />Thêm</button><div className="cd-mut cd-sm">Nút bấm một cái là ghi xong trên sơ đồ, hiện tối đa 8 nút.</div></div><div className="cd-chips">{m.templates[g].map(x => { const ten = `${x.condition_name}${x.severity ? ` ${MD[x.severity].toLowerCase()}` : ''}, ${TT[x.state].toLowerCase()}`; return dong(x, 'templates', ten, { group: g, condition: x.condition, state: x.state, severity: x.severity }) })}</div></div>)}
      <div className="cd-og"><div style={{ marginBottom: 8 }}><b>Câu ghi chú mẫu</b> <button className="cd-btn s" onClick={() => mo({ k: 'notes' })}><IconPlus size={14} />Thêm</button></div><div className="cd-chips">{m.note_presets.map(x => dong(x, 'notes', x.text))}</div></div></section>
    {f && <Dialog title={f.xoa ? `Bỏ "${f.ten}"?` : f.id ? 'Sửa' : f.k === 'notes' ? 'Thêm câu mẫu' : f.k === 'templates' ? 'Thêm nút hay dùng' : 'Thêm tình trạng'} width={460} danger={f.xoa} submitText={f.xoa ? 'Bỏ' : 'Lưu'} busy={busy} error={err} onClose={() => setF(null)} onSubmit={luu}>
      {f.xoa ? <div>Không chọn được ở lần ghi mới. Mốc cũ đã ghi vẫn giữ.</div> : f.k === 'templates' ? <><Field label="Tình trạng"><select className="cd-in" autoFocus value={f.condition} onChange={e => { setErr(''); setF({ ...f, condition: e.target.value }) }}><option value="">Chọn tình trạng</option>{m.conditions[f.group].map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>
        <Field label="Trạng thái"><select className="cd-in" value={f.state} onChange={e => setF({ ...f, state: e.target.value })}>{Object.entries(TT).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
        <Field label="Mức độ"><select className="cd-in" value={f.severity} onChange={e => setF({ ...f, severity: e.target.value })}>{Object.entries(MD).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field></> : <><Field label={f.k === 'notes' ? 'Câu' : 'Tên'}><input className="cd-in" autoFocus maxLength={f.k === 'notes' ? 200 : 100} value={f.ten} onChange={e => { setErr(''); setF({ ...f, ten: e.target.value }) }} /></Field>
        {f.k === 'conditions' && <div className="cd-f"><span>Màu</span><div className="cd-cols">{MAU.map(c => <button type="button" key={c} aria-label={`Màu ${c}`} className={f.mau === c ? 'on' : ''} style={{ background: c }} onClick={() => setF({ ...f, mau: c })} />)}<input type="color" aria-label="Màu khác" value={f.mau} onChange={e => setF({ ...f, mau: e.target.value })} /></div></div>}</>}
    </Dialog>}
  </>
}
