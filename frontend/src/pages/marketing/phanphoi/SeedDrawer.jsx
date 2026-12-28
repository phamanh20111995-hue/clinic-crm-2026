import { IconCopy } from '@tabler/icons-react'
import { Btn, Card, Drawer, Tag, dm } from '../../../components/khung'
import { copy } from '../../cai-dat/nhansu/chung'
import { nf, vnd } from '../ads'

export const COLS = [['viet', 'Soạn bài', ''], ['duyet', 'Chờ Lead duyệt', 'wa'], ['cho', 'Chờ nhóm duyệt', 'bl'], ['hien', 'Đang hiện', 'ok'], ['xong', 'Kết thúc', 'vi'], ['go', 'Bị gỡ, từ chối', 'rd']]
export const StatusTag = ({ s }) => { const c = COLS.find(x => x[0] === s); return <Tag plain tone={c[2]}>{c[1]}</Tag> }

/** actions: đúng các mục của nút ⋯, mục đầu là nút chính. */
export default function SeedDrawer({ x, group, place, actions, onClose }) {
  const main = x.can_next
  const rows = [['Nhóm', x.group_name], ['Nền tảng', place(x.platform)], ['Đăng bằng', x.account_name], ['Chương trình', x.program_name || 'Không thuộc chương trình'], ['Ngày đăng', dm(x.date)], ['Người soạn', x.by || '—'], x.approved_by && ['Người duyệt', x.approved_by],
    x.task && ['Lấy từ bài', x.task_title], x.link && ['Link bài', <a key="l" href={x.link} target="_blank" rel="noreferrer" className="kh-lnk" style={{ color: 'var(--c1)', overflowWrap: 'anywhere' }}>{x.link}</a>],
    ['Phí nhóm', <span key="p">{x.fee ? vnd(x.fee) : 'Không mất phí'}{x.expense && `, ${x.expense.code} ${x.expense.label.toLowerCase()}`}</span>]].filter(Boolean)
  return <Drawer label={`Chi tiết ${x.title}`} onClose={onClose} head={<><h2>{x.title}</h2><Tag plain>{x.code}</Tag><StatusTag s={x.status} /><span className="kh-r kh-fx">{actions.map(([l, fn], i) => <Btn key={l} p={main && i === 0} onClick={fn}>{l}</Btn>)}</span></>}>
    {x.note && <div className="kh-note wa" style={{ marginBottom: 9 }}><b>{x.status === 'go' ? 'Lý do' : 'Cần sửa'}:</b> {x.note}</div>}
    <div className="kh-two">
      <Card title="Nội dung" extra={x.text && <Btn s className="kh-r" onClick={() => copy(x.text, 'Đã chép nội dung')}><IconCopy size={15} />Chép</Btn>}><div className="kh-bd" style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{x.text || <span className="kh-mu">Chưa có nội dung.</span>}</div></Card>
      <div className="kh-stk">
        <Card title="Thông tin"><div className="kh-bd" style={{ display: 'grid', gridTemplateColumns: '120px 1fr', gap: '7px 12px' }}>{rows.map(([l, v]) => [<span key={l} className="kh-mu">{l}</span>, <span key={`${l}v`} style={{ minWidth: 0 }}>{v}</span>])}</div>{group?.rule && <div className="kh-note" style={{ margin: '0 16px 14px' }}><b>Quy định nhóm:</b> {group.rule}</div>}</Card>
        {['hien', 'xong'].includes(x.status) && <Card title="Kết quả"><div className="kh-bd td-kv"><span>Bình luận</span><b>{nf(x.comments)}</b><span>Khách nhắn nick</span><b>{nf(x.messages)}</b><span>SĐT mới</span><b>{nf(x.leads)}</b>{x.fee > 0 && <><span>Chi phí / SĐT</span><b>{x.leads ? vnd(x.fee / x.leads) : '—'}</b></>}</div></Card>}
      </div>
    </div>
  </Drawer>
}
