# CLAUDE.md

Guidance for Claude Code when working in this repository.

## What this is

A MoleditPy plugin that exports the 3D view as glTF 2.0 (`.glb` or single-file `.gltf`).
`gltf_exporter/` is the whole plugin; it ships as a zip of that directory.
It was split out of `moleditpy_paste_3d_to_powerpoint`, whose capture and writer code it
started from; the PowerPoint plugin keeps its own copy.

## Layout

- `scene_capture.py`: turns the plotter's visible actors into `Primitive`s in the
  camera frame, centered on the bounding box, plus the `ViewCamera` in that frame.
- `gltf_writer.py`: `build_glb` / `build_gltf`. No Qt and no VTK.
- `__init__.py`: the plugin contract and the Export-menu action. No Qt at module level.

## Facts that cost time

- glTF base colors are linear; VTK colors are sRGB. Convert, or models look washed out.
- The exported frame has +X right, +Y up, +Z toward the viewer, which is the glTF camera
  convention, so the camera node needs only a translation.
- VTK's parallel scale is half the view height: it is the orthographic `ymag`.

## Testing

```bash
python -m pytest tests/ -q -n auto
```

## Version

`PLUGIN_VERSION` in `__init__.py` is the single source of truth. Tags, releases and the
registry entry wait for the user's word.

## Copied maintenance scripts

See [scripts/COMMON_TOOLS.md](scripts/COMMON_TOOLS.md) for canonical ownership, pinned versions and update instructions.
