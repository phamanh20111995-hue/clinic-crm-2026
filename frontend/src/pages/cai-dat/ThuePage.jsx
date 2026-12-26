import { useState, useEffect, useCallback } from 'react'
import toast from 'react-hot-toast'
import { IconCalculator, IconPencil, IconPercentage, IconPlus, IconShieldCheck, IconTrash } from '@tabler/icons-react'
import { getSalaryRules, getSettings, saveSettings } from '../../api/cauhinh'
import { Dialog, Field, Head, Loading, LoadError, showErr } from './ui'

const vnd = (n) => `${Number(n).toLocaleString('vi-VN')}đ`
const pct = (n) => `${Number(n).toLocaleString('vi-VN')}%`
const tr = (n) => `${(n / 1e6).toLocaleString('vi-VN')} triệu`
const kyOf = (ym) => `${ym.slice(5)}/${ym.slice(0, 4)}`
const MONEY = [['self', 'Giảm trừ bản thân'], ['dependent', 'Giảm trừ mỗi người phụ thuộc']]
const RATES = [['bhxh', 'BHXH, phần nhân viên'], ['bhyt', 'BHYT, phần nhân viên'], ['bhtn', 'BHTN, phần nhân viên']]
const CAPS = [['cap', 'Lương đóng BHXH, BHYT tối đa'], ['cap_bhtn', 'Lương đóng BHTN tối đa']]
const pick = (o, keys) => Object.fromEntries(keys.map(k => [k, o[k]]))
const TAX = ['self', 'dependent', 'brackets'], INS = ['bhxh', 'bhyt', 'bhtn', 'cap', 'cap_bhtn']
const same = (a, b, keys) => JSON.stringify(pick(a, keys)) === JSON.stringify(pick(b, keys))
const num = (v) => (v === '' ? '' : Number(v))

