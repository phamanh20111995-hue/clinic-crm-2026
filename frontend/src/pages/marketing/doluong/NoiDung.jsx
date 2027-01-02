import { useCallback, useEffect, useState } from 'react'
import TimeFilter from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { getPosts } from '../../../api/marketing2'
import { useCatalog } from '../../../store/configStore'
import { Body, Btn, Failed, HeadActions, Kpis, Loading, Pick, Seg, Tag, dm, useUrlState } from '../../../components/khung'
import { nf, toExcel } from '../ads'
import { Table } from '../quangcao/theodoi'
import '../quangcao/theodoi.css'
import NhapBai from '../viec/NhapBai'
import { KetQua } from '../viec/TungKenh'
import { Channels, useMkt } from '../viec/shared'

const BY = [['bai', 'Từng bài'], ['pil', 'Trụ cột'], ['stg', 'Mục đích'], ['ch', 'Kênh'], ['cw', 'Người viết']]
const dec = (v, n) => v.toFixed(n).replace('.', ','), sum = (l, k) => l.reduce((s, p) => s + (p[k] || 0), 0)
const num = v => (v == null ? <span className="kh-mu">—</span> : nf(v)), value = p => (p.value == null ? '—' : p.by === 'view' ? nf(p.value) : dec(p.value, p.by === 'msg' ? 2 : 1))
const care = p => (p.save == null && p.share == null ? null : (p.save || 0) + (p.share || 0))

