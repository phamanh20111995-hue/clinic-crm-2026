import { useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { IconPlus } from '@tabler/icons-react'
import { deleteSeedItem, getSeeding, saveSeedItem } from '../../api/marketing2'
import { useCatalog } from '../../store/configStore'
import { Body, Btn, Card, Failed, HeadActions, Loading, Menu, Modal, Tag, dm, showErr } from '../../components/khung'
import { nf, vnd } from '../marketing/ads'
import { AccountForm, GroupForm } from '../marketing/phanphoi/SeedForms'
import { Table } from '../marketing/quangcao/theodoi'
import '../marketing/quangcao/theodoi.css'
import { useSeed } from './ctx'

const Name = ({ x }) => <td style={{ minWidth: 150 }}>{x.link ? <a href={x.link} target="_blank" rel="noreferrer" className="kh-lnk"><b>{x.name}</b></a> : <b>{x.name}</b>}{!x.is_active && <div className="kh-mu kh-sm">Đã ngừng dùng</div>}</td>

export default function NhomNick() {
  const { stamp, refresh } = useSeed(), places = useCatalog('mkt_seed_place'), [d, setD] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null)
  const load = useCallback(() => getSeeding({}).then(r => { setD(r.data); setFailed(false) }).catch(() => setFailed(true)), [])
  useEffect(() => { load() }, [load, stamp])
  if (!d) return <Body>{failed ? <Failed onRetry={load} /> : <Loading />}</Body>
  const done = msg => { toast.success(msg); refresh() }, close = () => setAsk(null), place = c => places.find(i => i.code === c)?.name ?? c
  const menu = (kind, x) => [['Sửa', () => setAsk({ kind, x })], [x.is_active ? 'Ngừng dùng' : 'Dùng lại', () => saveSeedItem(kind, x.id, { is_active: !x.is_active }).then(() => done(x.is_active ? 'Đã ngừng dùng' : 'Đã dùng lại')).catch(showErr)], !x.used && ['Xoá', () => setAsk({ del: kind, x })]]
  const off = x => (x.is_active ? undefined : { opacity: .55 })
  return <Body>
    <HeadActions>{d.can_edit && <Btn onClick={() => setAsk({ kind: 'groups' })}><IconPlus size={16} />Thêm nhóm</Btn>}{d.manage && <Btn p onClick={() => setAsk({ kind: 'accounts' })}><IconPlus size={16} />Thêm nick, trang</Btn>}</HeadActions>
    <Card title="Nick, trang"><Table cols={[['Nick, trang'], ['Nền tảng'], ['Loại'], ['Người phụ trách'], ['Đang nói chuyện', 1], ['SĐT đã xin', 1], ['Bài đã đăng', 1], d.manage && ['']]}>
      {d.accounts.map(a => <tr key={a.id} style={off(a)}><Name x={a} /><td>{a.platform_name}</td><td>{a.kind_name}</td><td>{a.owner_name || <span className="kh-bad">Chưa giao</span>}</td><td className="n">{nf(a.open)}</td><td className="n">{nf(a.leads)}</td><td className="n">{nf(a.posts)}</td>{d.manage && <td className="n"><Menu label={`Thao tác ${a.name}, ${a.platform_name}`} items={menu('accounts', a)} /></td>}</tr>)}
      {!d.accounts.length && <tr><td colSpan={8} className="kh-mu">Chưa có nick nào.{d.manage ? ' Bấm Thêm nick, trang để bắt đầu.' : ' Nhờ Lead Seeding thêm.'}</td></tr>}</Table>
      <div className="kh-pag kh-mu kh-sm">Đổi người phụ trách thì khách đang nói chuyện chuyển theo người mới, khách đã có số vẫn tính cho người đã xin số. Không lưu mật khẩu nick trong phần mềm.</div></Card>
    <Card title="Nhóm đăng bài"><Table cols={[['Nhóm'], ['Nền tảng'], ['Thành viên', 1], ['Quy định nhóm'], ['Quảng cáo'], ['Phí mỗi bài', 1], ['Đăng gần nhất'], ['Đăng tiếp'], ['SĐT mang về', 1], d.can_edit && ['']]}>
      {d.groups.map(g => <tr key={g.id} style={off(g)}><Name x={g} /><td><Tag color="#0369a1">{place(g.platform)}</Tag></td><td className="n">{g.members ? nf(g.members) : '—'}</td><td style={{ minWidth: 200 }}>{g.rule || '—'}</td>
        <td>{g.allow_ads ? <Tag tone="ok">Cho phép</Tag> : <Tag tone="rd">Không cho</Tag>}</td><td className="n" style={{ whiteSpace: 'nowrap' }}>{g.fee ? vnd(g.fee) : 'Không mất phí'}</td><td>{g.last ? dm(g.last) : 'Chưa đăng'}</td>
        <td style={{ whiteSpace: 'nowrap' }}>{!g.allow_ads ? <Tag plain>Chỉ trả lời</Tag> : g.left ? <Tag tone="wa">Còn {g.left} ngày</Tag> : <Tag tone="ok">Được đăng</Tag>}</td><td className="n">{nf(g.leads)}</td>{d.can_edit && <td className="n"><Menu label={`Thao tác ${g.name}`} items={menu('groups', g)} /></td>}</tr>)}
      {!d.groups.length && <tr><td colSpan={10} className="kh-mu">Chưa có nhóm nào.</td></tr>}</Table>
      <div className="kh-pag kh-mu kh-sm">Hai bài trong cùng một nhóm cách nhau ít nhất {d.gap} ngày, đổi được trong Cài đặt hoặc đặt riêng cho từng nhóm.</div></Card>
    {ask?.kind === 'accounts' && <AccountForm x={ask.x} kinds={d.account_kinds} onClose={close} onDone={done} />}
    {ask?.kind === 'groups' && <GroupForm x={ask.x} places={places} gap={d.gap} onClose={close} onDone={done} />}
    {ask?.del && <Modal title={`Xoá "${ask.x.name}"?`} submitText="Xoá" danger onClose={close} onSubmit={async () => { await deleteSeedItem(ask.del, ask.x.id); done('Đã xoá') }}><div>Xoá hẳn khỏi danh sách, không lấy lại được.</div></Modal>}
  </Body>
}
