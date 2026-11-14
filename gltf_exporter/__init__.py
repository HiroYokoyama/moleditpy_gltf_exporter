"""glTF Exporter - save the MoleditPy 3D view as a glTF 2.0 model.

Export > "Export 3D Scene as glTF..." writes whatever the 3D view shows -
molecules, CIF Viewer crystals, cube-file orbitals, other plugin overlays - with
its colors, gloss and transparency, as a binary .glb or a single-file .gltf.
The file also carries the current camera, so viewers that use glTF cameras
open it from the same direction.  One glTF unit is one angstrom.

Source code, README, and full license (GNU GPL):
    https://github.com/HiroYokoyama/moleditpy_gltf_exporter
Copyright (c) HiroYokoyama. Licensed under the GNU Lesser General Public License;
see the LICENSE file in the repository above for the full terms.
"""

import logging
import os

logger = logging.getLogger(__name__)

PLUGIN_NAME = "glTF Exporter"
PLUGIN_VERSION = "1.0.0"
PLUGIN_AUTHOR = "HiroYokoyama"
PLUGIN_DESCRIPTION = (
    "Export the 3D view as a glTF 2.0 model (.glb or .gltf) with its colors, "
    "transparency and camera."
)
PLUGIN_CATEGORY = "Export"
PLUGIN_TAGS = ["File", "Visualization"]
PLUGIN_DEPENDENCIES = ["numpy", "PySide6-Essentials", "pyvista"]
PLUGIN_OPTIONAL_DEPENDENCIES = []
PLUGIN_SUPPORTED_MOLEDITPY_VERSION = ">=5.0.0, <6.0.0"
PLUGIN_SUPPORTED_PYTHON_VERSION = ">=3.9, <3.15"

EXPORT_LABEL = "Export 3D Scene as glTF..."
GLB_FILTER = "glTF Binary (*.glb)"
GLTF_FILTER = "glTF, single file (*.gltf)"
FILE_FILTERS = f"{GLB_FILTER};;{GLTF_FILTER};;All Files (*)"

_context = None


def _status(message: str) -> None:
    if _context is not None:
        try:
            _context.show_status_message(message, 6000)
            return
        except Exception:  # pragma: no cover - host API guard
            logger.exception("%s: status bar unavailable", PLUGIN_NAME)
    logger.info("%s: %s", PLUGIN_NAME, message)


def _main_window():
    return _context.get_main_window() if _context is not None else None


def _warn(message: str) -> None:
    from PySide6.QtWidgets import QMessageBox

    QMessageBox.warning(_main_window(), PLUGIN_NAME, message)


def _capture():
    """Capture the 3D view, or warn and return None."""
    from .scene_capture import capture_scene

    plotter = _context.plotter if _context is not None else None
    if plotter is None:
        _warn("The 3D view is not available.")
        return None
    try:
        return capture_scene(plotter)
    except ValueError as exc:
        _warn(f"{exc}\nShow a structure in the 3D view first.")
    except Exception as exc:
        logger.exception("%s: capture failed", PLUGIN_NAME)
        _warn(f"Could not capture the 3D view:\n{exc}")
    return None


def _default_path() -> str:
    init_manager = getattr(_main_window(), "init_manager", None)
    current = getattr(init_manager, "current_file_path", None)
    if current:
        return os.path.splitext(current)[0] + ".glb"
    return os.path.join(os.path.expanduser("~"), "molecule.glb")


def output_path(path: str, selected_filter: str) -> str:
    """``path`` with the extension of the chosen format (.glb unless .gltf)."""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".glb", ".gltf"):
        return path
    return path + (".gltf" if selected_filter == GLTF_FILTER else ".glb")


def export_gltf(*_args) -> bool:
    """Export-menu action: write the 3D view to a .glb or .gltf file."""
    from PySide6.QtWidgets import QFileDialog

    from .gltf_writer import build_glb, build_gltf

    path, selected = QFileDialog.getSaveFileName(
        _main_window(), EXPORT_LABEL.rstrip("."), _default_path(), FILE_FILTERS
    )
    if not path:
        return False
    path = output_path(path, selected)
    scene = _capture()
    if scene is None:
        return False
    build = build_gltf if path.lower().endswith(".gltf") else build_glb
    try:
        data = build(
            scene.primitives,
            generator=f"MoleditPy {PLUGIN_NAME} {PLUGIN_VERSION}",
            camera=scene.camera,
        )
        with open(path, "wb") as fh:
            fh.write(data)
    except Exception as exc:
        logger.exception("%s: export failed", PLUGIN_NAME)
        _warn(f"Could not write {path}:\n{exc}")
        return False
    skipped = len(scene.skipped)
    note = f" ({skipped} object(s) without a mesh were left out)" if skipped else ""
    _status(f"3D scene exported to {path}{note}")
    return True


def initialize(context):
    """Add the glTF export to the Export menu."""
    global _context
    _context = context
    context.add_export_action(EXPORT_LABEL, export_gltf)
