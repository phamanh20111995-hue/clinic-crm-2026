import { useCallback, useEffect, useState } from 'react'
import { getTienSu } from '../../api/kham'

/** Lưu ý y tế ở đầu trang. Không xem được thì trả null, không chặn hồ sơ. */
export default function useTienSu(khach) {
  const [d, setD] = useState(null), tai = useCallback(() => getTienSu(khach).then(r => setD(r.data)).catch(() => {}), [khach])
  useEffect(() => { setD(null); tai() }, [tai])
  return [d, tai]
}
