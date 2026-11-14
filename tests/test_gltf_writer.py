import base64
import json
import math
import struct

import pytest

np = pytest.importorskip("numpy")

from gltf_exporter.gltf_writer import (
    Primitive,
    ViewCamera,
    build_glb,
    build_gltf,
    srgb_to_linear,
)


def _triangle(color=(1.0, 0.0, 0.0, 1.0), offset=0.0, **kw):
    pos = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], float) + offset
    nrm = np.array([[0, 0, 1]] * 3, float)
    return Primitive("tri", pos, nrm, np.array([[0, 1, 2]]), color=color, **kw)


def _parse(glb):
    magic, version, total = struct.unpack("<III", glb[:12])
    assert magic == 0x46546C67 and version == 2 and total == len(glb)
    js_len, js_type = struct.unpack("<II", glb[12:20])
    assert js_type == 0x4E4F534A and js_len % 4 == 0
    gltf = json.loads(glb[20 : 20 + js_len])
    bin_len, bin_type = struct.unpack("<II", glb[20 + js_len : 28 + js_len])
    assert bin_type == 0x004E4942 and bin_len == gltf["buffers"][0]["byteLength"]
    return gltf, glb[28 + js_len : 28 + js_len + bin_len]


def test_glb_structure_and_bounds():
    gltf, blob = _parse(build_glb([_triangle(), _triangle(offset=2.0)]))
    prims = gltf["meshes"][0]["primitives"]
    assert len(prims) == 2 and len(gltf["materials"]) == 2
    pos = gltf["accessors"][prims[1]["attributes"]["POSITION"]]
    assert pos["min"] == [2.0, 2.0, 2.0] and pos["max"] == [3.0, 3.0, 2.0]
    for view in gltf["bufferViews"]:
        assert view["byteOffset"] % 4 == 0
        assert view["byteOffset"] + view["byteLength"] <= len(blob)


def test_base_color_is_converted_to_linear():
    """sRGB written as-is is the washed-out model bug."""
    gltf, _ = _parse(build_glb([_triangle(color=(0.5, 0.0, 1.0, 1.0))]))
    base = gltf["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"]
    assert base[0] == pytest.approx(0.2140, abs=1e-3)
    assert base[1] == 0.0 and base[2] == pytest.approx(1.0)
    assert srgb_to_linear(0.04) == pytest.approx(0.04 / 12.92)


def test_transparency_sets_blend_mode():
    gltf, _ = _parse(build_glb([_triangle(color=(1, 0, 0, 0.4)), _triangle()]))
    assert gltf["materials"][0]["alphaMode"] == "BLEND"
    assert gltf["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"][
        3
    ] == pytest.approx(0.4)
    assert "alphaMode" not in gltf["materials"][1]


def test_vertex_colors_are_linear_floats():
    tri = _triangle(color=(1, 1, 1, 1))
    tri.vertex_colors = np.array(
        [[255, 0, 0, 255], [0, 128, 0, 255], [0, 0, 255, 100]], np.uint8
    )
    gltf, blob = _parse(build_glb([tri]))
    acc = gltf["accessors"][gltf["meshes"][0]["primitives"][0]["attributes"]["COLOR_0"]]
    assert acc["componentType"] == 5126 and acc["type"] == "VEC4"
    view = gltf["bufferViews"][acc["bufferView"]]
    cols = np.frombuffer(
        blob[view["byteOffset"] : view["byteOffset"] + view["byteLength"]], np.float32
    )
    cols = cols.reshape(-1, 4)
    assert cols[1, 1] == pytest.approx(srgb_to_linear(128 / 255), abs=1e-5)
    assert cols[2, 3] == pytest.approx(100 / 255, abs=1e-5)
    assert gltf["materials"][0]["alphaMode"] == "BLEND"


def test_zero_normals_do_not_produce_nan():
    tri = _triangle()
    tri.normals = np.zeros((3, 3))
    gltf, blob = _parse(build_glb([tri]))
    acc = gltf["accessors"][gltf["meshes"][0]["primitives"][0]["attributes"]["NORMAL"]]
    view = gltf["bufferViews"][acc["bufferView"]]
    nrm = np.frombuffer(
        blob[view["byteOffset"] : view["byteOffset"] + view["byteLength"]], np.float32
    )
    assert np.isfinite(nrm).all()


def test_empty_scene_is_rejected():
    empty = Primitive("e", np.zeros((0, 3)), np.zeros((0, 3)), np.zeros((0, 3), int))
    with pytest.raises(ValueError):
        build_glb([empty])


def test_non_finite_positions_are_rejected_instead_of_writing_invalid_json():
    tri = _triangle()
    tri.positions = tri.positions.copy()
    tri.positions[0, 0] = np.nan
    with pytest.raises(ValueError, match="Non-finite"):
        build_glb([tri])


def test_perspective_camera_node_looks_from_its_position():
    cam = ViewCamera(
        position=(0.0, 0.5, 12.0),
        parallel=False,
        aspect=1.5,
        yfov_deg=30.0,
        znear=8.0,
        zfar=16.0,
    )
    gltf, _ = _parse(build_glb([_triangle()], camera=cam))
    assert gltf["scenes"][0]["nodes"] == [0, 1]
    node = gltf["nodes"][1]
    assert node["camera"] == 0 and node["translation"] == [0.0, 0.5, 12.0]
    persp = gltf["cameras"][0]["perspective"]
    assert gltf["cameras"][0]["type"] == "perspective"
    assert persp["yfov"] == pytest.approx(math.radians(30.0))
    assert persp["aspectRatio"] == 1.5 and 0 < persp["znear"] < persp["zfar"]


def test_parallel_camera_is_orthographic_with_the_view_height():
    cam = ViewCamera(
        position=(0, 0, 10), parallel=True, aspect=2.0, ymag=5.0, znear=0.0, zfar=20.0
    )
    gltf, _ = _parse(build_glb([_triangle()], camera=cam))
    ortho = gltf["cameras"][0]["orthographic"]
    assert ortho == {"xmag": 10.0, "ymag": 5.0, "znear": 0.0, "zfar": 20.0}


def test_no_camera_means_a_single_node():
    gltf, _ = _parse(build_glb([_triangle()]))
    assert "cameras" not in gltf and gltf["scenes"][0]["nodes"] == [0]


def test_non_finite_camera_is_rejected():
    cam = ViewCamera(position=(0, float("nan"), 1), parallel=True)
    with pytest.raises(ValueError, match="camera"):
        build_glb([_triangle()], camera=cam)


def test_gltf_file_embeds_the_same_buffer_as_the_glb():
    cam = ViewCamera(position=(0, 0, 10), parallel=True)
    tris = [_triangle(), _triangle(color=(0, 1, 0, 0.5), offset=1.0)]
    glb_json, glb_blob = _parse(build_glb(tris, camera=cam))
    gltf = json.loads(build_gltf(tris, camera=cam))
    prefix = "data:application/octet-stream;base64,"
    uri = gltf["buffers"][0].pop("uri")
    assert uri.startswith(prefix)
    assert base64.b64decode(uri[len(prefix) :]) == glb_blob
    assert gltf == glb_json