/** Bài nào tốt so với các bài cùng kênh, cùng loại, chấm theo mục đích của bài. */
export default function NoiDung() {
  const m = useMkt(), t = useTimeRange('mktnd', { def: 'd30' }), [f, set] = useUrlState({ theo: 'bai', kenh: '', kq: '' }), [d, setD] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null), [nhap, setNhap] = useState(false)
  const pillars = useCatalog('mkt_pillar'), stages = useCatalog('mkt_stage'), { from, to } = t.params
  const load = useCallback(() => getPosts({ from, to }), [from, to])
  const run = useCallback(() => { let on = true; load().then(r => { if (on) { setD(r.data); setFailed(false) } }).catch(() => on && setFailed(true)); return () => { on = false } }, [load])
  useEffect(() => run(), [run, m.stamp])
  const nameOf = (l, c, none) => l.find(i => i.code === c)?.name ?? none, ch = c => m.channelOf[c]?.name ?? c
  const head = <div className="kh-fx"><Seg label="Xem theo" value={f.theo} onChange={theo => set({ theo })} options={BY} /><TimeFilter t={t} />{f.theo === 'bai' && d && <><Pick all="Mọi kênh" value={f.kenh} onChange={kenh => set({ kenh })} options={[...new Set(d.results.map(p => p.channel))].map(c => [c, ch(c)])} /><Pick all="Mọi kết quả" value={f.kq} onChange={kq => set({ kq })} options={[...new Set(d.results.map(p => p.verdict[0]))].map(k => [k, k])} /></>}</div>
  if (!d) return <Body>{head}{failed ? <Failed onRetry={run} /> : <Loading />}</Body>
  const all = d.results, group = { pil: p => nameOf(pillars, p.pillar, 'Chưa chọn trụ cột'), stg: p => nameOf(stages, p.stage, 'Chưa chọn mục đích'), ch: p => ch(p.channel), cw: p => p.writer_name || 'Chưa giao ai' }
  const agg = k => { const o = new Map(); all.forEach(p => { const n = group[k](p); o.set(n, [...(o.get(n) ?? []), p]) }); return [...o].map(([n, a]) => { const has = a.filter(p => p.view && p.msg != null); return { n, a, view: sum(a, 'view'), msg: sum(a, 'msg'), leads: sum(a, 'leads'), good: a.filter(p => p.verdict[0] === 'Tốt').length, rate: has.length ? sum(has, 'msg') / sum(has, 'view') * 1000 : null, sure: has.length } }) }
  const best = agg('pil').filter(x => x.sure > 1 && x.rate).sort((a, b) => b.rate - a.rate)[0], none = all.filter(p => p.verdict[0] === 'Chưa nhập số').length
  const rows = all.filter(p => (!f.kenh || p.channel === f.kenh) && (!f.kq || p.verdict[0] === f.kq)), groups = f.theo === 'bai' ? [] : agg(f.theo).sort((a, b) => b.leads - a.leads || b.msg - a.msg), title = BY.find(b => b[0] === f.theo)?.[1]
  const excel = () => (f.theo === 'bai' ? toExcel('noi-dung', ['Bài', 'Kênh', 'Ngày đăng', 'Mục đích', 'Xem', 'Lưu', 'Chia sẻ', 'Bình luận', 'Tin nhắn', 'SĐT', 'Chấm theo', 'Điểm', 'Kết quả', 'So mức giữa'], rows.map(p => [p.title, ch(p.channel), p.due, nameOf(stages, p.stage, ''), p.view, p.save, p.share, p.comment, p.msg, p.leads, p.by_name, p.value == null ? '' : Math.round(p.value * 100) / 100, p.verdict[0], p.ratio == null ? '' : Math.round(p.ratio * 100) / 100]))
    : toExcel(`noi-dung-theo-${f.theo}`, [title, 'Số bài', 'Bài tốt', 'Lượt xem', 'Tin nhắn', 'Tin trên 1.000 xem', 'SĐT'], groups.map(x => [x.n, x.a.length, x.good, x.view, x.msg, x.rate == null ? '' : Math.round(x.rate * 100) / 100, x.leads])))
  return <Body>{head}{d.can_result && <HeadActions><Btn p onClick={() => setNhap(true)}>Nhập số bài đăng từ file</Btn></HeadActions>}{nhap && <NhapBai channel={f.kenh} onClose={() => setNhap(false)} />}
    <Kpis items={[{ label: 'Bài đã đăng', value: nf(all.length), sub: 'Đăng mấy kênh tính mấy bài' }, { label: 'Lượt xem', value: nf(sum(all, 'view')) }, { label: 'Tin nhắn', value: nf(sum(all, 'msg')), tone: 'bl' }, { label: 'SĐT mới từ bài', value: nf(sum(all, 'leads')), tone: 'bl', sub: 'Khách được chọn đến từ bài' }]} />
    {best && <div className="kh-note">Trụ cột <b>{best.n}</b> ra tin nhắn tốt nhất: {dec(best.rate, 2)} tin trên 1.000 lượt xem.</div>}
    {none > 0 && <div className="kh-note wa kh-fx"><span><b>{none} bài chưa nhập kết quả</b> nên chưa chấm được.</span>{f.theo === 'bai' && f.kq !== 'Chưa nhập số' && <span className="kh-r"><Btn s onClick={() => set({ kq: 'Chưa nhập số', kenh: '' })}>Xem các bài này</Btn></span>}</div>}
    <section className="kh-card"><div className="kh-hd"><h3>{f.theo === 'bai' ? 'Từng bài' : `Theo ${title.toLowerCase()}`}</h3><span className="kh-r"><Btn s disabled={!all.length} onClick={excel}>Xuất Excel</Btn></span></div>
      {f.theo === 'bai' ? <Table cols={[['Bài'], ['Kênh'], ['Mục đích'], ['Xem', 1], ['Lưu, chia sẻ', 1], ['Bình luận', 1], ['Tin nhắn', 1], ['SĐT', 1], ['Chấm theo'], ['Kết quả'], d.can_result && ['']]}>{rows.map(p => <tr key={`${p.id}${p.channel}`}>
        <td style={{ minWidth: 190 }}><button type="button" className="kh-lnk" onClick={() => m.show(p.id)}>{p.title}</button><div className="kh-mu kh-sm">{[dm(p.due), p.writer_name && `${p.writer_name} viết`, p.maker_name && `${p.maker_name} ${p.media === 'video' ? 'dựng' : 'làm hình'}`].filter(Boolean).join(', ')}{p.link && <> · <a href={p.link} style={{ whiteSpace: 'nowrap' }} target="_blank" rel="noreferrer">Mở bài</a></>}</div></td>
        <td><Channels codes={[p.channel]} /></td><td>{nameOf(stages, p.stage, '—')}</td><td className="n">{num(p.view)}</td><td className="n">{num(care(p))}</td><td className="n">{num(p.comment)}</td><td className="n">{num(p.msg)}</td><td className="n">{nf(p.leads)}</td>
        <td className="kh-sm" style={{ whiteSpace: 'normal', minWidth: 130 }}>{p.by_name}{p.value != null && <div className="td-b">{value(p)}</div>}</td><td><Tag tone={p.verdict[1]} plain={!p.verdict[1]}>{p.verdict[0]}</Tag>{p.ratio != null && <div className="kh-mu kh-sm">{dec(p.ratio, 2)} lần mức giữa</div>}</td>
        {d.can_result && <td className="n"><Btn s onClick={() => setAsk(p)}>{p.verdict[0] === 'Chưa nhập số' ? 'Nhập số' : 'Sửa số'}</Btn></td>}</tr>)}{!rows.length && <tr><td colSpan={11} className="kh-mu">{all.length ? 'Không có bài nào khớp bộ lọc.' : 'Chưa có bài nào đăng trong khoảng này.'}</td></tr>}</Table>
        : <Table cols={[[title], ['Số bài', 1], ['Bài tốt', 1], ['Lượt xem', 1], ['Tin nhắn', 1], ['Tin trên 1.000 xem', 1], ['SĐT', 1]]}>{groups.map(x => <tr key={x.n}><td><b>{x.n}</b></td><td className="n">{x.a.length}</td><td className="n">{x.good}</td><td className="n">{nf(x.view)}</td><td className="n">{nf(x.msg)}</td><td className="n">{x.rate == null ? '—' : dec(x.rate, 2)}</td><td className="n">{nf(x.leads)}</td></tr>)}{!groups.length && <tr><td colSpan={7} className="kh-mu">Chưa có bài nào đăng trong khoảng này.</td></tr>}</Table>}
      <div className="kh-pag kh-mu kh-sm">So với mức giữa của các bài cùng kênh, cùng loại, sau ít nhất {d.days} ngày đăng. Tốt từ {dec(d.good / 100, 1)} lần, Kém dưới {dec(d.bad / 100, 1)} lần. Mẫu quảng cáo chấm riêng ở tab Mẫu quảng cáo.{d.more && ' Chỉ hiện 1.000 bài mới nhất.'}</div></section>
    {ask && <KetQua task={ask} channel={ask.channel} value={ask} onClose={() => setAsk(null)} />}
  </Body>
}
