#!/usr/bin/env python3
"""Download a fixed ordered set of HSK1 PDFs and make a compact text bundle.

This script is intended for a short-lived GitHub Actions runner authenticated with
Google Workload Identity Federation. It never prints Drive IDs, filenames or text.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import zipfile
from pathlib import Path
from typing import Iterable

import fitz
import google.auth
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.readonly"
MAX_PDF_BYTES = 100 * 1024 * 1024
MAX_BUNDLE_BYTES = 8 * 1024 * 1024
EXPECTED_SOURCES = ("textbook", "workbook", "handwriting")
ID_RE = re.compile(r"^[A-Za-z0-9_-]{10,200}$")


def parse_ids(raw: str) -> list[str]:
    try:
        ids = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("HSK1_SOURCE_FILES_JSON must be a JSON array of three Drive file IDs.") from exc
    if not isinstance(ids, list) or len(ids) != len(EXPECTED_SOURCES):
        raise ValueError("Exactly three ordered source file IDs are required.")
    if any(not isinstance(item, str) or not ID_RE.fullmatch(item) for item in ids):
        raise ValueError("A source ID is malformed.")
    if len(set(ids)) != len(ids):
        raise ValueError("Source file IDs must be unique.")
    return ids


def download_pdf(service, file_id: str, destination: Path) -> dict:
    """Download a PDF privately to runner scratch; don't disclose metadata."""
    try:
        meta = service.files().get(
            fileId=file_id,
            fields="mimeType,size,capabilities(canDownload)",
            supportsAllDrives=True,
        ).execute()
        if meta.get("mimeType") != "application/pdf" or not meta.get("capabilities", {}).get("canDownload", False):
            raise ValueError("A configured source is not a downloadable PDF.")
        size = int(meta.get("size", "0"))
        if size <= 0 or size > MAX_PDF_BYTES:
            raise ValueError("A configured PDF has an unsupported file size.")
        request = service.files().get_media(fileId=file_id, supportsAllDrives=True)
        with destination.open("wb") as stream:
            downloader = MediaIoBaseDownload(stream, request, chunksize=1024 * 1024)
            done = False
            while not done:
                _, done = downloader.next_chunk()
        if destination.stat().st_size != size:
            raise ValueError("A downloaded PDF did not match its advertised size.")
        with destination.open("rb") as stream:
            signature = stream.read(5)
        if signature != b"%PDF-":
            raise ValueError("A configured source did not contain a PDF document.")
        return {"bytes": size}
    except ValueError:
        raise
    except Exception as exc:  # don't leak HTTP URLs, Drive IDs, names, or response bodies
        raise RuntimeError("Drive download failed; check WIF, Drive API access, folder sharing and configured IDs.") from None


def extract_text(pdf_path: Path) -> tuple[str, list[int], int]:
    pages_without_text: list[int] = []
    blocks: list[str] = []
    try:
        with fitz.open(pdf_path) as pdf:
            page_count = pdf.page_count
            for page_number, page in enumerate(pdf, start=1):
                text = page.get_text("text").strip()
                if not text:
                    pages_without_text.append(page_number)
                blocks.append(f"--- Page {page_number} ---\n{text}" if text else f"--- Page {page_number}: no selectable text ---")
    except Exception:
        raise ValueError("A PDF could not be parsed; no OCR is performed.") from None
    return "\n\n".join(blocks) + "\n", pages_without_text, page_count


def make_bundle(pdf_paths: Iterable[Path], output_zip: Path) -> dict:
    """Build and validate a ZIP with ordered text and page-level extraction manifest."""
    paths = list(pdf_paths)
    if len(paths) != len(EXPECTED_SOURCES):
        raise ValueError("Exactly three source PDFs are required.")
    manifest = {"format_version": 1, "ocr_performed": False, "sources": []}
    output_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for index, (role, path) in enumerate(zip(EXPECTED_SOURCES, paths), start=1):
            text, missing_pages, page_count = extract_text(path)
            archive.writestr(f"{index:02d}_{role}.txt", text)
            manifest["sources"].append({
                "order": index,
                "source": role,
                "pages_total": page_count,
                "pages_without_selectable_text": missing_pages,
            })
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    size = output_zip.stat().st_size
    if size > MAX_BUNDLE_BYTES:
        output_zip.unlink(missing_ok=True)
        raise ValueError("Compressed text bundle exceeds the 8 MiB safety limit.")
    # Validate archive integrity before allowing encryption/upload.
    with zipfile.ZipFile(output_zip) as archive:
        if archive.testzip() is not None:
            output_zip.unlink(missing_ok=True)
            raise ValueError("Text bundle integrity check failed.")
    return {"bundle_bytes": size, "source_count": len(manifest["sources"]), "manifest": manifest}


def run_from_drive(raw_ids: str, output_zip: Path) -> dict:
    ids = parse_ids(raw_ids)
    try:
        credentials, _ = google.auth.default(scopes=[DRIVE_SCOPE])
        service = build("drive", "v3", credentials=credentials, cache_discovery=False)
    except Exception:
        raise RuntimeError("Google authentication setup failed; check GitHub OIDC and Workload Identity Federation.") from None
    with tempfile.TemporaryDirectory(prefix="hsk1-ingest-") as temp_dir:
        root = Path(temp_dir)
        pdf_paths = []
        for index, file_id in enumerate(ids, start=1):
            path = root / f"source_{index}.pdf"
            download_pdf(service, file_id, path)
            pdf_paths.append(path)
        return make_bundle(pdf_paths, output_zip)


def main() -> int:
    raw_ids = os.environ.get("HSK1_SOURCE_FILES_JSON", "")
    output = Path(os.environ.get("BUNDLE_PATH", "out/hsk1-text-bundle.zip"))
    if not raw_ids:
        raise SystemExit("Required GitHub Actions secret is missing; see README setup.")
    try:
        result = run_from_drive(raw_ids, output)
    except (ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from None
    # Print only harmless aggregate metadata; never names, IDs or extracted text.
    print(f"Built and verified encrypted-input bundle: {result['source_count']} PDFs, {result['bundle_bytes']} bytes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
