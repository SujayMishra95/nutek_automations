from __future__ import annotations

import json
import os
import re
import socket
import sys
import tempfile
import webbrowser
from pathlib import Path
from threading import Timer

import ezdxf
import matplotlib
matplotlib.use("Agg")
import matplotlib.backends.backend_pdf  # noqa: F401  (makes PyInstaller bundle the PDF backend)
import matplotlib.pyplot as plt
from ezdxf import bbox
from ezdxf.tools.text import estimate_mtext_extents
from ezdxf.addons.drawing import Frontend, RenderContext
from ezdxf.addons.drawing.config import (
    BackgroundPolicy,
    ColorPolicy,
    Configuration,
    HatchPolicy,
    LineweightPolicy,
)
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
from flask import Flask, jsonify, request, send_file


APP_NAME = "Nu-Teck Drawing Generator"
if getattr(sys, "frozen", False):
    BUNDLE_DIR = Path(sys._MEIPASS)
    APPLICATION_DIR = Path(sys.executable).resolve().parent
else:
    BUNDLE_DIR = Path(__file__).resolve().parent
    APPLICATION_DIR = BUNDLE_DIR

TEMPLATE_DIR = APPLICATION_DIR / "master_data"
if getattr(sys, "frozen", False) and not TEMPLATE_DIR.exists():
    TEMPLATE_DIR = BUNDLE_DIR / "master_data"
CONFIG_DIR = APPLICATION_DIR / "template_configs"
if getattr(sys, "frozen", False) and not CONFIG_DIR.exists():
    CONFIG_DIR = BUNDLE_DIR / "template_configs"
if getattr(sys, "frozen", False):
    # Next to the EXE may be read-only or synced by OneDrive, so use a per-user folder.
    OUTPUT_DIR = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "NuTeckDrawingGenerator" / "generated"
else:
    OUTPUT_DIR = APPLICATION_DIR / "generated"

SUPPORTED_TEMPLATE_EXTENSIONS = {".dxf"}

DEFAULT_FIELDS = [
    {"key": "project_code", "label": "Project Code", "type": "text", "default": "KPSFL-KN-24-25-26", "prefix": "PROJECT CODE:-"},
    {"key": "project_name", "label": "Project Name", "type": "text", "default": "SUGAR PLANT OF 2500 TCD.", "prefix": "PROJECT NAME:-"},
    {"key": "customer_name", "label": "Customer Name", "type": "text", "default": "SAISIDHA ENGG. INDUSTRIES. LTD.", "prefix": "CUSTOMER NAME:-"},
    {"key": "application", "label": "Application", "type": "text", "default": "CANE CHOPPER I/P.", "prefix": "APPLICATION:-"},
    {"key": "model", "label": "Model / Coupling", "type": "text", "default": "GC-105"},
    {"key": "date", "label": "Drawing Date", "type": "text", "default": "18.12.2026"},
    {"key": "revision", "label": "Revision", "type": "text", "default": "R-00"},
    {"key": "scale", "label": "Scale", "type": "text", "default": "1:1"},
    {"key": "material", "label": "Material", "type": "text", "default": "AS PER TABLE"},
    {"key": "finished_weight", "label": "Finished Weight", "type": "text", "default": ""},
    {"key": "max_speed", "label": "Maximum Speed (RPM)", "type": "text", "default": ""},
    {"key": "torque", "label": "Torque (Nm)", "type": "text", "default": ""},
    {"key": "power", "label": "Power (kW)", "type": "text", "default": ""},
]

app = Flask(
    __name__,
    static_folder=str(BUNDLE_DIR / "static") if getattr(sys, "frozen", False) else "static",
)
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024


def template_catalog() -> list[dict]:
    templates = []
    if not TEMPLATE_DIR.exists():
        return templates

    for path in sorted(TEMPLATE_DIR.iterdir(), key=lambda item: item.name.lower()):
        if path.is_file() and path.suffix.lower() in SUPPORTED_TEMPLATE_EXTENSIONS:
            templates.append({
                "id": path.stem,
                "name": path.stem,
                "filename": path.name,
                "format": path.suffix.upper().lstrip("."),
            })
    return templates


def find_template(template_id: str) -> Path | None:
    for template in template_catalog():
        if template["id"] == template_id:
            return TEMPLATE_DIR / template["filename"]
    return None


