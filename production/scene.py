"""DNS title study. Blender Cycles in a physical studio set, silent proof only."""

import bpy as b, math, json, sys
from mathutils import Vector
from pathlib import Path

if b.app.version < (5, 3, 1):
    raise RuntimeError("Install the validated Blender 5.3.1 build with OpenImageDenoise")

root = Path(sys.argv[-1])
cfg = json.loads((root / "scene.json").read_text())
b.ops.wm.read_factory_settings(use_empty=True)
s = b.context.scene
s.render.engine = "CYCLES"
s.cycles.samples = 32 if cfg["frames"] == 1 else 8
s.cycles.sample_clamp_indirect = 2.0
s.cycles.use_denoising = True
s.cycles.denoiser = "OPENIMAGEDENOISE"
s.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
s.cycles.max_bounces = 3
s.render.threads_mode = "FIXED"
s.render.threads = 4
s.render.resolution_x = cfg["width"]
s.render.resolution_y = cfg["width"] * 9 // 16
s.render.resolution_percentage = 100
s.render.image_settings.file_format = "PNG"
s.render.fps = 24
s.world = b.data.worlds.new("Studio")
s.world.color = (0.05, 0.05, 0.07)
s.view_settings.view_transform = "AgX"


def mat(name, color, metal, rough):
    m = b.data.materials.new(name)
    p = m.node_tree.nodes.get("Principled BSDF")
    for k, v in {
        "Base Color": (*color, 1),
        "Metallic": metal,
        "Roughness": rough,
    }.items():
        p.inputs[k].default_value = v
    return m


accent = {
    "amber": (1, 0.36, 0.08),
    "nocturne": (0.09, 0.37, 1),
    "pearl": (0.79, 0.84, 1),
}[cfg["look"]]
alloy = mat("Anodized alloy", accent, 0.75, 0.23)
porcelain = mat("Ivory lacquer", (1, 0.87, 0.68), 0.32, 0.23)
stone = mat("Obsidian", (0.029, 0.031, 0.046), 0.55, 0.31)


def cube(x, y, z, w, d, h, m):
    b.ops.mesh.primitive_cube_add(size=1, location=(x, y, z))
    o = b.context.object
    o.dimensions = (w, d, h)
    b.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.data.materials.append(m)
    mod = o.modifiers.new("Machined edge", "BEVEL")
    mod.width = 0.028
    mod.segments = 3


cube(0, 0, -0.11, 40, 36, 0.2, stone)
cube(0, 6, 3, 35, 0.5, 10, stone)
for i in range(-23, 24):
    cube(
        i * 0.48,
        4 + 0.6 * math.cos(i * 0.4),
        3,
        0.23,
        0.48,
        6,
        alloy if abs(i) % 5 == 0 else stone,
    )
for j in range(5):
    b.ops.mesh.primitive_torus_add(
        major_radius=2.1 + 0.13 * j,
        minor_radius=0.034,
        major_segments=96,
        minor_segments=8,
        location=(0.25, 1.4 + j * 0.3, 1.65),
        rotation=(math.pi / 2, 0, 0),
    )
    b.context.object.data.materials.append(alloy)
for side in (-1, 1):
    for i in range(7):
        cube(side * 4.6, i - 3, 1, 0.2, 0.2, 2 + i * 0.45, alloy)


def track(obj, target):
    obj.rotation_euler = (
        (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
    )


def softbox(pos, target, watts, size, color):
    b.ops.object.light_add(type="AREA", location=pos)
    o = b.context.object
    o.data.shape = "DISK"
    o.data.size = size
    o.data.energy = watts
    o.data.color = color
    track(o, target)


softbox((-3, -4, 6), (0, 0, 1), 1050, 5, (1, 0.91, 0.76))
softbox((4, 1, 4), (0, 0, 1), 1250, 3, accent)
softbox((-4, 3, 2), (0, 3, 1), 750, 2, accent)
softbox((0, -6, 2), (0, 0, 1), 300, 4, (0.65, 0.78, 1))
b.ops.object.camera_add()
cam = s.camera = b.context.object
cam.data.lens = 52
cam.data.dof.use_dof = True
cam.data.dof.aperture_fstop = 3.2
fontfile = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
font = b.data.fonts.load(str(fontfile)) if fontfile.exists() else None
for frame in range(cfg["frames"]):
    dest = root / f"{frame:04}.png"
    if dest.exists():
        continue
    t = frame / 24
    u = frame / max(cfg["frames"] - 1, 1)
    ease = u * u * (3 - 2 * u)
    cam.location = (-1.7 + ease * 2.8, -10 + ease * 1.1, 1.45 + ease * 0.64)
    track(cam, (0, 0, 1.56))
    cam.data.dof.focus_distance = (cam.location - Vector((0, 0, 1.56))).length
    active = [c for c in cfg["cues"] if c["start"] <= t < c["end"]]
    if len(active) > 3:
        raise ValueError(
            "More than three simultaneous words. Split into additional shots."
        )
    objs = []
    for i, c in enumerate(active):
        progress = min(1, (t - c["start"]) / min(0.24, (c["end"] - c["start"]) / 2))
        b.ops.object.text_add(
            location=(
                0,
                -i * 0.16,
                1.58
                + ((len(active) - 1) * 0.5 - i) * 0.92
                - 0.16 * (1 - progress) ** 2,
            ),
            rotation=(math.pi / 2, 0, 0.09 * (1 - progress) ** 2),
        )
        obj = b.context.object
        d = obj.data
        if font:
            d.font = font
        d.body = c["word"]
        d.align_x = "CENTER"
        d.align_y = "CENTER"
        d.extrude = 0.079
        d.bevel_depth = 0.012
        d.bevel_resolution = 3
        d.materials.append(porcelain if i == 0 else alloy)
        b.context.view_layer.update()
        scale = min(1.44, 5.2 / max(0.01, obj.dimensions.x))
        obj.scale = (scale,) * 3
        objs.append(obj)
    s.render.filepath = str(root / "inflight.png")
    b.ops.render.render(write_still=True)
    (root / "inflight.png").replace(dest)
    (root / "checkpoint").write_text(str(frame + 1))
    for obj in objs:
        b.data.objects.remove(obj, do_unlink=True)
