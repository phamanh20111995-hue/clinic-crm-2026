import { useState } from 'react'
import toast from 'react-hot-toast'
import { Btn, Card, Field, Modal, Tag } from '../../../components/khung'
import { NumIn, nf } from '../ads'
import { isOpen, useMkt } from './shared'

const R = [['view', 'Lượt xem, tiếp cận'], ['react', 'Tương tác'], ['msg', 'Tin nhắn'], ['save', 'Lưu'], ['share', 'Chia sẻ'], ['comment', 'Bình luận']]
const V = [['hook', 'Dừng xem 3 giây (%)', 100], ['full', 'Xem hết (%)', 100], ['avg', 'Xem trung bình (giây)'], ['len', 'Video dài (giây)']]
export function KetQua({ task, channel, value, onClose }) {
  const { run, channelOf, typeOf } = useMkt(), video = (task.media ?? typeOf[task.type]?.data.out) === 'video', all = video ? [...R, ...V] : R, [f, setF] = useState(Object.fromEntries(all.map(([k]) => [k, value?.[k] ?? null])))
  const box = ([k, l, max]) => <Field key={k} label={l}><NumIn nullable width="100%" max={max} label={l} value={f[k]} onChange={v => setF({ ...f, [k]: v })} /></Field>, grid = { gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))' }
  return <Modal title={`Kết quả trên ${channelOf[channel]?.name ?? channel}`} onClose={onClose} onSubmit={async () => { await run(task, 'channel', { channel, result: f }); toast.success('Đã lưu kết quả') }}>
    <div className="kh-mu">{task.title}</div><div className="kh-g2" style={grid}>{R.map(box)}</div>{video && <><b>Giữ chân người xem</b><div className="kh-g2" style={grid}>{V.map(box)}</div></>}
    <div className="kh-mu kh-sm">Lấy trên trang quản lý của kênh. Nhập lại lúc nào cũng được, số mới thay số cũ. Ô nào kênh không có thì để trống. Lưu, chia sẻ, bình luận dùng để chấm bài ở Đo lường, Nội dung.</div></Modal>
}
function ChuRieng({ t, channel, onClose }) {
  const { run, channelOf } = useMkt(), [f, setF] = useState({ caption: t.captions[channel] ?? '', time: t.times[channel] ?? '' }), name = channelOf[channel]?.name ?? channel
  return <Modal title={`Chữ và giờ đăng trên ${name}`} onClose={onClose} onSubmit={async () => { await run(t, 'channel', { channel, ...f }); toast.success('Đã lưu') }}>
    <Field label="Chữ đăng riêng" help="Để trống thì dùng chữ đăng kèm bài."><textarea autoFocus rows={7} maxLength={5000} className="kh-in" value={f.caption} onChange={e => setF({ ...f, caption: e.target.value })} /></Field>
    <Field label="Giờ đăng riêng" help={`Để trống thì theo giờ chung${t.time ? ` ${t.time}` : ''}.`}><input type="time" className="kh-in" style={{ width: 150 }} value={f.time} onChange={e => setF({ ...f, time: e.target.value })} /></Field></Modal>
}

/** Từng kênh của một việc: chữ, giờ riêng, link và kết quả sau khi đăng. */
export default function TungKenh({ t }) {
  const { channelOf } = useMkt(), [ask, setAsk] = useState(null), open = isOpen(t), done = t.status === 'xong'
  return <Card title="Từng kênh" extra={t.ads.length > 0 && <span className="kh-mu kh-sm">Đã thành mẫu quảng cáo: {t.ads.map(a => a.name).join('; ')}</span>}>{t.channels.map(c => { const r = t.results[c], u = t.links[c]; return <div key={c} className="kh-row" style={{ alignItems: 'flex-start' }}><Tag color={channelOf[c]?.color}>{channelOf[c]?.name ?? c}</Tag>
    <span style={{ flex: '1 1 0', minWidth: 0 }}><span>{t.captions[c] ? 'Chữ riêng' : t.caption ? 'Dùng chữ chung' : <span className="kh-warn">Chưa có chữ đăng kèm</span>}{(t.times[c] || t.time) && `, đăng ${t.times[c] || t.time}`}</span>
      {t.captions[c] && <div className="kh-mu kh-sm" style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{t.captions[c]}</div>}
      {u && <div><a className="kh-lnk" style={{ color: 'var(--c1)', overflowWrap: 'anywhere' }} href={u} target="_blank" rel="noreferrer">{u}</a></div>}
      {done && <div className="kh-mu kh-sm">{r ? [...R, ...V].filter(([k]) => r[k] != null).map(([k, l]) => `${l.split(',')[0].replace(/ \(.*/, '')} ${nf(r[k])}${{ hook: '%', full: '%', avg: ' giây', len: ' giây' }[k] ?? ''}`).join(', ') + (r.at ? `. Số tính tới ${r.at.slice(8, 10)}/${r.at.slice(5, 7)}` : '') : 'Chưa nhập kết quả'}</div>}</span>
    {open && t.can_edit && <Btn s onClick={() => setAsk({ c })}>Sửa</Btn>}{done && t.can_result && <Btn s onClick={() => setAsk({ c, kq: true })}>{r ? 'Sửa kết quả' : 'Nhập kết quả'}</Btn>}</div> })}
    {t.checks.length > 0 && <div className="kh-bd kh-mu kh-sm">Đã xác nhận: {t.checks.join('; ')}.</div>}
    {ask && (ask.kq ? <KetQua task={t} channel={ask.c} value={t.results[ask.c]} onClose={() => setAsk(null)} /> : <ChuRieng t={t} channel={ask.c} onClose={() => setAsk(null)} />)}</Card>
}