def load_template_config(template_id: str) -> dict:
    config_path = CONFIG_DIR / f"{template_id}.json"
    if config_path.exists():
        try:
            with config_path.open("r", encoding="utf-8") as handle:
                config = json.load(handle)
            if isinstance(config, dict):
                return config
        except (json.JSONDecodeError, OSError):
            pass

    return {
        "name": template_id,
        "fields": DEFAULT_FIELDS,
        "replacements": {},
    }


def entity_text(entity) -> str:
    if hasattr(entity.dxf, "text"):
        return str(entity.dxf.text)
    return ""


def set_entity_text(entity, text: str) -> None:
    if hasattr(entity.dxf, "text"):
        entity.dxf.text = text


def strip_dxf_formatting(text: str) -> str:
    return re.sub(r"\\[A-Za-z][^;]*;", "", text).replace(r"\P", " ")


def replace_prefix_text(text: str, prefix: str, value: str) -> str:
    if not value:
        return text

    plain = strip_dxf_formatting(text).strip()
    prefix_plain = prefix.strip()
    if plain.upper().startswith(prefix_plain.upper()):
        remainder = plain[len(prefix_plain):].strip()
        return text.replace(remainder, value, 1) if remainder and remainder in text else f"{prefix} {value}"

    if plain.upper() == prefix_plain.upper():
        return f"{prefix} {value}"

    return text


def replace_exact_text(text: str, value: str) -> str:
    return value


PAGE_LONG_SIDE_INCHES = 16.535  # A3 long side (420 mm)
TEXT_LIKE_ENTITIES = {"TEXT", "MTEXT", "DIMENSION", "LEADER", "HATCH"}


def drawing_frame(modelspace) -> tuple[float, float, float, float]:
    # Text extents are only estimates, so the sheet border is sized from geometry.
    geometry = [entity for entity in modelspace if entity.dxftype() not in TEXT_LIKE_ENTITIES]
    extents = bbox.extents(geometry)
    if not extents.has_data:
        extents = bbox.extents(modelspace)
    return extents.extmin.x, extents.extmin.y, extents.extmax.x, extents.extmax.y


def prevent_mtext_wrapping(modelspace) -> None:
    # Multiline text without a fixed width is meant to stay on one line, but the
    # renderer sizes its box from a default font. Our substitute font for the
    # template's SHX fonts is wider, so the last word wraps and collides with borders.
    for mtext in modelspace.query("MTEXT"):
        if mtext.has_columns or mtext.dxf.get("width", 0.0) > 1e-6:
            continue
        estimated_width, _ = estimate_mtext_extents(mtext)
        mtext.dxf.width = max(estimated_width * 4, mtext.dxf.char_height * 20)
        attachment = mtext.dxf.attachment_point
        if attachment in (2, 5, 8):
            mtext.text = r"\pxqc;" + mtext.text
        elif attachment in (3, 6, 9):
            mtext.text = r"\pxqr;" + mtext.text


def export_pdf(document, destination: Path) -> None:
    modelspace = document.modelspace()
    prevent_mtext_wrapping(modelspace)
    x_min, y_min, x_max, y_max = drawing_frame(modelspace)
    width = max(x_max - x_min, 1.0)
    height = max(y_max - y_min, 1.0)

    scale = PAGE_LONG_SIDE_INCHES / max(width, height)
    figure = plt.figure(figsize=(width * scale, height * scale), dpi=100)
    figure.patch.set_facecolor("white")
    axis = figure.add_axes([0, 0, 1, 1])
    axis.set_axis_off()

    # AutoCAD colour 7 is white on a dark screen; print it black on white paper.
    config = Configuration(
        background_policy=BackgroundPolicy.WHITE,
        color_policy=ColorPolicy.BLACK,
        lineweight_policy=LineweightPolicy.ABSOLUTE,
        hatch_policy=HatchPolicy.SHOW_APPROXIMATE_PATTERN,
        min_lineweight=0.18,
    )
    backend = MatplotlibBackend(axis, adjust_figure=False)
    Frontend(RenderContext(document), backend, config=config).draw_layout(modelspace, finalize=True)
    axis.set_xlim(x_min, x_max)
    axis.set_ylim(y_min, y_max)
    axis.set_aspect("equal", adjustable="box")

    try:
        figure.savefig(destination, format="pdf", facecolor="white")
    finally:
        plt.close(figure)


