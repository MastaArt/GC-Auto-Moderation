# Blender Auto Render
# 1.1.0
# Vasyl Lukianenko
# 3DGROUND
# https://3dground.net
#
# 1.1.0 - Blender 5.3 support:
#   - removed scene.cycles.progressive (gone since Cycles X, crashed the script)
#   - output is always a still PNG RGBA 8 bit at 100% resolution
#     (user files may have video / EXR output, 50% resolution, border render)
#   - compositor and sequencer are skipped (user node setups can break the preview)
#   - world / Background node are created when missing
#   - world.use_nodes is only set before Blender 5.0 (deprecated in 5.x)
#   - each step is guarded, so a problem in one step does not stop the render
#   - sky texture uses SINGLE_SCATTERING (old NISHITA look; 5.x default changed)

import bpy
import math
import os
import glob
import traceback

# Render quality
max_samples = 12
scene = bpy.context.scene
obj = bpy.ops.object
blend_file_path = bpy.data.filepath
blend_filename = os.path.basename(blend_file_path)
blend_dirname = os.path.dirname(blend_file_path)
blend_filename_no_ext = os.path.splitext(blend_filename)[0]
render_file_name = f"{blend_file_path}.png"
texture_dir = f"{blend_dirname}/**/*.*"
is_blender_5 = bpy.app.version >= (5, 0, 0)


def log_error(step):
    print(f"[GC Auto Render] {step} failed:")
    traceback.print_exc()


# Find missing tex
def find_missing_tex():
    files_lookup = {}
    for p in glob.glob(texture_dir, recursive=True):
        files_lookup[os.path.basename(p)] = p

    os.chdir(blend_dirname)
    for image in bpy.data.images.values():
        if image.source == "FILE":
            # Make absolute
            if image.filepath[:2] == "//":
                path = os.path.abspath(image.filepath[2:])
            else:
                path = image.filepath

            # Check if file does not exist
            if not os.path.exists(path):
                name = os.path.basename(path)
                if name in files_lookup:
                    image.filepath = "//" + os.path.relpath(files_lookup[name])

try:
    find_missing_tex()
except Exception:
    log_error("Find missing textures")


# Render settings
def setup_render():
    render = scene.render

    render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = max_samples
    # Time limit off: user files may have a tiny one
    if hasattr(scene.cycles, "time_limit"):
        scene.cycles.time_limit = 0.0

    render.resolution_x = 1024
    render.resolution_y = 1024
    render.resolution_percentage = 100
    render.pixel_aspect_x = 1.0
    render.pixel_aspect_y = 1.0
    render.use_border = False
    render.film_transparent = True

    # Preview must be the plain render result
    render.use_compositing = False
    render.use_sequencer = False

    # Still PNG, whatever the file had (FFMPEG / EXR / JPEG ...)
    settings = render.image_settings
    if hasattr(settings, "media_type"):
        settings.media_type = 'IMAGE'
    settings.file_format = 'PNG'
    settings.color_mode = 'RGBA'
    settings.color_depth = '8'
    settings.compression = 15
    render.use_file_extension = True

    render.filepath = render_file_name
    if os.path.exists(render_file_name):
        os.remove(render_file_name)

setup_render()


# Create and configure camera
def setup_camera():
    obj.select_all(action='DESELECT')
    obj.select_by_type(type='CAMERA')
    obj.delete()
    obj.camera_add(location=(0, 5, 5))
    camera = bpy.context.object
    camera.rotation_mode = 'XYZ'
    camera.rotation_euler = (math.radians(60), 0, math.radians(10))
    scene.camera = camera
    obj.select_all(action='SELECT')
    bpy.ops.view3d.camera_to_view_selected()
    camera.data.lens *= 0.95
    return camera

try:
    camera = setup_camera()
except Exception:
    log_error("Camera setup")


# Create and configure light source (point light behind the camera)
def setup_light():
    obj.select_all(action='DESELECT')
    obj.light_add(type='POINT', location=(0, -8, 8))
    light = bpy.context.object
    light.data.energy = 100  # Adjust light intensity as needed
    return light

try:
    light_source = setup_light()
except Exception:
    log_error("Light setup")


# Enable Skylight
def setup_sky():
    world = scene.world
    if world is None:
        world = bpy.data.worlds.new("GC Preview World")
        scene.world = world

    # world.use_nodes is deprecated in Blender 5.x (worlds always use nodes)
    if not is_blender_5:
        world.use_nodes = True

    tree = world.node_tree
    nodes = tree.nodes

    bg_node = next((n for n in nodes if n.type == 'BACKGROUND'), None)
    if bg_node is None:
        bg_node = nodes.new(type='ShaderNodeBackground')
        out_node = next((n for n in nodes if n.type == 'OUTPUT_WORLD'), None)
        if out_node is None:
            out_node = nodes.new(type='ShaderNodeOutputWorld')
        tree.links.new(bg_node.outputs['Background'], out_node.inputs['Surface'])

    sky_node = nodes.new(type='ShaderNodeTexSky')
    # Blender 5.x default is MULTIPLE_SCATTERING; old default NISHITA is now
    # SINGLE_SCATTERING - keep the old look of previews
    sky_types = sky_node.bl_rna.properties['sky_type'].enum_items.keys()
    if 'SINGLE_SCATTERING' in sky_types:
        sky_node.sky_type = 'SINGLE_SCATTERING'
    tree.links.new(sky_node.outputs['Color'], bg_node.inputs['Color'])

try:
    setup_sky()
except Exception:
    log_error("Background setup")


# Start rendering
try:
    bpy.ops.render.render(write_still=True)
except Exception:
    log_error("Render")

if os.path.exists(render_file_name):
    print(f"[GC Auto Render] Saved: {render_file_name}")
else:
    print(f"[GC Auto Render] No preview: {render_file_name}")

print("Render completed or stopped.")
