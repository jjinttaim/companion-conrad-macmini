# Dump an order-insensitive signature of a .blend: objects, meshes (sorted rounded vertices), materials, images, texts.
import bpy, sys, json, hashlib
src, out = sys.argv[sys.argv.index('--') + 1:][:2]
bpy.ops.wm.open_mainfile(filepath=src)
sig = {'file_version': list(bpy.data.version), 'app': bpy.app.version_string, 'objects': {}, 'materials': {}, 'images': {}, 'texts': {}, 'collections': {}}
for o in bpy.data.objects:
    e = {'type': o.type, 'parent': o.parent.name if o.parent else None,
         'mw': [round(v, 5) for row in o.matrix_world for v in row],
         'hide_render': o.hide_render, 'mats': [s.material.name if s.material else None for s in o.material_slots],
         'colls': sorted(c.name for c in o.users_collection)}
    if o.type == 'MESH':
        me = o.data
        vs = sorted((round(v.co.x, 4), round(v.co.y, 4), round(v.co.z, 4)) for v in me.vertices)
        e['nv'] = len(me.vertices); e['np'] = len(me.polygons)
        e['vhash'] = hashlib.sha256(json.dumps(vs).encode()).hexdigest()[:16]
        e['area'] = round(sum(p.area for p in me.polygons), 4)
        e['mods'] = [(m.type, m.name) for m in o.modifiers]
    elif o.type == 'CURVE' or o.type == 'FONT':
        e['data'] = o.data.name
        if o.type == 'FONT':
            e['body'] = o.data.body; e['size'] = round(o.data.size, 5); e['font'] = o.data.font.name if o.data.font else None
        else:
            e['splines'] = [[(round(p.co.x, 4), round(p.co.y, 4), round(p.co.z, 4)) for p in (s.bezier_points if s.type == 'BEZIER' else s.points)] for s in o.data.splines]
            e['bevel'] = round(o.data.bevel_depth, 5)
    elif o.type == 'CAMERA':
        e['lens'] = round(o.data.lens, 4)
    elif o.type == 'LIGHT':
        e['light'] = (o.data.type, round(o.data.energy, 3))
    sig['objects'][o.name] = e
for m in bpy.data.materials:
    e = {'users': m.users}
    if m.node_tree:
        nodes = {}
        for n in m.node_tree.nodes:
            ins = {}
            for i in n.inputs:
                if hasattr(i, 'default_value'):
                    try:
                        v = i.default_value
                        ins[i.identifier] = [round(x, 4) for x in v] if hasattr(v, '__len__') else (round(v, 4) if isinstance(v, float) else v)
                    except Exception:
                        pass
            nodes[n.name] = {'type': n.bl_idname, 'in': ins, 'img': n.image.name if getattr(n, 'image', None) else None}
        e['nodes'] = nodes
        e['links'] = sorted((l.from_node.name, l.from_socket.identifier, l.to_node.name, l.to_socket.identifier) for l in m.node_tree.links)
    sig['materials'][m.name] = e
for im in bpy.data.images:
    sig['images'][im.name] = {'size': list(im.size), 'packed': bool(im.packed_file), 'users': im.users,
                              'sha': hashlib.sha256(im.packed_file.data).hexdigest()[:16] if im.packed_file else None}
for t in bpy.data.texts:
    sig['texts'][t.name] = hashlib.sha256(t.as_string().encode()).hexdigest()[:16]
for c in bpy.data.collections:
    sig['collections'][c.name] = sorted(o.name for o in c.objects)
sig['fonts'] = sorted((f.name, bool(f.packed_file)) for f in bpy.data.fonts)
sc = bpy.context.scene
sig['scene'] = {'engine': sc.render.engine, 'res': [sc.render.resolution_x, sc.render.resolution_y], 'cam': sc.camera.name if sc.camera else None,
                'view': sc.view_settings.view_transform, 'look': sc.view_settings.look, 'exposure': round(sc.view_settings.exposure, 3), 'unit': sc.unit_settings.scale_length}
json.dump(sig, open(out, 'w'), indent=1, sort_keys=True, default=str)
print('SIG', src, 'file_version', sig['file_version'], 'objects', len(sig['objects']))
