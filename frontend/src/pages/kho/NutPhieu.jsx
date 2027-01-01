/* Nút "Tạo phiếu": năm loại phiếu kho, mở đúng form. mo: mở thẳng một loại, không hiện nút. */
import { useState } from 'react'
import { IconChevronDown, IconPlus } from '@tabler/icons-react'
import { Btn, Popup } from '../../components/khung'
import { useCan } from '../../store/configStore'
import { LOAI, useKho } from './chung'
import TaoPhieu from './TaoPhieu'

export default function NutPhieu({ mo, san, clinic, onClose, onDone }) {
  const can = useCan(), kho = useKho(), [loai, setLoai] = useState(mo ?? null)
  if (!can('inventory.stock') || !kho.clinics.length) return null
  return <>{!mo && <Popup width={200} button={open => <Btn p onClick={open}><IconPlus size={16} />Tạo phiếu<IconChevronDown size={15} /></Btn>}>{close => ['nhap', 'xuat', 'chuyen', 'huy', 'tra'].filter(k => k !== 'chuyen' || kho.all.length > 1).map(k => <button type="button" role="menuitem" key={k} onClick={() => { close(); setLoai(k) }}>{LOAI[k][0]}</button>)}</Popup>}
    {loai && <TaoPhieu loai={loai} san={{ clinic: clinic ? Number(clinic) : undefined, ...san }} onClose={() => { setLoai(null); onClose?.() }} onDone={r => { kho.tai(); onDone(r) }} />}</>
}
