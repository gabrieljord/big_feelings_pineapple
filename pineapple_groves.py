import bpy
import bmesh
import math
from mathutils import Vector

target = bpy.data.objects["pineapple_2"]

# 1. Calculate true world-space bounding box and center axis of pineapple_2
world_pts = [target.matrix_world @ v.co for v in target.data.vertices]
min_x, max_x = min(p.x for p in world_pts), max(p.x for p in world_pts)
min_y, max_y = min(p.y for p in world_pts), max(p.y for p in world_pts)
min_z, max_z = min(p.z for p in world_pts), max(p.z for p in world_pts)

cx = 0.5 * (min_x + max_x)
cy = 0.5 * (min_y + max_y)
height = max_z - min_z
max_rad = 0.5 * max(max_x - min_x, max_y - min_y)

# 2. Groove dimensions (automatically scaled to your model's size)
num_strands = 8                 # 10 clockwise + 10 counter-clockwise spirals
total_twist = math.radians(150)   # Spiral twist from bottom to top
groove_depth = max_rad * 0.055    # Inward V-groove cut depth
groove_width = max_rad * 0.09     # Surface width of each V-groove
z_start = min_z + height * 1   # Bottom rim margin
z_end = max_z - height * 1     # Top rim margin
steps = 48

inv_mat = target.matrix_world.inverted()
bm = bmesh.new()

# 3. Ray-cast from outside inward so cutters hug only the outer wall
for direction in (1, -1):
    for s in range(num_strands):
        theta0 = (2.0 * math.pi * s) / num_strands
        ring_verts = []
        last_r = max_rad * 0.85

        for i in range(steps + 1):
            t = i / steps
            z = z_start + t * (z_end - z_start)
            theta = theta0 + direction * (t - 0.5) * total_twist

            u_rad = Vector((math.cos(theta), math.sin(theta), 0.0))
            ray_start_w = Vector((cx, cy, z)) + u_rad * (max_rad * 2.5)
            ray_end_w = Vector((cx, cy, z))

            ray_orig_l = inv_mat @ ray_start_w
            ray_dir_l = ((inv_mat @ ray_end_w) - ray_orig_l).normalized()

            hit, loc_l, _, _ = target.ray_cast(ray_orig_l, ray_dir_l)
            if hit:
                surf_w = target.matrix_world @ loc_l
                last_r = Vector((surf_w.x - cx, surf_w.y - cy, 0.0)).length
            else:
                surf_w = Vector((cx, cy, z)) + u_rad * last_r

            u_tan = Vector((
                -direction * math.sin(theta) * total_twist * last_r,
                direction * math.cos(theta) * total_twist * last_r,
                z_end - z_start
            )).normalized()
            u_lat = u_tan.cross(u_rad).normalized()

            # 4-sided V-cutter profile (inner V-tip, left/right flanks, outer ridge)
            v_in  = bm.verts.new(surf_w - u_rad * groove_depth)
            v_L   = bm.verts.new(surf_w + u_lat * (groove_width * 0.5) + u_rad * (groove_depth * 0.25))
            v_out = bm.verts.new(surf_w + u_rad * (groove_depth * 2.5))
            v_R   = bm.verts.new(surf_w - u_lat * (groove_width * 0.5) + u_rad * (groove_depth * 0.25))
            ring_verts.append((v_in, v_L, v_out, v_R))

        for i in range(steps):
            a0, a1, a2, a3 = ring_verts[i]
            b0, b1, b2, b3 = ring_verts[i + 1]
            bm.faces.new((a0, a1, b1, b0))
            bm.faces.new((a1, a2, b2, b1))
            bm.faces.new((a2, a3, b3, b2))
            bm.faces.new((a3, a0, b0, b3))

        bm.faces.new(ring_verts[0][::-1])
        bm.faces.new(ring_verts[-1])

bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

# 4. Write cutter geometry into "Cylinder" and link to Boolean modifier
cutter_mesh = bpy.data.meshes.new("Diamond_Cutter_Mesh")
bm.to_mesh(cutter_mesh)
bm.free()

if "Cylinder" in bpy.data.objects:
    cutter_obj = bpy.data.objects["Cylinder"]
    cutter_obj.modifiers.clear()
    cutter_obj.matrix_world.identity()
    cutter_obj.data = cutter_mesh
else:
    cutter_obj = bpy.data.objects.new("Cylinder", cutter_mesh)
    bpy.context.collection.objects.link(cutter_obj)

cutter_obj.hide_set(True)

bool_mod = next((m for m in target.modifiers if m.type == 'BOOLEAN'), None)
if not bool_mod:
    bool_mod = target.modifiers.new(name="Boolean", type='BOOLEAN')
bool_mod.operation = 'DIFFERENCE'
bool_mod.object = cutter_obj
try:
    bool_mod.solver = 'FLOAT'
except Exception:
    pass