/* Báo cáo: theo kỳ, so kỳ trước, từng cơ sở, từng bộ phận, từng người. */
import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { IconChevronLeft, IconDownload } from '@tabler/icons-react'
import toast from 'react-hot-toast'
import api from '../../api/client'
import { getPerson, getReport, getReportBase } from '../../api/kpi'
import TimeFilter from '../../components/common/TimeFilter'
import useTimeRange from '../../components/common/useTimeRange'
import { Body, Btn, Empty, Failed, HeadActions, Loading, Page, Pick, Seg, Tag, showErr, useUrlState } from '../../components/khung'
import { useCan } from '../../store/configStore'
import { addDays, previousRange } from '../../utils/timeRange'
import { useTai } from '../ketoan/chung'
import { ChonO, DatChiTieu, DongGoc } from './hop'
import { Luoi, Mo, OSo, xuatExcel } from './khoi'

const TEN = { sum: 'Tổng hợp', money: 'Doanh thu', customers: 'Khách hàng', visits: 'Lịch hẹn', services: 'Dịch vụ, kho', people: 'Nhân viên', branches: 'Cơ sở' }
export default function BaoCaoPage() {
  const can = useCan(), nav = useNavigate(), [b, tai, hong] = useTai(getReportBase, ''), [f, set] = useUrlState({ tab: '', cs: '', bp: '', ng: '' }), [xem, setXem] = useState(null), [dat, setDat] = useState(null), [chon, setChon] = useState(false), [o, setO] = useState(null), t = useTimeRange('bao-cao', { def: 'mo' })
  useEffect(() => { api.get('/api/auth/ui-prefs/').then(r => setO(Array.isArray(r.data?.bao_cao_o) ? r.data.bao_cao_o : [])).catch(() => setO([])) }, [])
  const tab = b?.tabs.includes(f.tab) ? f.tab : b?.tabs[0], range = t.all ? [addDays(t.now, -1800), t.now] : t.range, [pa, pb] = previousRange(range, t.now), kha = !t.all
  const params = { from: range[0], to: range[1], ...(kha ? { prev_from: pa, prev_to: pb } : {}), clinic: f.cs || 'all' }, nguoi = tab === 'people' && f.bp && f.ng
  const [d, taiLai, loi] = useTai(() => (!tab ? null : (nguoi ? getPerson(f.bp, f.ng, params) : getReport(tab, { ...params, ...(tab === 'people' && f.bp ? { dept: f.bp } : {}) })).then(x => ({ ...x, khoa }))), JSON.stringify([tab, params, tab === 'people' && [f.bp, f.ng]]))
  const khoa = JSON.stringify([tab, tab === 'people' && [f.bp, f.ng]]), co = d && d.khoa === khoa
  const mo = useMemo(() => ({ tu: 'baocao', rows: b && !b.team ? setXem : undefined, nguoi: (bp, ng) => set({ tab: 'people', bp, ng: String(ng) }), bp: bp => set({ tab: 'people', bp, ng: '' }), sang: x => { const [k, bp = ''] = x.split(':'); set({ tab: k, bp, ng: '' }) }, datMucTieu: b?.goals ? () => setDat({}) : undefined }), [b, set])
  if (hong || !b) return <Page title="Báo cáo"><Body>{hong ? <Failed onRetry={tai} /> : <Loading />}</Body></Page>
  if (!tab) return <Page title="Báo cáo"><Body><Empty title="Chưa có báo cáo nào cho bạn">Kết quả của bạn nằm ở Tổng quan.</Empty></Body></Page>
  const bo = co && tab === 'people' && !nguoi && d.dept, tenBo = bo && d.depts.find(x => x.code === bo)?.name
  const mot = b.team && co && d.depts?.length === 1, tenTab = nguoi && co ? d.name : TEN[tab]
  const dung = o?.length ? o : co && d.first, kpis = co ? (tab === 'sum' ? d.kpis.filter(x => dung?.includes(x.key)) : d.kpis) : []
  const cards = co ? d.cards.map(c => (c.title === 'Từng người' && b.goals && d.goals?.length ? { ...c, datChiTieu: () => setDat({ dept: bo, ten: tenBo }) } : c)) : []
  const luuO = async v => { await api.patch('/api/auth/ui-prefs/', { bao_cao_o: v }); setO(v); toast.success('Đã lưu ô số của bạn') }
  return <Page title="Báo cáo" groups={[{ key: 'bc', label: 'Báo cáo', tabs: b.tabs.map(k => ({ key: k, label: TEN[k], title: k === tab ? tenTab : undefined })) }]} tab={tab} onTab={k => set({ tab: k, bp: '', ng: '' })}>
    <Mo.Provider value={mo}><HeadActions>{tab === 'sum' && <Btn disabled={!co} onClick={() => setChon(true)}>Chọn ô số</Btn>}{can('settings.update') && <Btn onClick={() => nav('/cai-dat?trang=bao-cao')}>Cài đặt</Btn>}<Btn disabled={!co} onClick={() => { try { xuatExcel(`bao-cao-${tab}-${range.join('_')}`, `${tenTab}${tenBo ? `, ${tenBo}` : ''}, ${t.text}`, { kpis, cards: d.cards }) } catch (e) { showErr(e) } }}><IconDownload size={16} />Xuất Excel</Btn></HeadActions>
      <Body>
        <div className="kh-fx">{nguoi && <Btn onClick={() => set({ ng: '' })}><IconChevronLeft size={16} />{co ? d.dept_name : 'Quay lại'}</Btn>}{nguoi && co && d.people.length > 1 && <Pick label="Người" value={f.ng} onChange={ng => set({ ng })} options={d.people.map(x => [String(x.id), x.name])} />}<TimeFilter t={t} />
          {b.clinics.length > 1 && !nguoi && tab !== 'branches' && <Pick all="Mọi cơ sở" label="Cơ sở" value={f.cs} onChange={cs => set({ cs })} options={b.clinics.map(c => [String(c.id), c.name])} />}
          {nguoi && co && <><Tag tone="vi" plain>{d.dept_name}</Tag>{d.clinic && <Tag>{d.clinic}</Tag>}</>}{mot && !nguoi && <Tag tone="vi" plain>Nhóm {d.depts[0].name}</Tag>}
          <span className="kh-mu">{kha ? `So với ${pa.slice(8)}/${pa.slice(5, 7)}${pa.slice(0, 4) === pb.slice(0, 4) ? '' : `/${pa.slice(0, 4)}`} đến ${pb.slice(8)}/${pb.slice(5, 7)}/${pb.slice(0, 4)}` : 'Năm năm gần nhất'}</span>{!b.team && tab !== 'people' && tab !== 'branches' && <span className="kh-mu kh-r">Bấm ô số để xem cách tính và từng dòng</span>}</div>
        {tab === 'people' && !nguoi && co && d.depts.length > 1 && <div className="bc-bp"><Seg label="Bộ phận" value={d.dept ?? ''} onChange={bp => set({ bp })} options={[['', 'Tất cả'], ...d.depts.map(x => [x.code, x.name])]} /></div>}
        {loi ? <Failed onRetry={taiLai} /> : !co ? <Loading /> : <><OSo items={kpis} ten="kỳ trước" /><Luoi cards={cards} />{nguoi && <p className="kh-mu kh-sm">{d.note}</p>}</>}
      </Body>
      {xem && <DongGoc ma={xem} params={params} onClose={() => setXem(null)} />}
      {dat && <DatChiTieu {...dat} onClose={() => setDat(null)} onDone={taiLai} />}
      {chon && <ChonO items={d.kpis} chon={dung} macDinh={d.first} onClose={() => setChon(false)} onSave={luuO} />}
    </Mo.Provider></Page>
}
