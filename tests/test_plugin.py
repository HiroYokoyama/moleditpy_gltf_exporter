import json
import struct
from types import SimpleNamespace

import pytest

import gltf_exporter as plugin


class FakeContext:
    def __init__(self, plotter=None):
        self.plotter = plotter
        self.export_actions = []
        self.messages = []

    def add_export_action(self, label, callback):
        self.export_actions.append((label, callback))

    def show_status_message(self, message, timeout=3000):
        self.messages.append(message)

    def get_main_window(self):
        return None


def test_metadata():
    assert plugin.PLUGIN_NAME == "glTF Exporter"
    assert plugin.PLUGIN_CATEGORY == "Export"
    assert len(plugin.PLUGIN_DESCRIPTION) <= 120


def test_initialize_registers_the_export_action():
    ctx = FakeContext()
    plugin.initialize(ctx)
    assert ctx.export_actions == [(plugin.EXPORT_LABEL, plugin.export_gltf)]


def _fake_scene():
    np = pytest.importorskip("numpy")
    from gltf_exporter.gltf_writer import Primitive, ViewCamera
    from gltf_exporter.scene_capture import CapturedScene

    tri = Primitive(
        "t",
        np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], float),
        np.array([[0, 0, 1]] * 3, float),
        np.array([[0, 1, 2]]),
    )
    camera = ViewCamera(position=(0, 0, 10), parallel=True, ymag=2.0)
    return CapturedScene(primitives=[tri], camera=camera, skipped=["label"])


def _choose(monkeypatch, path, selected=""):
    from PySide6 import QtWidgets

    monkeypatch.setattr(
        QtWidgets.QFileDialog,
        "getSaveFileName",
        staticmethod(lambda *a, **k: (str(path), selected)),
    )


@pytest.fixture
def ready(monkeypatch):
    pytest.importorskip("PySide6")
    from gltf_exporter import scene_capture

    ctx = FakeContext(plotter=object())
    plugin.initialize(ctx)
    monkeypatch.setattr(scene_capture, "capture_scene", lambda plotter: _fake_scene())
    return ctx


def test_export_writes_glb_with_the_camera(monkeypatch, tmp_path, ready):
    _choose(monkeypatch, tmp_path / "out", plugin.GLB_FILTER)
    assert plugin.export_gltf() is True
    data = (tmp_path / "out.glb").read_bytes()
    assert data[:4] == b"glTF"
    (js_len,) = struct.unpack("<I", data[12:16])
    gltf = json.loads(data[20 : 20 + js_len])
    assert gltf["cameras"][0]["type"] == "orthographic"
    assert "1 object(s) without a mesh" in ready.messages[-1]


def test_gltf_filter_writes_a_text_gltf(monkeypatch, tmp_path, ready):
    _choose(monkeypatch, tmp_path / "out", plugin.GLTF_FILTER)
    assert plugin.export_gltf() is True
    gltf = json.loads((tmp_path / "out.gltf").read_text(encoding="utf-8"))
    assert gltf["buffers"][0]["uri"].startswith("data:application/octet-stream;base64,")


def test_typed_extension_wins_over_the_filter(monkeypatch, tmp_path, ready):
    _choose(monkeypatch, tmp_path / "model.GLTF", plugin.GLB_FILTER)
    assert plugin.export_gltf() is True
    assert (tmp_path / "model.GLTF").read_bytes()[:1] == b"{"


def test_export_cancelled_does_nothing(monkeypatch, ready):
    _choose(monkeypatch, "")
    assert plugin.export_gltf() is False