export default function ThuePage() {
  const [data, setData] = useState(null)
  const [failed, setFailed] = useState(false)
  const [tab, setTab] = useState(null)
  const [trial, setTrial] = useState({ salary: 30000000, dependents: 1 })
  const [form, setForm] = useState(null)
  const [askDelete, setAskDelete] = useState(false)
  const [busy, setBusy] = useState(false)
  const load = useCallback(() => getSalaryRules(trial).then(r => { setFailed(false); setData(r.data) }).catch(() => setFailed(true)), [trial])
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t) }, [load])

  if (failed) return <><Head title="Thuế, bảo hiểm" /><LoadError onRetry={load} /></>
  if (!data) return <><Head title="Thuế, bảo hiểm" /><Loading /></>
  const periods = [...data.periods].reverse()
  const p = periods.find(x => x.from === tab) ?? periods.find(x => x.from === data.current)
  const { tax, insurance: ins } = p
  // mức tự nhập BẮT ĐẦU đúng tháng này thì mới xoá được ở đây
  const ownTax = tax.custom && tax.from === p.from, ownIns = ins.custom && ins.from === p.from

  /** Đọc bản đang lưu ngay trước khi ghi để không đè phần người khác vừa thêm. */
  const write = async (change, msg, next) => {
    setBusy(true)
    try {
      const now = (await getSettings(null)).data
      const values = change({ tax: now['salary.tax'].value, ins: now['salary.insurance'].value })
      await saveSettings({ 'salary.tax': values.tax, 'salary.insurance': values.ins })
      setForm(null); setAskDelete(false); await load(); setTab(next); toast.success(msg)
    } catch (e) { showErr(e) } finally { setBusy(false) }
  }
  const baseOf = (from) => periods.find(x => x.from <= from) ?? periods.at(-1)
  const copy = (x) => structuredClone({ ...pick(x.tax, TAX), ...pick(x.insurance, INS) })
  /** Đổi kỳ: chưa sửa gì thì điền lại theo mức đang có ở kỳ đó, đã sửa thì giữ. */
  const setFrom = (from) => setForm(f => ({ ...f, ...(same(f, copy(baseOf(f.from)), [...TAX, ...INS]) ? copy(baseOf(from)) : {}), from }))
  const without = (rows, from) => rows.filter(r => r.from !== from)
  const openForm = (isNew) => setForm({ isNew, from: isNew ? '' : p.from, law: isNew ? '' : (ownTax && tax.law) || (ownIns && ins.law) || '', ...copy(isNew ? baseOf('') : p) })
  const submit = () => {
    if (!/^\d{4}-\d{2}$/.test(form.from)) { toast.error('Chọn kỳ lương bắt đầu áp dụng.'); return }
    if (form.isNew && data.periods.some(x => x.from === form.from && ((x.tax.custom && x.tax.from === x.from) || (x.insurance.custom && x.insurance.from === x.from)))) {
      toast.error(`Kỳ ${kyOf(form.from)} đã có mức tự nhập, hãy sửa mức đó.`); return
    }
    // so với mức đang có hiệu lực ở tháng đó: phần nào không đổi thì không lưu, để vẫn theo luật
    const base = baseOf(form.from)
    const keepTax = same(form, base.tax, TAX) && !(base.from === form.from && base.tax.custom && base.tax.from === form.from)
    const keepIns = same(form, base.insurance, INS) && !(base.from === form.from && base.insurance.custom && base.insurance.from === form.from)
    if (keepTax && keepIns) { toast.error('Chưa đổi mức nào.'); return }
    const law = form.law.trim()
    write(({ tax: t, ins: i }) => ({
      tax: keepTax ? t : [...without(t, form.from), { from: form.from, ...pick(form, TAX), law }],
      ins: keepIns ? i : [...without(i, form.from), { from: form.from, ...pick(form, INS), law }],
    }), 'Đã lưu mức mới', form.from)
  }
  const bracket = (i, col, v) => setForm({ ...form, brackets: form.brackets.map((b, k) => (k === i ? b.map((x, c) => (c === col ? v : x)) : b)) })
  const numField = (k, label, props) => <Field key={k} label={label}><input type="number" min={0} className="cd-in" value={form[k]} onChange={e => setForm({ ...form, [k]: num(e.target.value) })} {...props} /></Field>
  const line = (label, value) => <div key={label} className="cd-row"><div>{label}</div><b>{value}</b></div>

  return (
    <>
      <Head title="Thuế, bảo hiểm"><button className="cd-btn p" onClick={() => openForm(true)}><IconPlus size={16} />Thêm mức mới</button></Head>
      <div className="cd-tabs">{periods.map(x => (
        <button key={x.from} className={x === p ? 'on' : ''} onClick={() => setTab(x.from)}>Từ kỳ lương {kyOf(x.from)} {x.from === data.current && <span className="cd-tag ok">Đang áp dụng</span>}</button>
      ))}</div>
      <div className="cd-two">
        <section className="cd-card">
          <div className="cd-ct"><span className="cd-ci"><IconPercentage size={17} /></span>Thuế TNCN {tax.custom && <span className="cd-tag vi">Tự nhập</span>}</div>
          <table>
            <thead><tr><th>Thu nhập tính thuế mỗi tháng</th><th className="n">Thuế suất</th></tr></thead>
            <tbody>{tax.brackets.map(([top, rate], i) => {
              const low = i ? tax.brackets[i - 1][0] : 0
              return <tr key={i}><td>{top === null ? (i ? `Trên ${tr(low)}` : 'Mọi mức') : i ? `Trên ${tr(low)} đến ${tr(top)}` : `Đến ${tr(top)}`}</td><td className="n">{pct(rate)}</td></tr>
            })}</tbody>
          </table>
          {MONEY.map(([k, l]) => line(l, vnd(tax[k])))}
          {tax.law && <div className="cd-mut cd-sm">{tax.law}</div>}
        </section>
        <section className="cd-card">
          <div className="cd-ct"><span className="cd-ci"><IconShieldCheck size={17} /></span>Bảo hiểm {ins.custom && <span className="cd-tag vi">Tự nhập</span>}</div>
          {RATES.map(([k, l]) => line(l, pct(ins[k])))}
          {CAPS.map(([k, l]) => line(l, vnd(ins[k])))}
          {ins.law && <div className="cd-mut cd-sm">{ins.law}</div>}
        </section>
      </div>
      <div style={{ display: 'flex', gap: 8, marginBottom: 10, flex: 'none' }}>
        <button className="cd-btn" onClick={() => openForm(false)}><IconPencil size={16} />Sửa mức từ kỳ {kyOf(p.from)}</button>
        {(ownTax || ownIns) && <button className="cd-btn" onClick={() => setAskDelete(true)}><IconTrash size={16} />Xoá mức tự nhập</button>}
      </div>
      <section className="cd-card">
        <div className="cd-ct"><span className="cd-ci"><IconCalculator size={17} /></span>Thử tính</div>
        <div className="cd-unit" style={{ margin: '6px 0 12px' }}>Lương <input type="number" min={0} step={1000000} className="cd-in num" style={{ width: 150 }} aria-label="Lương thử tính" value={trial.salary} onChange={e => setTrial({ ...trial, salary: e.target.value })} /> đ,
          <input type="number" min={0} className="cd-in num" aria-label="Số người phụ thuộc" value={trial.dependents} onChange={e => setTrial({ ...trial, dependents: e.target.value })} /> người phụ thuộc</div>
        <div style={{ overflow: 'auto' }}><table>
          <thead><tr><th>Từ kỳ lương</th><th className="n">Bảo hiểm</th><th className="n">Thu nhập tính thuế</th><th className="n">Thuế</th><th className="n">Còn nhận</th></tr></thead>
          <tbody>{periods.map(x => <tr key={x.from}><td>{kyOf(x.from)}</td><td className="n">{vnd(x.trial.insurance)}</td><td className="n">{vnd(x.trial.taxable)}</td><td className="n">{vnd(x.trial.total)}</td><td className="n"><b>{vnd(Number(trial.salary || 0) - x.trial.insurance - x.trial.total)}</b></td></tr>)}</tbody>
        </table></div>
        <div className="cd-mut cd-sm" style={{ marginTop: 8 }}>Coi như lương đóng bảo hiểm bằng lương nhập vào.</div>
      </section>
      {form && (
        <Dialog title={form.isNew ? 'Thêm mức mới' : `Sửa mức từ kỳ ${kyOf(form.from)}`} busy={busy} onClose={() => setForm(null)} onSubmit={submit}>
          {form.isNew && <Field label="Áp dụng từ kỳ lương"><input autoFocus type="month" className="cd-in" value={form.from} onChange={e => setFrom(e.target.value)} /></Field>}
          <div className="cd-f"><span>Biểu thuế</span>
            <table>
              <thead><tr><th>Đến (đồng mỗi tháng)</th><th>Thuế suất (%)</th><th aria-label="Thao tác" /></tr></thead>
              <tbody>{form.brackets.map(([top, rate], i) => (
                <tr key={i}><td>{top === null ? 'trở lên' : <input type="number" min={1} step={1000000} className="cd-in" aria-label={`Đến, bậc ${i + 1}`} value={top} onChange={e => bracket(i, 0, num(e.target.value))} />}</td>
                  <td><input type="number" min={0} max={100} step="any" className="cd-in num" aria-label={`Thuế suất, bậc ${i + 1}`} value={rate} onChange={e => bracket(i, 1, num(e.target.value))} /></td>
                  <td className="n">{top !== null && <button type="button" className="cd-ib" aria-label={`Xoá bậc ${i + 1}`} onClick={() => setForm({ ...form, brackets: form.brackets.filter((_, k) => k !== i) })}><IconTrash size={16} /></button>}</td></tr>
              ))}</tbody>
            </table>
            <button type="button" className="cd-btn s" style={{ justifySelf: 'start' }} disabled={form.brackets.length >= 12} onClick={() => setForm({ ...form, brackets: [...form.brackets.slice(0, -1), ['', ''], form.brackets.at(-1)] })}><IconPlus size={15} />Thêm bậc</button>
          </div>
          <div className="cd-two">{MONEY.map(([k, l]) => numField(k, `${l} (đ)`, { step: 100000 }))}</div>
          <div className="cd-three">{RATES.map(([k, l]) => numField(k, `${l.split(',')[0]} (%)`, { step: 'any', max: 100 }))}</div>
          <div className="cd-two">{CAPS.map(([k, l]) => numField(k, `${l} (đ)`, { step: 100000 }))}</div>
          <Field label="Theo văn bản"><input maxLength={200} className="cd-in" value={form.law} onChange={e => setForm({ ...form, law: e.target.value })} /></Field>
        </Dialog>
      )}
      {askDelete && (
        <Dialog title={`Xoá mức tự nhập từ kỳ ${kyOf(p.from)}?`} submitText="Xoá" danger busy={busy} onClose={() => setAskDelete(false)}
          onSubmit={() => write(({ tax: t, ins: i }) => ({ tax: without(t, p.from), ins: without(i, p.from) }), 'Đã xoá mức tự nhập', null)}>
          <div>Các kỳ lương từ tháng này trở đi quay về mức trước đó. Bảng lương đã duyệt không đổi.</div>
        </Dialog>
      )}
    </>
  )
}
