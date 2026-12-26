export default function SaveBar({ form }) {
  if (!form.dirty) return null
  return (
    <div className="cd-save">
      <span>Có thay đổi chưa lưu</span>
      <button className="cd-btn cd-r" disabled={form.busy} onClick={form.discard}>Bỏ thay đổi</button>
      <button className="cd-btn p" disabled={form.busy} onClick={form.save}>{form.busy ? 'Đang lưu…' : 'Lưu'}</button>
    </div>
  )
}
