from __future__ import annotations

import argparse
import atexit
import base64
import collections
import contextlib
import hmac
import io
import json
import math
import os
import re
import secrets
import socket
import sys
import threading
import tempfile
import time
import traceback
import urllib.parse
import webbrowser
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pymupdf

BASE_DIR = Path(__file__).resolve().parent
INDEX_PATH = BASE_DIR / "index.html"

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
PORT_FALLBACK_ATTEMPTS = 10

ALLOWED_DPIS = {150, 300, 600, 1200}
ALLOWED_IMAGE_FORMATS = {"png", "jpeg"}
MAX_UPLOAD_BYTES = 100 * 1024 * 1024     # 100 MB per uploaded PDF
MAX_JSON_BYTES = 2 * 1024 * 1024         # 2 MB per JSON control request
MAX_SESSION_BYTES = 500 * 1024 * 1024    # 500 MB cached PDFs per session (incl. pending)
MAX_PENDING_FILES = 20                   # Bounded pending encrypted uploads
PENDING_TTL_SECONDS = 600                # 10 min expiration for pending uploads
MAX_PIXELS = 100_000_000                 # Guard against poster-size OOM at high DPI
MAX_PASSWORD_BYTES = 127                 # PDF AES-256 (R5/R6) max password length
DEFAULT_THUMB_MAX_DIM = 360
DEFAULT_PREVIEW_MAX_DIM = 1600
MIN_IMAGE_DIM = 64
MAX_IMAGE_DIM = 2000
THUMB_CACHE_MAX_ENTRIES = 200
THUMB_CACHE_MAX_BYTES = 64 * 1024 * 1024
DEFAULT_BLANK_WIDTH_PT = 612.0           # US Letter width (8.5 in)
DEFAULT_BLANK_HEIGHT_PT = 792.0          # US Letter height (11 in)
MIN_PAGE_DIM_PT = 36.0                   # 0.5 in
MAX_PAGE_DIM_PT = 14400.0                # 200 in
DEFAULT_JPEG_QUALITY = 88
MAX_EXPORT_JOBS = 10
MAX_ACTIVE_EXPORT_WORKERS = 2
MAX_RASTER_CUMULATIVE_PIXELS = 500_000_000
EXPORT_JOB_TTL_SECONDS = 300             # 5 min retention for finished jobs
MAX_FILENAME_STEM_LEN = 180

WINDOWS_RESERVED_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_INVALID_FILENAME_CHARS_RE = re.compile(r'[<>:"/\\|?*]')

SESSION_TOKEN = secrets.token_urlsafe(32)


def _detect_tobytes_deflate_options() -> tuple[bool, bool]:
    """Check whether installed PyMuPDF supports deflate_images and deflate_fonts."""
    try:
        with pymupdf.open() as probe:
            probe.new_page(width=72, height=72)
            probe.tobytes(deflate=True, deflate_images=True, deflate_fonts=True)
        return True, True
    except TypeError:
        return False, False


SUPPORTS_DEFLATE_IMAGES, SUPPORTS_DEFLATE_FONTS = _detect_tobytes_deflate_options()