def test_export_without_3d_view_warns(monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    warnings = []
    monkeypatch.setattr(plugin, "_warn", warnings.append)
    plugin.initialize(FakeContext(plotter=None))
    _choose(monkeypatch, tmp_path / "out.glb")
    assert plugin.export_gltf() is False
    assert warnings == ["The 3D view is not available."]
    assert not (tmp_path / "out.glb").exists()


def test_empty_view_warns(monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    from gltf_exporter import scene_capture

    def nothing(plotter):
        raise ValueError("Nothing exportable is shown in the 3D view.")

    warnings = []
    monkeypatch.setattr(plugin, "_warn", warnings.append)
    monkeypatch.setattr(scene_capture, "capture_scene", nothing)
    plugin.initialize(FakeContext(plotter=object()))
    _choose(monkeypatch, tmp_path / "out.glb")
    assert plugin.export_gltf() is False
    assert "Show a structure" in warnings[0]


def test_default_path_follows_the_open_file():
    ctx = FakeContext()
    mw = SimpleNamespace(
        init_manager=SimpleNamespace(current_file_path="C:/work/benzene.pmeprj")
    )
    ctx.get_main_window = lambda: mw
    plugin.initialize(ctx)
    assert plugin._default_path().replace("\\", "/") == "C:/work/benzene.glb"


@pytest.mark.parametrize(
    "path,selected,expected",
    [
        ("a", plugin.GLB_FILTER, "a.glb"),
        ("a", plugin.GLTF_FILTER, "a.gltf"),
        ("a", "", "a.glb"),
        ("a.glb", plugin.GLTF_FILTER, "a.glb"),
        ("a.v1", plugin.GLTF_FILTER, "a.v1.gltf"),
    ],
)
def test_output_path(path, selected, expected):
    assert plugin.output_path(path, selected) == expected


def _answer(monkeypatch, yes):
    """Answer the overwrite question; returns the list of questions asked."""
    from PySide6.QtWidgets import QMessageBox

    asked = []
    button = QMessageBox.StandardButton.Yes if yes else QMessageBox.StandardButton.No

    def question(parent, title, text, *args):
        asked.append(text)
        return button

    monkeypatch.setattr(QMessageBox, "question", staticmethod(question))
    return asked


@pytest.mark.parametrize("yes", [True, False])
def test_added_extension_asks_before_replacing_a_file(
    monkeypatch, tmp_path, ready, yes
):
    target = tmp_path / "out.glb"
    target.write_bytes(b"old")
    asked = _answer(monkeypatch, yes)
    _choose(monkeypatch, tmp_path / "out", plugin.GLB_FILTER)
    assert plugin.export_gltf() is yes
    assert len(asked) == 1 and "out.glb" in asked[0]
    assert (target.read_bytes() == b"old") is not yes


def test_name_confirmed_by_the_dialog_is_not_asked_again(monkeypatch, tmp_path, ready):
    (tmp_path / "out.glb").write_bytes(b"old")
    asked = _answer(monkeypatch, False)
    _choose(monkeypatch, tmp_path / "out.glb", plugin.GLB_FILTER)
    assert plugin.export_gltf() is True
    assert asked == []


def test_gltf_type_wins_over_the_suggested_extension(monkeypatch, tmp_path, ready):
    suggested = tmp_path / "benzene.glb"
    monkeypatch.setattr(plugin, "_default_path", lambda: str(suggested))
    _choose(monkeypatch, suggested, plugin.GLTF_FILTER)
    assert plugin.export_gltf() is True
    assert not suggested.exists()
    assert (tmp_path / "benzene.gltf").read_bytes()[:1] == b"{"


def test_missing_atoms_are_reported_in_a_dialog(monkeypatch, tmp_path, ready):
    from gltf_exporter import scene_capture

    scene = _fake_scene()
    scene.atoms_left_out = True
    monkeypatch.setattr(scene_capture, "capture_scene", lambda plotter: scene)
    warnings = []
    monkeypatch.setattr(plugin, "_warn", warnings.append)
    _choose(monkeypatch, tmp_path / "out.glb")
    assert plugin.export_gltf() is True
    assert len(warnings) == 1 and "Large System Viewer" in warnings[0]
