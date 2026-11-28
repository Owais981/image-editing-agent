import { useState } from 'react'
import { API } from './api'

const FIELDS = ['', 'title', 'name', 'role', 'month', 'message']
const COLORS = { title: '#ef4444', name: '#22c55e', role: '#3b82f6', month: '#a855f7', message: '#f59e0b' }
const MEDIA = API.replace(/\/api\/?$/, '')

export default function Review({ template, onClose, onSaved }) {
  const spec = template.spec
  const [W, H] = spec.cfg.size
  const [lines, setLines] = useState(() => spec.cfg.lines.map(l => ({ ...l })))
  const [photo, setPhoto] = useState(() => (spec.cfg.photo ? { ...spec.cfg.photo } : null))
  const [msg, setMsg] = useState('')
  const img = `${MEDIA}/media/refs/${spec.ref_dir}/template.png`

  const setField = (i, field) => setLines(ls => ls.map(l => (l.i === i ? { ...l, field: field || null } : l)))
  const setPh = patch => setPhoto(p => ({ ...p, ...patch }))
  const pct = (v, total) => `${(v / total) * 100}%`

  async function save() {
    setMsg('Saving...')
    const cfg = { ...spec.cfg, lines, photo }
    const r = await fetch(`${API}/templates/${template.id}/`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ spec: { ...spec, cfg } }),
    })
    if (r.ok) onSaved()
    else setMsg('Save failed: ' + (await r.text()).slice(0, 200))
  }

  return (
    <div className="fixed inset-0 bg-black/60 overflow-auto p-4 z-50">
      <div className="bg-white rounded-xl max-w-5xl mx-auto p-4 grid md:grid-cols-2 gap-4">
        <div>
          <div className="relative w-full border" style={{ aspectRatio: `${W} / ${H}` }}>
            <img src={img} alt="" className="absolute inset-0 w-full h-full" />
            {lines.map(l => (
              <div key={l.i} className="absolute text-[10px] leading-none"
                style={{ left: pct(l.box[0], W), top: pct(l.box[1], H), width: pct(l.box[2] - l.box[0], W),
                  height: pct(l.box[3] - l.box[1], H), border: `2px solid ${COLORS[l.field] || '#9ca3af'}` }}>
                <span className="bg-black text-white px-0.5">{l.i}</span>
              </div>
            ))}
            {photo && (
              <div className="absolute"
                style={{ left: pct(photo.x, W), top: pct(photo.y, H), width: pct(photo.w, W), height: pct(photo.h, H),
                  border: '3px dashed #22c55e' }} />
            )}
          </div>
        </div>

        <div className="space-y-3">
          <p className="text-sm text-slate-600">Choose what each line is for. "(keep)" leaves the text unchanged (e.g. "Congratulations").</p>
          <div className="max-h-72 overflow-auto space-y-1">
            {lines.map(l => (
              <div key={l.i} className="flex items-center gap-2 text-xs">
                <span className="w-6 text-right font-semibold">{l.i}</span>
                <select value={l.field || ''} onChange={e => setField(l.i, e.target.value)} className="border rounded px-1 py-1">
                  {FIELDS.map(f => <option key={f} value={f}>{f || '(keep)'}</option>)}
                </select>
                <span className="truncate">{l.text}</span>
              </div>
            ))}
          </div>

          {photo ? (
            <div className="border rounded-lg p-3 space-y-2">
              <div className="text-sm font-medium">Photo spot</div>
              <div className="grid grid-cols-4 gap-2">
                {['x', 'y', 'w', 'h'].map(k => (
                  <label key={k} className="text-xs">{k}
                    <input type="number" value={photo[k]} onChange={e => setPh({ [k]: Number(e.target.value) })}
                      className="w-full border rounded px-1 py-1" />
                  </label>
                ))}
              </div>
              <div className="flex gap-3 items-center text-xs">
                <select value={photo.shape || 'rounded'} onChange={e => setPh({ shape: e.target.value })} className="border rounded px-1 py-1">
                  <option value="rect">rectangle</option>
                  <option value="rounded">rounded</option>
                  <option value="circle">circle</option>
                </select>
                <label><input type="checkbox" checked={!!photo.cutout} onChange={e => setPh({ cutout: e.target.checked })} /> cutout (remove the photo background)</label>
              </div>
            </div>
          ) : (
            <button type="button" className="text-sm underline text-blue-700"
              onClick={() => setPhoto({ x: Math.round(W * 0.3), y: Math.round(H * 0.3), w: Math.round(W * 0.4), h: Math.round(H * 0.4),
                shape: 'rounded', radius: 28, overlay: null, cutout: false })}>
              Add photo spot
            </button>
          )}

          <div className="flex gap-2">
            <button type="button" onClick={save} className="flex-1 bg-slate-900 text-white rounded-lg py-2">Save</button>
            <button type="button" onClick={onClose} className="px-4 rounded-lg border">Cancel</button>
          </div>
          {msg && <p className="text-sm text-slate-700">{msg}</p>}
        </div>
      </div>
    </div>
  )
}
