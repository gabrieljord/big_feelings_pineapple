import bpy
import bmesh
import math
from mathutils import Vector

target = (
    bpy.data.objects.get("pineapple_top")
    or bpy.data.objects.get("pineapple_design_top")
)
if target is None:
    obj = bpy.context.active_object
    if obj is not None and obj.type == 'MESH' and obj.name not in ("Cylinder", "Cylinder_CCW"):
        target = obj
    else:
        raise RuntimeError("Target mesh object ('pineapple_top' or 'pineapple_design_top') not found")

# Clear existing modifiers so ray-casting samples the un-grooved base mesh
target.modifiers.clear()
bpy.context.view_layer.update()

# 1. Calculate world-space bounding box, center axis, and curved top fillet Z bounds
world_pts = [target.matrix_world @ v.co for v in target.data.vertices]
min_x, max_x = min(p.x for p in world_pts), max(p.x for p in world_pts)
min_y, max_y = min(p.y for p in world_pts), max(p.y for p in world_pts)
max_z = max(p.z for p in world_pts)

cx = 0.5 * (min_x + max_x)
cy = 0.5 * (min_y + max_y)
max_rad = 0.5 * max(max_x - min_x, max_y - min_y)
outer_r_global = max(math.hypot(p.x - cx, p.y - cy) for p in world_pts)

inv_mat = target.matrix_world.inverted()
norm_mat = inv_mat.transposed().to_3x3()

# Locate where the curved top fillet starts (above any vertical flange collar/plug)
fillet_min_zs = []
for poly in target.data.polygons:
    center_w = target.matrix_world @ poly.center
    r = math.hypot(center_w.x - cx, center_w.y - cy)
    if r > 0.5 * outer_r_global:
        n_w = (norm_mat @ poly.normal).normalized()
        nr = ((center_w.x - cx) * n_w.x + (center_w.y - cy) * n_w.y) / r if r > 1e-5 else 0.0
        if nr > 0.2 and n_w.z > 0.005:
            poly_min_z = min(
                (target.matrix_world @ target.data.vertices[vi].co).z
                for vi in poly.vertices
            )
            fillet_min_zs.append(poly_min_z)

if not fillet_min_zs:
    raise RuntimeError("Could not detect curved top fillet surface on target mesh")

z_fillet = min(fillet_min_zs)
z_top = max_z
fillet_h = max(z_top - z_fillet, 1e-3)

# 2. Groove dimensions (matching pineapple_holes.blend proportions, confined to top fillet)
num_strands = 8                          # 8 clockwise + 8 counter-clockwise spirals
total_twist = math.radians(45.0)         # 45-deg twist closes 8-strand diamond lattice across fillet
groove_depth = outer_r_global * 0.0409   # Inward V-groove cut depth (~1.62 mm)
groove_width = outer_r_global * 0.09     # Surface width of each V-groove (~3.56 mm)
phi_start = math.radians(2.0)            # Start just inside the curved fillet base
phi_end = math.radians(78.0)             # Stop cleanly on upper fillet before flat top rim
steps = 48


def raycast_fillet(theta, phi):
    """Ray-cast inward from outside the curved top fillet at azimuth theta and elevation phi."""
    u_rad = Vector((math.cos(theta), math.sin(theta), 0.0))

    # Locate the outer edge of the flat top rim at this azimuth so rays follow the elliptical profile
    probe_z = z_top - min(0.05, fillet_h * 0.01)
    top_orig_w = Vector((cx, cy, probe_z)) + u_rad * (max_rad * 2.5)
    top_end_w = Vector((cx, cy, probe_z))
    top_orig_l = inv_mat @ top_orig_w
    top_vec_l = (inv_mat @ top_end_w) - top_orig_l
    h_top, l_top, n_top, _ = target.ray_cast(
        top_orig_l, top_vec_l.normalized(), distance=top_vec_l.length
    )
    if h_top and (norm_mat @ n_top).normalized().dot(u_rad) > 0.05:
        p_top = target.matrix_world @ l_top
        r_top = math.hypot(p_top.x - cx, p_top.y - cy)
    else:
        r_top = max_rad * 0.5

    pivot_w = Vector((cx, cy, z_fillet)) + u_rad * r_top
    ray_dir_in_w = -(u_rad * math.cos(phi) + Vector((0.0, 0.0, math.sin(phi)))).normalized()
    ray_start_w = pivot_w - ray_dir_in_w * (max_rad * 2.0)

    ray_orig_l = inv_mat @ ray_start_w
    ray_vec_l = (inv_mat @ pivot_w) - ray_orig_l
    hit, loc_l, norm_l, _ = target.ray_cast(
        ray_orig_l, ray_vec_l.normalized(), distance=ray_vec_l.length
    )
    if hit and (norm_mat @ norm_l).normalized().dot(-ray_dir_in_w) > 0.05:
        surf_w = target.matrix_world @ loc_l
        n_w = (norm_mat @ norm_l).normalized()
        return surf_w, n_w
    return None, None


