import { useCallback, useEffect, useState } from 'react'
import { getMonth } from '../../../api/marketing2'

/** Số một tháng so với kế hoạch, dùng chung cho Điều hành, Mục tiêu tháng, Phễu. */
export function useMonth(month) {
  const [d, setD] = useState(null), [failed, setFailed] = useState(false)
  const load = useCallback(() => getMonth(month).then(r => { setD(r.data); setFailed(false) }).catch(() => setFailed(true)), [month])
  useEffect(() => { let on = true; setD(null); getMonth(month).then(r => { if (on) { setD(r.data); setFailed(false) } }).catch(() => on && setFailed(true)); return () => { on = false } }, [month])
  return { d, failed, load }
}

/** Bảng trong thẻ. cols: [[tên cột, là số]]. */
export const Table = ({ cols, children, foot }) => <div className="kh-lst td-t"><div className="kh-tw"><table><thead><tr>{cols.filter(Boolean).map(([l, n], i) => <th key={i} className={n ? 'n' : ''}>{l}</th>)}</tr></thead><tbody>{children}</tbody>{foot && <tfoot>{foot}</tfoot>}</table></div></div>
