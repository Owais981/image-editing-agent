import { useRef, useState } from 'react'
import { API } from './api'

const W = 1080, H = 1080, VIEW = 540, K = VIEW / W

const PRESETS = {
  text: { type: 'text', id: 'name', text: '{{name}}', x: 540, y: 500, align: 'center', font: 'Poppins-Bold', size: 60, min_size: 30, color: 'text', max_w: 900 },
  image_slot: { type: 'image_slot', id: 'photo', x: 340, y: 200, w: 400, h: 400, shape: 'circle', border: 'accent', border_w: 8 },
  shape: { type: 'shape', x: 0, y: 0, w: 1080, h: 16, fill: 'accent' },
  logo: { type: 'logo', x: 490, y: 30, w: 100 },
}

export default function Editor({ onSaved }) {
  const [name, setName] = useState('My Template')
  const [bg, setBg] = useState('#0f172a')
  const [accent, setAccent] = useState('#fbbf24')
  const [bgImage, setBgImage] = useState(null)
  const [layers, setLayers] = useState([{ ...PRESETS.image_slot }, { ...PRESETS.text }])
  const [sel, setSel] = useState(0)
  const [msg, setMsg] = useState('')
  const drag = useRef(null)

  const layer = layers[sel]
  const update = patch => setLayers(ls => ls.map((l, i) => (i === sel ? { ...l, ...patch } : l)))
  const add = type => { setLayers([...layers, { ...PRESETS[type] }]); setSel(layers.length) }
  const remove = () => { setLayers(layers.filter((_, i) => i !== sel)); setSel(0) }

  function onDown(e, i) {
    setSel(i)
    drag.current = { i, sx: e.clientX, sy: e.clientY, ox: layers[i].x, oy: layers[i].y }
    e.target.setPointerCapture(e.pointerId)
  }
  function onMove(e) {
    const d = drag.current
    if (!d) return
    const x = Math.round(d.ox + (e.clientX - d.sx) / K)
    const y = Math.round(d.oy + (e.clientY - d.sy) / K)
    setLayers(ls => ls.map((l, i) => (i === d.i ? { ...l, x, y } : l)))
  }

  async function uploadBg(file) {
    if (!file) return
    const fd = new FormData(); fd.append('image', file)
    const r = await fetch(`${API}/template-assets/`, { method: 'POST', body: fd })
    const d = await r.json()
    if (r.ok) setBgImage(d); else setMsg(d.error || 'Upload failed')
  }

  async function save() {
    const canvas = { w: W, h: H, bg, ...(bgImage && { bg_image: bgImage.file }) }
    const spec = { canvas, accent, layers }
    const r = await fetch(`${API}/templates/`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name, spec }),
    })
    if (r.ok) { setMsg('Template saved. Select it in the Make Post tab.'); onSaved?.() }
    else setMsg('Save failed: ' + (await r.text()).slice(0, 200))
  }

  const box = l => {
    const w = l.w ?? l.max_w ?? 300
    const h = l.h ?? (l.size ? l.size * 1.3 : 60)
    const left = l.type === 'text' && l.align === 'center' ? l.x - w / 2 : l.x
    return { left: left * K, top: l.y * K, width: w * K, height: h * K }
  }

  const num = (k, label) => (
    <label className="text-xs block">{label}
      <input type="number" value={layer[k] ?? ''} onChange={e => update({ [k]: Number(e.target.value) })}
        className="w-full border rounded px-2 py-1" />
    </label>
  )

  return (
    <div className="grid lg:grid-cols-[560px_1fr] gap-4">
      <div className="bg-white rounded-xl border p-2">
        <div className="relative overflow-hidden mx-auto" style={{ width: VIEW, height: VIEW, background: bg }}
          onPointerMove={onMove} onPointerUp={() => (drag.current = null)}>
          {bgImage && <img src={bgImage.url} className="absolute inset-0 w-full h-full pointer-events-none" alt="" />}
          {layers.map((l, i) => (
            <div key={i} onPointerDown={e => onDown(e, i)} style={box(l)}
              className={`absolute cursor-move text-[10px] flex items-center justify-center select-none ${i === sel ? 'outline outline-2 outline-blue-500' : 'outline outline-1 outline-white/40'}`}>
              <span className="bg-black/50 text-white px-1 rounded pointer-events-none">
                {l.type === 'text' ? l.text : l.type}
              </span>
            </div>
          ))}
        </div>
        <p className="text-xs text-slate-500 mt-2 text-center">Drag layers to position them. Canvas is 1080 x 1080.</p>
      </div>

      <div className="bg-white rounded-xl border p-4 space-y-3">
        <input className="w-full border rounded px-3 py-2" value={name} onChange={e => setName(e.target.value)} placeholder="Template name" />
        <div className="flex flex-wrap gap-4 items-center text-sm">
          <label>Background <input type="color" value={bg} onChange={e => setBg(e.target.value)} /></label>
          <label>Accent <input type="color" value={accent} onChange={e => setAccent(e.target.value)} /></label>
          <label className="underline text-blue-700 cursor-pointer">Upload your own design as background
            <input type="file" accept="image/*" className="hidden" onChange={e => uploadBg(e.target.files[0])} />
          </label>
          {bgImage && <button className="text-red-600" onClick={() => setBgImage(null)}>Remove design</button>}
        </div>
        <div className="flex flex-wrap gap-2">
          {Object.keys(PRESETS).map(t => (
            <button key={t} onClick={() => add(t)} className="px-3 py-1 text-sm border rounded-lg">+ {t.replace('_', ' ')}</button>
          ))}
        </div>
        {layer && (
          <div className="border rounded-lg p-3 space-y-2">
            <div className="flex justify-between text-sm font-medium">
              Selected: {layer.type}
              <button onClick={remove} className="text-red-600">Delete</button>
            </div>
            <div className="grid grid-cols-3 gap-2">
              {num('x', 'X')}{num('y', 'Y')}
              {'w' in layer && num('w', 'Width')}{'h' in layer && num('h', 'Height')}
              {layer.type === 'text' && num('size', 'Font size')}
              {layer.type === 'text' && num('max_w', 'Max width')}
            </div>
            {layer.type === 'text' && (
              <>
                <label className="text-xs block">Text (use {'{{name}}'}, {'{{designation}}'}, {'{{month}}'}, {'{{message}}'})
                  <input className="w-full border rounded px-2 py-1" value={layer.text} onChange={e => update({ text: e.target.value })} />
                </label>
                <label className="text-xs block">Layer id (use "name" for the scalable name)
                  <input className="w-full border rounded px-2 py-1" value={layer.id || ''} onChange={e => update({ id: e.target.value })} />
                </label>
                <div className="flex gap-3 text-xs">
                  <select value={layer.align} onChange={e => update({ align: e.target.value })} className="border rounded px-1">
                    <option>left</option><option>center</option>
                  </select>
                  <select value={layer.font} onChange={e => update({ font: e.target.value })} className="border rounded px-1">
                    <option>Poppins-Bold</option><option>Poppins-Regular</option>
                  </select>
                  <select value={layer.color} onChange={e => update({ color: e.target.value })} className="border rounded px-1">
                    <option value="text">auto text</option><option value="accent">accent</option>
                  </select>
                </div>
              </>
            )}
            {layer.type === 'image_slot' && (
              <select value={layer.shape} onChange={e => update({ shape: e.target.value })} className="border rounded px-1 text-xs">
                <option value="circle">circle</option><option value="rect">rectangle</option>
              </select>
            )}
          </div>
        )}
        <button onClick={save} className="w-full bg-slate-900 text-white rounded-lg py-2">Save template</button>
        {msg && <p className="text-sm text-slate-700">{msg}</p>}
      </div>
    </div>
  )
}