class ApiError(Exception):
    """Structured error returned to the browser as JSON."""

    def __init__(self, status: int, code: str, message: str, extra: dict | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.extra = extra or {}


class _ExportCancelled(Exception):
    """Internal control-flow exception raised when an export job is cancelled."""


class FileStore:
    """Thread-safe in-memory cache of uploaded and pending encrypted PDFs."""

    def __init__(self, max_bytes: int, max_pending: int, pending_ttl: float):
        self._lock = threading.Lock()
        self._files: dict[str, dict] = {}
        self._pending: dict[str, dict] = {}
        self._total_bytes = 0
        self._max_bytes = max_bytes
        self._max_pending = max_pending
        self._pending_ttl = pending_ttl

    def _prune_expired_pending_locked(self) -> None:
        now = time.monotonic()
        expired = [
            pid
            for pid, entry in self._pending.items()
            if (now - entry["created_at"]) >= self._pending_ttl
        ]
        for pid in expired:
            removed = self._pending.pop(pid)
            self._total_bytes -= len(removed["bytes"])

    def _ensure_capacity_locked(self, incoming_bytes: int) -> None:
        if self._total_bytes + incoming_bytes > self._max_bytes:
            limit_mb = self._max_bytes // (1024 * 1024)
            raise ApiError(
                413,
                "session_full",
                f"Session cache limit ({limit_mb} MB) reached. Delete files or click Clear All to free memory.",
            )

    def add(
        self,
        name: str,
        data: bytes,
        password: str | None,
        page_count: int,
        meta: dict | None = None,
    ) -> str:
        with self._lock:
            self._prune_expired_pending_locked()
            self._ensure_capacity_locked(len(data))
            file_id = secrets.token_urlsafe(12)
            self._files[file_id] = {
                "name": name,
                "bytes": data,
                "password": password,
                "page_count": page_count,
                "meta": meta or {},
            }
            self._total_bytes += len(data)
            return file_id

    def get(self, file_id: str) -> dict:
        with self._lock:
            entry = self._files.get(file_id)
            if entry is None:
                raise ApiError(
                    404,
                    "file_not_found",
                    "Uploaded file is no longer in session memory. Please re-upload.",
                )
            return entry

    def delete(self, file_id: str) -> bool:
        with self._lock:
            entry = self._files.pop(file_id, None)
            if entry is None:
                return False
            self._total_bytes -= len(entry["bytes"])
            return True

    def add_pending(self, name: str, data: bytes) -> str:
        with self._lock:
            self._prune_expired_pending_locked()
            if len(self._pending) >= self._max_pending:
                raise ApiError(
                    429,
                    "too_many_pending",
                    "Too many locked PDFs waiting for a password. Unlock or cancel one first.",
                )
            self._ensure_capacity_locked(len(data))
            pending_id = secrets.token_urlsafe(12)
            self._pending[pending_id] = {
                "name": name,
                "bytes": data,
                "created_at": time.monotonic(),
            }
            self._total_bytes += len(data)
            return pending_id

    def get_pending(self, pending_id: str) -> dict:
        with self._lock:
            self._prune_expired_pending_locked()
            entry = self._pending.get(pending_id)
            if entry is None:
                raise ApiError(
                    404,
                    "pending_not_found",
                    "Pending locked PDF expired or was discarded. Please re-upload.",
                )
            return entry

    def pop_pending(self, pending_id: str) -> bool:
        with self._lock:
            self._prune_expired_pending_locked()
            entry = self._pending.pop(pending_id, None)
            if entry is None:
                return False
            self._total_bytes -= len(entry["bytes"])
            return True

    def promote_pending(
        self,
        pending_id: str,
        password: str | None,
        page_count: int,
        meta: dict | None = None,
    ) -> str:
        """Atomically move a pending encrypted upload into active files without double-counting bytes."""
        with self._lock:
            self._prune_expired_pending_locked()
            entry = self._pending.pop(pending_id, None)
            if entry is None:
                raise ApiError(
                    404,
                    "pending_not_found",
                    "Pending locked PDF expired or was discarded. Please re-upload.",
                )
            file_id = secrets.token_urlsafe(12)
            self._files[file_id] = {
                "name": entry["name"],
                "bytes": entry["bytes"],
                "password": password,
                "page_count": page_count,
                "meta": meta or {},
            }
            return file_id

    def clear(self) -> None:
        with self._lock:
            self._files.clear()
            self._pending.clear()
            self._total_bytes = 0


class ThumbCache:
    """Thread-safe bounded LRU cache for rendered page thumbnails."""

    def __init__(self, max_entries: int, max_bytes: int):
        self._lock = threading.Lock()
        self._max_entries = max_entries
        self._max_bytes = max_bytes
        self._total_bytes = 0
        self._entries: collections.OrderedDict[tuple[str, int, int, int, str], bytes] = (
            collections.OrderedDict()
        )

    def get(self, key: tuple[str, int, int, int, str]) -> bytes | None:
        with self._lock:
            data = self._entries.get(key)
            if data is not None:
                self._entries.move_to_end(key)
            return data

    def put(self, key: tuple[str, int, int, int, str], data: bytes) -> None:
        with self._lock:
            if len(data) > self._max_bytes:
                return
            if key in self._entries:
                self._total_bytes -= len(self._entries[key])
                self._entries.move_to_end(key)
            self._entries[key] = data
            self._total_bytes += len(data)
            while len(self._entries) > self._max_entries or self._total_bytes > self._max_bytes:
                _, removed = self._entries.popitem(last=False)
                self._total_bytes -= len(removed)

    def delete_file(self, file_id: str) -> None:
        with self._lock:
            to_delete = [key for key in self._entries if key[0] == file_id]
            for key in to_delete:
                removed = self._entries.pop(key, None)
                if removed is not None:
                    self._total_bytes -= len(removed)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._total_bytes = 0


@dataclass
class ExportJob:
    id: str
    filename: str
    total_pages: int
    state: str = "queued"
    current_page: int = 0
    percent: int = 0
    warnings: list[str] = field(default_factory=list)
    output_path: str | None = None
    output_size: int = 0
    error: str = ""
    cancel_event: threading.Event = field(default_factory=threading.Event)
    created_at: float = field(default_factory=time.monotonic)
    finished_at: float | None = None


class ExportJobStore:
    """Thread-safe tracker for non-blocking PDF export jobs."""

    def __init__(self, max_jobs: int, ttl_seconds: float):
        self._lock = threading.Lock()
        self._jobs: dict[str, ExportJob] = {}
        self._max_jobs = max_jobs
        self._ttl_seconds = ttl_seconds
        self._temp_dir = Path(tempfile.gettempdir())
        self._temp_prefix = "pdf-combiner-export-"

    def cleanup_stale_files(self, max_age_seconds: float = 86400) -> None:
        cutoff = time.time() - max_age_seconds
        for path in self._temp_dir.glob(f"{self._temp_prefix}*.pdf"):
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink(missing_ok=True)
            except OSError:
                pass

    def _delete_output_locked(self, job: ExportJob) -> None:
        path = job.output_path
        job.output_path = None
        if path:
            try:
                Path(path).unlink(missing_ok=True)
            except OSError:
                pass

    def _prune_locked(self) -> None:
        now = time.monotonic()
        expired = [
            jid
            for jid, job in self._jobs.items()
            if job.finished_at is not None and (now - job.finished_at) >= self._ttl_seconds
        ]
        for jid in expired:
            job = self._jobs.pop(jid)
            self._delete_output_locked(job)

    def create(self, filename: str, total_pages: int) -> ExportJob:
        with self._lock:
            self._prune_locked()
            if len(self._jobs) >= self._max_jobs:
                raise ApiError(
                    429,
                    "too_many_jobs",
                    "Too many export jobs in progress. Wait for one to finish or cancel it.",
                )
            job_id = secrets.token_urlsafe(12)
            job = ExportJob(id=job_id, filename=filename, total_pages=total_pages)
            self._jobs[job_id] = job
            return job

    def get_status(self, job_id: str) -> dict:
        with self._lock:
            self._prune_locked()
            job = self._jobs.get(job_id)
            if job is None:
                raise ApiError(404, "job_not_found", "Export job was not found or has expired.")
            return {
                "state": job.state,
                "currentPage": job.current_page,
                "totalPages": job.total_pages,
                "percent": job.percent,
                "warnings": list(job.warnings),
                "outputSize": job.output_size,
                "filename": job.filename,
                "error": job.error,
            }

    def update_progress(self, job_id: str, current_page: int, total_pages: int) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job.state not in ("running", "cancelling"):
                return
            job.current_page = current_page
            job.total_pages = total_pages
            job.percent = int(min(100, round((current_page / max(total_pages, 1)) * 100)))

    def mark_running(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job.state != "queued":
                return False
            if job.cancel_event.is_set():
                job.state = "cancelled"
                job.finished_at = time.monotonic()
                return False
            job.state = "running"
            return True

    def finish_success(self, job_id: str, output_path: str, warnings: list[str]) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                try:
                    Path(output_path).unlink(missing_ok=True)
                except OSError:
                    pass
                return
            if job.cancel_event.is_set():
                job.state = "cancelled"
                try:
                    Path(output_path).unlink(missing_ok=True)
                except OSError:
                    pass
                job.output_size = 0
                job.finished_at = time.monotonic()
                return
            job.state = "done"
            job.current_page = job.total_pages
            job.percent = 100
            job.warnings = list(warnings)
            job.output_path = output_path
            job.output_size = Path(output_path).stat().st_size
            job.finished_at = time.monotonic()

    def finish_cancelled(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            job.state = "cancelled"
            self._delete_output_locked(job)
            job.output_size = 0
            job.finished_at = time.monotonic()

    def finish_error(self, job_id: str, message: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            job.state = "error"
            job.error = message
            self._delete_output_locked(job)
            job.output_size = 0
            job.finished_at = time.monotonic()

    def cancel(self, job_id: str) -> str:
        with self._lock:
            self._prune_locked()
            job = self._jobs.get(job_id)
            if job is None:
                raise ApiError(404, "job_not_found", "Export job was not found or has expired.")
            job.cancel_event.set()
            if job.state == "queued":
                job.state = "cancelled"
                job.finished_at = time.monotonic()
                return "cancelled"
            if job.state == "running":
                job.state = "cancelling"
                return "cancelling"
            return job.state

    def take_download(self, job_id: str) -> tuple[str, str, int]:
        with self._lock:
            self._prune_locked()
            job = self._jobs.get(job_id)
            if job is None:
                raise ApiError(404, "job_not_found", "Export job was not found or has expired.")
            if job.state != "done" or job.output_path is None:
                raise ApiError(409, "job_not_ready", f"Export job is not ready to download (state: {job.state}).")
            path = job.output_path
            filename = job.filename
            size = job.output_size
            job.output_path = None
            self._jobs.pop(job_id, None)
            return path, filename, size

    def clear(self) -> None:
        with self._lock:
            for job in self._jobs.values():
                job.cancel_event.set()
                self._delete_output_locked(job)
            self._jobs.clear()


STORE = FileStore(MAX_SESSION_BYTES, MAX_PENDING_FILES, PENDING_TTL_SECONDS)
THUMB_CACHE = ThumbCache(THUMB_CACHE_MAX_ENTRIES, THUMB_CACHE_MAX_BYTES)
EXPORT_JOBS = ExportJobStore(MAX_EXPORT_JOBS, EXPORT_JOB_TTL_SECONDS)
EXPORT_JOBS.cleanup_stale_files()
atexit.register(EXPORT_JOBS.clear)
EXPORT_WORKERS = threading.BoundedSemaphore(MAX_ACTIVE_EXPORT_WORKERS)


def encode_pdf_string(text: str) -> str:
    """Encode a Python string as a PDF string using PyMuPDF when available."""
    if hasattr(pymupdf, "get_pdf_str"):
        return pymupdf.get_pdf_str(text)
    if all(32 <= ord(ch) <= 126 for ch in text):
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        return f"({escaped})"
    return "<FEFF" + text.encode("utf-16-be").hex().upper() + ">"


def sanitize_display_filename(raw_name: str | None, fallback: str = "document.pdf") -> str:
    """Strip paths and control characters from an uploaded filename."""
    cleaned = _CONTROL_CHARS_RE.sub("", (raw_name or "").replace("\\", "/"))
    base = cleaned.rsplit("/", 1)[-1].strip()
    return base or fallback


def sanitize_output_filename(raw_name: str | None, fallback: str = "combined.pdf") -> str:
    """Sanitize a download filename for safe cross-platform saving and Content-Disposition."""
    if not isinstance(raw_name, str):
        return fallback
    # Strip any path components and control / reserved characters.
    name = _CONTROL_CHARS_RE.sub("", raw_name.replace("\\", "/"))
    name = name.rsplit("/", 1)[-1]
    name = _INVALID_FILENAME_CHARS_RE.sub("", name)
    name = name.strip().rstrip(". ")
    if not name:
        return fallback

    # Strip existing .pdf suffix before validating stem & length.
    if name.lower().endswith(".pdf"):
        stem = name[:-4]
    else:
        stem = name
    stem = stem.strip().rstrip(". ")
    if not stem:
        return fallback

    # Windows treats device names with any extension (e.g. CON.pdf, nul.a.pdf) as reserved.
    first_segment = stem.split(".", 1)[0].strip().upper()
    if stem.upper() in WINDOWS_RESERVED_NAMES or first_segment in WINDOWS_RESERVED_NAMES:
        return fallback

    if len(stem) > MAX_FILENAME_STEM_LEN:
        stem = stem[:MAX_FILENAME_STEM_LEN].rstrip(". ")
    if not stem:
        return fallback

    return f"{stem}.pdf"


def build_content_disposition(filename: str) -> str:
    """Build RFC 6266 / RFC 5987 Content-Disposition header with ASCII fallback + UTF-8 form."""
    safe = sanitize_output_filename(filename)
    ascii_chars: list[str] = []
    for ch in safe:
        code = ord(ch)
        if 32 <= code <= 126 and ch not in ('"', "\\", ";"):
            ascii_chars.append(ch)
        else:
            ascii_chars.append("_")
    ascii_fallback = "".join(ascii_chars).strip().rstrip(". ")
    if not ascii_fallback.lower().endswith(".pdf"):
        ascii_fallback = "combined.pdf"
    stem_check = ascii_fallback[:-4].strip().rstrip(". ").split(".", 1)[0].upper()
    if not stem_check or stem_check in WINDOWS_RESERVED_NAMES:
        ascii_fallback = "combined.pdf"
    utf8_encoded = urllib.parse.quote(safe, safe="")
    return f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{utf8_encoded}'


def normalize_rotation(value) -> int:
    try:
        rot = int(value)
    except (TypeError, ValueError) as exc:
        raise ApiError(400, "invalid_rotation", "Rotation must be 0, 90, 180, or 270.") from exc
    rot %= 360
    if rot not in (0, 90, 180, 270):
        raise ApiError(400, "invalid_rotation", "Rotation must be 0, 90, 180, or 270.")
    return rot


def clamp_image_dim(raw_value, default: int) -> int:
    if raw_value is None or raw_value == "":
        return default
    try:
        dim = int(raw_value)
    except (TypeError, ValueError) as exc:
        raise ApiError(400, "invalid_dimension", "maxDim must be an integer.") from exc
    return max(MIN_IMAGE_DIM, min(MAX_IMAGE_DIM, dim))


def parse_image_format(raw_value) -> tuple[str, str]:
    fmt = "png" if raw_value is None else str(raw_value).strip().lower()
    if fmt == "jpg":
        fmt = "jpeg"
    if fmt not in ALLOWED_IMAGE_FORMATS:
        raise ApiError(400, "invalid_format", "Image format must be 'png' or 'jpeg'.")
    mime = "image/jpeg" if fmt == "jpeg" else "image/png"
    return fmt, mime


def open_pdf_entry(entry: dict) -> pymupdf.Document:
    """Open a cached PDF entry and authenticate if it requires a password."""
    doc = pymupdf.open(stream=entry["bytes"], filetype="pdf")
    if doc.needs_pass:
        pw = entry.get("password") or ""
        if not pw or doc.authenticate(pw) == 0:
            doc.close()
            raise ApiError(401, "wrong_password", "Stored password could not open the PDF.")
    return doc


def render_page_image(
    page: pymupdf.Page,
    max_dim: int,
    extra_rotation: int = 0,
    img_format: str = "png",
    jpeg_quality: int = DEFAULT_JPEG_QUALITY,
) -> bytes:
    """Render a PDF page honoring cropbox and rotation, capped to max_dim on the longest side."""
    original_rotation = page.rotation
    if extra_rotation:
        page.set_rotation((original_rotation + extra_rotation) % 360)
    pix = None
    try:
        # page.rect already reflects cropbox + current rotation in PyMuPDF.
        rect = page.rect
        longest = max(rect.width, rect.height, 1.0)
        zoom = min(max(max_dim / longest, 0.05), 4.0)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), annots=True, alpha=False)
        if img_format == "jpeg":
            return pix.tobytes("jpeg", jpg_quality=jpeg_quality)
        return pix.tobytes("png")
    finally:
        pix = None
        if extra_rotation:
            page.set_rotation(original_rotation)


def render_page_png(page: pymupdf.Page, max_dim: int, extra_rotation: int = 0) -> bytes:
    """Convenience wrapper rendering a PDF page to PNG bytes."""
    return render_page_image(page, max_dim, extra_rotation=extra_rotation, img_format="png")


def _parse_xref_id(val: str) -> int | None:
    try:
        return int(val.split()[0])
    except (ValueError, IndexError):
        return None


def _dict_entry_has_key(doc: pymupdf.Document, key_type: str, key_val: str, target_key: str) -> bool:
    if key_type == "xref":
        xref = _parse_xref_id(key_val)
        if xref is None:
            return False
        t, _ = doc.xref_get_key(xref, target_key)
        return t != "null"
    if key_type == "dict":
        return re.search(rf"/{re.escape(target_key)}(?![A-Za-z0-9])", key_val) is not None
    return False


def doc_has_acroform(doc: pymupdf.Document) -> bool:
    cat = doc.pdf_catalog()
    af_type, _ = doc.xref_get_key(cat, "AcroForm")
    return af_type != "null"


def doc_has_xfa(doc: pymupdf.Document) -> bool:
    cat = doc.pdf_catalog()
    af_type, af_val = doc.xref_get_key(cat, "AcroForm")
    return _dict_entry_has_key(doc, af_type, af_val, "XFA")


def doc_has_js(doc: pymupdf.Document) -> bool:
    cat = doc.pdf_catalog()
    names_type, names_val = doc.xref_get_key(cat, "Names")
    if _dict_entry_has_key(doc, names_type, names_val, "JavaScript"):
        return True

    oa_type, oa_val = doc.xref_get_key(cat, "OpenAction")
    if oa_type == "xref":
        oa_xref = _parse_xref_id(oa_val)
        if oa_xref is not None:
            s_type, s_val = doc.xref_get_key(oa_xref, "S")
            js_type, _ = doc.xref_get_key(oa_xref, "JS")
            if (s_type == "name" and s_val == "/JavaScript") or js_type != "null":
                return True
    elif oa_type == "dict":
        if re.search(r"/S\s*/JavaScript(?![A-Za-z0-9])", oa_val) or re.search(r"/JS(?![A-Za-z0-9])", oa_val):
            return True
    return False


def strip_doc_js(doc: pymupdf.Document) -> bool:
    """Remove document-level /Names/JavaScript and JS /OpenAction entries."""
    stripped = False
    cat = doc.pdf_catalog()

    names_type, names_val = doc.xref_get_key(cat, "Names")
    if names_type == "xref":
        names_xref = _parse_xref_id(names_val)
        if names_xref is not None:
            js_type, _ = doc.xref_get_key(names_xref, "JavaScript")
            if js_type != "null":
                doc.xref_set_key(names_xref, "JavaScript", "null")
                stripped = True
    elif names_type == "dict" and re.search(r"/JavaScript(?![A-Za-z0-9])", names_val):
        names_xref = doc.get_new_xref()
        doc.update_object(names_xref, names_val)
        doc.xref_set_key(names_xref, "JavaScript", "null")
        doc.xref_set_key(cat, "Names", f"{names_xref} 0 R")
        stripped = True

    oa_type, oa_val = doc.xref_get_key(cat, "OpenAction")
    oa_is_js = False
    if oa_type == "xref":
        oa_xref = _parse_xref_id(oa_val)
        if oa_xref is not None:
            s_type, s_val = doc.xref_get_key(oa_xref, "S")
            js_type, _ = doc.xref_get_key(oa_xref, "JS")
            oa_is_js = (s_type == "name" and s_val == "/JavaScript") or js_type != "null"
    elif oa_type == "dict":
        oa_is_js = bool(
            re.search(r"/S\s*/JavaScript(?![A-Za-z0-9])", oa_val)
            or re.search(r"/JS(?![A-Za-z0-9])", oa_val)
        )
    if oa_is_js:
        doc.xref_set_key(cat, "OpenAction", "null")
        stripped = True

    return stripped


def strip_page_actions_and_attachments(doc: pymupdf.Document) -> int:
    """Remove page, annotation, widget, and link actions plus file-attachment annotations."""
    removed = 0
    for page in doc:
        for annot in list(page.annots() or ()):
            if annot.type[0] == pymupdf.PDF_ANNOT_FILE_ATTACHMENT:
                page.delete_annot(annot)
                removed += 1
                continue
            xref = annot.xref
            for key in ("A", "AA"):
                kind, value = doc.xref_get_key(xref, key)
                if kind != "null":
                    doc.xref_set_key(xref, key, "null")
                    removed += 1
        links = page.get_links()
        for link in links:
            xref = link.get("xref")
            if xref:
                for key in ("A", "AA"):
                    kind, _ = doc.xref_get_key(xref, key)
                    if kind != "null":
                        doc.xref_set_key(xref, key, "null")
                        removed += 1
        kind, _ = doc.xref_get_key(page.xref, "AA")
        if kind != "null":
            doc.xref_set_key(page.xref, "AA", "null")
            removed += 1
    return removed


def doc_has_metadata(doc: pymupdf.Document) -> bool:
    meta = doc.metadata or {}
    # PyMuPDF always synthesizes 'format' and 'encryption' even when Info dict is empty.
    if any(
        str(v).strip()
        for k, v in meta.items()
        if k not in ("format", "encryption") and v is not None
    ):
        return True
    try:
        xml = doc.get_xml_metadata()
    except Exception:
        xml = ""
    return bool((xml or "").strip())


def inspect_document(doc: pymupdf.Document, name: str, file_size: int, was_encrypted: bool) -> dict:
    """Collect document-level and per-page metadata for the uploaded PDF."""
    pages_info: list[dict] = []
    any_widgets = False
    any_sig_widget = False

    for page in doc:
        widgets = list(page.widgets() or ())
        has_widgets = len(widgets) > 0
        if has_widgets:
            any_widgets = True
            if not any_sig_widget and any(
                w.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE for w in widgets
            ):
                any_sig_widget = True
        has_annots = any(True for _ in (page.annots() or ()))
        rect = page.rect
        pages_info.append(
            {
                "widthPt": round(float(rect.width), 2),
                "heightPt": round(float(rect.height), 2),
                "rotation": int(page.rotation) % 360,
                "hasWidgets": has_widgets,
                "hasAnnots": has_annots,
            }
        )

    has_signatures = (doc.get_sigflags() > 0) or any_sig_widget
    has_acroform = doc_has_acroform(doc) or any_widgets
    has_xfa = doc_has_xfa(doc)
    has_embedded = doc.embfile_count() > 0
    has_js = doc_has_js(doc)
    has_bookmarks = bool(doc.get_toc())
    has_metadata = doc_has_metadata(doc)

    return {
        "name": name,
        "fileSize": file_size,
        "pageCount": len(doc),
        "wasEncrypted": bool(was_encrypted or doc.is_encrypted),
        "hasAcroform": has_acroform,
        "hasXfa": has_xfa,
        "hasSignatures": has_signatures,
        "hasMetadata": has_metadata,
        "hasEmbeddedFiles": has_embedded,
        "hasJs": has_js,
        "hasBookmarks": has_bookmarks,
        "pages": pages_info,
    }


def has_need_appearances(doc: pymupdf.Document) -> bool:
    """Return True if the document's /AcroForm asks viewers to regenerate appearances."""
    cat = doc.pdf_catalog()
    af_type, af_val = doc.xref_get_key(cat, "AcroForm")
    if af_type == "xref":
        af_xref = _parse_xref_id(af_val)
        if af_xref is None:
            return False
        na_type, na_val = doc.xref_get_key(af_xref, "NeedAppearances")
        return na_type == "bool" and na_val == "true"
    if af_type == "dict":
        return bool(re.search(r"/NeedAppearances\s+true\b", af_val))
    return False


def widget_missing_appearance(doc: pymupdf.Document, widget: pymupdf.Widget) -> bool:
    """Return True if a widget is missing its normal (/N) appearance stream."""
    ap_type, ap_val = doc.xref_get_key(widget.xref, "AP")
    if ap_type == "null":
        return True
    if ap_type == "xref":
        ap_xref = _parse_xref_id(ap_val)
        if ap_xref is None:
            return True
        n_type, _ = doc.xref_get_key(ap_xref, "N")
        return n_type == "null"
    if ap_type == "dict":
        return re.search(r"/N(?![A-Za-z0-9])", ap_val) is None
    return False


def ensure_need_appearances(doc: pymupdf.Document) -> None:
    """Set /AcroForm /NeedAppearances true so viewers display updated editable fields."""
    cat = doc.pdf_catalog()
    af_type, af_val = doc.xref_get_key(cat, "AcroForm")
    if af_type == "xref":
        af_xref = _parse_xref_id(af_val)
        if af_xref is None:
            return
        doc.xref_set_key(af_xref, "NeedAppearances", "true")
    elif af_type == "dict":
        af_xref = doc.get_new_xref()
        doc.update_object(af_xref, af_val)
        doc.xref_set_key(af_xref, "NeedAppearances", "true")
        doc.xref_set_key(cat, "AcroForm", f"{af_xref} 0 R")


def refresh_missing_appearances(doc: pymupdf.Document) -> list[int]:
    """Regenerate widget appearances before baking when missing or flagged stale.

    Returns 0-based page indices where at least one widget appearance was refreshed.
    """
    force = has_need_appearances(doc)
    refreshed_pages: list[int] = []
    for page_idx, page in enumerate(doc):
        page_refreshed = False
        for widget in page.widgets() or ():
            if widget.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE:
                continue
            if force or widget_missing_appearance(doc, widget):
                with contextlib.suppress(Exception):
                    widget.update()
                    page_refreshed = True
        if page_refreshed:
            refreshed_pages.append(page_idx)
    return refreshed_pages


def prefix_widget_names(
    doc: pymupdf.Document,
    page: pymupdf.Page,
    prefix: str,
    visited: set[int],
) -> None:
    """Prefix /T field names up the full /Parent chain so merged forms do not collide."""
    for widget in page.widgets() or ():
        curr = widget.xref
        while curr and curr not in visited:
            visited.add(curr)
            t_type, t_val = doc.xref_get_key(curr, "T")
            if t_type == "string":
                doc.xref_set_key(curr, "T", encode_pdf_string(f"{prefix}_{t_val}"))
            p_type, p_val = doc.xref_get_key(curr, "Parent")
            if p_type == "xref":
                next_xref = _parse_xref_id(p_val)
                if next_xref is None:
                    break
                curr = next_xref
            else:
                break


def is_pdf_bytes(data: bytes) -> bool:
    return b"%PDF-" in data[:1024]


def decode_header_value(raw: str | None) -> str:
    if not raw:
        return ""
    return urllib.parse.unquote(raw)


def _format_page_list(page_numbers: list[int], limit: int = 8) -> str:
    unique = sorted(set(page_numbers))
    shown = ", ".join(str(p) for p in unique[:limit])
    if len(unique) > limit:
        return f"{shown}, +{len(unique) - limit} more"
    return shown


def _validate_page_dim(raw_value, default: float, label: str) -> float:
    if raw_value is None:
        return default
    if isinstance(raw_value, bool):
        raise ApiError(400, "invalid_order", f"Blank page {label} must be a number.")
    try:
        val = float(raw_value)
    except (TypeError, ValueError) as exc:
        raise ApiError(400, "invalid_order", f"Blank page {label} must be a number.") from exc
    if not math.isfinite(val) or val < MIN_PAGE_DIM_PT or val > MAX_PAGE_DIM_PT:
        raise ApiError(
            400,
            "invalid_order",
            f"Blank page {label} must be between {int(MIN_PAGE_DIM_PT)} and {int(MAX_PAGE_DIM_PT)} pt.",
        )
    return val


def validate_export_request(payload: dict) -> dict:
    """Validate export options and page order up front before building or spawning a worker."""
    raw_order = payload.get("order")
    if not isinstance(raw_order, list) or not raw_order:
        raise ApiError(400, "empty_order", "No pages selected to export.")

    mode = payload.get("formMode", "editable")
    if mode not in ("editable", "bake", "raster"):
        raise ApiError(400, "invalid_mode", "Invalid formMode.")

    field_scope = payload.get("fieldScope", "page")
    if field_scope not in ("page", "file"):
        raise ApiError(400, "invalid_scope", "Invalid fieldScope.")

    dpi_raw = payload.get("dpi", 300)
    try:
        dpi = int(dpi_raw)
    except (TypeError, ValueError) as exc:
        raise ApiError(400, "invalid_dpi", "Invalid DPI value.") from exc
    if dpi not in ALLOWED_DPIS:
        raise ApiError(400, "invalid_dpi", "DPI must be 150, 300, 600, or 1200.")

    raster_format, _ = parse_image_format(payload.get("rasterFormat", "jpeg"))

    jpeg_quality_raw = payload.get("jpegQuality", DEFAULT_JPEG_QUALITY)
    try:
        jpeg_quality = int(jpeg_quality_raw)
    except (TypeError, ValueError) as exc:
        raise ApiError(400, "invalid_quality", "jpegQuality must be an integer between 1 and 100.") from exc
    if jpeg_quality < 1 or jpeg_quality > 100:
        raise ApiError(400, "invalid_quality", "jpegQuality must be between 1 and 100.")

    watermark_text = payload.get("watermarkText", "")
    if not isinstance(watermark_text, str) or len(watermark_text) > 300:
        raise ApiError(400, "invalid_watermark", "Watermark text must be at most 300 characters.")
    watermark_position = payload.get("watermarkPosition", "diagonal")
    if watermark_position not in ("diagonal", "header", "footer"):
        raise ApiError(400, "invalid_watermark", "Invalid watermark position.")
    try:
        watermark_opacity = float(payload.get("watermarkOpacity", 0.2))
    except (TypeError, ValueError) as exc:
        raise ApiError(400, "invalid_watermark", "Watermark opacity must be between 0.05 and 1.") from exc
    if not math.isfinite(watermark_opacity) or not 0.05 <= watermark_opacity <= 1:
        raise ApiError(400, "invalid_watermark", "Watermark opacity must be between 0.05 and 1.")
    page_number_text = payload.get("pageNumberText", "")
    if not isinstance(page_number_text, str) or len(page_number_text) > 100:
        raise ApiError(400, "invalid_page_number", "Page numbering format must be at most 100 characters.")
    page_number_position = payload.get("pageNumberPosition", "footer")
    if page_number_position not in ("header", "footer"):
        raise ApiError(400, "invalid_page_number", "Invalid page numbering position.")
    try:
        page_number_start = int(payload.get("pageNumberStart", 1))
    except (TypeError, ValueError) as exc:
        raise ApiError(400, "invalid_page_number", "Page number start must be a positive integer.") from exc
    if page_number_start < 1:
        raise ApiError(400, "invalid_page_number", "Page number start must be a positive integer.")

    raw_overrides = payload.get("rasterOverrides", "")
    if not isinstance(raw_overrides, str):
        raise ApiError(400, "invalid_raster_overrides", "Selective raster settings must be text.")
    raster_overrides: dict[int, dict[str, int]] = {}
    if raw_overrides.strip():
        for part in raw_overrides.split(";"):
            match = re.fullmatch(r"\s*(\d+)(?:\s*-\s*(\d+))?\s*:\s*(\d+)(?:\s*/\s*(\d+))?\s*", part)
            if not match:
                raise ApiError(400, "invalid_raster_overrides", "Use page ranges like 1-3:600/90;8:300/80 (page range:DPI/JPEG quality).")
            first = int(match.group(1))
            last = int(match.group(2) or first)
            override_dpi = int(match.group(3))
            override_quality = int(match.group(4) or jpeg_quality)
            if first < 1 or last < first or last > len(raw_order):
                raise ApiError(400, "invalid_raster_overrides", f"Raster override page ranges must be within 1-{len(raw_order)} and in ascending order.")
            if override_dpi not in ALLOWED_DPIS or not 1 <= override_quality <= 100:
                raise ApiError(400, "invalid_raster_overrides", "Override DPI must be 150, 300, 600, or 1200; JPEG quality must be 1-100.")
            for page_number in range(first, last + 1):
                if page_number in raster_overrides:
                    raise ApiError(400, "invalid_raster_overrides", "Selective raster page ranges cannot overlap.")
                raster_overrides[page_number] = {"dpi": override_dpi, "jpegQuality": override_quality}

    password = payload.get("password", "")
    if not isinstance(password, str):
        raise ApiError(400, "invalid_password", "Password must be text.")
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ApiError(
            400,
            "invalid_password",
            f"Password exceeds the PDF AES-256 limit of {MAX_PASSWORD_BYTES} UTF-8 bytes.",
        )

    filename = sanitize_output_filename(payload.get("outputFilename") or payload.get("filename"))
    validated_order: list[dict] = []
    cumulative_pixels = 0
    for out_idx, item in enumerate(raw_order):
        if not isinstance(item, dict):
            raise ApiError(400, "invalid_order", "Malformed page entry.")
        extra_rot = normalize_rotation(item.get("rotation", 0))
        if item.get("isBlank"):
            width_pt = _validate_page_dim(item.get("widthPt"), DEFAULT_BLANK_WIDTH_PT, "widthPt")
            height_pt = _validate_page_dim(item.get("heightPt"), DEFAULT_BLANK_HEIGHT_PT, "heightPt")
            validated_order.append(
                {
                    "isBlank": True,
                    "widthPt": width_pt,
                    "heightPt": height_pt,
                    "rotation": extra_rot,
                }
            )
            continue

        file_id = item.get("fileId")
        if not isinstance(file_id, str):
            raise ApiError(400, "invalid_order", "Missing fileId in page order.")
        entry = STORE.get(file_id)
        try:
            page_idx = int(item["pageIdx"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ApiError(400, "invalid_order", "Invalid pageIdx in page order.") from exc
        if page_idx < 0 or page_idx >= entry["page_count"]:
            raise ApiError(400, "invalid_order", "Page index out of range.")

        resolved = raster_overrides.get(out_idx + 1, {"dpi": dpi, "jpegQuality": jpeg_quality})
        item_dpi = resolved["dpi"]
        if mode == "raster":
            pages_meta = (entry.get("meta") or {}).get("pages") or []
            if page_idx < len(pages_meta):
                pm = pages_meta[page_idx]
                px_w = pm["widthPt"] * item_dpi / 72.0
                px_h = pm["heightPt"] * item_dpi / 72.0
                if math.ceil(px_w) * math.ceil(px_h) > MAX_PIXELS:
                    raise ApiError(
                        400,
                        "page_too_large",
                        (
                            f"Output page {out_idx + 1} ({entry['name']} #{page_idx + 1}) exceeds the safe "
                            f"raster pixel limit at {item_dpi} DPI. Choose a lower DPI or Vector Flatten."
                        ),
                    )
                cumulative_pixels += math.ceil(px_w) * math.ceil(px_h)
                if cumulative_pixels > MAX_RASTER_CUMULATIVE_PIXELS:
                    raise ApiError(
                        413,
                        "raster_memory_limit",
                        "This raster export exceeds the cumulative memory safety limit. Lower the DPI or export fewer pages at a time.",
                    )

        validated_order.append(
            {
                "isBlank": False,
                "fileId": file_id,
                "pageIdx": page_idx,
                "rotation": extra_rot,
                "rasterDpi": item_dpi,
                "rasterJpegQuality": resolved["jpegQuality"],
            }
        )

    return {
        "order": validated_order,
        "formMode": mode,
        "fieldScope": field_scope,
        "dpi": dpi,
        "rasterFormat": raster_format,
        "jpegQuality": jpeg_quality,
        "rasterOverrides": raster_overrides,
        "grayscale": bool(payload.get("grayscale", False)),
        "stripMeta": bool(payload.get("stripMeta", True)),
        "stripEmbedded": bool(payload.get("stripEmbedded", False)),
        "addBookmarks": bool(payload.get("addBookmarks", False)),
        "mergeSourceToc": bool(payload.get("mergeSourceToc", False)),
        "watermarkText": watermark_text,
        "watermarkPosition": watermark_position,
        "watermarkOpacity": watermark_opacity,
        "pageNumberText": page_number_text,
        "pageNumberPosition": page_number_position,
        "pageNumberStart": page_number_start,
        "compress": bool(payload.get("compress", True)),
        "password": password,
        "filename": filename,
    }


def _collect_initial_warnings(order: list[dict], mode: str, strip_embedded: bool) -> list[str]:
    warnings: list[str] = []
    seen_files: dict[str, dict] = {}
    for item in order:
        if item["isBlank"]:
            continue
        fid = item["fileId"]
        if fid not in seen_files:
            seen_files[fid] = STORE.get(fid)

    xfa_names = [e["name"] for e in seen_files.values() if (e.get("meta") or {}).get("hasXfa")]
    if xfa_names:
        joined = ", ".join(xfa_names)
        if mode == "editable":
            warnings.append(
                f"XFA form detected in {joined}. Merging may lose interactive XFA behavior; consider Vector Flatten if fields look wrong."
            )
        else:
            warnings.append(f"XFA form detected in {joined}. Verify flattened output carefully.")

    sig_names = [e["name"] for e in seen_files.values() if (e.get("meta") or {}).get("hasSignatures")]
    if sig_names:
        joined = ", ".join(sig_names)
        warnings.append(
            f"Digital signatures detected in {joined}. Merging, rotating, or flattening invalidates existing cryptographic signatures."
        )

    emb_names = [e["name"] for e in seen_files.values() if (e.get("meta") or {}).get("hasEmbeddedFiles")]
    if emb_names and not strip_embedded:
        joined = ", ".join(emb_names)
        warnings.append(f"Embedded file attachments in {joined} are not carried over when assembling pages.")

    return warnings


def _bookmark_title_for_filename(name: str) -> str:
    safe = sanitize_output_filename(name, fallback="Document.pdf")
    title = safe[:-4].strip() if safe.lower().endswith(".pdf") else safe.strip()
    return title or "Document"


def build_export_pdf(
    opts: dict,
    cancel_event: threading.Event | None = None,
    progress_cb=None,
    output_path: str | None = None,
) -> tuple[str | bytes, list[str]]:
    """Assemble and serialize the output PDF according to validated export options."""
    order: list[dict] = opts["order"]
    mode: str = opts["formMode"]
    field_scope: str = opts["fieldScope"]
    dpi: int = opts["dpi"]
    raster_format: str = opts["rasterFormat"]
    jpeg_quality: int = opts["jpegQuality"]
    grayscale: bool = opts["grayscale"]
    strip_meta: bool = opts["stripMeta"]
    strip_embedded: bool = opts["stripEmbedded"]
    add_bookmarks: bool = opts["addBookmarks"]
    merge_source_toc: bool = opts.get("mergeSourceToc", False)
    watermark_text: str = opts.get("watermarkText", "")
    watermark_position: str = opts.get("watermarkPosition", "diagonal")
    watermark_opacity: float = opts.get("watermarkOpacity", 0.2)
    page_number_text: str = opts.get("pageNumberText", "")
    page_number_position: str = opts.get("pageNumberPosition", "footer")
    page_number_start: int = opts.get("pageNumberStart", 1)
    compress: bool = opts["compress"]
    password: str = opts["password"]
    total_pages = len(order)

    warnings = _collect_initial_warnings(order, mode, strip_embedded)
    toc: list[list] = []
    source_page_map: dict[str, dict[int, list[int]]] = collections.defaultdict(lambda: collections.defaultdict(list))
    prev_file_id: str | None = None
    refreshed_out_pages: list[int] = []
    needs_appearances = False

    def check_cancelled() -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise _ExportCancelled()

    with contextlib.ExitStack() as stack:
        out_doc = stack.enter_context(pymupdf.open())
        src_docs: dict[str, pymupdf.Document] = {}

        def get_src_doc(fid: str) -> pymupdf.Document:
            if fid not in src_docs:
                src_docs[fid] = stack.enter_context(open_pdf_entry(STORE.get(fid)))
            return src_docs[fid]

        def record_bookmark(item: dict, out_page_num: int) -> None:
            nonlocal prev_file_id
            if not add_bookmarks:
                return
            if item["isBlank"]:
                prev_file_id = None
                return
            fid = item["fileId"]
            if fid != prev_file_id:
                entry = STORE.get(fid)
                toc.append([1, _bookmark_title_for_filename(entry["name"]), out_page_num])
                prev_file_id = fid

        for out_page_num, item in enumerate(order, 1):
            if not item["isBlank"]:
                source_page_map[item["fileId"]][item["pageIdx"] + 1].append(out_page_num)

        def insert_blank(item: dict) -> None:
            blank_page = out_doc.new_page(width=item["widthPt"], height=item["heightPt"])
            if item["rotation"]:
                blank_page.set_rotation(item["rotation"])

        if mode == "raster":
            colorspace = pymupdf.csGRAY if grayscale else pymupdf.csRGB
            for out_idx, item in enumerate(order):
                check_cancelled()
                if item["isBlank"]:
                    insert_blank(item)
                else:
                    file_id = item["fileId"]
                    page_idx = item["pageIdx"]
                    extra_rot = item["rotation"]
                    page_dpi = item.get("rasterDpi", dpi)
                    page_quality = item.get("rasterJpegQuality", jpeg_quality)
                    zoom = page_dpi / 72.0
                    entry = STORE.get(file_id)
                    src_page = get_src_doc(file_id)[page_idx]
                    rect = src_page.rect
                    px_w = rect.width * zoom
                    px_h = rect.height * zoom
                    if math.ceil(px_w) * math.ceil(px_h) > MAX_PIXELS:
                        raise ApiError(
                            400,
                            "page_too_large",
                            (
                                f"Output page {out_idx + 1} ({entry['name']} #{page_idx + 1}) exceeds the safe "
                                f"raster pixel limit at {page_dpi} DPI. Choose a lower DPI or Vector Flatten."
                            ),
                        )
                    pix = None
                    img_bytes = None
                    try:
                        pix = src_page.get_pixmap(
                            matrix=pymupdf.Matrix(zoom, zoom),
                            colorspace=colorspace,
                            annots=True,
                            alpha=False,
                        )
                        if raster_format == "jpeg":
                            img_bytes = pix.tobytes("jpeg", jpg_quality=page_quality)
                        else:
                            img_bytes = pix.tobytes("png")
                        new_page = out_doc.new_page(width=rect.width, height=rect.height)
                        new_page.insert_image(new_page.rect, stream=img_bytes)
                        if extra_rot:
                            new_page.set_rotation(extra_rot)
                    finally:
                        pix = None
                        del pix
                        img_bytes = None
                        del img_bytes

                record_bookmark(item, out_idx + 1)
                if progress_cb is not None:
                    progress_cb(out_idx + 1, total_pages)

        elif mode == "bake":
            # Bake each source PDF once with its own /AcroForm and /DR resources intact,
            # in unrotated coordinate space, then insert the requested pages and rotations.
            baked_docs: dict[str, pymupdf.Document] = {}
            baked_refreshed_src_pages: dict[str, set[int]] = {}
            for out_idx, item in enumerate(order):
                check_cancelled()
                if item["isBlank"]:
                    insert_blank(item)
                else:
                    file_id = item["fileId"]
                    page_idx = item["pageIdx"]
                    extra_rot = item["rotation"]
                    if file_id not in baked_docs:
                        bdoc = stack.enter_context(open_pdf_entry(STORE.get(file_id)))
                        refreshed = refresh_missing_appearances(bdoc)
                        saved_rotations = [pg.rotation for pg in bdoc]
                        for pg in bdoc:
                            if pg.rotation:
                                pg.set_rotation(0)
                        bdoc.bake(annots=True, widgets=True)
                        for pg, rot in zip(bdoc, saved_rotations):
                            if rot:
                                pg.set_rotation(rot)
                        baked_docs[file_id] = bdoc
                        baked_refreshed_src_pages[file_id] = set(refreshed)
                    if page_idx in baked_refreshed_src_pages[file_id]:
                        refreshed_out_pages.append(out_idx + 1)
                    out_doc.insert_pdf(baked_docs[file_id], from_page=page_idx, to_page=page_idx)
                    if extra_rot:
                        out_page = out_doc[-1]
                        out_page.set_rotation((out_page.rotation + extra_rot) % 360)

                record_bookmark(item, out_idx + 1)
                if progress_cb is not None:
                    progress_cb(out_idx + 1, total_pages)

        elif field_scope == "file":
            # Keep multi-page linked fields connected within each copy of a source file,
            # while isolating separate uploaded files and duplicated pages.
            # Insert each copy group in a single insert_pdf() call so PyMuPDF preserves
            # shared /Parent field dictionaries instead of wiping /AcroForm /Fields or
            # duplicating /Parent objects with renamed suffixes.
            file_groups: dict[str, list[dict]] = {}
            ordered_groups: list[dict] = []
            blanks: list[tuple[int, dict]] = []
            group_counter = 0

            for out_idx, item in enumerate(order):
                check_cancelled()
                if item["isBlank"]:
                    blanks.append((out_idx, item))
                    continue
                file_id = item["fileId"]
                page_idx = item["pageIdx"]
                extra_rot = item["rotation"]
                groups = file_groups.setdefault(file_id, [])
                target_group = next((g for g in groups if page_idx not in g["slots"]), None)
                if target_group is None:
                    target_group = {
                        "fileId": file_id,
                        "prefix": f"g{group_counter}",
                        "slots": {},
                    }
                    group_counter += 1
                    groups.append(target_group)
                    ordered_groups.append(target_group)
                target_group["slots"][page_idx] = (out_idx, extra_rot)

            tracked: list[tuple[int | None, int]] = []
            pages_processed = 0

            for group in ordered_groups:
                check_cancelled()
                entry = STORE.get(group["fileId"])
                with open_pdf_entry(entry) as gdoc:
                    visited: set[int] = set()
                    for pg in gdoc:
                        prefix_widget_names(gdoc, pg, group["prefix"], visited)
                    if not needs_appearances and (
                        has_need_appearances(gdoc)
                        or any(
                            widget_missing_appearance(gdoc, w)
                            for pg in gdoc
                            for w in (pg.widgets() or ())
                        )
                    ):
                        needs_appearances = True
                    group_page_count = len(gdoc)
                    out_doc.insert_pdf(gdoc)
                for src_idx in range(group_page_count):
                    slot_info = group["slots"].get(src_idx)
                    if slot_info is None:
                        tracked.append((None, 0))
                    else:
                        tracked.append(slot_info)
                        pages_processed += 1
                        if progress_cb is not None:
                            progress_cb(pages_processed, total_pages)

            for out_idx, blank_item in blanks:
                check_cancelled()
                insert_blank(blank_item)
                # insert_blank already applies blank_item["rotation"].
                tracked.append((out_idx, 0))
                pages_processed += 1
                if progress_cb is not None:
                    progress_cb(pages_processed, total_pages)

            # Drop unused pages from partial groups (use delete_page, not select,
            # so /AcroForm and shared /Parent references stay intact on save).
            for cur_idx in range(len(tracked) - 1, -1, -1):
                if tracked[cur_idx][0] is None:
                    out_doc.delete_page(cur_idx)
                    tracked.pop(cur_idx)

            # Move kept pages into the exact requested output order and apply rotations.
            for target_idx in range(len(order)):
                cur_idx = next(i for i in range(target_idx, len(tracked)) if tracked[i][0] == target_idx)
                if cur_idx != target_idx:
                    out_doc.move_page(cur_idx, target_idx)
                    moved = tracked.pop(cur_idx)
                    tracked.insert(target_idx, moved)
                extra_rot = tracked[target_idx][1]
                if extra_rot:
                    out_page = out_doc[target_idx]
                    out_page.set_rotation((out_page.rotation + extra_rot) % 360)

            for out_idx, item in enumerate(order):
                record_bookmark(item, out_idx + 1)

            if needs_appearances:
                ensure_need_appearances(out_doc)

        else:
            # Per-page isolation: open a fresh source document per page extraction because
            # PyMuPDF's _do_widgets() mutates/clears indirect /AcroForm /Fields on the source
            # document during insert_pdf().
            for out_idx, item in enumerate(order):
                check_cancelled()
                if item["isBlank"]:
                    insert_blank(item)
                else:
                    file_id = item["fileId"]
                    page_idx = item["pageIdx"]
                    extra_rot = item["rotation"]
                    entry = STORE.get(file_id)
                    with open_pdf_entry(entry) as src_copy, pymupdf.open() as tmp:
                        src_needs_appearances = has_need_appearances(src_copy)
                        tmp.insert_pdf(src_copy, from_page=page_idx, to_page=page_idx)
                        prefix_widget_names(tmp, tmp[0], f"p{out_idx}", set())
                        if not needs_appearances and (
                            src_needs_appearances
                            or any(widget_missing_appearance(tmp, w) for w in (tmp[0].widgets() or ()))
                        ):
                            needs_appearances = True
                        out_doc.insert_pdf(tmp)
                    if extra_rot:
                        out_page = out_doc[-1]
                        out_page.set_rotation((out_page.rotation + extra_rot) % 360)

                record_bookmark(item, out_idx + 1)
                if progress_cb is not None:
                    progress_cb(out_idx + 1, total_pages)

            if needs_appearances:
                ensure_need_appearances(out_doc)

        check_cancelled()

        if refreshed_out_pages:
            warnings.append(
                f"Refreshed missing form appearance streams on output page(s) {_format_page_list(refreshed_out_pages)} before flattening."
            )
        if mode == "editable" and needs_appearances:
            warnings.append(
                "Set NeedAppearances flag so PDF viewers regenerate missing form field appearances."
            )

        if merge_source_toc:
            merged_toc: list[list] = []
            if add_bookmarks:
                merged_toc.extend(toc)
            seen_source_files: set[str] = set()
            for item in order:
                if item["isBlank"] or item["fileId"] in seen_source_files:
                    continue
                fid = item["fileId"]
                seen_source_files.add(fid)
                src_toc = get_src_doc(fid).get_toc()
                if not src_toc:
                    continue
                entry = STORE.get(fid)
                mapped_source_pages = source_page_map[fid]
                if not mapped_source_pages:
                    continue
                merged_toc.append([1, _bookmark_title_for_filename(entry["name"]), min(p for positions in mapped_source_pages.values() for p in positions)])
                source_entries: list[list] = []
                for level, title, source_page, *rest in src_toc:
                    mapped_pages = source_page_map[fid].get(source_page, [])
                    for mapped_page in mapped_pages:
                        source_entries.append([int(level) + 1, str(title), mapped_page, *rest])
                base_level = min((row[0] for row in source_entries), default=2)
                for row in source_entries:
                    row[0] = min(10, max(2, row[0] - base_level + 2))
                merged_toc.extend(source_entries)
            if merged_toc:
                out_doc.set_toc(merged_toc)
        elif add_bookmarks and toc:
            out_doc.set_toc(toc)

        for out_idx, page in enumerate(out_doc):
            rect = page.rect
            if watermark_text:
                unrotated_rect = page.rect * page.derotation_matrix
                if watermark_position == "diagonal":
                    point = pymupdf.Point(unrotated_rect.width * 0.12, unrotated_rect.height * 0.72) * page.rotation_matrix
                    page.insert_text(point, watermark_text, fontsize=max(18, unrotated_rect.width * 0.045), morph=(point, pymupdf.Matrix(1).prerotate(25)), color=(0.35, 0.35, 0.35), overlay=True, fill_opacity=watermark_opacity)
                else:
                    point = pymupdf.Point(36, 24 if watermark_position == "header" else unrotated_rect.height - 18) * page.rotation_matrix
                    page.insert_text(point, watermark_text, fontsize=11, color=(0.35, 0.35, 0.35), overlay=True, fill_opacity=watermark_opacity)
            if page_number_text:
                number = page_number_text.replace("{n}", str(page_number_start + out_idx)).replace("{total}", str(total_pages))
                unrotated_rect = page.rect * page.derotation_matrix
                point = pymupdf.Point(unrotated_rect.width / 2 - 45, 24 if page_number_position == "header" else unrotated_rect.height - 18) * page.rotation_matrix
                page.insert_text(point, number, fontsize=10, color=(0.2, 0.2, 0.2), overlay=True)

        if strip_embedded:
            emb_names = list(out_doc.embfile_names())
            for emb_name in emb_names:
                out_doc.embfile_del(emb_name)
            stripped_js = strip_doc_js(out_doc)
            stripped_actions = strip_page_actions_and_attachments(out_doc)
            if emb_names or stripped_js or stripped_actions:
                parts: list[str] = []
                if emb_names:
                    parts.append(f"{len(emb_names)} embedded file(s)")
                if stripped_js:
                    parts.append("document-level JavaScript")
                if stripped_actions:
                    parts.append(f"{stripped_actions} page or annotation action(s)/attachment(s)")
                warnings.append(f"Stripped {' and '.join(parts)} from output.")

        if strip_meta:
            out_doc.set_metadata({})
            out_doc.del_xml_metadata()
        else:
            first_non_blank = next((item for item in order if not item["isBlank"]), None)
            if first_non_blank is not None:
                first_doc = get_src_doc(first_non_blank["fileId"])
                out_doc.set_metadata(first_doc.metadata or {})

        if compress:
            save_kwargs: dict = {
                "garbage": 2 if mode == "raster" else 4,
                "deflate": True,
            }
            if SUPPORTS_DEFLATE_IMAGES:
                save_kwargs["deflate_images"] = True
            if SUPPORTS_DEFLATE_FONTS:
                save_kwargs["deflate_fonts"] = True
        else:
            save_kwargs = {
                "garbage": 0,
                "deflate": False,
            }
            if SUPPORTS_DEFLATE_IMAGES:
                save_kwargs["deflate_images"] = False
            if SUPPORTS_DEFLATE_FONTS:
                save_kwargs["deflate_fonts"] = False

        if password:
            # Keep owner_pw <= 40 chars to satisfy PyMuPDF's Document.save() wrapper limit.
            owner_pw = secrets.token_urlsafe(24)
            perms = (
                pymupdf.PDF_PERM_ACCESSIBILITY
                | pymupdf.PDF_PERM_PRINT
                | pymupdf.PDF_PERM_COPY
            )
            if mode == "editable":
                perms |= pymupdf.PDF_PERM_FORM | pymupdf.PDF_PERM_ANNOTATE
            save_kwargs.update(
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                user_pw=password,
                owner_pw=owner_pw,
                permissions=perms,
            )

        if output_path is None:
            pdf_out = serialize_pdf_bytes(out_doc, save_kwargs)
        else:
            serialize_pdf_file(out_doc, output_path, save_kwargs)
            pdf_out = output_path

    return pdf_out, warnings


def serialize_pdf_bytes(doc: pymupdf.Document, save_kwargs: dict) -> bytes:
    """Serialize doc to bytes, supporting AES-256 UTF-8 passwords up to 127 bytes.

    PyMuPDF's Document.save() wrapper rejects passwords longer than 40 Python characters
    even though MuPDF supports the full 127 UTF-8 byte AES-256 (R5/R6) limit.
    """
    user_pw = save_kwargs.get("user_pw")
    owner_pw = save_kwargs.get("owner_pw")
    if (user_pw and len(user_pw) > 40) or (owner_pw and len(owner_pw) > 40):
        mupdf = pymupdf.mupdf
        pdf = pymupdf._as_pdf_document(doc)
        opts = mupdf.PdfWriteOptions()
        opts.do_garbage = int(save_kwargs.get("garbage", 0))
        opts.do_compress = int(bool(save_kwargs.get("deflate", False)))
        opts.do_compress_images = int(bool(save_kwargs.get("deflate_images", False)))
        opts.do_compress_fonts = int(bool(save_kwargs.get("deflate_fonts", False)))
        opts.do_encrypt = int(save_kwargs["encryption"])
        opts.permissions = int(save_kwargs.get("permissions", 0))
        if owner_pw is not None:
            opts.opwd_utf8_set_value(owner_pw)
        elif user_pw is not None:
            opts.opwd_utf8_set_value(user_pw)
        if user_pw is not None:
            opts.upwd_utf8_set_value(user_pw)
        pdf.m_internal.resynth_required = 0
        pymupdf.JM_embedded_clean(pdf)
        pymupdf.JM_ensure_identity(pdf)
        bio = io.BytesIO()
        out = pymupdf.JM_new_output_fileptr(bio)
        mupdf.pdf_write_document(pdf, out, opts)
        out.fz_close_output()
        return bio.getvalue()
    return doc.tobytes(**save_kwargs)


def serialize_pdf_file(doc: pymupdf.Document, path: str, save_kwargs: dict) -> None:
    user_pw = save_kwargs.get("user_pw")
    owner_pw = save_kwargs.get("owner_pw")
    if (user_pw and len(user_pw) > 40) or (owner_pw and len(owner_pw) > 40):
        mupdf = pymupdf.mupdf
        pdf = pymupdf._as_pdf_document(doc)
        opts = mupdf.PdfWriteOptions()
        opts.do_garbage = int(save_kwargs.get("garbage", 0))
        opts.do_compress = int(bool(save_kwargs.get("deflate", False)))
        opts.do_compress_images = int(bool(save_kwargs.get("deflate_images", False)))
        opts.do_compress_fonts = int(bool(save_kwargs.get("deflate_fonts", False)))
        opts.do_encrypt = int(save_kwargs["encryption"])
        opts.permissions = int(save_kwargs.get("permissions", 0))
        opts.opwd_utf8_set_value(owner_pw or user_pw)
        if user_pw is not None:
            opts.upwd_utf8_set_value(user_pw)
        pdf.m_internal.resynth_required = 0
        pymupdf.JM_embedded_clean(pdf)
        pymupdf.JM_ensure_identity(pdf)
        with open(path, "wb") as output_file:
            output = pymupdf.JM_new_output_fileptr(output_file)
            mupdf.pdf_write_document(pdf, output, opts)
            output.fz_close_output()
        return
    doc.save(path, **save_kwargs)


def _run_export_job(job_id: str, opts: dict, cancel_event: threading.Event) -> None:
    if not EXPORT_WORKERS.acquire(blocking=False):
        EXPORT_JOBS.finish_error(job_id, "All local export workers are busy. Wait for an export to finish, then try again.")
        return
    try:
        if not EXPORT_JOBS.mark_running(job_id):
            return
        fd, output_path = tempfile.mkstemp(prefix="pdf-combiner-export-", suffix=".pdf")
        os.close(fd)
        _, warnings = build_export_pdf(
            opts,
            cancel_event=cancel_event,
            progress_cb=lambda cur, total: EXPORT_JOBS.update_progress(job_id, cur, total),
            output_path=output_path,
        )
        EXPORT_JOBS.finish_success(job_id, output_path, warnings)
    except _ExportCancelled:
        if "output_path" in locals():
            Path(output_path).unlink(missing_ok=True)
        EXPORT_JOBS.finish_cancelled(job_id)
    except ApiError as err:
        if "output_path" in locals():
            Path(output_path).unlink(missing_ok=True)
        EXPORT_JOBS.finish_error(job_id, err.message)
    except pymupdf.FileDataError:
        if "output_path" in locals():
            Path(output_path).unlink(missing_ok=True)
        EXPORT_JOBS.finish_error(job_id, "One of the PDF files could not be processed.")
    except Exception:
        if "output_path" in locals():
            Path(output_path).unlink(missing_ok=True)
        traceback.print_exc(file=sys.stderr)
        EXPORT_JOBS.finish_error(job_id, "An unexpected error occurred while exporting the PDF.")
    finally:
        EXPORT_WORKERS.release()


def build_csp(nonce: str) -> str:
    return (
        f"default-src 'self'; "
        f"script-src 'nonce-{nonce}' 'self'; "
        f"style-src 'self'; "
        f"img-src 'self' data: blob:; "
        f"connect-src 'self'; "
        f"base-uri 'none'; "
        f"form-action 'none'; "
        f"frame-ancestors 'none'"
    )


class LocalPDFServer(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"
    daemon_threads = True


class Handler(BaseHTTPRequestHandler):
    timeout = 30

    def _expected_hosts(self) -> set[str]:
        port = self.server.server_address[1]
        return {f"127.0.0.1:{port}", f"localhost:{port}"}

    def _check_host_and_origin(self) -> None:
        hosts = self._expected_hosts()
        host = (self.headers.get("Host") or "").lower()
        if host not in hosts:
            raise ApiError(403, "invalid_host", "Request host is not allowed.")
        origin = self.headers.get("Origin")
        if origin:
            allowed_origins = {f"http://{h}" for h in hosts}
            if origin.lower() not in allowed_origins:
                raise ApiError(403, "invalid_origin", "Cross-origin requests are blocked.")

    def _check_csrf(self) -> None:
        token = self.headers.get("X-CSRF-Token") or ""
        if not hmac.compare_digest(token, SESSION_TOKEN):
            raise ApiError(403, "invalid_csrf", "Missing or invalid session token. Refresh the page.")

    def _read_body(self, max_bytes: int) -> bytes:
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            raise ApiError(411, "missing_length", "Content-Length header is required.")
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise ApiError(400, "invalid_length", "Invalid Content-Length header.") from exc
        if length <= 0:
            raise ApiError(400, "empty_body", "Request body cannot be empty.")
        if length > max_bytes:
            limit_mb = max_bytes // (1024 * 1024)
            raise ApiError(413, "payload_too_large", f"Request exceeds the {limit_mb} MB limit.")
        body = self.rfile.read(length)
        if len(body) != length:
            raise ApiError(400, "incomplete_body", "Request body was truncated.")
        return body

    def _read_json(self) -> dict:
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            raise ApiError(415, "unsupported_media_type", "Expected application/json.")
        raw = self._read_body(MAX_JSON_BYTES)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ApiError(400, "invalid_json", "Request body is not valid JSON.") from exc
        if not isinstance(payload, dict):
            raise ApiError(400, "invalid_json", "JSON payload must be an object.")
        return payload

    def _send_bytes(
        self,
        status: int,
        data: bytes,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        if data:
            self.wfile.write(data)

    def _send_file(self, path: str, size: int, content_type: str, extra_headers: dict[str, str] | None = None) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        try:
            with open(path, "rb") as source:
                while chunk := source.read(1024 * 1024):
                    self.wfile.write(chunk)
        finally:
            try:
                Path(path).unlink(missing_ok=True)
            except OSError:
                pass

    def _send_json(self, status: int, obj: dict) -> None:
        self._send_bytes(status, json.dumps(obj).encode("utf-8"), "application/json; charset=utf-8")

    def _send_api_error(self, err: ApiError) -> None:
        body = {"error": err.code, "message": err.message}
        body.update(err.extra)
        self._send_json(err.status, body)

    def do_GET(self) -> None:
        try:
            self._check_host_and_origin()
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path

            if path == "/favicon.ico":
                self._send_bytes(204, b"", "image/x-icon")
                return
            static_assets = {
                "/app.js": (BASE_DIR / "app.js", "text/javascript; charset=utf-8"),
                "/styles.css": (BASE_DIR / "styles.css", "text/css; charset=utf-8"),
            }
            if path in static_assets:
                asset_path, content_type = static_assets[path]
                self._send_bytes(200, asset_path.read_bytes(), content_type)
                return
            if path == "/export/status":
                self._check_csrf()
                params = urllib.parse.parse_qs(parsed.query)
                job_id = (params.get("jobId") or [""])[0]
                if not job_id:
                    raise ApiError(400, "invalid_request", "Missing jobId query parameter.")
                self._send_json(200, EXPORT_JOBS.get_status(job_id))
                return
            if path != "/":
                self._send_json(404, {"error": "not_found", "message": "Not found."})
                return

            nonce = secrets.token_urlsafe(16)
            html = (
                INDEX_PATH.read_text(encoding="utf-8")
                .replace("__CSRF_TOKEN__", SESSION_TOKEN)
                .replace("__CSP_NONCE__", nonce)
            )
            self._send_bytes(
                200,
                html.encode("utf-8"),
                "text/html; charset=utf-8",
                {"Content-Security-Policy": build_csp(nonce)},
            )
        except (BrokenPipeError, ConnectionResetError, TimeoutError, socket.timeout):
            pass
        except ApiError as err:
            self._send_api_error(err)
        except OSError:
            traceback.print_exc(file=sys.stderr)
            self._send_json(500, {"error": "io_error", "message": "An internal I/O error occurred."})
        except Exception:
            traceback.print_exc(file=sys.stderr)
            self._send_json(500, {"error": "server_error", "message": "An unexpected server error occurred."})

    def do_POST(self) -> None:
        try:
            self._check_host_and_origin()
            self._check_csrf()
            path = urllib.parse.urlsplit(self.path).path

            if path == "/upload":
                self._handle_upload()
            elif path == "/unlock":
                self._handle_unlock()
            elif path == "/discard-pending":
                self._handle_discard_pending()
            elif path == "/delete-file":
                self._handle_delete_file()
            elif path == "/thumb":
                self._handle_thumb()
            elif path == "/preview":
                self._handle_preview()
            elif path == "/export/start":
                self._handle_export_start()
            elif path == "/export/download":
                self._handle_export_download()
            elif path == "/export/cancel":
                self._handle_export_cancel()
            elif path == "/merge":
                self._handle_merge()
            elif path == "/clear":
                self._handle_clear()
            else:
                self._send_json(404, {"error": "not_found", "message": "Unknown endpoint."})
        except (BrokenPipeError, ConnectionResetError, TimeoutError, socket.timeout):
            pass
        except ApiError as err:
            self._send_api_error(err)
        except pymupdf.FileDataError:
            self._send_json(400, {"error": "invalid_pdf", "message": "File could not be parsed as a valid PDF."})
        except OSError:
            traceback.print_exc(file=sys.stderr)
            self._send_json(500, {"error": "io_error", "message": "An internal I/O error occurred."})
        except Exception:
            traceback.print_exc(file=sys.stderr)
            self._send_json(500, {"error": "server_error", "message": "An unexpected server error occurred."})

    def _should_include_legacy_thumbs(self, query: str) -> bool:
        header_val = (self.headers.get("X-Include-Thumbs") or "").strip().lower()
        if header_val in ("1", "true", "yes"):
            return True
        params = urllib.parse.parse_qs(query)
        q_val = (params.get("includeThumbs") or params.get("thumbs") or [""])[0].strip().lower()
        return q_val in ("1", "true", "yes")

    def _handle_upload(self) -> None:
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype not in ("application/pdf", "application/octet-stream"):
            raise ApiError(415, "unsupported_media_type", "Upload must be a PDF binary.")

        data = self._read_body(MAX_UPLOAD_BYTES)
        if not is_pdf_bytes(data):
            raise ApiError(400, "invalid_pdf", "File does not appear to be a valid PDF.")

        name = sanitize_display_filename(decode_header_value(self.headers.get("X-Filename")))
        password = decode_header_value(self.headers.get("X-PDF-Password"))
        query = urllib.parse.urlsplit(self.path).query
        include_thumbs = self._should_include_legacy_thumbs(query)

        with pymupdf.open(stream=data, filetype="pdf") as doc:
            stored_pw: str | None = None
            was_encrypted = bool(doc.is_encrypted)
            if doc.needs_pass:
                was_encrypted = True
                if not password:
                    pending_id = STORE.add_pending(name, data)
                    raise ApiError(
                        401,
                        "password_required",
                        f"{name} is password-protected.",
                        {"pendingId": pending_id, "name": name},
                    )
                if doc.authenticate(password) == 0:
                    pending_id = STORE.add_pending(name, data)
                    raise ApiError(
                        401,
                        "wrong_password",
                        f"Incorrect password for {name}.",
                        {"pendingId": pending_id, "name": name},
                    )
                stored_pw = password

            if len(doc) == 0:
                raise ApiError(400, "empty_pdf", f"{name} has no pages.")

            meta = inspect_document(doc, name, len(data), was_encrypted)
            thumbs = None
            if include_thumbs:
                thumbs = [
                    base64.b64encode(render_page_png(page, DEFAULT_THUMB_MAX_DIM)).decode("ascii")
                    for page in doc
                ]
            page_count = len(doc)

        file_id = STORE.add(name, data, stored_pw, page_count, meta=meta)
        resp = {"fileId": file_id, **meta}
        if thumbs is not None:
            resp["thumbs"] = thumbs
        self._send_json(200, resp)

    def _handle_unlock(self) -> None:
        payload = self._read_json()
        pending_id = payload.get("pendingId")
        if not isinstance(pending_id, str) or not pending_id:
            raise ApiError(400, "invalid_request", "Missing pendingId.")
        password = payload.get("password", "")
        if not isinstance(password, str):
            raise ApiError(400, "invalid_password", "Password must be text.")

        entry = STORE.get_pending(pending_id)
        name = entry["name"]
        data = entry["bytes"]
        include_thumbs = bool(payload.get("includeThumbs", False))

        with pymupdf.open(stream=data, filetype="pdf") as doc:
            stored_pw: str | None = None
            if doc.needs_pass:
                if not password:
                    raise ApiError(
                        401,
                        "password_required",
                        f"{name} is password-protected.",
                        {"pendingId": pending_id, "name": name},
                    )
                if doc.authenticate(password) == 0:
                    raise ApiError(
                        401,
                        "wrong_password",
                        f"Incorrect password for {name}.",
                        {"pendingId": pending_id, "name": name},
                    )
                stored_pw = password

            if len(doc) == 0:
                STORE.pop_pending(pending_id)
                raise ApiError(400, "empty_pdf", f"{name} has no pages.")

            meta = inspect_document(doc, name, len(data), True)
            thumbs = None
            if include_thumbs:
                thumbs = [
                    base64.b64encode(render_page_png(page, DEFAULT_THUMB_MAX_DIM)).decode("ascii")
                    for page in doc
                ]
            page_count = len(doc)

        file_id = STORE.promote_pending(pending_id, stored_pw, page_count, meta=meta)
        resp = {"fileId": file_id, **meta}
        if thumbs is not None:
            resp["thumbs"] = thumbs
        self._send_json(200, resp)

    def _handle_discard_pending(self) -> None:
        payload = self._read_json()
        pending_id = payload.get("pendingId")
        if not isinstance(pending_id, str) or not pending_id:
            raise ApiError(400, "invalid_request", "Missing pendingId.")
        discarded = STORE.pop_pending(pending_id)
        self._send_json(200, {"ok": True, "discarded": discarded})

    def _handle_delete_file(self) -> None:
        payload = self._read_json()
        file_id = payload.get("fileId")
        if not isinstance(file_id, str) or not file_id:
            raise ApiError(400, "invalid_request", "Missing fileId.")
        deleted = STORE.delete(file_id)
        THUMB_CACHE.delete_file(file_id)
        if not deleted:
            raise ApiError(404, "file_not_found", "File was not found in session memory.")
        self._send_json(200, {"ok": True, "deleted": True})

    def _parse_page_render_request(self, payload: dict, default_max_dim: int) -> tuple[str, int, int, int, str, str]:
        file_id = payload.get("fileId")
        if not isinstance(file_id, str) or not file_id:
            raise ApiError(400, "invalid_request", "Missing fileId.")
        entry = STORE.get(file_id)

        try:
            page_idx = int(payload["pageIdx"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ApiError(400, "invalid_page", "Invalid pageIdx.") from exc
        if page_idx < 0 or page_idx >= entry["page_count"]:
            raise ApiError(400, "invalid_page", "Page index out of range.")

        rot_raw = payload.get("rotation", payload.get("rot", 0))
        extra_rot = normalize_rotation(rot_raw)
        max_dim = clamp_image_dim(payload.get("maxDim"), default_max_dim)
        img_format, mime = parse_image_format(payload.get("format"))
        return file_id, page_idx, extra_rot, max_dim, img_format, mime

    def _handle_thumb(self) -> None:
        payload = self._read_json()
        file_id, page_idx, extra_rot, max_dim, img_format, mime = self._parse_page_render_request(
            payload, DEFAULT_THUMB_MAX_DIM
        )
        cache_key = (file_id, page_idx, extra_rot, max_dim, img_format)
        cached = THUMB_CACHE.get(cache_key)
        if cached is not None:
            self._send_bytes(200, cached, mime)
            return

        entry = STORE.get(file_id)
        with open_pdf_entry(entry) as doc:
            img_bytes = render_page_image(
                doc[page_idx],
                max_dim,
                extra_rotation=extra_rot,
                img_format=img_format,
            )
        THUMB_CACHE.put(cache_key, img_bytes)
        self._send_bytes(200, img_bytes, mime)

    def _handle_preview(self) -> None:
        payload = self._read_json()
        file_id, page_idx, extra_rot, max_dim, img_format, mime = self._parse_page_render_request(
            payload, DEFAULT_PREVIEW_MAX_DIM
        )
        encoding = str(payload.get("encoding", "binary")).strip().lower()
        if encoding not in ("binary", "base64"):
            raise ApiError(400, "invalid_encoding", "encoding must be 'binary' or 'base64'.")

        entry = STORE.get(file_id)
        with open_pdf_entry(entry) as doc:
            img_bytes = render_page_image(
                doc[page_idx],
                max_dim,
                extra_rotation=extra_rot,
                img_format=img_format,
            )

        if encoding == "base64":
            self._send_json(200, {"image": base64.b64encode(img_bytes).decode("ascii")})
            return
        self._send_bytes(200, img_bytes, mime)

    def _handle_export_start(self) -> None:
        payload = self._read_json()
        opts = validate_export_request(payload)
        if not EXPORT_WORKERS.acquire(blocking=False):
            raise ApiError(429, "workers_busy", "All local export workers are busy. Wait for an export to finish, then try again.")
        EXPORT_WORKERS.release()
        job = EXPORT_JOBS.create(opts["filename"], len(opts["order"]))
        worker = threading.Thread(
            target=_run_export_job,
            args=(job.id, opts, job.cancel_event),
            daemon=True,
        )
        worker.start()
        self._send_json(200, {"jobId": job.id})

    def _handle_export_download(self) -> None:
        payload = self._read_json()
        job_id = payload.get("jobId")
        if not isinstance(job_id, str) or not job_id:
            raise ApiError(400, "invalid_request", "Missing jobId.")
        output_path, filename, output_size = EXPORT_JOBS.take_download(job_id)
        self._send_file(
            output_path,
            output_size,
            "application/pdf",
            {"Content-Disposition": build_content_disposition(filename)},
        )

    def _handle_export_cancel(self) -> None:
        payload = self._read_json()
        job_id = payload.get("jobId")
        if not isinstance(job_id, str) or not job_id:
            raise ApiError(400, "invalid_request", "Missing jobId.")
        state = EXPORT_JOBS.cancel(job_id)
        self._send_json(200, {"ok": True, "state": state})

    def _handle_merge(self) -> None:
        payload = self._read_json()
        opts = validate_export_request(payload)
        pdf_out, _warnings = build_export_pdf(opts)
        self._send_bytes(
            200,
            pdf_out,
            "application/pdf",
            {"Content-Disposition": build_content_disposition(opts["filename"])},
        )

    def _handle_clear(self) -> None:
        if self.headers.get("Content-Length") not in (None, "0"):
            self._read_json()
        EXPORT_JOBS.clear()
        THUMB_CACHE.clear()
        STORE.clear()
        self._send_json(200, {"ok": True})

    def log_message(self, format: str, *args) -> None:
        pass


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Local-only PDF combiner and editor.")
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"Preferred localhost port to bind (default: {DEFAULT_PORT}).",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically open the default web browser.",
    )
    args = parser.parse_args(argv)
    if args.port < 0 or args.port > 65535:
        parser.error("--port must be between 0 and 65535.")
    return args


def bind_server(host: str, preferred_port: int) -> LocalPDFServer:
    if preferred_port == 0:
        return LocalPDFServer((host, 0), Handler)
    last_err: OSError | None = None
    for offset in range(PORT_FALLBACK_ATTEMPTS + 1):
        candidate = preferred_port + offset
        if candidate > 65535:
            break
        try:
            return LocalPDFServer((host, candidate), Handler)
        except OSError as exc:
            last_err = exc
    try:
        return LocalPDFServer((host, 0), Handler)
    except OSError as exc:
        raise last_err or exc


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    if not INDEX_PATH.is_file():
        print(f"Error: Missing {INDEX_PATH}. Run app.py from the repository folder.", file=sys.stderr)
        sys.exit(1)

    try:
        server = bind_server(DEFAULT_HOST, args.port)
    except OSError as exc:
        print(f"Error: Could not bind a localhost port (preferred port {args.port}): {exc}", file=sys.stderr)
        if args.port != 0:
            print("Choose another preferred port with --port <number> and try again.", file=sys.stderr)
        sys.exit(1)
    port = server.server_address[1]
    url = f"http://{DEFAULT_HOST}:{port}"
    if args.port != 0 and port != args.port:
        print(f"Preferred port {args.port} was unavailable; using {url} instead.")
    print(f"Running locally at {url} (Press Ctrl+C to stop)")

    timer: threading.Timer | None = None
    if not args.no_browser:
        timer = threading.Timer(0.25, webbrowser.open, args=(url,))
        timer.daemon = True
        timer.start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server...")
    finally:
        if timer is not None:
            timer.cancel()
        server.server_close()
        EXPORT_JOBS.clear()
        THUMB_CACHE.clear()
        STORE.clear()


if __name__ == "__main__":
    main()
