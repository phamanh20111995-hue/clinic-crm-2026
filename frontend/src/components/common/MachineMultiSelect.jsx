import { useState, useRef, useEffect } from 'react'
import { getMachines } from '../../api/letan'

// Chon NHIEU may, loc theo phong dieu tri (roomId). Khong bat buoc.
// value = [id...], names = [ten...] (hien thi), onChange(ids, names)
export default function MachineMultiSelect({ value = [], names = [], roomId, onChange, accent = '#4338ca' }) {
  const [open, setOpen] = useState(false)
  const [list, setList] = useState([])
  const [loading, setLoading] = useState(false)
  const [sel, setSel] = useState(() => value.map(String))
  const ref = useRef(null)

  useEffect(() => { setSel(value.map(String)) }, [value.join(',')]) // eslint-disable-line

  const openDd = () => {
    if (!roomId) return
    setOpen(true); setLoading(true); setSel(value.map(String))
    getMachines(roomId)
      .then(r => setList((r.data?.results ?? r.data ?? []).filter(m => m.is_active !== false)))
      .catch(() => setList([]))
      .finally(() => setLoading(false))
  }
  const close = () => setOpen(false)

  useEffect(() => {
    if (!open) return
    const onDoc = e => { if (ref.current && !ref.current.contains(e.target)) close() }
    document.addEventListener('mousedown', onDoc)
    return () => document.removeEventListener('mousedown', onDoc)
  }, [open])

  const toggle = (id) => setSel(s => s.includes(String(id)) ? s.filter(x => x !== String(id)) : [...s, String(id)])
  const save = () => {
    const ids = sel.map(Number)
    const nm = list.filter(m => sel.includes(String(m.id))).map(m => m.name)
    onChange?.(ids, nm)
    close()
  }

  return (
    <span ref={ref} style={{ position: 'relative', display: 'inline-block' }} onClick={e => e.stopPropagation()}>
      <span
        onDoubleClick={openDd}
        title={roomId ? 'Kích đúp để chọn máy' : 'Chọn phòng điều trị trước'}
        style={{ cursor: roomId ? 'cell' : 'not-allowed', userSelect: 'none', display: 'inline-flex', flexWrap: 'wrap', gap: 4, alignItems: 'center' }}
      >
        {names.length === 0
          ? <span style={{ color: '#94a3b8' }}>—</span>
          : names.map((n, i) => (
              <span key={i} style={{ background: '#eef2ff', color: accent, borderRadius: 5, padding: '1px 7px', fontSize: 11, whiteSpace: 'nowrap' }}>{n}</span>
            ))}
      </span>

      {open && (
        <div style={{ position: 'absolute', top: 'calc(100% + 4px)', left: 0, zIndex: 100, background: '#fff', border: '1px solid #dde3ef', borderRadius: 8, boxShadow: '0 8px 24px rgba(0,0,0,.15)', minWidth: 200, padding: 6 }}>
          <div style={{ fontSize: 10.5, fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', letterSpacing: .3, padding: '2px 6px 6px' }}>Máy (chọn nhiều)</div>
          {loading ? (
            <div style={{ padding: 10, fontSize: 12, color: '#9ca3af' }}>Đang tải...</div>
          ) : list.length === 0 ? (
            <div style={{ padding: 10, fontSize: 12, color: '#9ca3af' }}>Phòng này chưa có máy</div>
          ) : list.map(m => (
            <label key={m.id} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '6px 6px', borderRadius: 6, cursor: 'pointer', fontSize: 12.5, color: '#334155' }}>
              <input type="checkbox" checked={sel.includes(String(m.id))} onChange={() => toggle(m.id)} />
              {m.name}
            </label>
          ))}
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 6, paddingTop: 6, marginTop: 4, borderTop: '1px solid #f1f5f9' }}>
            <button onClick={close} style={{ padding: '5px 10px', borderRadius: 6, border: '1px solid #dde3ef', background: '#fff', fontSize: 12, cursor: 'pointer' }}>Đóng</button>
            <button onClick={save} style={{ padding: '5px 12px', borderRadius: 6, border: 'none', background: '#6d28d9', color: '#fff', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>Lưu</button>
          </div>
        </div>
      )}
    </span>
  )
}
