from pathlib import Path

import ezdxf

import app as app_module


def test_template_catalog_contains_dxf_file():
    templates = app_module.template_catalog()
    assert templates
    assert templates[0]["format"] == "DXF"


def test_generate_endpoint_modifies_copy(tmp_path, monkeypatch):
    source = app_module.template_catalog()[0]
    template_path = app_module.find_template(source["id"])
    assert template_path is not None

    output_dir = tmp_path / "generated"
    monkeypatch.setattr(app_module, "OUTPUT_DIR", output_dir)

    client = app_module.app.test_client()
    response = client.post("/api/generate", json={
        "template_id": source["id"],
        "output_name": "test drawing",
        "output_format": "dxf",
        "fields": {
            "project_code": "TEST-100",
            "project_name": "TEST PROJECT",
            "customer_name": "TEST CUSTOMER",
            "application": "TEST APPLICATION",
            "model": "TEST-MODEL",
            "date": "31.12.2026",
            "revision": "R-01",
            "scale": "1:1",
            "material": "TEST MATERIAL",
            "finished_weight": "",
            "max_speed": "",
            "torque": "",
            "power": "",
        },
    })

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["filename"] == "test drawing.dxf"
    assert Path(payload["filename"]).suffix == ".dxf"

    generated = output_dir / payload["filename"]
    assert generated.is_file()

    document = ezdxf.readfile(str(generated))
    texts = [
        str(entity.dxf.text)
        for entity in document.modelspace()
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and hasattr(entity.dxf, "text")
    ]
    assert any("TEST-100" in text for text in texts)


def test_available_destination_avoids_locked_file(tmp_path, monkeypatch):
    locked = tmp_path / "drawing.pdf"
    locked.write_bytes(b"%PDF")
    original_unlink = Path.unlink

    def fake_unlink(self, *args, **kwargs):
        if self == locked:
            raise PermissionError(13, "Permission denied")
        return original_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fake_unlink)

    assert app_module.available_destination(locked) == tmp_path / "drawing (2).pdf"
    assert app_module.available_destination(tmp_path / "other.pdf") == tmp_path / "other.pdf"


def test_generate_endpoint_creates_pdf(tmp_path, monkeypatch):
    source = app_module.template_catalog()[0]
    output_dir = tmp_path / "generated"
    monkeypatch.setattr(app_module, "OUTPUT_DIR", output_dir)

    client = app_module.app.test_client()
    response = client.post("/api/generate", json={
        "template_id": source["id"],
        "output_name": "test pdf",
        "output_format": "pdf",
        "fields": {
            "project_code": "TEST-PDF",
            "project_name": "PDF PROJECT",
            "customer_name": "PDF CUSTOMER",
            "application": "PDF APPLICATION",
            "model": "PDF-MODEL",
            "date": "31.12.2026",
            "revision": "R-01",
            "scale": "1:1",
            "material": "TEST MATERIAL",
        },
    })

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["filename"] == "test pdf.pdf"

    generated = output_dir / payload["filename"]
    assert generated.is_file()
    assert generated.read_bytes().startswith(b"%PDF")
