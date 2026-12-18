"""The `generate_tshirt_pattern` tool: JSON schema for Claude + the function that runs it."""
from __future__ import annotations

from .engine import build, layout, validate
from .export import to_dxf, to_pdf, to_svg

_num = lambda d: {"type": "number", "description": d}

TOOL = {
    "name": "generate_tshirt_pattern",
    "description": (
        "Generate a parametric crewneck T-shirt pattern (front bodice, back bodice, sleeve, neckband). "
        "Call ONLY after the user has confirmed the measurements (or gave all exact values and asked to generate). "
        "All lengths are in centimetres. The engine validates ranges and returns errors you must relay to the user."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "size_label": {"type": "string", "description": "XS, S, M, L, XL, XXL or 'custom'"},
            "fit": {"type": "string", "enum": ["slim", "regular", "oversized"]},
            "fabric_type": {"type": "string", "enum": ["stretch_knit", "low_stretch"]},
            "fabric_stretch_percent": _num("Fabric stretch %, 0-100. Rigid cotton 0-5, jersey 25-40."),
            "chest_circumference": _num("Finished garment chest, cm (60-160)"),
            "body_length_hps": _num("High point shoulder to hem, cm (45-95)"),
            "shoulder_width": _num("Shoulder point to shoulder point, cm (32-62)"),
            "sleeve_length": _num("Shoulder point to sleeve hem, cm (12-70)"),
            "bicep_circumference": _num("Sleeve circumference at underarm, cm (20-65)"),
            "neck_width": _num("Neck opening width, cm (13-26)"),
            "neck_drop_front": _num("Front neck drop, cm (5-18)"),
            "neck_drop_back": _num("Back neck drop, cm (1.5-5)"),
            "seam_allowance_cm": _num("Seam allowance, cm (0.5-2.5). Default 1.0"),
            "hem_allowance_cm": _num("Hem allowance, cm (1.5-4.5). Default 2.5"),
            "neckband_width_cm": _num("Finished neckband width, cm (1-4). Default 2.0"),
            "export_formats": {"type": "array", "items": {"type": "string", "enum": ["svg_preview", "pdf_a4_tiled", "dxf"]}},
        },
        "required": ["fit", "fabric_type", "fabric_stretch_percent", "chest_circumference", "body_length_hps",
                     "shoulder_width", "sleeve_length", "bicep_circumference", "neck_width",
                     "neck_drop_front", "neck_drop_back", "export_formats"],
    },
}


def run_tool(args: dict) -> tuple[dict, dict]:
    """Returns (summary for Claude, files for the UI). Files never go back to the model."""
    c, errors, warns = validate(args)
    if errors:
        return {"status": "error", "errors": errors}, {}
    pieces, derived, errors, more = build(c)
    warns += more
    if errors:
        return {"status": "error", "errors": errors}, {}

    placed, W, H = layout(pieces)
    formats = list(dict.fromkeys(["svg_preview", *args.get("export_formats", [])]))
    meta = {
        "title": f"Crewneck T-shirt | size {c['size_label']} | {c['fit']} fit | {c['fabric_type']} {c['stretch']:g}% stretch",
        "allowances": f"Seam allowance {c['seam_allowance_cm']:g} cm  |  hem allowance {c['hem_allowance_cm']:g} cm  |  neckband {c['neckband_width_cm']:g} cm finished",
    }
    files = {"svg": to_svg(placed, W, H, meta["title"] + "  |  " + meta["allowances"])}
    summary = {"status": "success", "formats_generated": formats, "warnings": warns, "derived": derived,
               "pieces": [{"name": p.name, "quantity": p.qty} for p in pieces],
               "sheet_cm": [round(W), round(H)]}
    if "pdf_a4_tiled" in formats:
        files["pdf"], summary["pdf_pages"] = to_pdf(placed, W, H, meta)
    if "dxf" in formats:
        files["dxf"] = to_dxf(placed, H)
    return summary, files