def generate_modified_document(source: Path, fields: dict, replacements: dict) -> tuple[ezdxf.document.Drawing, int]:
    document = ezdxf.readfile(str(source))
    modelspace = document.modelspace()
    changed = 0

    for entity in modelspace.query("TEXT MTEXT"):
        original = entity_text(entity)
        plain = strip_dxf_formatting(original).strip()
        replacement = None

        for old_value, new_value in replacements.items():
            if plain == old_value or plain.startswith(old_value):
                replacement = new_value
                break

        if replacement is None:
            for field in DEFAULT_FIELDS:
                key = field["key"]
                value = str(fields.get(key, "")).strip()
                if not value:
                    continue

                prefix = field.get("prefix")
                if prefix and plain.upper().startswith(prefix.upper()):
                    replacement = replace_prefix_text(original, prefix, value)
                    break

                if plain.upper() == str(field.get("default", "")).upper():
                    replacement = replace_exact_text(original, value)
                    break

        if replacement is not None and replacement != original:
            set_entity_text(entity, replacement)
            changed += 1

    return document, changed


def available_destination(path: Path) -> Path:
    # A previous file may be open in a viewer or locked by a sync client;
    # fall back to a numbered name instead of failing.
    candidate = path
    counter = 1
    while True:
        try:
            if candidate.exists():
                candidate.unlink()
            return candidate
        except OSError:
            counter += 1
            candidate = path.with_name(f"{path.stem} ({counter}){path.suffix}")


@app.get("/api/templates")
def api_templates():
    return jsonify(template_catalog())


@app.get("/api/templates/<template_id>")
def api_template(template_id: str):
    template_path = find_template(template_id)
    if template_path is None:
        return jsonify({"error": "Template not found"}), 404

    config = load_template_config(template_id)
    fields = config.get("fields", DEFAULT_FIELDS)
    return jsonify({
        "id": template_id,
        "name": config.get("name", template_id),
        "filename": template_path.name,
        "fields": fields,
    })


@app.post("/api/generate")
def api_generate():
    payload = request.get_json(silent=True) or {}
    template_id = str(payload.get("template_id", "")).strip()
    fields = payload.get("fields", {})
    output_name = str(payload.get("output_name", "")).strip()
    output_format = str(payload.get("output_format", "pdf")).strip().lower()

    source = find_template(template_id)
    if source is None:
        return jsonify({"error": "Select a valid template"}), 400
    if not isinstance(fields, dict):
        return jsonify({"error": "Invalid field values"}), 400

    safe_name = re.sub(r'[<>:"/\\|?*\x00-\x1F]', "-", output_name).strip(" .")
    if not safe_name:
        safe_name = f"{template_id}-generated"
    output_extension = ".pdf" if output_format == "pdf" else ".dxf"
    if not safe_name.lower().endswith(output_extension):
        for existing_extension in (".dxf", ".pdf"):
            if safe_name.lower().endswith(existing_extension):
                safe_name = safe_name[:-len(existing_extension)]
                break
        safe_name += output_extension

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    destination = available_destination(OUTPUT_DIR / safe_name)
    config = load_template_config(template_id)
    replacements = config.get("replacements", {})
    if not isinstance(replacements, dict):
        replacements = {}

    try:
        document, changed = generate_modified_document(source, fields, replacements)
        if output_format == "pdf":
            export_pdf(document, destination)
        else:
            document.saveas(destination)
    except Exception as exc:
        return jsonify({"error": f"Could not generate the drawing: {exc}"}), 500

    return jsonify({
        "download_url": f"/api/download/{destination.name}",
        "filename": destination.name,
        "changed_entities": changed,
    })


@app.get("/api/download/<path:filename>")
def api_download(filename: str):
    if Path(filename).name != filename:
        return jsonify({"error": "Invalid filename"}), 400

    destination = OUTPUT_DIR / filename
    if not destination.is_file():
        return jsonify({"error": "Generated file not found"}), 404
    return send_file(destination, as_attachment=True, download_name=filename)


@app.get("/")
def index():
    return app.send_static_file("index.html")


def find_available_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main() -> None:
    port = find_available_port()
    Timer(0.8, lambda: webbrowser.open(f"http://127.0.0.1:{port}/")).start()
    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
