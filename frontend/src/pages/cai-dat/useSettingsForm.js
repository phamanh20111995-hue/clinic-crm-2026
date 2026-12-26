import { useState, useEffect, useCallback } from 'react'
import toast from 'react-hot-toast'
import { getSettings, saveSettings } from '../../api/cauhinh'
import useConfigStore from '../../store/configStore'
import { showErr } from './ui'

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)

/** Nháp + lưu cho một nhóm cài đặt. clinic null = dùng chung toàn hệ. */
export default function useSettingsForm(keys, clinic, onDirty) {
  const [info, setInfo] = useState(null)
  const [draft, setDraft] = useState({})
  const [failed, setFailed] = useState(false)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    setFailed(false)
    getSettings(clinic).then(r => { setInfo(r.data); setDraft({}) }).catch(() => setFailed(true))
  }, [clinic])
  useEffect(load, [load])

  const dirty = keys.some(k => k in draft && !same(draft[k], info?.[k]?.value))
  useEffect(() => { onDirty?.(dirty); return () => onDirty?.(false) }, [dirty, onDirty])

  const send = async (values, msg) => {
    setBusy(true)
    try {
      const r = await saveSettings(values, clinic)
      setInfo(r.data)
      setDraft(d => Object.fromEntries(Object.entries(d).filter(([k]) => !(k in values))))
      toast.success(msg)
      useConfigStore.getState().reload().catch(() => {})
    } catch (e) { showErr(e) } finally { setBusy(false) }
  }

  return {
    info, failed, busy, dirty, load,
    value: (k) => (k in draft ? draft[k] : info?.[k]?.value),
    set: (k, v) => setDraft(d => ({ ...d, [k]: v })),
    discard: () => setDraft({}),
    save: () => send(Object.fromEntries(keys.filter(k => k in draft && !same(draft[k], info[k].value)).map(k => [k, draft[k]])), 'Đã lưu cài đặt'),
    reset: (k) => send({ [k]: null }, 'Đã dùng lại cài đặt chung'),
  }
}
