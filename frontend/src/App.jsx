import { useEffect, useState } from 'react'
import { API } from './api'
import Editor from './Editor'
import Review from './Review'

const inputCls = 'w-full border border-slate-300 rounded-lg px-3 py-2 text-sm'

export default function App() {
  const [tab, setTab] = useState('make')
  const [templates, setTemplates] = useState([])

  const loadTemplates = () =>
    fetch(`${API}/templates/`).then(r => r.json()).then(d => setTemplates(d.results || d)).catch(() => {})
  useEffect(() => { loadTemplates() }, [])

  return (
    <div className="max-w-6xl mx-auto p-4">
      <header className="flex items-center justify-between mb-4">
        <h1 className="text-2xl font-bold text-slate-800">Image Editing Agent</h1>
        <nav className="flex gap-2">
          {[['make', 'Make Post'], ['editor', 'Template Editor']].map(([k, l]) => (
            <button key={k} onClick={() => setTab(k)}
              className={`px-4 py-2 rounded-lg text-sm font-medium ${tab === k ? 'bg-slate-900 text-white' : 'bg-white border'}`}>
              {l}
            </button>
          ))}
        </nav>
      </header>
      {tab === 'make' ? <MakePost templates={templates} reload={loadTemplates} /> : <Editor onSaved={loadTemplates} />}
    </div>
  )
}

function ColorPick({ label, value, onChange }) {
  return (
    <label className="flex items-center gap-2 text-sm">
      <input type="color" value={value || '#000000'} onChange={e => onChange(e.target.value)} className="h-8 w-10" />
      {label}
    </label>
  )
}

