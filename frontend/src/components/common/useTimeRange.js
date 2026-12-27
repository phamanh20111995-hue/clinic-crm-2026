import { useEffect, useMemo, useState } from 'react'
import { isDay, kindOf, localDay, presetRange, previousRange, rangeName, rangeText, stepRange, today } from '../../utils/timeRange'

// Trên địa chỉ trang: ?tg=<màn>~<khoảng>~<tính theo>~<so kỳ trước>. Tải lại vẫn giữ, sang màn khác thì về mặc định của màn đó.
function read(screen, bases) {
  const [scr, pick, base, cmp] = (new URLSearchParams(window.location.search).get('tg') || '').split('~')
  if (scr !== screen || !pick) return null
  const range = pick.split('_')
  const ok = presetRange(pick) || (range.length === 2 && range.every(isDay) && range[0] <= range[1])
  return ok ? { pick, base: bases.some(([k]) => k === base) ? base : bases[0]?.[0] ?? '', cmp: cmp === '1' } : null
}

/**
 * Trạng thái bộ lọc thời gian của một màn, đưa vào <TimeFilter t={...} />.
 * def: khoảng mở sẵn. bases: [[mã, tên]] các mốc ngày chọn được, mốc đầu là mặc định.
 */
export default function useTimeRange(screen, { def = 'mo', bases = [], initial } = {}) {
  const [st, setSt] = useState(() => read(screen, bases) ?? { pick: initial || def, base: bases[0]?.[0] ?? '', cmp: false })
  const now = today()
  const first = bases[0]?.[0] ?? ''

  useEffect(() => {
    const p = new URLSearchParams(window.location.search)
    if (st.pick === def && st.base === first && !st.cmp) p.delete('tg')
    else p.set('tg', [screen, st.pick, st.base, st.cmp ? 1 : ''].join('~'))
    const qs = p.toString()
    window.history.replaceState(window.history.state, '', window.location.pathname + (qs ? '?' + qs : ''))
  }, [st, screen, def, first])

  return useMemo(() => {
    const range = presetRange(st.pick, now) ?? st.pick.split('_')
    const [a, b] = range, all = !a
    const prev = !all && st.cmp ? previousRange(range, now) : null
    const inside = (v, [x, y]) => { const d = localDay(v); return !x || (!!d && d >= x && d <= y) }
    const setRange = r => setSt(s => ({ ...s, pick: r[0] ? r.join('_') : 'all' }))
    return {
      a, b, all, range, base: st.base, bases, cmp: st.cmp, now, kind: kindOf(range),
      name: rangeName(range, now), text: rangeText(range), prevText: prev && rangeText(prev),
      params: all ? {} : { from: a, to: b },
      prevParams: prev && { from: prev[0], to: prev[1] },
      has: v => inside(v, range),
      hadPrev: v => !!prev && inside(v, prev),
      setPick: pick => setSt(s => ({ ...s, pick })),
      setRange,
      step: n => setRange(stepRange(range, n)),
      setBase: base => setSt(s => ({ ...s, base })),
      setCmp: cmp => setSt(s => ({ ...s, cmp })),
      showAll: () => setSt(s => ({ ...s, pick: 'all' })),
    }
  }, [st, now]) // eslint-disable-line react-hooks/exhaustive-deps
}
