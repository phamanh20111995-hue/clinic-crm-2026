import { IconBuildingBank } from '@tabler/icons-react'
import { Field } from './ui'

const ROWS = [['bank', 'Ngân hàng', 'Ví dụ: Vietcombank'], ['number', 'Số tài khoản', ''], ['owner', 'Chủ tài khoản', '']]

export default function TaiKhoanNhan({ value, onChange, onReset }) {
  return (
    <section className="cd-card">
      <div className="cd-ct"><span className="cd-ci"><IconBuildingBank size={17} /></span>Tài khoản nhận chuyển khoản
        {onReset && <><span className="cd-tag vi">Cài riêng</span><button className="cd-btn s" onClick={onReset}>Dùng lại cài đặt chung</button></>}</div>
      <div className="cd-three" style={{ marginTop: 8 }}>{ROWS.map(([k, l, ph]) => (
        <Field key={k} label={l}><input className="cd-in" maxLength={80} placeholder={ph} value={value[k]} onChange={e => onChange({ ...value, [k]: e.target.value })} /></Field>
      ))}</div>
      <div className="cd-mut cd-sm" style={{ marginTop: 8 }}>Hiện khi tạo hợp đồng thu bằng chuyển khoản.</div>
    </section>
  )
}
