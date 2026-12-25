from __future__ import annotations

import base64
import contextlib
import hmac
import json
import os
import re
import secrets
import sys
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pymupdf

BASE_DIR = Path(__file__).resolve().parent
INDEX_PATH = BASE_DIR / "index.html"

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765

ALLOWED_DPIS = {150, 300, 600, 1200}
MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 MB per uploaded PDF
MAX_JSON_BYTES = 2 * 1024 * 1024      # 2 MB per JSON control request
MAX_SESSION_BYTES = 500 * 1024 * 1024 # 500 MB cached PDFs per session
MAX_PIXELS = 180_000_000              # Guard against poster-size OOM at high DPI
MAX_PASSWORD_BYTES = 127              # PDF AES-256 (R5/R6) max password length
THUMB_MAX_DIM = 320
PREVIEW_MAX_DIM = 1400

SESSION_TOKEN = secrets.token_urlsafe(32)


class ApiError(Exception):
    """Structured error returned to the browser as JSON."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class FileStore:
    """Thread-safe in-memory cache of uploaded PDFs for the current session."""

    def __init__(self, max_bytes: int):
        self._lock = threading.Lock()
        self._files: dict[str, dict] = {}
        self._total_bytes = 0
        self._max_bytes = max_bytes

    def add(self, name: str, data: bytes, password: str | None, page_count: int) -> str:
        with self._lock:
            if self._total_bytes + len(data) > self._max_bytes:
                limit_mb = self._max_bytes // (1024 * 1024)
                raise ApiError(
                    413,
                    "session_full",
                    f"Session cache limit ({limit_mb} MB) reached. Click Clear All to free memory.",
                )
            file_id = secrets.token_urlsafe(12)
            self._files[file_id] = {
                "name": name,
                "bytes": data,
                "password": password,
                "page_count": page_count,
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

    def clear(self) -> None:
        with self._lock:
            self._files.clear()
            self._total_bytes = 0


STORE = FileStore(MAX_SESSION_BYTES)


def encode_pdf_string(text: str) -> str:
    """Encode a Python string as a PDF literal string (ASCII) or UTF-16BE hex string."""
    if all(32 <= ord(ch) <= 126 for ch in text):
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        return f"({escaped})"
    return "<FEFF" + text.encode("utf-16-be").hex().upper() + ">"


def normalize_rotation(value) -> int:
    try:
        rot = int(value)
    except (TypeError, ValueError) as exc:
        raise ApiError(400, "invalid_rotation", "Rotation must be 0, 90, 180, or 270.") from exc
    rot %= 360
    if rot not in (0, 90, 180, 270):
        raise ApiError(400, "invalid_rotation", "Rotation must be 0, 90, 180, or 270.")
    return rot


def open_pdf_entry(entry: dict) -> pymupdf.Document:
    """Open a cached PDF entry and authenticate if it requires a password."""
    doc = pymupdf.open(stream=entry["bytes"], filetype="pdf")
    if doc.needs_pass:
        pw = entry.get("password") or ""
        if not pw or doc.authenticate(pw) == 0:
            doc.close()
            raise ApiError(401, "wrong_password", "Stored password could not open the PDF.")
    return doc


def render_page_png(page: pymupdf.Page, max_dim: int, extra_rotation: int = 0) -> bytes:
    """Render a PDF page to PNG bytes capped to max_dim on the longest side."""
    original_rotation = page.rotation
    if extra_rotation:
        page.set_rotation((original_rotation + extra_rotation) % 360)
    try:
        rect = page.rect
        longest = max(rect.width, rect.height, 1.0)
        zoom = min(max(max_dim / longest, 0.05), 2.5)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), annots=True, alpha=False)
        return pix.tobytes("png")
    finally:
        if extra_rotation:
            page.set_rotation(original_rotation)


def has_need_appearances(doc: pymupdf.Document) -> bool:
    """Return True if the document's /AcroForm asks viewers to regenerate appearances."""
    cat = doc.pdf_catalog()
    af_type, af_val = doc.xref_get_key(cat, "AcroForm")
    if af_type == "xref":
        try:
            af_xref = int(af_val.split()[0])
        except (ValueError, IndexError):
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
        try:
            ap_xref = int(ap_val.split()[0])
        except (ValueError, IndexError):
            return True
        n_type, _ = doc.xref_get_key(ap_xref, "N")
        return n_type == "null"
    if ap_type == "dict":
        return "/N" not in ap_val
    return False


