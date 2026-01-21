from __future__ import annotations

from datetime import datetime
from pathlib import Path
import json
import uuid

from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory, abort
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
METADATA_FILE = UPLOAD_DIR / "files.json"

app = Flask(__name__)
app.config["SECRET_KEY"] = "change-me"


def ensure_storage() -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    if not METADATA_FILE.exists():
        METADATA_FILE.write_text("[]", encoding="utf-8")


def load_metadata() -> list[dict]:
    ensure_storage()
    try:
        return json.loads(METADATA_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def save_metadata(items: list[dict]) -> None:
    METADATA_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def format_bytes(value: int) -> str:
    thresholds = [
        (1024 ** 4, "ТБ"),
        (1024 ** 3, "ГБ"),
        (1024 ** 2, "МБ"),
        (1024, "КБ"),
    ]
    for factor, suffix in thresholds:
        if value >= factor:
            return f"{value / factor:.2f} {suffix}"
    return f"{value} Б"


@app.context_processor
def inject_helpers():
    return {"format_bytes": format_bytes}


@app.route("/")
def index():
    items = load_metadata()
    return render_template("index.html", files=items)


@app.route("/upload", methods=["POST"])
def upload_file():
    if "file" not in request.files:
        flash("Выберите файл для загрузки.")
        return redirect(url_for("index"))

    file = request.files["file"]
    if file.filename == "":
        flash("Выберите файл для загрузки.")
        return redirect(url_for("index"))

    ensure_storage()
    original_name = secure_filename(file.filename)
    file_id = uuid.uuid4().hex
    saved_name = f"{file_id}-{original_name}"
    destination = UPLOAD_DIR / saved_name

    file.save(destination)

    size_bytes = destination.stat().st_size
    metadata = load_metadata()
    metadata.insert(
        0,
        {
            "id": file_id,
            "original_name": original_name,
            "stored_name": saved_name,
            "size": size_bytes,
            "uploaded_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
        },
    )
    save_metadata(metadata)

    flash("Файл успешно загружен. Скопируйте ссылку и делитесь ею с кем угодно.")
    return redirect(url_for("index"))


@app.route("/download/<file_id>")
def download_file(file_id: str):
    metadata = load_metadata()
    item = next((entry for entry in metadata if entry["id"] == file_id), None)
    if not item:
        abort(404)

    return send_from_directory(
        UPLOAD_DIR,
        item["stored_name"],
        as_attachment=True,
        download_name=item["original_name"],
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
