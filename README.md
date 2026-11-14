# glTF Exporter for MoleditPy

A [MoleditPy](https://github.com/HiroYokoyama/python_molecular_editor) plugin that saves
the 3D view as a glTF 2.0 model.

**Export > Export 3D Scene as glTF...** writes what the 3D view shows (molecules, CIF
Viewer crystals, cube-file orbitals and other plugin overlays) as either:

- **glTF Binary (`.glb`)**: one compact file, or
- **glTF single file (`.gltf`)**: JSON with the geometry embedded.

The model keeps the colors, gloss and transparency of the view. Lines and wireframes
become tubes as thick as they look on screen. The file also contains the current camera
(perspective, or orthographic for a parallel view), so viewers that use glTF cameras,
such as Blender, open the model from the same direction. One glTF unit is one angstrom.

Text labels, 2D overlays, point sprites and volume renderings have no mesh and are left
out; the status bar says how many objects were skipped.

## Install

Install it from MoleditPy's Plugin Installer, or unzip the release into your plugin folder.
Requires MoleditPy 5 with numpy, PySide6 and PyVista (all part of MoleditPy).

## Development

```bash
python -m pytest tests/ -q -n auto
```

The API test checks the plugin against `../python_molecular_editor` when that checkout
is beside this one.

## License

LGPL-3.0-or-later. See [LICENSING.md](LICENSING.md).
