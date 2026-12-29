import { Bar } from '../../components/khung'

/** Gói còn buổi. ds: [{id, name, left, total, contract, usable}] */
export default function GoiCon({ ds }) { const l = ds.filter(c => c.left > 0); return l.length ? l.map(c => <div key={c.id} className="hs-gc"><div className="kh-fx"><b>{c.name}</b><span className="kh-r">còn <b>{c.left}</b>/{c.total}</span></div><Bar done={c.total - c.left} total={c.total} /><div className="kh-mu kh-sm">{c.contract}{!c.usable && ', đơn chưa duyệt nên chưa dùng được'}</div></div>) : <span className="kh-mu">Không còn gói nào.</span> }
