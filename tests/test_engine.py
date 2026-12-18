import pytest

from stitchspec.tool import run_tool

BASE = {
    "XS": (86, 66, 42, 20, 30, 16.5, 8.0, 2.2), "S": (92, 68, 44, 21.5, 32, 17.5, 8.5, 2.5),
    "M": (100, 71, 46, 23, 34.5, 18.5, 9.0, 2.5), "L": (108, 74, 48.5, 24.5, 37, 19.5, 9.5, 2.8),
    "XL": (116, 76, 51, 25.5, 39.5, 20.5, 10.0, 3.0), "XXL": (124, 78, 53.5, 26.5, 42, 21.5, 10.5, 3.0),
}
KEYS = ["chest_circumference", "body_length_hps", "shoulder_width", "sleeve_length", "bicep_circumference",
        "neck_width", "neck_drop_front", "neck_drop_back"]


def args(size="M", **kw):
    d = dict(zip(KEYS, BASE[size]), size_label=size, fit="regular", fabric_type="stretch_knit",
             fabric_stretch_percent=30, export_formats=["svg_preview", "pdf_a4_tiled", "dxf"])
    d.update(kw)
    return d


@pytest.mark.parametrize("size", BASE)
def test_every_baseline_size_builds_all_formats(size):
    s, f = run_tool(args(size))
    assert s["status"] == "success", s
    assert f["svg"].startswith("<svg") and f["pdf"].startswith(b"%PDF") and b"SECTION" in f["dxf"]
    assert [p["name"] for p in s["pieces"]] == ["Front Bodice", "Back Bodice", "Sleeve", "Neckband"]


@pytest.mark.parametrize("fit,extra", [("oversized", dict(chest_circumference=110, shoulder_width=50, body_length_hps=74, sleeve_length=25)),
                                       ("slim", dict(chest_circumference=97))])
def test_fits(fit, extra):
    s, _ = run_tool(args(fit=fit, **extra))
    assert s["status"] == "success", s


def test_out_of_range_is_rejected():
    s, f = run_tool(args(chest_circumference=300))
    assert s["status"] == "error" and not f


def test_slim_needs_stretch():
    s, _ = run_tool(args(fit="slim", fabric_stretch_percent=5))
    assert s["status"] == "error"


def test_rigid_fabric_warns_about_small_neck():
    s, _ = run_tool(args(fabric_type="low_stretch", fabric_stretch_percent=3))
    assert s["status"] == "success" and any("Neck opening" in w for w in s["warnings"])
