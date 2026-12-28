import { useEffect, useRef, useState } from 'react'
import { IconArrowLeft, IconExternalLink, IconPhoto, IconSend, IconX } from '@tabler/icons-react'
import { actConversation, saveConversation } from '../../api/trucpage'
import { getReplies } from '../../api/marketing2'
import { Btn, Menu, Seg, Tag, showErr } from '../../components/khung'
import { useCan } from '../../store/configStore'
import { copy } from '../cai-dat/nhansu/chung'
import { PageTag, STATUS, nameOf, span, useTruc } from './chung'

const hm = v => new Date(v).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })
const dayOf = v => new Date(v).toLocaleDateString('vi-VN', { weekday: 'long', day: '2-digit', month: '2-digit', year: 'numeric' })

export default function Chat({ c, onDone, menu, onBack }) {
  const { base } = useTruc(), live = !c.manual && base.pages.find(p => p.code === c.page)?.connected, box = useRef(null), n = c.messages.length, down = () => { if (box.current) box.current.scrollTop = box.current.scrollHeight }
  useEffect(down, [c.id, n])
  const save = (d, msg) => saveConversation(c.id, d).then(r => onDone(r.data, msg)).catch(showErr)
  const file = m => actConversation(c.id, 'file', { message: m.id }).then(r => onDone(r.data, 'Đã đưa ảnh vào hồ sơ khách')).catch(showErr)
  return <section aria-label="Hội thoại">
    <div className="tp-hd"><button type="button" className="kh-btn s tp-back" onClick={onBack}><IconArrowLeft size={15} />Danh sách</button>
      <div><b>{nameOf(c)}</b><div className="tp-tags"><PageTag code={c.page} />{c.wait !== null && <Tag tone="wa">Chờ {c.wait < 1 ? 'dưới 1 phút' : span(c.wait)}</Tag>}{c.reason && <Tag plain>{c.reason}</Tag>}</div></div>
      <span className="kh-r kh-fx">{c.link && <a className="kh-btn s" href={c.link} target="_blank" rel="noreferrer"><IconExternalLink size={15} />Mở trên trang</a>}
        <select className="kh-in w0" aria-label="Người phụ trách" disabled={!c.can_edit} value={c.user ?? ''} onChange={e => save({ user: e.target.value ? +e.target.value : null }, 'Đã đổi người phụ trách')}><option value="">Chưa ai nhận</option>{c.user && !base.people.some(p => p.id === c.user) && <option value={c.user}>{c.user_name}</option>}{base.people.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
        <select className="kh-in w0" aria-label="Trạng thái hội thoại" disabled={!c.can_edit} value={c.status} onChange={e => save({ status: e.target.value }, 'Đã đổi trạng thái')}>{STATUS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
        {c.can_edit && <Menu label={`Thao tác ${c.name}`} items={menu} />}</span></div>
    <div className="tp-sc tp-ms" ref={box}>{!n && <div className="tp-day">Khách cho số ngay, chưa ghi tin nào.</div>}{c.messages.map((m, i) => <div key={m.id}>
      {(!i || dayOf(c.messages[i - 1].at) !== dayOf(m.at)) && <div className="tp-day">{dayOf(m.at)}</div>}
      <div className={`tp-m ${m.side}`}><div>{m.image && <a href={m.image} target="_blank" rel="noreferrer"><img src={m.image} alt="Ảnh trong tin nhắn" onLoad={() => i > n - 4 && down()} /></a>}{m.text}
        <small>{m.by && `${m.by}, `}{hm(m.at)}{m.in_file && ', đã vào hồ sơ'}</small>{m.image && m.side === 'k' && c.customer && !m.in_file && c.can_edit && <button type="button" className="kh-lnk" onClick={() => file(m)}>Đưa vào hồ sơ khách</button>}</div></div></div>)}</div>
    {c.can_edit && <Composer key={c.id} c={c} live={live} onDone={onDone} />}
  </section>
}

function Composer({ c, live, onDone }) {
  const can = useCan(), [side, setSide] = useState('out'), [text, setText] = useState(''), [files, setFiles] = useState([]), [busy, setBusy] = useState(false), [replies, setReplies] = useState([]), pick = useRef(null)
  const allow = can('mkt.reply'), out = side === 'out', [auto, hand] = c.left ?? [], locked = live && hand <= 0
  useEffect(() => { if (allow) getReplies().then(r => setReplies(r.data)).catch(() => {}) }, [allow])
  const add = list => { const got = [...list].filter(f => f.type.startsWith('image/')); setFiles(o => [...o, ...got].slice(0, 6)) }      // chép ra trước, ô chọn file bị xoá ngay sau đó
  const send = async t => {
    const body = (t ?? text).trim()
    if (busy || (!body && !files.length)) return
    setBusy(true)
    try {
      const r = await actConversation(c.id, side, { text: body, images: t ? [] : files })
      if (out && !live && !t && body) copy(body, 'Đã ghi và chép, dán vào trang để gửi khách')
      if (!t) { setText(''); setFiles([]) }
      onDone(r.data, out && (live || t || !body) ? (live ? '' : 'Đã ghi') : out ? '' : 'Đã ghi tin của khách')
    } catch (e) { showErr(e) } finally { setBusy(false) }
  }
  if (locked) return <div className="tp-in"><div className="kh-note wa">Đã quá hạn nhắn của nền tảng tính từ tin cuối của khách. Hãy gọi điện, hoặc đợi khách nhắn lại.</div></div>
  return <div className="tp-in">
    {hand <= 0 ? <div className="kh-note wa">Đã quá hạn nhắn của nền tảng tính từ tin cuối của khách, có thể không gửi được trên trang.</div> : auto <= 0 && <div className="kh-note wa">Khách nhắn đã lâu, nhân viên còn {span(Math.round(hand * 60))} để nhắn lại.</div>}
    {!live && <div className="kh-fx"><Seg label="Ghi tin của ai" value={side} onChange={setSide} options={[['out', 'Mình trả lời'], ['in', 'Khách nhắn']]} />{out && c.wait !== null && <Btn s disabled={busy} title="Đã trả lời ở Facebook, Pancake rồi, chỉ cần dừng đồng hồ" onClick={() => send('Đã trả lời trên trang')}>Đã trả lời trên trang</Btn>}</div>}
    {out && replies.length > 0 && <div className="tp-qr" aria-label="Trả lời nhanh">{replies.map(r => <Btn s key={r.id} title={r.text} onClick={() => setText(t => (t.trim() ? `${t.trim()}\n${r.text}` : r.text))}>{r.name}</Btn>)}</div>}
    {files.length > 0 && <div className="kh-fx">{files.map((f, i) => <Tag key={i} plain>{f.name || 'Ảnh vừa dán'}<button type="button" className="kh-ic" style={{ width: 18, height: 18 }} aria-label="Bỏ ảnh này" onClick={() => setFiles(files.filter((_, j) => j !== i))}><IconX size={13} /></button></Tag>)}</div>}
    <div style={{ display: 'flex', gap: 6, alignItems: 'flex-end' }}>
      <input ref={pick} type="file" hidden multiple accept=".jpg,.jpeg,.png,.webp" onChange={e => { add(e.target.files); e.target.value = '' }} />
      <button type="button" className="kh-ic" aria-label="Thêm ảnh" title="Thêm ảnh, dán bằng Ctrl+V cũng được" onClick={() => pick.current.click()}><IconPhoto size={19} /></button>
      <textarea className="kh-in" rows={2} maxLength={5000} aria-label={out ? 'Tin trả lời' : 'Tin của khách'} placeholder={out ? 'Nhập tin trả lời' : 'Chép tin của khách vào đây'} value={text} onChange={e => setText(e.target.value)} onPaste={e => { if (e.clipboardData.files.length) { e.preventDefault(); add(e.clipboardData.files) } }} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send() } }} />
      <Btn p disabled={busy || (!text.trim() && !files.length)} onClick={() => send()}><IconSend size={15} />{live ? 'Gửi' : out ? 'Ghi, chép' : 'Ghi'}</Btn>
    </div>
    {!live && out && <div className="kh-mu kh-sm">Trang này chưa nối nên tin chưa tự gửi. Bấm thì ghi lại và chép sẵn, dán sang trang để gửi khách.</div>}
  </div>
}