function MakePost({ templates, reload }) {
  const [templateId, setTemplateId] = useState('')
  const [photo, setPhoto] = useState(null)
  const [f, setF] = useState({ title: '', name: '', designation: '', month: '', message: '' })
  const [instruction, setInstruction] = useState('')
  const [bg, setBg] = useState('')
  const [accent, setAccent] = useState('')
  const [job, setJob] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState('')
  const [review, setReview] = useState(false)
  const selected = templates.find(t => String(t.id) === String(templateId))

  useEffect(() => { if (!templateId && templates.length) setTemplateId(templates[0].id) }, [templates])

  const colors = () => ({ ...(bg && { bg }), ...(accent && { accent }) })

  async function importTemplate(file) {
    if (!file) return
    setBusy(true); setError('')
    const fd = new FormData()
    fd.append('image', file)
    fd.append('name', file.name.replace(/\.[^.]+$/, ''))
    try {
      const r = await fetch(`${API}/templates/from-image/`, { method: 'POST', body: fd })
      const d = await r.json()
      if (!r.ok) throw new Error(d.error || JSON.stringify(d))
      await reload()
      setTemplateId(d.id)
    } catch (err) { setError(err.message) }
    setBusy(false)
  }

  async function create(e) {
    e.preventDefault()
    if (!photo) return setError('Please choose a photo.')
    setBusy(true); setError('')
    const fd = new FormData()
    fd.append('template', templateId)
    fd.append('photo', photo)
    fd.append('inputs', JSON.stringify(f))
    fd.append('instruction', instruction)
    Object.entries(colors()).forEach(([k, v]) => fd.append(k, v))
    try {
      const r = await fetch(`${API}/jobs/`, { method: 'POST', body: fd })
      const d = await r.json()
      if (!r.ok) throw new Error(JSON.stringify(d))
      setJob(d)
    } catch (err) { setError(err.message) }
    setBusy(false)
  }

  async function revise(text) {
    setBusy(true); setError('')
    try {
      const r = await fetch(`${API}/jobs/${job.id}/revise/`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ instruction: text, ...colors() }),
      })
      const d = await r.json()
      if (!r.ok) throw new Error(JSON.stringify(d))
      setJob(d); setRevision('')
    } catch (err) { setError(err.message) }
    setBusy(false)
  }

  async function fromReference(file) {
    if (!file) return
    const fd = new FormData(); fd.append('image', file)
    const r = await fetch(`${API}/palette/`, { method: 'POST', body: fd })
    const d = await r.json()
    if (r.ok) { setBg(d.bg); setAccent(d.accent) } else setError(d.error || 'Palette failed')
  }

  const quick = ['Make name bigger', 'Green theme', 'Blue theme', 'Remove background', 'Dark background']

  return (
    <div className="grid md:grid-cols-2 gap-4">
      {review && selected && <Review template={selected} onClose={() => setReview(false)} onSaved={() => { setReview(false); reload() }} />}
      <form onSubmit={create} className="bg-white rounded-xl border p-4 space-y-3">
        <h2 className="font-semibold">1. Details</h2>
        <select className={inputCls} value={templateId} onChange={e => setTemplateId(e.target.value)}>
          {templates.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
        </select>
        <label className="block text-sm text-blue-700 underline cursor-pointer">
          Import design (PNG, JPG, PDF or PPTX)
          <input type="file" accept=".png,.jpg,.jpeg,.webp,.pdf,.pptx,.ppt,.odp" className="hidden" onChange={e => importTemplate(e.target.files[0])} />
        </label>
        {selected?.spec?.mode === 'reference' && (
          <button type="button" onClick={() => setReview(true)} className="block text-sm text-blue-700 underline">
            Review / fix labels (title, name, photo spot)
          </button>
        )}
        <input type="file" accept="image/*" onChange={e => setPhoto(e.target.files[0])} className="text-sm" />
        {['title', 'name', 'designation', 'month', 'message'].map(k => (
          <input key={k} className={inputCls} placeholder={k[0].toUpperCase() + k.slice(1)}
            value={f[k]} onChange={e => setF({ ...f, [k]: e.target.value })} />
        ))}
        <textarea className={inputCls} rows={2} value={instruction} onChange={e => setInstruction(e.target.value)}
          placeholder="Optional instruction, e.g. Make Ali Khan Employee of the Month for November" />
        <div className="flex flex-wrap gap-4 items-center">
          <ColorPick label="Background" value={bg} onChange={setBg} />
          <ColorPick label="Accent" value={accent} onChange={setAccent} />
          <label className="text-sm text-blue-700 cursor-pointer underline">
            Colours from reference image
            <input type="file" accept="image/*" className="hidden" onChange={e => fromReference(e.target.files[0])} />
          </label>
        </div>
        <button disabled={busy} className="w-full bg-slate-900 text-white rounded-lg py-2 disabled:opacity-50">
          {busy ? 'Working...' : 'Create post'}
        </button>
        {error && <p className="text-sm text-red-600 break-words">{error}</p>}
      </form>

      <div className="bg-white rounded-xl border p-4 space-y-3">
        <h2 className="font-semibold">2. Result</h2>
        {!job && <p className="text-sm text-slate-500">Your post will appear here.</p>}
        {job && job.status === 'failed' && <p className="text-sm text-red-600">Failed: {job.quality?.error}</p>}
        {job && job.result && (
          <>
            <img src={`${job.result}?t=${Date.now()}`} alt="result" className="w-full rounded-lg border" />
            {job.quality?.warnings?.map(w => <p key={w} className="text-xs text-amber-700">Warning: {w}</p>)}
            <div className="flex flex-wrap gap-2">
              {quick.map(q => (
                <button key={q} disabled={busy} onClick={() => revise(q)}
                  className="text-xs px-2 py-1 rounded-full border hover:bg-slate-50">{q}</button>
              ))}
            </div>
            <div className="flex gap-2">
              <input className={inputCls} placeholder="Revision, e.g. make name bigger" value={revision}
                onChange={e => setRevision(e.target.value)} />
              <button disabled={busy || !revision} onClick={() => revise(revision)}
                className="px-3 rounded-lg bg-slate-900 text-white text-sm">Apply</button>
            </div>
            <div className="flex gap-3 text-sm">
              Download:
              {['png', 'jpg', 'pdf', 'webp'].map(f => (
                <a key={f} href={`${API}/jobs/${job.id}/download/?fmt=${f}`} className="text-blue-700 underline">{f.toUpperCase()}</a>
              ))}
            </div>
          </>
        )}
      </div>
    </div>
  )
}
