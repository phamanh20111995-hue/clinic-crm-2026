import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import toast from 'react-hot-toast'
import { actConversation, deleteConversation, getConversation, getInbox, saveConversation } from '../../api/trucpage'
import TimeFilter from '../../components/common/TimeFilter'
import useTimeRange from '../../components/common/useTimeRange'
import { Avatar, Body, Btn, DataTable, Empty, Failed, Kanban, Kpis, Loading, Menu, Modal, Pick, Search, Seg, Tag, showErr, useUrlState } from '../../components/khung'
import { useSetting } from '../../store/configStore'
import { nf } from '../marketing/ads'
import { dmt } from '../marketing/viec/shared'
import BenPhai from './BenPhai'
import Chat from './Chat'
import { BookForm, CareForm, ChatForm, DropForm, HoldForm, LinkForm } from './Forms'
import { PageTag, STATUS, STEPS, StatusTag, StepTag, VIEWS, ago, nameOf, order, span, useTruc } from './chung'

const POLL = 15000
const Wait = ({ c, sla }) => (c.wait === null ? null : <span className={c.wait > sla ? 'kh-bad' : 'kh-warn'}>chờ {c.wait < 1 ? 'dưới 1 phút' : span(c.wait)}</span>)

export default function HoiThoai({ onCount, onNew }) {
  const { base, stamp, refresh } = useTruc(), t = useTimeRange('truc', { def: 'mo' }), { from, to } = t.params, sla = useSetting('inbox.sla', 5)
  const [f, set] = useUrlState({ xem: 'hd', q: '', ht: '', kenh: '', tt: '', ai: '', hd: '' }), [d, setD] = useState(null), [failed, setFailed] = useState(false), [cur, setCur] = useState(null), [ask, setAsk] = useState(null)
  const [q, setQ] = useState(f.q), id = +f.hd || null, open = useRef(id), last = useRef(0)
  open.current = id
  useEffect(() => { const h = setTimeout(() => q !== f.q && set({ q }), 300); return () => clearTimeout(h) }, [q])            // eslint-disable-line react-hooks/exhaustive-deps
  const load = useCallback(() => { const n = ++last.current; return getInbox({ from, to, q: f.q }).then(r => { if (n !== last.current) return; setD(r.data); onCount(r.data.count); setFailed(false) }).catch(() => n === last.current && setFailed(true)) }, [from, to, f.q, onCount])
  useEffect(() => { load(); const h = setInterval(load, POLL); return () => clearInterval(h) }, [load, stamp])
  const pull = useCallback(() => {
    if (!id) return
    getConversation(id).then(r => { if (open.current !== id) return; setCur(r.data); if (r.data.unread && r.data.can_edit) actConversation(id, 'read').then(load).catch(() => {}) }).catch(e => { if (open.current === id && e.response?.status === 404) { toast.error('Hội thoại này không còn hoặc đã giao cho người khác.'); setCur(null); set({ hd: '' }) } })
  }, [id, load, set])
  useEffect(() => { if (!id) { setCur(null); return } pull(); const h = setInterval(pull, POLL); return () => clearInterval(h) }, [pull, id, stamp])

  const views = useMemo(() => VIEWS(base.me, sla), [base.me, sla]), all = useMemo(() => [...(d?.results ?? [])].sort(order), [d])
  const pre = useMemo(() => all.filter(c => (!f.kenh || c.page === f.kenh) && (!f.tt || c.status === f.tt) && (!f.ai || (f.ai === '0' ? !c.user : c.user === +f.ai))), [all, f.kenh, f.tt, f.ai])
  const rows = useMemo(() => pre.filter((views.find(v => v[0] === f.ht) ?? views[0])[2]), [pre, views, f.ht])
  if (!d) return <Body>{failed ? <Failed onRetry={load} /> : <Loading />}</Body>

  /** Mọi thao tác xong đều qua đây: hội thoại đang mở lấy bản mới, danh sách tải lại. */
  const done = (x, msg) => { if (msg) toast.success(msg); if (x?.gone) { setCur(null); set({ hd: '' }) } else if (x?.id && x.id === open.current) setCur(x); load() }
  const act = (c, action, data, msg) => actConversation(c.id, action, data).then(r => done(r.data, msg)).catch(e => { showErr(e); load() })
  const ask1 = type => c => setAsk({ type, c })
  /** Form cần đủ hồ sơ khách thì tải chi tiết trước. */
  const askFull = type => c => (c.messages ? setAsk({ type, c }) : getConversation(c.id).then(r => setAsk({ type, c: r.data })).catch(showErr))
  const show = c => set({ xem: 'hd', hd: String(c.id) })
  const menu = c => (!c.can_edit ? [] : [
    c.wait !== null && ['Đã trả lời trên trang', () => act(c, 'out', { text: 'Đã trả lời trên trang' }, 'Đã ghi')],
    c.user !== base.me && base.people.some(p => p.id === base.me) && ['Nhận về mình', () => saveConversation(c.id, { user: base.me }).then(r => done(r.data, 'Đã nhận')).catch(showErr)],
    ['Tạm giữ, hẹn nhắn lại', () => ask1('hold')(c)],
    c.status !== 'xong' && ['Hoàn tất', () => saveConversation(c.id, { status: 'xong' }).then(r => done(r.data, 'Đã hoàn tất')).catch(showErr)],
    c.status === 'xong' && ['Mở lại', () => act(c, 'reopen', {}, 'Đã mở lại')],
    !c.customer && ['Gắn khách có sẵn', () => ask1('link')(c)],
    c.customer && base.book && ['Đặt lịch', () => askFull('book')(c)],
    !c.customer && !c.reason && ['Không tiềm năng', () => ask1('drop')(c)],
    ['Sửa', () => ask1('form')(c)],
    c.can_delete && c.manual && !c.is_lead && ['Xoá', () => ask1('del')(c)],
  ].filter(Boolean))
  const drop = (c, key) => {
    if (c.step === 'co') return toast.error('Khách đã có hồ sơ nên không kéo lại được.')
    if (key === 'bo') return ask1('drop')(c)
    if (key === 'co') { show(c); return toast(c.phone ? 'Bấm Tạo khách, giao Tele ở cột bên phải.' : 'Nhập số điện thoại ở cột bên phải rồi tạo khách.') }
    if (c.step === 'bo') return act(c, 'reopen', {}, 'Đã mở lại')
    if (key === 'so') { show(c); return toast('Thêm ảnh khách gửi vào hội thoại thì thẻ tự sang bước này.') }
    if (key === 'anh' && c.step === 'moi') return act(c, 'out', { text: 'Đã trả lời trên trang' }, 'Đã ghi')
    toast.error('Không lùi lại bước này được.')
  }
  const kenh = <Pick all="Mọi trang" value={f.kenh} onChange={v => set({ kenh: v })} options={base.pages.map(p => [p.code, p.name])} />, tt = <Pick all="Mọi trạng thái" value={f.tt} onChange={v => set({ tt: v })} options={STATUS} />
  const ht = <Pick label="Hiển thị" value={f.ht} onChange={v => set({ ht: v })} options={views.map(([k, l, fn]) => [k, `${l} (${pre.filter(fn).length})`])} />
  const none = !d.results.length && !f.q
  const w = all.filter(c => c.wait !== null)
  return <Body>
    <div className="kh-fx"><Seg label="Cách xem" value={f.xem} onChange={xem => set({ xem })} options={[['hd', 'Hội thoại'], ['kb', 'Kanban'], ['bang', 'Bảng chi tiết']]} />
      {f.xem !== 'hd' && <><Search value={q} onChange={setQ} placeholder="Tìm tên, số, nội dung" />{ht}{kenh}{tt}</>}
      {base.all && <Pick all="Mọi người" value={f.ai} onChange={ai => set({ ai })} options={[['0', 'Chưa ai nhận'], ...base.people.map(p => [String(p.id), p.name])]} />}<TimeFilter t={t} />
      {!base.pages.some(p => p.connected) && <span className="kh-r kh-mu kh-sm">Chưa nối trang nào, đang ghi tay</span>}</div>
    {d.more && <div className="kh-note wa">Nhiều quá nên chỉ hiện 600 hội thoại mới nhất. Chọn khoảng ngắn hơn.</div>}
    {none ? <Empty title="Chưa có khách nhắn trong khoảng này">{base.work && <Btn p onClick={onNew}>Thêm khách nhắn</Btn>}</Empty>
      : f.xem === 'hd' ? <div className={`kh-fill tp-ib${id ? ' sel' : ''}`}>
        <section aria-label="Danh sách hội thoại"><div className="tp-top"><Search value={q} onChange={setQ} placeholder="Tìm tên, số, nội dung" />{ht}<div className="tp-pair">{kenh}{tt}</div></div>
          <div className="tp-sc">{rows.map(c => <button key={c.id} type="button" aria-current={c.id === id || undefined} className={`tp-iv${c.id === id ? ' on' : ''}${c.unread ? ' un' : ''}`} onClick={() => set({ hd: String(c.id) })}><Avatar name={nameOf(c)} />
            <span style={{ minWidth: 0 }}><span className="l"><b>{nameOf(c)}</b>{c.wait !== null ? <Wait c={c} sla={sla} /> : <span className="kh-mu">{ago(c.last_at)}</span>}</span><p>{c.last_side === 'n' && 'Bạn: '}{c.last_text || 'Khách cho số ngay'}</p><span className="tp-tags"><PageTag code={c.page} />{c.due ? <Tag tone="rd">Đến giờ nhắn lại</Tag> : <StatusTag s={c.status} />}{c.customer && <Tag plain tone="vi">Đã có hồ sơ</Tag>}</span></span></button>)}
            {!rows.length && <div className="kh-bd kh-mu">Không có hội thoại khớp.</div>}</div></section>
        {cur && cur.id === id ? <><Chat c={cur} onDone={done} menu={menu(cur)} onBack={() => set({ hd: '' })} /><BenPhai key={cur.id} c={cur} onDone={done} open={type => setAsk({ type, c: cur })} /></> : <section style={{ gridColumn: 'span 2' }}>{id ? <Loading /> : <Empty title="Chọn một hội thoại ở bên trái" />}</section>}
      </div> : <>
        <Kpis items={[{ label: 'Đang chờ trả lời', value: nf(w.length), tone: w.length ? 'wa' : '' }, { label: `Chờ quá ${sla} phút`, value: nf(w.filter(c => c.wait > sla).length), tone: w.some(c => c.wait > sla) ? 'rd' : '' }, { label: 'Đến giờ nhắn lại', value: nf(all.filter(c => c.due).length) }, { label: 'Chưa ai nhận', value: nf(all.filter(c => !c.user && c.status !== 'xong').length) }, { label: 'Ra khách mới', value: nf(all.filter(c => c.is_lead).length), tone: 'ok' }]} />
        {f.xem === 'kb' ? <Kanban columns={STEPS.map(([key, label, tone]) => ({ key, label, tone }))} items={rows} colOf={c => c.step} canDrag={c => c.can_edit && c.step !== 'co'} onDrop={drop} card={(c, drag) => <article key={c.id} className={`kh-kc${c.wait > sla || c.due ? ' late' : ''}${drag['data-drag'] ? ' drag' : ''}`} tabIndex={0} onClick={() => show(c)} onKeyDown={e => { if (e.key === 'Enter' && e.target === e.currentTarget) show(c) }} {...drag}>
          {c.can_edit && <Menu label={`Thao tác ${c.name}`} items={menu(c)} />}<h4>{nameOf(c)}</h4><div className="tp-tags"><PageTag code={c.page} />{c.step === 'anh' && c.phone && <Tag tone="ok">Đã có số</Tag>}</div>
          <div className="kh-sm" style={{ overflowWrap: 'anywhere' }}>{c.last_side === 'n' && 'Bạn: '}{c.last_text}</div>{(c.program_name || c.origin_name) && <div className="kh-mu kh-sm">{c.program_name || c.origin_name}</div>}{c.reason && <div className="kh-sm">{c.reason}</div>}
          <div className="kh-kf">{c.wait !== null ? <Tag tone={c.wait > sla ? 'rd' : 'wa'}><Wait c={c} sla={sla} /></Tag> : c.due ? <Tag tone="rd">Đến giờ nhắn lại</Tag> : c.status === 'giu' ? <Tag tone="wa">{c.remind_at ? `Nhắn lại ${dmt(c.remind_at)}` : 'Tạm giữ'}</Tag> : <span className="kh-mu kh-sm">{ago(c.last_at)}</span>}{c.user ? <Avatar name={c.user_name} /> : c.status !== 'xong' && <span className="kh-bad kh-sm">Chưa ai nhận</span>}</div></article>} />
          : <DataTable rows={rows} actions={c => c.can_edit && <Menu label={`Thao tác ${c.name}`} items={menu(c)} />} empty="Không có hội thoại khớp." columns={[
            { key: 'name', label: 'Khách', min: 140, render: c => <button type="button" className="kh-lnk" onClick={() => show(c)}>{nameOf(c)}</button> }, { key: 'page', label: 'Trang', render: c => <PageTag code={c.page} /> }, { key: 'text', label: 'Tin cuối', min: 220, render: c => <>{c.last_side === 'n' && 'Bạn: '}{c.last_text}</> },
            { key: 'from', label: 'Đến từ', min: 150, render: c => c.program_name || c.origin_name || <span className="kh-mu">Chưa rõ</span> }, { key: 'step', label: 'Bước', render: c => <StepTag s={c.step} /> }, { key: 'status', label: 'Hội thoại', render: c => <StatusTag s={c.status} /> },
            { key: 'user', label: 'Phụ trách', render: c => c.user_name || <span className="kh-bad">Chưa ai nhận</span> }, { key: 'wait', label: 'Đang chờ', num: true, render: c => (c.wait === null ? '—' : <Wait c={c} sla={sla} />) }, { key: 'at', label: 'Gần nhất', render: c => dmt(c.last_at) }]} />}
      </>}
    {ask?.type === 'form' && <ChatForm c={ask.c} onClose={() => setAsk(null)} onSaved={x => { if (x.id === open.current) setCur(x) }} />}
    {ask?.type === 'link' && <LinkForm c={ask.c} onClose={() => setAsk(null)} onDone={done} />}
    {ask?.type === 'book' && ask.c.card && <BookForm c={ask.c} onClose={() => setAsk(null)} onDone={done} />}
    {ask?.type === 'drop' && <DropForm c={ask.c} onClose={() => setAsk(null)} onDone={done} />}
    {ask?.type === 'hold' && <HoldForm c={ask.c} onClose={() => setAsk(null)} onDone={done} />}
    {ask?.type === 'care' && <CareForm c={ask.c} onClose={() => setAsk(null)} onDone={done} />}
    {ask?.type === 'del' && <Modal title={`Xoá "${nameOf(ask.c)}"?`} danger submitText="Xoá" onClose={() => setAsk(null)} onSubmit={async () => { await deleteConversation(ask.c.id); toast.success('Đã xoá'); set({ hd: '' }); refresh() }}><div>Xoá cả tin nhắn trong hội thoại, không lấy lại được. Chỉ xoá khi nhập nhầm; khách không mua thì chọn Không tiềm năng.</div></Modal>}
  </Body>
}
