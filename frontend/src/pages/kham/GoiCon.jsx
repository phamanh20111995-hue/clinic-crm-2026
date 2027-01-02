import { Bar } from '../../components/khung'
import { MAU, chuHan, useHan } from '../customer-detail/hanGoi'

/** Gói còn buổi. ds: [{id, name, left, con_lai, total, contract, usable, until, months}]. con_lai tính cả gói đã hết hạn. */
export default function GoiCon({ ds }) { const han = useHan(), l = ds.map(c => ({ ...c, left: c.con_lai ?? c.left, h: han(c.until) })).filter(c => c.left > 0); return l.length ? l.map(c => <div key={c.id} className="hs-gc"><div className="kh-fx"><b>{c.name}</b><span className="kh-r">còn <b>{c.left}</b>/{c.total}</span></div><Bar done={c.total - c.left} total={c.total} /><div className="kh-sm kh-fx"><span className="kh-mu">{c.contract}{!c.usable && c.h !== 'het' && ', đơn chưa duyệt nên chưa dùng được'}</span><span className={`kh-r ${MAU[c.h] || 'kh-mu'}`}>{chuHan(c.until, c.h, c.months)}</span></div></div>) : <span className="kh-mu">Không còn gói nào.</span> }