def fillet_taper(t, edge_bot=0.08, edge_top=0.10):
    """Smoothly taper groove depth/width at both fillet boundaries."""
    if t < edge_bot:
        u = t / edge_bot
        return 0.5 - 0.5 * math.cos(math.pi * u)
    if t > 1.0 - edge_top:
        u = (1.0 - t) / edge_top
        return 0.5 - 0.5 * math.cos(math.pi * u)
    return 1.0


def build_cutter_obj(obj_name, mesh_name, direction):
    bm = bmesh.new()

    for s in range(num_strands):
        theta0 = (2.0 * math.pi * s) / num_strands
        samples = []

        for i in range(steps + 1):
            t = i / steps
            phi = phi_start + t * (phi_end - phi_start)
            theta = theta0 + direction * (t - 0.5) * total_twist
            surf_w, n_w = raycast_fillet(theta, phi)
            if surf_w is not None:
                samples.append((t, surf_w, n_w))

        if len(samples) < 2:
            continue

        ring_verts = []
        for i, (t, surf_w, n_w) in enumerate(samples):
            if i == 0:
                u_tan = (samples[1][1] - samples[0][1]).normalized()
            elif i == len(samples) - 1:
                u_tan = (samples[-1][1] - samples[-2][1]).normalized()
            else:
                u_tan = (samples[i + 1][1] - samples[i - 1][1]).normalized()

            u_n = (n_w - u_tan * n_w.dot(u_tan)).normalized()
            u_lat = u_tan.cross(u_n).normalized()

            scale_f = max(0.02, fillet_taper(t))
            d = groove_depth * scale_f
            w = groove_width * scale_f

            # 4-sided V-cutter profile aligned to the curved fillet normal
            v_in  = bm.verts.new(surf_w - u_n * d)
            v_L   = bm.verts.new(surf_w + u_lat * (w * 0.5) + u_n * (d * 0.25 + 0.2))
            v_out = bm.verts.new(surf_w + u_n * (d * 2.5 + 0.5))
            v_R   = bm.verts.new(surf_w - u_lat * (w * 0.5) + u_n * (d * 0.25 + 0.2))
            ring_verts.append((v_in, v_L, v_out, v_R))

        for i in range(len(ring_verts) - 1):
            a0, a1, a2, a3 = ring_verts[i]
            b0, b1, b2, b3 = ring_verts[i + 1]
            bm.faces.new((a0, a1, b1, b0))
            bm.faces.new((a1, a2, b2, b1))
            bm.faces.new((a2, a3, b3, b2))
            bm.faces.new((a3, a0, b0, b3))

        bm.faces.new(ring_verts[0][::-1])
        bm.faces.new(ring_verts[-1])

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    cutter_mesh = bpy.data.meshes.new(mesh_name)
    bm.to_mesh(cutter_mesh)
    bm.free()

    target_col = target.users_collection[0] if target.users_collection else bpy.context.collection
    if obj_name in bpy.data.objects:
        cutter_obj = bpy.data.objects[obj_name]
        old_mesh = cutter_obj.data
        cutter_obj.modifiers.clear()
        cutter_obj.matrix_world.identity()
        cutter_obj.data = cutter_mesh
        if old_mesh and old_mesh.users == 0:
            bpy.data.meshes.remove(old_mesh)
    else:
        cutter_obj = bpy.data.objects.new(obj_name, cutter_mesh)
        target_col.objects.link(cutter_obj)

    cutter_obj.hide_set(True)
    cutter_obj.hide_render = True
    return cutter_obj


# 3. Build separate CW and CCW cutters and link to sequential EXACT Booleans
cutter_cw = build_cutter_obj("Cylinder", "Diamond_Cutter_CW_Mesh", 1)
cutter_ccw = build_cutter_obj("Cylinder_CCW", "Diamond_Cutter_CCW_Mesh", -1)

for mod_name, cutter_obj in (("Boolean_CW", cutter_cw), ("Boolean_CCW", cutter_ccw)):
    bool_mod = target.modifiers.new(name=mod_name, type='BOOLEAN')
    bool_mod.operation = 'DIFFERENCE'
    bool_mod.object = cutter_obj
    bool_mod.solver = 'EXACT'