def ensure_need_appearances(doc: pymupdf.Document) -> None:
    """Set /AcroForm /NeedAppearances true so viewers display updated editable fields."""
    cat = doc.pdf_catalog()
    af_type, af_val = doc.xref_get_key(cat, "AcroForm")
    if af_type == "xref":
        try:
            af_xref = int(af_val.split()[0])
        except (ValueError, IndexError):
            return
        doc.xref_set_key(af_xref, "NeedAppearances", "true")
    elif af_type == "dict":
        af_xref = doc.get_new_xref()
        doc.update_object(af_xref, af_val)
        doc.xref_set_key(af_xref, "NeedAppearances", "true")
        doc.xref_set_key(cat, "AcroForm", f"{af_xref} 0 R")


def refresh_missing_appearances(doc: pymupdf.Document) -> None:
    """Regenerate widget appearances before baking when missing or flagged stale."""
    force = has_need_appearances(doc)
    for page in doc:
        for widget in page.widgets() or ():
            if widget.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE:
                continue
            if force or widget_missing_appearance(doc, widget):
                with contextlib.suppress(Exception):
                    widget.update()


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
                try:
                    curr = int(p_val.split()[0])
                except (ValueError, IndexError):
                    break
            else:
                break


def is_pdf_bytes(data: bytes) -> bool:
    return b"%PDF-" in data[:1024]


def decode_header_value(raw: str | None) -> str:
    if not raw:
        return ""
    return urllib.parse.unquote(raw)


