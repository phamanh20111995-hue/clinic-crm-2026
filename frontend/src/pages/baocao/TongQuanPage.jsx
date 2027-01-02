/* Tổng quan: màn đầu tiên khi đăng nhập. Quản lý, Chủ doanh nghiệp: hôm nay của cơ sở. Người khác: việc hôm nay, kết quả tháng này. */
import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getHome } from '../../api/kpi'
import { Body, Btn, Failed, Loading, Page, Pick, useUrlState } from '../../components/khung'
import { useCan } from '../../store/configStore'
import { useTai } from '../ketoan/chung'
import { DatChiTieu, DongGoc } from './hop'
import { Khoi, Luoi, Mo, OSo } from './khoi'

const THU = ['Chủ nhật', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy'], p2 = n => String(n).padStart(2, '0')
const luc = v => { const d = new Date(v); return `${THU[d.getDay()]} ${p2(d.getDate())}/${p2(d.getMonth() + 1)}/${d.getFullYear()}, tới ${p2(d.getHours())}:${p2(d.getMinutes())}` }
export default function TongQuanPage() {
  const can = useCan(), nav = useNavigate(), [f, set] = useUrlState({ cs: '' }), [xem, setXem] = useState(null), [dat, setDat] = useState(false), [d, tai, hong] = useTai(() => getHome(f.cs), f.cs)
  const nhip = d?.kind === 'mine' ? 300000 : 60000      // danh sách gọi của CSKH nặng hơn nên làm mới thưa hơn
  useEffect(() => { const t = setInterval(() => { if (!document.hidden) tai() }, nhip); return () => clearInterval(t) }, [tai, nhip])
  const mo = useMemo(() => ({ tu: 'kpi', rows: setXem, nguoi: (bp, id) => nav(`/bao-cao?tab=people&bp=${bp}&ng=${id}`), datMucTieu: can('reports.goals') ? () => setDat(true) : undefined }), [can, nav])
  const ngay = d?.kind === 'day', bc = can('reports.more')
  return <Page title="Tổng quan" actions={bc && <Btn onClick={() => nav('/bao-cao')}>Mở Báo cáo</Btn>}><Mo.Provider value={ngay ? mo : { ...mo, rows: undefined, nguoi: d?.team ? mo.nguoi : undefined }}>
    {hong ? <Body><Failed onRetry={tai} /></Body> : !d ? <Body><Loading /></Body> : <Body>
      <div className="kh-fx">{ngay && d.clinics.length > 1 && <Pick all="Mọi cơ sở" label="Cơ sở" value={f.cs} onChange={cs => set({ cs })} options={d.clinics.map(c => [String(c.id), c.name])} />}
        <span className="kh-mu">{luc(d.now)}. {ngay ? 'Tự làm mới mỗi phút. Bấm ô số để xem cách tính và từng dòng.' : d.team ? `Việc của nhóm hôm nay, và kết quả từ đầu tháng ${d.month}.` : `Việc của bạn hôm nay, và kết quả từ đầu tháng ${d.month}.`}</span></div>
      {ngay ? <><OSo items={d.kpis} /><div className="bc-chia"><div className="kh-stk">{d.cards.map(c => <Khoi key={c.title} c={c} />)}</div><div className="kh-stk">{d.side.map(c => <Khoi key={c.title} c={c} />)}</div></div></>
        : <><Luoi cards={[...d.cards, ...d.side]} />
          {d.blocks.map(b => <div key={b.name} className="kh-stk"><h2 className="bc-nhom">{d.blocks.length > 1 ? `${b.name}, tháng ${d.month}` : `Tháng ${d.month}`}</h2><OSo items={b.kpis} ten="tháng trước" /><Luoi cards={b.cards} /><p className="kh-mu kh-sm">{b.note}</p></div>)}</>}
    </Body>}
    {xem && <DongGoc ma={xem} params={{ clinic: f.cs || 'all', ...homNay(d.now) }} onClose={() => setXem(null)} />}
    {dat && <DatChiTieu onClose={() => setDat(false)} onDone={tai} />}
  </Mo.Provider></Page>
}
const homNay = v => { const d = new Date(v), s = `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}`; return { from: s, to: s } }
