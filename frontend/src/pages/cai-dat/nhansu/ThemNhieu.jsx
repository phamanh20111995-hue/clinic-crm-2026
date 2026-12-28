import { useState } from 'react'
import { createUsers } from '../../../api/auth'
import { Tag } from '../../../components/khung'
import { useCatalog } from '../../../store/configStore'
import { Dialog } from '../ui'
import { MKT, deptsFor, digits, errText, plain, rowErrors } from './chung'

const SAMPLE = 'Họ tên\tĐiện thoại\tEmail\tVai trò\tCơ sở\n'

/** Dán danh sách từ Excel, sửa dòng sai ngay tại chỗ rồi tạo một lượt. */
export default function ThemNhieu({ users, roles, clinics, isOwner, onClose, onDone }) {
  const depts = useCatalog('mkt_dept')
  const [text, setText] = useState(''), [rows, setRows] = useState([]), [server, setServer] = useState({}), [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  const usable = roles.filter(r => r.base !== 'CHU_DN' && (isOwner || !r.owner_only)), base = v => roles.find(r => r.value === v)?.base ?? v
  const read = (v) => {
    setText(v); setServer({}); setErr('')
    setRows(v.split('\n').filter(l => l.trim()).map(l => {
      const c = l.split('\t').map(x => x.trim())
      if (/^ho (va )?ten$/.test(plain(c[0]))) return null
      const d = digits(c[1]), role = usable.find(r => [r.label, r.value, r.value.replace(/_/g, ' ')].some(x => plain(x) === plain(c[3])))?.value ?? ''
      const ids = clinics.filter(k => (c[4] ?? '').split(/[,;]/).some(x => x.trim() && [k.name, k.code].some(y => plain(y) === plain(x)))).map(k => k.id)
      return { name: c[0], phone: /^[1-9]\d{8}$/.test(d) ? `0${d}` : d, email: (c[2] ?? '').toLowerCase(), role, clinics: ids.length ? ids : clinics.length === 1 ? [clinics[0].id] : [], dept: base(role) === 'LEAD_MKT' ? 'lead' : '' }
    }).filter(Boolean))
  }
  const change = (i, v) => { setServer({}); setErr(''); setRows(rows.map((r, n) => (n === i ? { ...r, ...v } : r))) }
  const problem = (r, i) => {
    if (server[i]) return server[i]
    if (!r.name) return 'Thiếu họ tên.'
    if (!/^0\d{9}$/.test(digits(r.phone))) return 'Số điện thoại phải đủ 10 số.'
    const same = users.find(u => digits(u.phone) === digits(r.phone) || (r.email && u.email.toLowerCase() === r.email))
    if (same) return `Số điện thoại hoặc email này là của ${same.name}.`
    if (rows.some((o, n) => n < i && (digits(o.phone) === digits(r.phone) || (r.email && o.email === r.email)))) return 'Trùng với dòng trên.'
    if (r.email && !/^\S+@\S+\.\S+$/.test(r.email)) return 'Email chưa đúng.'
    if (!r.role) return 'Chọn vai trò.'
    if (!r.clinics.length) return 'Chọn cơ sở.'
    if (MKT.includes(base(r.role)) && !r.dept) return 'Chọn bộ phận Marketing.'
  }
  const bad = rows.filter(problem).length
  const save = async () => {
    setBusy(true); setErr('')
    try { const { data } = await createUsers(rows.map(r => ({ name: r.name, phone: r.phone, email: r.email, role: r.role, clinic_ids: r.clinics, home_clinic: r.clinics[0], ...(r.dept ? { depts: [r.dept] } : {}) }))); onDone(data) } catch (e) { setServer(rowErrors(e) ?? {}); setErr(errText(e)); setBusy(false) }
  }
  return (
    <Dialog title="Thêm nhiều người" width={940} keep busy={busy} disabled={!rows.length || bad > 0} error={err} onClose={onClose} onSubmit={save}
      submitText={!rows.length ? 'Tạo tài khoản' : bad ? `Còn ${bad} dòng cần sửa` : `Tạo ${rows.length} tài khoản`}
      left={<button type="button" className="cd-btn" onClick={() => read(`${SAMPLE}Đinh Thu Trang\t0987000111\ttrang@vidu.vn\tLễ tân\t${clinics[0]?.name ?? ''}\nTạ Đình Phong\t987000333\t\tMarketing\t${clinics[0]?.name ?? ''}`)}>Điền ví dụ</button>}>
      <div className="cd-mut">Chép 5 cột từ Excel theo thứ tự <b>Họ tên, Điện thoại, Email, Vai trò, Cơ sở</b> rồi dán vào đây. Không có email thì để trống cột đó.</div>
      <textarea className="cd-in" rows={5} aria-label="Dán danh sách" value={text} onChange={e => read(e.target.value)} />
      {rows.length > 0 && <div className="tk-pr"><table>
        <thead><tr><th>Họ tên</th><th>Điện thoại</th><th>Vai trò</th><th>Cơ sở</th><th>Kiểm tra</th></tr></thead>
        <tbody>{rows.map((r, i) => { const p = problem(r, i), n = i + 1; return (
          <tr key={i}>
            <td><input className="cd-in" aria-label={`Họ tên dòng ${n}`} value={r.name} onChange={e => change(i, { name: e.target.value })} />{r.email && <input className="cd-in" style={{ marginTop: 5 }} aria-label={`Email dòng ${n}`} value={r.email} onChange={e => change(i, { email: e.target.value.trim().toLowerCase() })} />}</td>
            <td><input className="cd-in" style={{ width: 120 }} aria-label={`Điện thoại dòng ${n}`} value={r.phone} onChange={e => change(i, { phone: e.target.value })} /></td>
            <td><select className="cd-in" aria-label={`Vai trò dòng ${n}`} value={r.role} onChange={e => change(i, { role: e.target.value, dept: base(e.target.value) === 'LEAD_MKT' ? 'lead' : '' })}><option value="">Chọn</option>{usable.map(x => <option key={x.value} value={x.value}>{x.label}</option>)}</select>
              {MKT.includes(base(r.role)) && <select className="cd-in" style={{ marginTop: 5 }} aria-label={`Bộ phận dòng ${n}`} value={r.dept} onChange={e => change(i, { dept: e.target.value })}><option value="">Chọn bộ phận</option>{deptsFor(depts, base(r.role)).map(d => <option key={d.code} value={d.code}>{d.name}</option>)}</select>}</td>
            <td><select className="cd-in" aria-label={`Cơ sở dòng ${n}`} value={r.clinics.length > 1 ? 'many' : r.clinics[0] ?? ''} onChange={e => change(i, { clinics: e.target.value === 'many' ? clinics.map(c => c.id) : e.target.value ? [Number(e.target.value)] : [] })}><option value="">Chọn</option>{clinics.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}{clinics.length > 1 && <option value="many">{r.clinics.length > 1 && r.clinics.length < clinics.length ? `${r.clinics.length} cơ sở` : 'Mọi cơ sở'}</option>}</select></td>
            <td style={{ minWidth: 150 }}>{p ? <span className="tk-r">{p}</span> : <Tag tone="ok">Được</Tag>}</td>
          </tr>) })}</tbody>
      </table></div>}
    </Dialog>
  )
}