def build_csp(nonce: str) -> str:
    return (
        f"default-src 'self'; "
        f"script-src 'nonce-{nonce}'; "
        f"style-src 'nonce-{nonce}'; "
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

    def _send_json(self, status: int, obj: dict) -> None:
        self._send_bytes(status, json.dumps(obj).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self) -> None:
        try:
            self._check_host_and_origin()
            path = urllib.parse.urlsplit(self.path).path
            if path == "/favicon.ico":
                self._send_bytes(204, b"", "image/x-icon")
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
        except (BrokenPipeError, ConnectionResetError):
            pass
        except ApiError as err:
            self._send_json(err.status, {"error": err.code, "message": err.message})
        except OSError as err:
            self._send_json(500, {"error": "io_error", "message": str(err)})

    def do_POST(self) -> None:
        try:
            self._check_host_and_origin()
            self._check_csrf()
            path = urllib.parse.urlsplit(self.path).path

            if path == "/upload":
                self._handle_upload()
            elif path == "/preview":
                self._handle_preview()
            elif path == "/merge":
                self._handle_merge()
            elif path == "/clear":
                self._handle_clear()
            else:
                self._send_json(404, {"error": "not_found", "message": "Unknown endpoint."})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except ApiError as err:
            self._send_json(err.status, {"error": err.code, "message": err.message})
        except pymupdf.FileDataError:
            self._send_json(400, {"error": "invalid_pdf", "message": "File could not be parsed as a valid PDF."})
        except Exception as err:
            self._send_json(500, {"error": "server_error", "message": f"Unexpected error: {err}"})

    def _handle_upload(self) -> None:
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype not in ("application/pdf", "application/octet-stream"):
            raise ApiError(415, "unsupported_media_type", "Upload must be a PDF binary.")

        data = self._read_body(MAX_UPLOAD_BYTES)
        if not is_pdf_bytes(data):
            raise ApiError(400, "invalid_pdf", "File does not appear to be a valid PDF.")

        raw_name = decode_header_value(self.headers.get("X-Filename")) or "document.pdf"
        name = Path(raw_name.replace("\\", "/")).name or "document.pdf"
        password = decode_header_value(self.headers.get("X-PDF-Password"))

        with pymupdf.open(stream=data, filetype="pdf") as doc:
            stored_pw: str | None = None
            if doc.needs_pass:
                if not password:
                    raise ApiError(401, "password_required", f"{name} is password-protected.")
                if doc.authenticate(password) == 0:
                    raise ApiError(401, "wrong_password", f"Incorrect password for {name}.")
                stored_pw = password

            if len(doc) == 0:
                raise ApiError(400, "empty_pdf", f"{name} has no pages.")

            thumbs = [
                base64.b64encode(render_page_png(page, THUMB_MAX_DIM)).decode("ascii")
                for page in doc
            ]
            page_count = len(doc)

        file_id = STORE.add(name, data, stored_pw, page_count)
        self._send_json(200, {"fileId": file_id, "name": name, "pageCount": page_count, "thumbs": thumbs})

    def _handle_preview(self) -> None:
        payload = self._read_json()
        file_id = payload.get("fileId")
        if not isinstance(file_id, str):
            raise ApiError(400, "invalid_request", "Missing fileId.")
        entry = STORE.get(file_id)

        try:
            page_idx = int(payload["pageIdx"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ApiError(400, "invalid_page", "Invalid pageIdx.") from exc
        if page_idx < 0 or page_idx >= entry["page_count"]:
            raise ApiError(400, "invalid_page", "Page index out of range.")

        extra_rot = normalize_rotation(payload.get("rotation", 0))
        with open_pdf_entry(entry) as doc:
            png = render_page_png(doc[page_idx], PREVIEW_MAX_DIM, extra_rot)
        self._send_json(200, {"image": base64.b64encode(png).decode("ascii")})

    def _handle_clear(self) -> None:
        if self.headers.get("Content-Length") not in (None, "0"):
            self._read_json()
        STORE.clear()
        self._send_json(200, {"ok": True})

    def _validate_order(self, raw_order) -> list[tuple[str, int, int]]:
        if not isinstance(raw_order, list) or not raw_order:
            raise ApiError(400, "empty_order", "No pages selected to export.")
        validated: list[tuple[str, int, int]] = []
        for item in raw_order:
            if not isinstance(item, dict):
                raise ApiError(400, "invalid_order", "Malformed page entry.")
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
            extra_rot = normalize_rotation(item.get("rotation", 0))
            validated.append((file_id, page_idx, extra_rot))
        return validated

    def _handle_merge(self) -> None:
        payload = self._read_json()
        order = self._validate_order(payload.get("order"))

        mode = payload.get("formMode", "editable")
        if mode not in ("editable", "bake", "raster"):
            raise ApiError(400, "invalid_mode", "Invalid formMode.")

        field_scope = payload.get("fieldScope", "page")
        if field_scope not in ("page", "file"):
            raise ApiError(400, "invalid_scope", "Invalid fieldScope.")

        dpi = payload.get("dpi", 300)
        try:
            dpi = int(dpi)
        except (TypeError, ValueError) as exc:
            raise ApiError(400, "invalid_dpi", "Invalid DPI value.") from exc
        if dpi not in ALLOWED_DPIS:
            raise ApiError(400, "invalid_dpi", "DPI must be 150, 300, 600, or 1200.")

        password = payload.get("password", "")
        if not isinstance(password, str):
            raise ApiError(400, "invalid_password", "Password must be text.")
        if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
            raise ApiError(
                400,
                "invalid_password",
                f"Password exceeds the PDF AES-256 limit of {MAX_PASSWORD_BYTES} UTF-8 bytes.",
            )

        strip_meta = bool(payload.get("stripMeta", True))
        zoom = dpi / 72.0

        with contextlib.ExitStack() as stack:
            out_doc = stack.enter_context(pymupdf.open())
            src_docs: dict[str, pymupdf.Document] = {}

            def get_src_doc(fid: str) -> pymupdf.Document:
                if fid not in src_docs:
                    src_docs[fid] = stack.enter_context(open_pdf_entry(STORE.get(fid)))
                return src_docs[fid]

            if mode == "raster":
                for file_id, page_idx, extra_rot in order:
                    src_page = get_src_doc(file_id)[page_idx]
                    rect = src_page.rect
                    px_w = rect.width * zoom
                    px_h = rect.height * zoom
                    if px_w * px_h > MAX_PIXELS:
                        raise ApiError(
                            400,
                            "page_too_large",
                            f"Page {page_idx + 1} is too large to rasterize at {dpi} DPI. Choose a lower DPI or Vector Flatten.",
                        )
                    pix = src_page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), annots=True, alpha=False)
                    new_page = out_doc.new_page(width=rect.width, height=rect.height)
                    new_page.insert_image(new_page.rect, stream=pix.tobytes("png"))
                    if extra_rot:
                        new_page.set_rotation(extra_rot)

            elif mode == "bake":
                # Bake each source PDF once with its own /AcroForm and /DR resources intact,
                # in unrotated coordinate space, then insert the requested pages and rotations.
                baked_docs: dict[str, pymupdf.Document] = {}
                for file_id, page_idx, extra_rot in order:
                    if file_id not in baked_docs:
                        bdoc = stack.enter_context(open_pdf_entry(STORE.get(file_id)))
                        refresh_missing_appearances(bdoc)
                        saved_rotations = [pg.rotation for pg in bdoc]
                        for pg in bdoc:
                            if pg.rotation:
                                pg.set_rotation(0)
                        bdoc.bake(annots=True, widgets=True)
                        for pg, rot in zip(bdoc, saved_rotations):
                            if rot:
                                pg.set_rotation(rot)
                        baked_docs[file_id] = bdoc
                    out_doc.insert_pdf(baked_docs[file_id], from_page=page_idx, to_page=page_idx)
                    if extra_rot:
                        out_page = out_doc[-1]
                        out_page.set_rotation((out_page.rotation + extra_rot) % 360)

            elif field_scope == "file":
                # Keep multi-page linked fields connected within each copy of a source file,
                # while isolating separate uploaded files and duplicated pages.
                file_groups: dict[str, list[dict]] = {}
                group_counter = 0
                needs_appearances = False

                for file_id, page_idx, extra_rot in order:
                    groups = file_groups.setdefault(file_id, [])
                    target_group = next((g for g in groups if page_idx not in g["seen"]), None)
                    if target_group is None:
                        prefix = f"g{group_counter}"
                        group_counter += 1
                        gdoc = stack.enter_context(open_pdf_entry(STORE.get(file_id)))
                        visited: set[int] = set()
                        for pg in gdoc:
                            prefix_widget_names(gdoc, pg, prefix, visited)
                        if not needs_appearances and (
                            has_need_appearances(gdoc)
                            or any(
                                widget_missing_appearance(gdoc, w)
                                for pg in gdoc
                                for w in (pg.widgets() or ())
                            )
                        ):
                            needs_appearances = True
                        target_group = {"doc": gdoc, "seen": set()}
                        groups.append(target_group)

                    target_group["seen"].add(page_idx)
                    out_doc.insert_pdf(target_group["doc"], from_page=page_idx, to_page=page_idx)
                    if extra_rot:
                        out_page = out_doc[-1]
                        out_page.set_rotation((out_page.rotation + extra_rot) % 360)

                if needs_appearances:
                    ensure_need_appearances(out_doc)

            else:
                # Per-page isolation: parse each source file once, rename widgets on a 1-page temp copy.
                needs_appearances = False
                for out_idx, (file_id, page_idx, extra_rot) in enumerate(order):
                    src_doc = get_src_doc(file_id)
                    with pymupdf.open() as tmp:
                        tmp.insert_pdf(src_doc, from_page=page_idx, to_page=page_idx)
                        prefix_widget_names(tmp, tmp[0], f"p{out_idx}", set())
                        if not needs_appearances and (
                            has_need_appearances(src_doc)
                            or any(widget_missing_appearance(tmp, w) for w in (tmp[0].widgets() or ()))
                        ):
                            needs_appearances = True
                        out_doc.insert_pdf(tmp)
                    if extra_rot:
                        out_page = out_doc[-1]
                        out_page.set_rotation((out_page.rotation + extra_rot) % 360)

                if needs_appearances:
                    ensure_need_appearances(out_doc)

            if strip_meta:
                out_doc.set_metadata({})
                out_doc.del_xml_metadata()
            else:
                first_doc = get_src_doc(order[0][0])
                out_doc.set_metadata(first_doc.metadata or {})

            garbage_level = 2 if mode == "raster" else 4
            if password:
                owner_pw = secrets.token_urlsafe(32)
                perms = (
                    pymupdf.PDF_PERM_ACCESSIBILITY
                    | pymupdf.PDF_PERM_PRINT
                    | pymupdf.PDF_PERM_COPY
                )
                if mode == "editable":
                    perms |= pymupdf.PDF_PERM_FORM | pymupdf.PDF_PERM_ANNOTATE
                pdf_out = out_doc.tobytes(
                    garbage=garbage_level,
                    deflate=True,
                    encryption=pymupdf.PDF_ENCRYPT_AES_256,
                    user_pw=password,
                    owner_pw=owner_pw,
                    permissions=perms,
                )
            else:
                pdf_out = out_doc.tobytes(garbage=garbage_level, deflate=True)

        self._send_bytes(200, pdf_out, "application/pdf")

    def log_message(self, format: str, *args) -> None:
        pass


def main() -> None:
    if not INDEX_PATH.is_file():
        print(f"Error: Missing {INDEX_PATH}. Run app.py from the repository folder.", file=sys.stderr)
        sys.exit(1)

    try:
        server = LocalPDFServer((DEFAULT_HOST, DEFAULT_PORT), Handler)
    except OSError:
        server = LocalPDFServer((DEFAULT_HOST, 0), Handler)

    port = server.server_address[1]
    url = f"http://{DEFAULT_HOST}:{port}"
    print(f"Running locally at {url} (Press Ctrl+C to stop)")

    timer = threading.Timer(0.25, webbrowser.open, args=(url,))
    timer.daemon = True
    timer.start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server...")
    finally:
        timer.cancel()
        server.server_close()
        STORE.clear()


if __name__ == "__main__":
    main()
