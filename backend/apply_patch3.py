from pathlib import Path

p = Path('agent/engine/reference.py')
ref = p.read_text(encoding='utf-8')
if 'whole person in the design' in ref:
    raise SystemExit('Already patched.')
old = '''    if photo_path and slot and slot.get('cutout'):
        try:
            pinfo = _person.ensure(folder)
        except Exception as exc:
            warnings.append('Could not remove the old person (%s).' % str(exc)[:80])
'''
new = '''    if photo_path and slot and (slot.get('cutout') or slot.get('shape') == 'circle'):
        try:
            pinfo = _person.ensure(folder)
        except Exception as exc:
            warnings.append('Could not remove the old person (%s).' % str(exc)[:80])
        if pinfo and not slot.get('cutout'):
            b = pinfo['box']
            if (b[2] - b[0]) * (b[3] - b[1]) < 2.0 * slot['w'] * slot['h']:
                pinfo = None  # a normal photo spot, not a whole person standing in the design
            else:
                cfg['photo']['cutout'] = True  # whole person in the design: cut the new person out too
'''
if ref.count(old) != 1:
    raise SystemExit('Patch anchor not found. Nothing was changed. (Did apply_patch2.py run first?)')
p.write_text(ref.replace(old, new), encoding='utf-8')
print('Patched OK')
