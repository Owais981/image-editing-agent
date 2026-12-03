from pathlib import Path

E = Path('agent/engine')
ref = (E / 'reference.py').read_text(encoding='utf-8')
bld = (E / 'reference_build.py').read_text(encoding='utf-8')
if '_person.place_person' in ref:
    raise SystemExit('Already patched.')
if not (E / 'person.py').exists():
    raise SystemExit('person.py is missing in agent\\engine. Do the person.py step first.')


def swap(text, old, new, label, counts):
    counts[label] = text.count(old)
    return text.replace(old, new)


c = {}
ref = swap(ref, "    groups = {}\n", '''    from . import person as _person
    slot = cfg.get('photo')
    pinfo = None
    if photo_path and slot and slot.get('cutout'):
        try:
            pinfo = _person.ensure(folder)
        except Exception as exc:
            warnings.append('Could not remove the old person (%s).' % str(exc)[:80])
    person_mode = bool(pinfo)
    if person_mode:
        margins = [l['box'][0] for l in cfg['lines'] if l.get('field') in ('title', 'role', 'message', 'month')]
        for L in cfg['lines']:
            if (L.get('field') == 'name' and L.get('align') == 'left' and margins
                    and L['box'][0] > min(margins) + 0.08 * W):
                L['box'][0] = int(min(margins))

    groups = {}
''', 'A1', c)
ref = swap(ref, "    base = _erase_boxes(base, [L['box'] for ls in groups.values() for L in ls])\n", '''    if person_mode:
        base = Image.open(folder / pinfo['bg']).convert('RGB')
        if base.size != (W, H):
            base = base.resize((W, H), Image.LANCZOS)
    base = _person.erase_text_pixels(base, [L['box'] for ls in groups.values() for L in ls])
''', 'A2', c)
ref = swap(ref, "            _place_cutout(canvas, rgba, slot, face)\n", '''            if person_mode and face:
                _person.place_person(canvas, rgba, face, pinfo['face'], pinfo['box'])
            else:
                _place_cutout(canvas, rgba, slot, face)
''', 'A3', c)
ref = swap(ref, "        max_w = min(max(uw * (1.25 if wrap else 1.8), uw), limit)\n",
           "        max_w = min(max(uw * (1.25 if wrap else 1.8), uw), limit)\n"
           "        if person_mode and first.get('align') != 'center':\n"
           "            max_w = min(max_w, max(pinfo['face'][0] - 10 - ux0, uw))\n", 'A4', c)
bld = swap(bld, "    alpha = np.array(remove(img).getchannel('A'))\n",
           "    from .person import session\n    alpha = np.array(remove(img, session=session()).getchannel('A'))\n", 'B1', c)

if any(v != 1 for v in c.values()):
    raise SystemExit('Patch anchors not found %s. Nothing was changed.' % c)
(E / 'reference.py').write_text(ref, encoding='utf-8')
(E / 'reference_build.py').write_text(bld, encoding='utf-8')
print('Patched OK', c)
