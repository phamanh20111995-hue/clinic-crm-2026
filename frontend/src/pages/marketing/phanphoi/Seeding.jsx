import { useCallback, useEffect, useMemo, useState } from 'react'
import toast from 'react-hot-toast'
import { actSeed, deleteSeed, getSeeding } from '../../../api/marketing2'
import { useCatalog } from '../../../store/configStore'
import { Body, Btn, Card, DataTable, Empty, Failed, Kanban, Kpis, Loading, Menu, Modal, Pick, Search, Seg, Tag, dm, showErr, useUrlState } from '../../../components/khung'
import TimeFilter from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { nf, vnd } from '../ads'
import { useSeed } from '../../seeding/ctx'
import { ExpenseModal, LiveModal, NoteModal, ResultModal, SeedForm } from './SeedForms'
import SeedDrawer, { COLS, StatusTag } from './SeedDrawer'

const NEXT = { viet: 'Chuyển bước', duyet: 'Duyệt', cho: 'Chuyển bước', hien: 'Kết thúc' }
const plain = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase()

export default function Seeding({ creating, setCreating }) {
  const m = useSeed(), places = useCatalog('mkt_seed_place'), t = useTimeRange('mkt-seed', { def: 'mo' }), { from, to } = t.params
  const [f, set] = useUrlState({ xem: 'kb', q: '', nhom: '', an: 'fee', xep: '' }), [d, setD] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null), [openId, setOpen] = useState(null)
  const load = useCallback(() => getSeeding({ from, to }).then(r => { setD(r.data); setFailed(false) }).catch(() => setFailed(true)), [from, to])
  useEffect(() => { let on = true; getSeeding({ from, to }).then(r => { if (on) { setD(r.data); setFailed(false) } }).catch(() => on && setFailed(true)); return () => { on = false } }, [from, to, m.stamp])
  const place = c => places.find(i => i.code === c)?.name ?? c
  const rows = useMemo(() => { const w = plain(f.q).split(/\s+/).filter(Boolean); return (d?.posts ?? []).filter(x => (!f.nhom || x.group === +f.nhom) && w.every(k => plain(`${x.code} ${x.title} ${x.group_name}`).includes(k))) }, [d, f.q, f.nhom])
  if (!d) return <Body>{failed ? <Failed onRetry={load} /> : <Loading />}</Body>

  const done = msg => { toast.success(msg); m.refresh(); return load() }
  const act = async (x, action, data, msg) => { await actSeed(x.id, action, { status: x.status, ...data }); await done(msg) }
  const quick = (x, action, msg) => act(x, action, {}, msg).catch(e => { showErr(e); load() })
  const next = x => x.status === 'viet' ? quick(x, 'send', d.need_approve ? 'Đã gửi, báo Lead duyệt' : 'Đã chuyển sang Chờ nhóm duyệt') : x.status === 'duyet' ? quick(x, 'approve', 'Đã duyệt, báo người soạn gửi bài lên nhóm') : setAsk({ type: x.status === 'cho' ? 'live' : 'end', x })
  const menu = x => [
    ['Xem chi tiết', () => setOpen(x.id)],
    x.can_next && [{ viet: d.need_approve ? 'Gửi Lead duyệt' : 'Gửi nhóm duyệt', duyet: 'Duyệt', cho: 'Nhóm đã duyệt, dán link', hien: 'Kết thúc' }[x.status], () => next(x)],
    x.can_edit && (x.status === 'viet' || (d.manage && ['duyet', 'cho'].includes(x.status))) && ['Sửa', () => setAsk({ type: 'form', x })],
    ((x.status === 'duyet' && d.manage) || (x.status === 'cho' && x.can_edit)) && ['Trả lại để sửa', () => setAsk({ type: 'back', x })],
    x.can_edit && ['hien', 'xong'].includes(x.status) && ['Nhập kết quả', () => setAsk({ type: 'result', x })],
    x.can_edit && ['cho', 'hien'].includes(x.status) && [x.status === 'cho' ? 'Nhóm từ chối' : 'Bị gỡ', () => setAsk({ type: 'gone', x })],
    x.can_edit && ['cho', 'hien', 'xong'].includes(x.status) && (!x.expense || x.expense.status === 'tu_choi') && x.fee > 0 && ['Tạo đề xuất chi phí nhóm', () => setAsk({ type: 'expense', x })],
    x.can_reopen && ['Mở lại', () => quick(x, 'reopen', 'Đã mở lại')],
    x.can_edit && ['Tạo bài giống bài này', () => setAsk({ type: 'form', copy: x })],
    x.can_edit && x.status === 'viet' && ['Xoá', () => setAsk({ type: 'del', x })],
  ]
  const nextBtn = x => x.can_next && <Btn s onClick={e => { e.stopPropagation(); next(x) }}>{NEXT[x.status]}</Btn>
  const drop = (x, key) => {
    const at = k => COLS.findIndex(c => c[0] === k)
    if (key === 'go') return ['cho', 'hien'].includes(x.status) ? setAsk({ type: 'gone', x }) : toast.error('Chỉ bài đã gửi nhóm mới bị gỡ, từ chối.')
    if (key === 'viet' && ((x.status === 'duyet' && d.manage) || x.status === 'cho')) return setAsk({ type: 'back', x })
    const want = COLS[at(x.status) + 1]
    if (key === want?.[0] || (x.status === 'viet' && key === 'cho' && !d.need_approve)) return x.can_next ? next(x) : toast.error('Bước này do Lead duyệt.')
    toast.error(['xong', 'go'].includes(x.status) ? 'Bài đã xong. Lead bấm ⋯, chọn Mở lại.' : `Bước tiếp theo là "${want[1]}". Không nhảy bước được.`)
  }
  const columns = [
    { key: 'code', label: 'Mã', render: x => <span className="kh-mu" style={{ whiteSpace: 'nowrap' }}>{x.code}</span>, sort: x => x.id },
    { key: 'title', label: 'Bài', lock: true, min: 210, render: x => <button type="button" className="kh-lnk" onClick={() => setOpen(x.id)}>{x.title}</button>, sort: x => x.title },
    { key: 'group', label: 'Nhóm', min: 140, render: x => x.group_name, sort: x => x.group_name },
    { key: 'place', label: 'Nền tảng', render: x => <Tag color="#0369a1">{place(x.platform)}</Tag>, sort: x => place(x.platform) },
    { key: 'account', label: 'Đăng bằng', min: 120, render: x => x.account_name, sort: x => x.account_name },
    { key: 'program', label: 'Chương trình', min: 130, render: x => x.program_name || '—', sort: x => x.program_name || null },
    { key: 'date', label: 'Ngày', render: x => dm(x.date), sort: x => x.date },
    { key: 'status', label: 'Trạng thái', render: x => <StatusTag s={x.status} />, sort: x => COLS.findIndex(c => c[0] === x.status) },
    { key: 'comments', label: 'Bình luận', num: true, render: x => nf(x.comments), sort: x => x.comments },
    { key: 'messages', label: 'Khách nhắn', num: true, render: x => nf(x.messages), sort: x => x.messages },
    { key: 'leads', label: 'SĐT', num: true, render: x => nf(x.leads), sort: x => x.leads },
    { key: 'fee', label: 'Phí', num: true, render: x => (x.fee ? vnd(x.fee) : '—'), sort: x => x.fee },
    { key: 'link', label: 'Link', render: x => (x.link ? <a href={x.link} target="_blank" rel="noreferrer" className="kh-lnk" style={{ color: 'var(--c1)' }}>Mở bài</a> : '—') },
  ]
  const s = d.stats, post = d.posts.find(x => x.id === openId)
  return <Body>
    <Kpis items={[{ label: 'Đang hiện trên nhóm', value: nf(s.live), tone: 'ok' }, { label: 'Khách nhắn nick', value: nf(s.messages), tone: 'bl' }, { label: 'SĐT mới', value: nf(s.leads), tone: 'bl' }, { label: 'Phí nhóm', value: vnd(s.fee) }, { label: 'Chi phí / SĐT', value: s.leads && s.fee ? vnd(s.fee / s.leads) : '—', tone: 'bl' }]} />
    <div className="kh-fx">
      <Seg label="Cách xem" value={f.xem} onChange={xem => set({ xem })} options={[['kb', 'Kanban'], ['bang', 'Bảng chi tiết']]} />
        <Search value={f.q} onChange={q => set({ q })} placeholder="Tìm bài, nhóm" />
        <Pick all="Mọi nhóm" value={f.nhom} onChange={nhom => set({ nhom })} options={d.groups.filter(g => g.used).map(g => [String(g.id), g.name])} />
      <TimeFilter t={t} />
    </div>
    {!d.posts.length ? <Empty title={d.groups.length ? 'Chưa có bài seeding nào trong khoảng này' : 'Chưa có nhóm nào'}>{d.can_edit && (d.groups.length ? <Btn p onClick={() => setCreating(true)}>Tạo bài seeding</Btn> : <Btn p onClick={() => m.go('nick')}>Thêm nhóm, nick trước</Btn>)}</Empty>
          : f.xem === 'bang' ? <DataTable columns={columns} rows={rows} hidden={f.an.split(',').filter(Boolean)} onHidden={h => set({ an: h.join(',') || '-' })} sort={f.xep} onSort={xep => set({ xep })} actions={x => <span style={{ display: 'inline-flex', gap: 4, alignItems: 'center' }}>{nextBtn(x)}<Menu label={`Thao tác ${x.title}`} items={menu(x)} /></span>} />
            : <Kanban columns={COLS.map(([key, label, tone]) => ({ key, label, tone }))} items={rows} colOf={x => x.status} canDrag={x => x.can_edit} onDrop={drop} card={(x, drag) => (
              <article key={x.id} className={`kh-kc${drag['data-drag'] ? ' drag' : ''}`} tabIndex={0} onClick={() => setOpen(x.id)} onKeyDown={e => { if (e.key === 'Enter' && e.target === e.currentTarget) setOpen(x.id) }} {...drag}>
                <Menu label={`Thao tác ${x.title}`} items={menu(x)} />
                <h4>{x.title}</h4>
                <div className="kh-fx" style={{ gap: 4 }}><Tag color="#0369a1">{place(x.platform)}</Tag>{x.is_reply && <Tag plain>Trả lời câu hỏi</Tag>}</div>
                <div className="kh-mu kh-sm">{x.group_name}<br />Đăng bằng: {x.account_name}</div>
                {x.note && <div className="kh-bad kh-sm">{x.note}</div>}
                <div className="kh-kf"><span className="kh-sm">{dm(x.date)}</span>{['hien', 'xong'].includes(x.status) && <span className="kh-sm">{nf(x.comments)} bình luận, {nf(x.leads)} SĐT</span>}</div>
                {x.can_next && <div>{nextBtn(x)}</div>}
              </article>)} />}
    {post && <SeedDrawer x={post} group={d.groups.find(g => g.id === post.group)} place={place} onClose={() => setOpen(null)} actions={menu(post).slice(1).filter(i => i && i[0] !== 'Tạo bài giống bài này')} />}
    {(creating || ask?.type === 'form') && <SeedForm d={d} x={ask?.x} copy={ask?.copy} place={place} onClose={() => { setCreating(false); setAsk(null) }} onDone={done} />}
    {ask?.type === 'live' && <LiveModal x={ask.x} onClose={() => setAsk(null)} act={act} />}
    {['result', 'end'].includes(ask?.type) && <ResultModal x={ask.x} end={ask.type === 'end'} onClose={() => setAsk(null)} act={act} />}
    {['back', 'gone'].includes(ask?.type) && <NoteModal x={ask.x} type={ask.type} onClose={() => setAsk(null)} act={act} />}
    {ask?.type === 'expense' && <ExpenseModal x={ask.x} onClose={() => setAsk(null)} act={act} />}
    {ask?.type === 'del' && <Modal title={`Xoá "${ask.x.title}"?`} submitText="Xoá" danger onClose={() => setAsk(null)} onSubmit={async () => { await deleteSeed(ask.x.id); await done('Đã xoá') }}><div>Bài đang soạn bị xoá hẳn, không lấy lại được.</div></Modal>}
  </Body>
}
