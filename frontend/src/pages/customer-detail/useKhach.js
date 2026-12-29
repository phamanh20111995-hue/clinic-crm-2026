import { useCallback, useEffect, useRef, useState } from 'react'
import { getCustomerContracts, getCustomerDetail } from '../../api/customerDetail'
import { useCan } from '../../store/configStore'

/** Hồ sơ và đơn hàng của một khách. id trống thì chưa tải. */
export default function useKhach(id) {
  const [d, setD] = useState({ id: null, khach: null, don: [], loi: null }), can = useCan(), tien = can('contracts.read'), luot = useRef(0)      // lần tải cũ về sau thì bỏ, không đè lần mới
  const tai = useCallback(() => {
    if (!id) return Promise.resolve()
    const n = ++luot.current, dat = x => { if (n === luot.current) setD(x) }
    return Promise.all([getCustomerDetail(id), tien ? getCustomerContracts(id).catch(() => { throw new Error('don') }) : { data: [] }])
      .then(([k, h]) => dat({ id, khach: k.data, don: h.data?.results ?? h.data ?? [], loi: null }))
      .catch(e => dat({ id, khach: null, don: [], loi: [403, 404].includes(e.response?.status) ? 'quyen' : 'mang' }))
  }, [id, tien])
  useEffect(() => { tai() }, [tai])
  return { ...(d.id === id ? d : { khach: null, don: [], loi: null }), tai }
}
