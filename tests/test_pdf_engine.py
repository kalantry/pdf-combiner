from __future__ import annotations

import concurrent.futures
import http.client
import json
from unittest import mock
import re
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from pathlib import Path

import pymupdf

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import app  # noqa: E402


# ---------------------------------------------------------------------------
# Synthetic PDF generators (no binary fixtures committed)
# ---------------------------------------------------------------------------


def make_pdf_bytes(
    pages: list[tuple[float, float, int, str]],
    *,
    password: str | None = None,
    metadata: dict | None = None,
    xmp: str | None = None,
    embedded_file: tuple[str, bytes] | None = None,
) -> bytes:
    """Create a synthetic PDF from a list of (width, height, rotation, text)."""
    with pymupdf.open() as doc:
        for width, height, rotation, text in pages:
            page = doc.new_page(width=width, height=height)
            if text:
                page.insert_text((72, 72), text, fontsize=14, color=(0.1, 0.2, 0.6))
            # Draw a colored rectangle so raster/grayscale checks see real pixel content.
            page.draw_rect(
                pymupdf.Rect(72, 100, min(width - 72, 220), min(height - 72, 180)),
                color=(0.8, 0.1, 0.1),
                fill=(0.2, 0.7, 0.3),
            )
            if rotation:
                page.set_rotation(rotation)
        if metadata is not None:
            doc.set_metadata(metadata)
        if xmp is not None:
            doc.set_xml_metadata(xmp)
        if embedded_file is not None:
            emb_name, emb_bytes = embedded_file
            doc.embfile_add(emb_name, emb_bytes)

        save_kwargs: dict = {}
        if password is not None:
            save_kwargs = {
                "encryption": pymupdf.PDF_ENCRYPT_AES_256,
                "user_pw": password,
                "owner_pw": "owner-" + password,
                "permissions": pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_COPY,
            }
        return doc.tobytes(**save_kwargs)


def make_zero_page_pdf_bytes() -> bytes:
    """Minimal valid PDF structure containing a /Pages tree with /Count 0."""
    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return bytes(out)


def make_form_with_shared_parent_radio_pdf() -> bytes:
    """Create a 2-page PDF with a text field and a radio group sharing a /Parent dict.

    Structure:
      - Page 1: text field 'full_name', radio option 'optA' (child of shared /Parent 'choice_group')
      - Page 2: text field 'city', radio option 'optB' (child of shared /Parent 'choice_group')
    """
    with pymupdf.open() as doc:
        p1 = doc.new_page(width=612, height=792)
        p1.insert_text((72, 60), "Form Page 1", fontsize=14)
        txt1 = pymupdf.Widget()
        txt1.field_name = "full_name"
        txt1.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        txt1.field_value = "Alice Example"
        txt1.rect = pymupdf.Rect(72, 90, 260, 114)
        p1.add_widget(txt1)

        p2 = doc.new_page(width=612, height=792)
        p2.insert_text((72, 60), "Form Page 2", fontsize=14)
        txt2 = pymupdf.Widget()
        txt2.field_name = "city"
        txt2.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        txt2.field_value = "New York"
        txt2.rect = pymupdf.Rect(72, 90, 260, 114)
        p2.add_widget(txt2)

        # Build a genuine PDF radio button group with a shared /Parent dict across pages 1 and 2.
        parent_xref = doc.get_new_xref()
        kid1_xref = doc.get_new_xref()
        kid2_xref = doc.get_new_xref()

        # Simple normal appearance streams for Off and selected states.
        off_ap = doc.get_new_xref()
        doc.update_object(
            off_ap,
            "<< /Type /XObject /Subtype /Form /BBox [0 0 18 18] /Resources << >> >>",
        )
        doc.update_stream(off_ap, b"q 0.5 w 1 1 16 16 re S Q")

        on_ap_a = doc.get_new_xref()
        doc.update_object(
            on_ap_a,
            "<< /Type /XObject /Subtype /Form /BBox [0 0 18 18] /Resources << >> >>",
        )
        doc.update_stream(on_ap_a, b"q 0.5 w 1 1 16 16 re S 0 0 0 rg 5 5 8 8 re f Q")

        on_ap_b = doc.get_new_xref()
        doc.update_object(
            on_ap_b,
            "<< /Type /XObject /Subtype /Form /BBox [0 0 18 18] /Resources << >> >>",
        )
        doc.update_stream(on_ap_b, b"q 0.5 w 1 1 16 16 re S 0 0 0 rg 5 5 8 8 re f Q")

        # Parent field dict (Ff 49152 = Radio (1<<15) | NoToggleToOff (1<<14))
        doc.update_object(
            parent_xref,
            f"<< /FT /Btn /Ff 49152 /T (choice_group) /V /OptA /Kids [{kid1_xref} 0 R {kid2_xref} 0 R] >>",
        )
        p1_xref = doc[0].xref
        p2_xref = doc[1].xref
        doc.update_object(
            kid1_xref,
            (
                f"<< /Type /Annot /Subtype /Widget /Parent {parent_xref} 0 R "
                f"/P {p1_xref} 0 R /Rect [72 140 90 158] /AS /OptA "
                f"/AP << /N << /OptA {on_ap_a} 0 R /Off {off_ap} 0 R >> >> >>"
            ),
        )
        doc.update_object(
            kid2_xref,
            (
                f"<< /Type /Annot /Subtype /Widget /Parent {parent_xref} 0 R "
                f"/P {p2_xref} 0 R /Rect [72 140 90 158] /AS /Off "
                f"/AP << /N << /OptB {on_ap_b} 0 R /Off {off_ap} 0 R >> >> >>"
            ),
        )

        # Append kid widgets to each page's /Annots array.
        for page_xref, kid_xref in ((p1_xref, kid1_xref), (p2_xref, kid2_xref)):
            a_type, a_val = doc.xref_get_key(page_xref, "Annots")
            if a_type == "array":
                new_val = a_val.rstrip()[:-1] + f" {kid_xref} 0 R]"
                doc.xref_set_key(page_xref, "Annots", new_val)
            elif a_type == "xref":
                ax = int(a_val.split()[0])
                arr_obj = doc.xref_object(ax).rstrip()
                doc.update_object(ax, arr_obj[:-1] + f" {kid_xref} 0 R]")
            else:
                doc.xref_set_key(page_xref, "Annots", f"[{kid_xref} 0 R]")

        # Append parent field xref to /AcroForm /Fields (handle both indirect and inline dicts).
        cat = doc.pdf_catalog()
        af_type, af_val = doc.xref_get_key(cat, "AcroForm")
        if af_type == "xref":
            af_xref = int(af_val.split()[0])
        elif af_type == "dict":
            af_xref = doc.get_new_xref()
            doc.update_object(af_xref, af_val)
            doc.xref_set_key(cat, "AcroForm", f"{af_xref} 0 R")
        else:
            af_xref = doc.get_new_xref()
            doc.update_object(af_xref, "<< /Fields [] >>")
            doc.xref_set_key(cat, "AcroForm", f"{af_xref} 0 R")

        f_type, f_val = doc.xref_get_key(af_xref, "Fields")
        if f_type == "array":
            new_fields = f_val.rstrip()[:-1] + f" {parent_xref} 0 R]"
            doc.xref_set_key(af_xref, "Fields", new_fields)
        elif f_type == "xref":
            fx = int(f_val.split()[0])
            arr_obj = doc.xref_object(fx).rstrip()
            doc.update_object(fx, arr_obj[:-1] + f" {parent_xref} 0 R]")
        else:
            doc.xref_set_key(af_xref, "Fields", f"[{parent_xref} 0 R]")

        return doc.tobytes()


def make_form_with_annot_pdf() -> bytes:
    """Create a 1-page PDF with searchable text, a filled text widget, and a text annotation."""
    with pymupdf.open() as doc:
        page = doc.new_page(width=612, height=792)
        page.insert_text((72, 72), "Searchable Baker Street 221B", fontsize=14)
        w = pymupdf.Widget()
        w.field_name = "applicant"
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_value = "Sherlock"
        w.rect = pymupdf.Rect(72, 110, 250, 136)
        page.add_widget(w)
        page.add_text_annot((300, 120), "Reviewer comment here")
        return doc.tobytes()


def make_xfa_pdf() -> bytes:
    """Create a synthetic PDF whose /AcroForm dict contains an /XFA entry."""
    with pymupdf.open() as doc:
        page = doc.new_page(width=612, height=792)
        page.insert_text((72, 72), "XFA placeholder", fontsize=12)
        xfa_stream = doc.get_new_xref()
        doc.update_object(xfa_stream, "<< >>")
        doc.update_stream(xfa_stream, b"<xdp:xdp xmlns:xdp='http://ns.adobe.com/xdp/'></xdp:xdp>")
        af_xref = doc.get_new_xref()
        doc.update_object(af_xref, f"<< /Fields [] /XFA {xfa_stream} 0 R >>")
        doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"{af_xref} 0 R")
        return doc.tobytes()


# ---------------------------------------------------------------------------
# Live server test base
# ---------------------------------------------------------------------------


class LiveServerTestCase(unittest.TestCase):
    server: app.LocalPDFServer
    port: int
    thread: threading.Thread
    tmpdir: tempfile.TemporaryDirectory[str]

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.server = app.bind_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)
        app.EXPORT_JOBS.clear()
        app.THUMB_CACHE.clear()
        app.STORE.clear()
        cls.tmpdir.cleanup()

    def setUp(self) -> None:
        app.EXPORT_JOBS.clear()
        app.THUMB_CACHE.clear()
        app.STORE.clear()

    def _request(
        self,
        method: str,
        path: str,
        *,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
        include_csrf: bool = True,
    ) -> tuple[int, http.client.HTTPMessage, bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            hdrs: dict[str, str] = {"Host": f"127.0.0.1:{self.port}"}
            if include_csrf:
                hdrs["X-CSRF-Token"] = app.SESSION_TOKEN
            if headers:
                hdrs.update(headers)
            conn.request(method, path, body=body, headers=hdrs)
            resp = conn.getresponse()
            data = resp.read()
            return resp.status, resp.headers, data
        finally:
            conn.close()

    def _post_json(
        self,
        path: str,
        payload: dict,
        *,
        include_csrf: bool = True,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, http.client.HTTPMessage, bytes]:
        raw = json.dumps(payload).encode("utf-8")
        hdrs = {"Content-Type": "application/json"}
        if headers:
            hdrs.update(headers)
        return self._request("POST", path, body=raw, headers=hdrs, include_csrf=include_csrf)

    def _upload_pdf(
        self,
        pdf_bytes: bytes,
        filename: str = "doc.pdf",
        password: str | None = None,
    ) -> tuple[int, http.client.HTTPMessage, dict]:
        hdrs = {
            "Content-Type": "application/pdf",
            "X-Filename": urllib.parse.quote(filename, safe=""),
        }
        if password is not None:
            hdrs["X-PDF-Password"] = urllib.parse.quote(password, safe="")
        status, resp_hdrs, data = self._request("POST", "/upload", body=pdf_bytes, headers=hdrs)
        return status, resp_hdrs, json.loads(data.decode("utf-8"))

    def _write_temp_pdf(self, name: str, data: bytes) -> Path:
        path = Path(self.tmpdir.name) / name
        path.write_bytes(data)
        return path

    def _run_async_export(self, payload: dict) -> tuple[dict, bytes, http.client.HTTPMessage]:
        status, _, start_data = self._post_json("/export/start", payload)
        self.assertEqual(status, 200, start_data.decode("utf-8", errors="replace"))
        job_id = json.loads(start_data.decode("utf-8"))["jobId"]

        deadline = time.monotonic() + 30
        job_status: dict = {}
        while time.monotonic() < deadline:
            st, _, st_data = self._request("GET", f"/export/status?jobId={urllib.parse.quote(job_id)}")
            self.assertEqual(st, 200, st_data.decode("utf-8", errors="replace"))
            job_status = json.loads(st_data.decode("utf-8"))
            if job_status["state"] in ("done", "error", "cancelled"):
                break
            time.sleep(0.02)
        self.assertEqual(job_status.get("state"), "done", f"Unexpected export state: {job_status}")

        dl_st, dl_hdrs, dl_bytes = self._post_json("/export/download", {"jobId": job_id})
        self.assertEqual(dl_st, 200, dl_bytes.decode("utf-8", errors="replace"))
        return job_status, dl_bytes, dl_hdrs


# ---------------------------------------------------------------------------
# Phase 5 Test Cases
# ---------------------------------------------------------------------------


class TestPDFEngine(LiveServerTestCase):
    def test_00_export_temp_file_streaming_and_download_cleanup(self) -> None:
        pdf_bytes = make_pdf_bytes([(612, 792, 0, "Disk-backed export")])
        _, _, uploaded = self._upload_pdf(pdf_bytes, "disk_export.pdf")
        status, _, response = self._post_json(
            "/export/start",
            {"order": [{"fileId": uploaded["fileId"], "pageIdx": 0, "rotation": 0}]},
        )
        self.assertEqual(status, 200)
        job_id = json.loads(response)["jobId"]
        deadline = time.monotonic() + 10
        job = None
        while time.monotonic() < deadline:
            with app.EXPORT_JOBS._lock:
                job = app.EXPORT_JOBS._jobs.get(job_id)
                if job and job.state == "done":
                    break
            time.sleep(0.01)
        self.assertIsNotNone(job)
        self.assertEqual(job.state, "done")
        output_path = job.output_path
        self.assertTrue(output_path)
        self.assertTrue(Path(output_path).is_file())
        self.assertGreater(Path(output_path).stat().st_size, 0)
        status, headers, data = self._post_json("/export/download", {"jobId": job_id})
        self.assertEqual(status, 200)
        self.assertTrue(data.startswith(b"%PDF-"))
        self.assertEqual(int(headers["Content-Length"]), len(data))
        deadline = time.monotonic() + 1
        while Path(output_path).exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertFalse(Path(output_path).exists())

    def test_00_export_temp_file_cleanup_on_cancel_and_expiry(self) -> None:
        store = app.ExportJobStore(max_jobs=4, ttl_seconds=0.01)
        cancelled = store.create("cancelled.pdf", 1)
        cancel_path = Path(self.tmpdir.name) / "cancelled-export.pdf"
        cancel_path.write_bytes(b"%PDF-test")
        cancelled.output_path = str(cancel_path)
        cancelled.state = "running"
        store.finish_cancelled(cancelled.id)
        self.assertFalse(cancel_path.exists())

        expired = store.create("expired.pdf", 1)
        expiry_path = Path(self.tmpdir.name) / "expired-export.pdf"
        expiry_path.write_bytes(b"%PDF-test")
        store.finish_success(expired.id, str(expiry_path), [])
        self.assertTrue(expiry_path.exists())
        time.sleep(0.02)
        with self.assertRaises(app.ApiError):
            store.get_status(expired.id)
        self.assertFalse(expiry_path.exists())

    # 1. Security & Route Hygiene
    def test_01_security_and_route_hygiene(self) -> None:
        for forbidden_path in ("/app.py", "/.git/config", "/README.md"):
            status, _, _ = self._request("GET", forbidden_path, include_csrf=False)
            self.assertEqual(status, 404, f"Expected 404 for {forbidden_path}, got {status}")

        # Spoofed Host header -> 403
        st_host, _, _ = self._request(
            "GET", "/", headers={"Host": "evil.com"}, include_csrf=False
        )
        self.assertEqual(st_host, 403)

        # Spoofed Origin header -> 403
        st_origin, _, _ = self._request(
            "POST",
            "/clear",
            body=b"",
            headers={"Origin": "https://evil.com"},
            include_csrf=True,
        )
        self.assertEqual(st_origin, 403)

        # Missing/wrong X-CSRF-Token on POST and GET API routes -> 403
        for method, path, body in (
            ("GET", "/export/status?jobId=abc", None),
            ("POST", "/upload", b"%PDF-1.4"),
            ("POST", "/export/start", b"{}"),
            ("POST", "/clear", b""),
        ):
            st_missing, _, _ = self._request(
                method, path, body=body, include_csrf=False
            )
            self.assertEqual(st_missing, 403, f"Missing CSRF not rejected on {method} {path}")
            st_wrong, _, _ = self._request(
                method,
                path,
                body=body,
                headers={"X-CSRF-Token": "wrong-token"},
                include_csrf=False,
            )
            self.assertEqual(st_wrong, 403, f"Wrong CSRF not rejected on {method} {path}")

        # Dynamic CSP nonce matching inline <script> and <style>
        st1, hdrs1, html1_bytes = self._request("GET", "/", include_csrf=False)
        st2, hdrs2, html2_bytes = self._request("GET", "/", include_csrf=False)
        self.assertEqual(st1, 200)
        self.assertEqual(st2, 200)

        csp1 = hdrs1.get("Content-Security-Policy", "")
        csp2 = hdrs2.get("Content-Security-Policy", "")
        m1_script = re.search(r"script-src 'nonce-([^']+)'", csp1)
        m1_style = re.search(r"style-src 'nonce-([^']+)'", csp1)
        m2_script = re.search(r"script-src 'nonce-([^']+)'", csp2)
        self.assertIsNotNone(m1_script, f"Missing script nonce in CSP: {csp1}")
        self.assertIsNotNone(m1_style, f"Missing style nonce in CSP: {csp1}")
        self.assertIsNotNone(m2_script, f"Missing script nonce in CSP: {csp2}")
        nonce1 = m1_script.group(1)
        nonce2 = m2_script.group(1)
        self.assertEqual(nonce1, m1_style.group(1))
        self.assertNotEqual(nonce1, nonce2)

        html1 = html1_bytes.decode("utf-8")
        self.assertIn(f'<script nonce="{nonce1}">', html1)
        self.assertIn(f'<style nonce="{nonce1}">', html1)
        self.assertNotIn("__CSP_NONCE__", html1)
        self.assertNotIn("__CSRF_TOKEN__", html1)

    # 2. Input Edge Cases & Pending Unlock
    def test_02_input_edge_cases_and_pending_unlock(self) -> None:
        # Empty body -> 400
        st, _, _ = self._request(
            "POST",
            "/upload",
            body=b"",
            headers={"Content-Type": "application/pdf", "X-Filename": "empty.pdf"},
        )
        self.assertEqual(st, 400)

        # Non-PDF bytes -> 400
        st, _, _ = self._upload_pdf(b"hello world, not a pdf", "notpdf.pdf")
        self.assertEqual(st, 400)

        # Corrupt PDF -> 400
        st, _, _ = self._upload_pdf(b"%PDF-1.4\n1 0 obj\n<< /Broken", "corrupt.pdf")
        self.assertEqual(st, 400)

        # 0-page PDF -> 400
        st, _, body = self._upload_pdf(make_zero_page_pdf_bytes(), "zero.pdf")
        self.assertEqual(st, 400)
        self.assertEqual(body.get("error"), "empty_pdf")

        # Encrypted PDF upload -> 401 with pendingId
        enc_bytes = make_pdf_bytes([(612, 792, 0, "Secret PDF")], password="open-sesame")
        self._write_temp_pdf("encrypted.pdf", enc_bytes)
        st, _, body = self._upload_pdf(enc_bytes, "encrypted.pdf")
        self.assertEqual(st, 401)
        self.assertEqual(body.get("error"), "password_required")
        pending_id = body.get("pendingId")
        self.assertTrue(pending_id)
        self.assertGreater(app.STORE._total_bytes, 0)

        # Wrong password via /unlock -> 401, still recoverable without re-upload
        st_bad, _, raw_bad = self._post_json(
            "/unlock", {"pendingId": pending_id, "password": "wrong-password"}
        )
        body_bad = json.loads(raw_bad.decode("utf-8"))
        self.assertEqual(st_bad, 401)
        self.assertEqual(body_bad.get("error"), "wrong_password")
        self.assertEqual(body_bad.get("pendingId"), pending_id)

        # Right password via /unlock -> 200 + metadata
        st_ok, _, raw_ok = self._post_json(
            "/unlock", {"pendingId": pending_id, "password": "open-sesame"}
        )
        body_ok = json.loads(raw_ok.decode("utf-8"))
        self.assertEqual(st_ok, 200)
        self.assertTrue(body_ok.get("wasEncrypted"))
        self.assertEqual(body_ok.get("pageCount"), 1)
        file_id = body_ok["fileId"]
        self.assertEqual(app.STORE._total_bytes, len(enc_bytes))

        # /delete-file frees session bytes
        st_del, _, del_body = self._post_json("/delete-file", {"fileId": file_id})
        self.assertEqual(st_del, 200)
        self.assertTrue(json.loads(del_body.decode("utf-8"))["deleted"])
        self.assertEqual(app.STORE._total_bytes, 0)

        # Second /delete-file -> 404
        st_del2, _, _ = self._post_json("/delete-file", {"fileId": file_id})
        self.assertEqual(st_del2, 404)

        # /discard-pending cleans up pending bytes
        st_p, _, body_p = self._upload_pdf(enc_bytes, "encrypted2.pdf")
        self.assertEqual(st_p, 401)
        pid2 = body_p["pendingId"]
        self.assertEqual(app.STORE._total_bytes, len(enc_bytes))

        st_disc, _, disc_data = self._post_json("/discard-pending", {"pendingId": pid2})
        self.assertEqual(st_disc, 200)
        self.assertTrue(json.loads(disc_data.decode("utf-8"))["discarded"])
        self.assertEqual(app.STORE._total_bytes, 0)

        st_after, _, _ = self._post_json(
            "/unlock", {"pendingId": pid2, "password": "open-sesame"}
        )
        self.assertEqual(st_after, 404)

    # 3. Filename Sanitization
    def test_03_filename_sanitization(self) -> None:
        cases = [
            ("../../CON.pdf", "combined.pdf"),
            ("a:b*c?d<e>f|g.pdf", "abcdefg.pdf"),
            ("report. . .pdf  ", "report.pdf"),
            ("trailing...   ", "trailing.pdf"),
            ("résumé_日本語.pdf", "résumé_日本語.pdf"),
        ]
        for raw, expected in cases:
            safe = app.sanitize_output_filename(raw)
            self.assertEqual(safe, expected, f"sanitize_output_filename({raw!r}) -> {safe!r}")
            disp = app.build_content_disposition(raw)
            self.assertTrue(disp.startswith("attachment; "), disp)
            self.assertIn('filename="', disp)
            expected_utf8 = urllib.parse.quote(expected, safe="")
            self.assertIn(f"filename*=UTF-8''{expected_utf8}", disp)
            # ASCII header value check (http.client requires latin-1/ASCII encodable header)
            disp.encode("ascii")

        # Also verify over HTTP download with a Unicode filename
        pdf_bytes = make_pdf_bytes([(612, 792, 0, "Unicode name test")])
        _, _, up = self._upload_pdf(pdf_bytes, "src.pdf")
        _, _, hdrs = self._run_async_export(
            {
                "order": [{"fileId": up["fileId"], "pageIdx": 0, "rotation": 0}],
                "outputFilename": "résumé_日本語.pdf",
            }
        )
        disp = hdrs.get("Content-Disposition", "")
        self.assertIn(
            f"filename*=UTF-8''{urllib.parse.quote('résumé_日本語.pdf', safe='')}", disp
        )

    # 4. Merge, Reorder, Blank Page & Rotation
    def test_04_merge_reorder_blank_and_rotation(self) -> None:
        letter_bytes = make_pdf_bytes([(612, 792, 0, "Portrait Letter")])
        landscape_bytes = make_pdf_bytes([(792, 612, 0, "Landscape Page")])
        a4_bytes = make_pdf_bytes([(595, 842, 0, "A4 Page")])

        _, _, up_letter = self._upload_pdf(letter_bytes, "letter.pdf")
        _, _, up_land = self._upload_pdf(landscape_bytes, "landscape.pdf")
        _, _, up_a4 = self._upload_pdf(a4_bytes, "a4.pdf")

        order = [
            {"fileId": up_a4["fileId"], "pageIdx": 0, "rotation": 90},
            {"isBlank": True, "widthPt": 612, "heightPt": 792, "rotation": 0},
            {"fileId": up_letter["fileId"], "pageIdx": 0, "rotation": 180},
            {"fileId": up_land["fileId"], "pageIdx": 0, "rotation": 270},
            {"fileId": up_letter["fileId"], "pageIdx": 0, "rotation": 0},  # duplicate
        ]
        expected_dims = [
            (842, 595),  # A4 rotated 90
            (612, 792),  # Blank US Letter
            (612, 792),  # Letter rotated 180
            (612, 792),  # Landscape rotated 270
            (612, 792),  # Duplicate Letter unrotated
        ]

        for mode in ("editable", "bake", "raster"):
            payload = {
                "order": order,
                "formMode": mode,
                "dpi": 150,
                "rasterFormat": "png",
            }
            _, out_bytes, _ = self._run_async_export(payload)
            with pymupdf.open(stream=out_bytes, filetype="pdf") as out_doc:
                self.assertEqual(len(out_doc), 5, f"Wrong page count in {mode} mode")
                for idx, (exp_w, exp_h) in enumerate(expected_dims):
                    rect = out_doc[idx].rect
                    self.assertAlmostEqual(
                        rect.width, exp_w, delta=1.5, msg=f"{mode} page {idx} width"
                    )
                    self.assertAlmostEqual(
                        rect.height, exp_h, delta=1.5, msg=f"{mode} page {idx} height"
                    )
                # Verify blank page has no text and no images
                self.assertEqual(out_doc[1].get_text().strip(), "")
                self.assertEqual(len(out_doc[1].get_images()), 0)

                if mode in ("editable", "bake"):
                    self.assertIn("A4 Page", out_doc[0].get_text())
                    self.assertIn("Portrait Letter", out_doc[2].get_text())
                    self.assertIn("Landscape Page", out_doc[3].get_text())
                    self.assertIn("Portrait Letter", out_doc[4].get_text())

    # 5. Form Isolation & /Parent Safety
    def test_05_form_isolation_and_parent_safety(self) -> None:
        form_bytes = make_form_with_shared_parent_radio_pdf()
        self._write_temp_pdf("form_parent.pdf", form_bytes)
        _, _, up = self._upload_pdf(form_bytes, "form_parent.pdf")
        fid = up["fileId"]
        self.assertTrue(up["hasAcroform"])

        # Insert the 2-page PDF twice: [p0, p1, p0, p1]
        order = [
            {"fileId": fid, "pageIdx": 0, "rotation": 0},
            {"fileId": fid, "pageIdx": 1, "rotation": 0},
            {"fileId": fid, "pageIdx": 0, "rotation": 0},
            {"fileId": fid, "pageIdx": 1, "rotation": 0},
        ]

        # Page mode: duplicated widgets have distinct /T names (no value collision)
        _, page_bytes, _ = self._run_async_export(
            {"order": order, "formMode": "editable", "fieldScope": "page"}
        )
        with pymupdf.open(stream=page_bytes, filetype="pdf") as out_doc:
            text_names = []
            radio_names = []
            for p_idx in range(4):
                for w in out_doc[p_idx].widgets() or ():
                    if w.field_type == pymupdf.PDF_WIDGET_TYPE_TEXT:
                        text_names.append(w.field_name)
                    elif w.field_type == pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON:
                        radio_names.append(w.field_name)
            self.assertEqual(len(text_names), 4, f"Unexpected text widgets: {text_names}")
            self.assertEqual(len(set(text_names)), 4, f"Text names collided: {text_names}")
            self.assertEqual(len(radio_names), 4, f"Unexpected radio widgets: {radio_names}")
            self.assertEqual(len(set(radio_names)), 4, f"Radio names collided: {radio_names}")

        # File mode: copy 1 fields stay linked internally while copy 2 fields are isolated from copy 1
        _, file_bytes, _ = self._run_async_export(
            {"order": order, "formMode": "editable", "fieldScope": "file"}
        )
        with pymupdf.open(stream=file_bytes, filetype="pdf") as out_doc:
            page_radios: list[list[str]] = []
            page_texts: list[list[str]] = []
            for p_idx in range(4):
                r_names = [
                    w.field_name
                    for w in (out_doc[p_idx].widgets() or ())
                    if w.field_type == pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON
                ]
                t_names = [
                    w.field_name
                    for w in (out_doc[p_idx].widgets() or ())
                    if w.field_type == pymupdf.PDF_WIDGET_TYPE_TEXT
                ]
                page_radios.append(r_names)
                page_texts.append(t_names)

            self.assertEqual(len(page_radios[0]), 1)
            self.assertEqual(len(page_radios[1]), 1)
            self.assertEqual(len(page_radios[2]), 1)
            self.assertEqual(len(page_radios[3]), 1)
            # Copy 1 radio buttons share the same linked field name.
            self.assertEqual(page_radios[0][0], page_radios[1][0])
            # Copy 2 radio buttons share the same linked field name.
            self.assertEqual(page_radios[2][0], page_radios[3][0])
            # Copy 1 and Copy 2 radio groups are isolated from each other.
            self.assertNotEqual(page_radios[0][0], page_radios[2][0])
            # Text fields in Copy 1 and Copy 2 are isolated from each other.
            self.assertNotEqual(page_texts[0][0], page_texts[2][0])
            self.assertNotEqual(page_texts[1][0], page_texts[3][0])

    # 6. Bake vs Raster
    def test_06_bake_vs_raster_and_max_pixels(self) -> None:
        annot_bytes = make_form_with_annot_pdf()
        _, _, up = self._upload_pdf(annot_bytes, "annot.pdf")
        fid = up["fileId"]

        # Vector Flatten (bake): zero interactive widgets/annots, text remains searchable
        _, bake_bytes, _ = self._run_async_export(
            {"order": [{"fileId": fid, "pageIdx": 0, "rotation": 0}], "formMode": "bake"}
        )
        with pymupdf.open(stream=bake_bytes, filetype="pdf") as bdoc:
            page = bdoc[0]
            self.assertEqual(list(page.widgets() or ()), [])
            self.assertEqual(list(page.annots() or ()), [])
            self.assertIn("Searchable Baker Street 221B", page.get_text())

        # Raster JPEG grayscale
        _, jpg_bytes, _ = self._run_async_export(
            {
                "order": [{"fileId": fid, "pageIdx": 0, "rotation": 0}],
                "formMode": "raster",
                "dpi": 150,
                "rasterFormat": "jpeg",
                "grayscale": True,
            }
        )
        with pymupdf.open(stream=jpg_bytes, filetype="pdf") as rdoc:
            page = rdoc[0]
            self.assertEqual(list(page.widgets() or ()), [])
            self.assertEqual(list(page.annots() or ()), [])
            self.assertEqual(page.get_text().strip(), "")
            imgs = page.get_images(full=True)
            self.assertEqual(len(imgs), 1)
            img_info = rdoc.extract_image(imgs[0][0])
            self.assertIn(img_info["ext"], ("jpeg", "jpg"))
            self.assertEqual(img_info["colorspace"], 1)  # DeviceGray

        # Raster PNG color
        _, png_bytes, _ = self._run_async_export(
            {
                "order": [{"fileId": fid, "pageIdx": 0, "rotation": 0}],
                "formMode": "raster",
                "dpi": 150,
                "rasterFormat": "png",
                "grayscale": False,
            }
        )
        with pymupdf.open(stream=png_bytes, filetype="pdf") as pdoc:
            page = pdoc[0]
            self.assertEqual(page.get_text().strip(), "")
            imgs = page.get_images(full=True)
            self.assertEqual(len(imgs), 1)
            img_info = pdoc.extract_image(imgs[0][0])
            self.assertEqual(img_info["ext"], "png")
            self.assertEqual(img_info["colorspace"], 3)  # DeviceRGB

        # Poster-sized page exceeding MAX_PIXELS -> 400 (not 500/crash)
        poster_bytes = make_pdf_bytes([(10000, 10000, 0, "Huge poster")])
        _, _, up_poster = self._upload_pdf(poster_bytes, "poster.pdf")
        st_huge, _, body_huge = self._post_json(
            "/export/start",
            {
                "order": [{"fileId": up_poster["fileId"], "pageIdx": 0, "rotation": 0}],
                "formMode": "raster",
                "dpi": 150,
            },
        )
        self.assertEqual(st_huge, 400)
        self.assertEqual(json.loads(body_huge.decode("utf-8")).get("error"), "page_too_large")

    def test_06b_selective_raster_page_ranges(self) -> None:
        pdf_bytes = make_pdf_bytes([(612, 792, 0, f"Page {i}") for i in range(3)])
        _, _, uploaded = self._upload_pdf(pdf_bytes, "selective.pdf")
        payload = {
            "order": [{"fileId": uploaded["fileId"], "pageIdx": i, "rotation": 0} for i in range(3)],
            "formMode": "raster",
            "dpi": 150,
            "rasterFormat": "jpeg",
            "jpegQuality": 70,
            "rasterOverrides": "2:300/95",
        }
        opts = app.validate_export_request(payload)
        self.assertEqual([item["rasterDpi"] for item in opts["order"]], [150, 300, 150])
        self.assertEqual([item["rasterJpegQuality"] for item in opts["order"]], [70, 95, 70])
        _, output_bytes, _ = self._run_async_export(payload)
        with pymupdf.open(stream=output_bytes, filetype="pdf") as out_doc:
            image_widths = []
            for page in out_doc:
                image_xref = page.get_images(full=True)[0][0]
                image_widths.append(out_doc.extract_image(image_xref)["width"])
        self.assertEqual(image_widths[1], image_widths[0] * 2)

    # 7. Privacy & Metadata
    def test_07_privacy_metadata_embedded_and_bookmarks(self) -> None:
        xmp_xml = (
            '<?xpacket begin="" id="W5M0MpCehiHzreSzNTczkc9d"?>'
            '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
            '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
            '<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">'
            "<dc:title>Secret XMP Title</dc:title>"
            "</rdf:Description></rdf:RDF></x:xmpmeta>"
            '<?xpacket end="w"?>'
        )
        meta_in = {
            "title": "Confidential Info Title",
            "author": "Jane Doe",
            "subject": "Private Subject",
        }
        doc_a = make_pdf_bytes(
            [(612, 792, 0, "Doc A p1"), (612, 792, 0, "Doc A p2")],
            metadata=meta_in,
            xmp=xmp_xml,
            embedded_file=("secret.txt", b"top secret attachment"),
        )
        doc_b = make_pdf_bytes([(612, 792, 0, "Doc B p1")])

        _, _, up_a = self._upload_pdf(doc_a, "Alpha Report.pdf")
        _, _, up_b = self._upload_pdf(doc_b, "Beta Annex.pdf")
        self.assertTrue(up_a["hasMetadata"])
        self.assertTrue(up_a["hasEmbeddedFiles"])

        _, out_bytes, _ = self._run_async_export(
            {
                "order": [
                    {"fileId": up_a["fileId"], "pageIdx": 0, "rotation": 0},
                    {"fileId": up_a["fileId"], "pageIdx": 1, "rotation": 0},
                    {"fileId": up_b["fileId"], "pageIdx": 0, "rotation": 0},
                ],
                "formMode": "editable",
                "stripMeta": True,
                "stripEmbedded": True,
                "addBookmarks": True,
            }
        )
        with pymupdf.open(stream=out_bytes, filetype="pdf") as out_doc:
            out_meta = out_doc.metadata or {}
            non_synth = {
                k: v
                for k, v in out_meta.items()
                if k not in ("format", "encryption") and str(v or "").strip()
            }
            self.assertEqual(non_synth, {}, f"Info metadata not stripped: {non_synth}")
            self.assertEqual((out_doc.get_xml_metadata() or "").strip(), "")
            self.assertEqual(out_doc.embfile_count(), 0)
            self.assertEqual(
                out_doc.get_toc(),
                [
                    [1, "Alpha Report", 1],
                    [1, "Beta Annex", 3],
                ],
            )

    # 8. AES-256 Encryption (including UTF-8)
    def test_08_aes256_utf8_encryption(self) -> None:
        pdf_bytes = make_pdf_bytes([(612, 792, 0, "Encrypted export test")])
        _, _, up = self._upload_pdf(pdf_bytes, "plain.pdf")

        for utf8_pw in ("pässwörd_日本語_🔒", "é" * 63):
            self.assertLessEqual(len(utf8_pw.encode("utf-8")), 127)
            _, enc_bytes, _ = self._run_async_export(
                {
                    "order": [{"fileId": up["fileId"], "pageIdx": 0, "rotation": 0}],
                    "password": utf8_pw,
                }
            )
            with pymupdf.open(stream=enc_bytes, filetype="pdf") as doc:
                self.assertTrue(doc.needs_pass)
                self.assertEqual(doc.authenticate("wrong-pass"), 0)
                self.assertNotEqual(doc.authenticate(utf8_pw), 0)
                self.assertIn("Encrypted export test", doc[0].get_text())

        # >127 UTF-8 bytes (even if <127 Unicode characters!) -> 400
        too_long_pw = "é" * 64  # 64 chars, 128 UTF-8 bytes
        self.assertLess(len(too_long_pw), 127)
        self.assertGreater(len(too_long_pw.encode("utf-8")), 127)
        st, _, err_body = self._post_json(
            "/export/start",
            {
                "order": [{"fileId": up["fileId"], "pageIdx": 0, "rotation": 0}],
                "password": too_long_pw,
            },
        )
        self.assertEqual(st, 400)
        self.assertEqual(json.loads(err_body.decode("utf-8")).get("error"), "invalid_password")

    # 9. Warnings Detection
    def test_09_xfa_warning_detection(self) -> None:
        xfa_bytes = make_xfa_pdf()
        _, _, up = self._upload_pdf(xfa_bytes, "xfa_form.pdf")
        self.assertTrue(up["hasXfa"])

        job_status, _, _ = self._run_async_export(
            {
                "order": [{"fileId": up["fileId"], "pageIdx": 0, "rotation": 0}],
                "formMode": "editable",
            }
        )
        warnings = job_status.get("warnings") or []
        self.assertTrue(
            any("XFA" in w for w in warnings), f"Expected XFA warning, got: {warnings}"
        )

    # 10. Async Export Job + Cancel + Concurrency
    def test_10_async_export_cancel_and_concurrent_thumbs(self) -> None:
        # 20-page PDF
        pages = [(612, 792, 0, f"Concurrent Page {i + 1}") for i in range(20)]
        twenty_bytes = make_pdf_bytes(pages)
        _, _, up = self._upload_pdf(twenty_bytes, "twenty.pdf")
        fid = up["fileId"]

        # Start -> poll -> download -> verify job cleanup afterward
        st, _, start_data = self._post_json(
            "/export/start",
            {"order": [{"fileId": fid, "pageIdx": 0, "rotation": 0}], "formMode": "editable"},
        )
        self.assertEqual(st, 200)
        job_id = json.loads(start_data.decode("utf-8"))["jobId"]

        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            ss, _, sdata = self._request("GET", f"/export/status?jobId={urllib.parse.quote(job_id)}")
            self.assertEqual(ss, 200)
            if json.loads(sdata.decode("utf-8"))["state"] == "done":
                break
            time.sleep(0.01)

        dl_st, dl_hdrs, dl_bytes = self._post_json("/export/download", {"jobId": job_id})
        self.assertEqual(dl_st, 200)
        self.assertTrue(dl_bytes.startswith(b"%PDF-"))
        self.assertIn("Content-Disposition", dl_hdrs)

        # Verify cleanup after download
        st_after_dl, _, _ = self._request(
            "GET", f"/export/status?jobId={urllib.parse.quote(job_id)}"
        )
        self.assertEqual(st_after_dl, 404)
        st_redl, _, _ = self._post_json("/export/download", {"jobId": job_id})
        self.assertEqual(st_redl, 404)

        # Test /export/cancel with a heavier 20-page 300 DPI raster export
        cancel_order = [{"fileId": fid, "pageIdx": i, "rotation": 0} for i in range(20)]
        st_c, _, c_start = self._post_json(
            "/export/start",
            {
                "order": cancel_order,
                "formMode": "raster",
                "dpi": 300,
                "rasterFormat": "png",
            },
        )
        self.assertEqual(st_c, 200)
        c_job_id = json.loads(c_start.decode("utf-8"))["jobId"]
        cancel_st, _, cancel_body = self._post_json("/export/cancel", {"jobId": c_job_id})
        self.assertEqual(cancel_st, 200)
        cancel_info = json.loads(cancel_body.decode("utf-8"))
        self.assertTrue(cancel_info["ok"])
        self.assertIn(cancel_info["state"], ("cancelling", "cancelled", "done"))

        deadline = time.monotonic() + 20
        final_state = ""
        while time.monotonic() < deadline:
            ss, _, sdata = self._request("GET", f"/export/status?jobId={urllib.parse.quote(c_job_id)}")
            self.assertEqual(ss, 200)
            final_state = json.loads(sdata.decode("utf-8"))["state"]
            if final_state in ("cancelled", "done", "error"):
                break
            time.sleep(0.02)
        self.assertIn(final_state, ("cancelled", "done"), f"Unexpected cancel state: {final_state}")
        if final_state == "cancelled":
            dl_cancelled, _, _ = self._post_json("/export/download", {"jobId": c_job_id})
            self.assertEqual(dl_cancelled, 409)

        # 16 concurrent /thumb requests against the 20-page PDF
        def fetch_thumb(page_idx: int) -> tuple[int, bytes]:
            status, _, data = self._post_json(
                "/thumb",
                {"fileId": fid, "pageIdx": page_idx, "maxDim": 240, "format": "png"},
            )
            return status, data

        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
            results = list(pool.map(fetch_thumb, range(16)))

        for idx, (status, data) in enumerate(results):
            self.assertEqual(status, 200, f"Thumb {idx} failed with status {status}")
            self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"), f"Thumb {idx} not a valid PNG")

    def test_11_mid_job_export_cancellation(self) -> None:
        pdf_bytes = make_pdf_bytes([(612, 792, 0, f"Cancel page {i}") for i in range(6)])
        _, _, uploaded = self._upload_pdf(pdf_bytes, "mid_cancel.pdf")
        entered = threading.Event()

        def slow_build(opts, cancel_event=None, progress_cb=None, output_path=None):
            progress_cb(2, len(opts["order"]))
            entered.set()
            if not cancel_event.wait(timeout=5):
                raise AssertionError("Cancellation was not delivered to the running export")
            raise app._ExportCancelled()

        payload = {
            "order": [{"fileId": uploaded["fileId"], "pageIdx": i, "rotation": 0} for i in range(6)],
            "formMode": "editable",
        }
        with mock.patch.object(app, "build_export_pdf", side_effect=slow_build):
            status, _, start_body = self._post_json("/export/start", payload)
            self.assertEqual(status, 200)
            job_id = json.loads(start_body)["jobId"]
            self.assertTrue(entered.wait(timeout=5), "Export worker never reached its mid-job checkpoint")
            status, _, cancel_body = self._post_json("/export/cancel", {"jobId": job_id})
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(cancel_body)["state"], "cancelling")
            deadline = time.monotonic() + 5
            final_state = ""
            while time.monotonic() < deadline:
                status, _, body = self._request("GET", f"/export/status?jobId={urllib.parse.quote(job_id)}")
                self.assertEqual(status, 200)
                final_state = json.loads(body)["state"]
                if final_state in ("cancelled", "error"):
                    break
                time.sleep(0.01)
        self.assertEqual(final_state, "cancelled")

    def test_12_oversized_cumulative_raster_rejected(self) -> None:
        page_count = 36
        pdf_bytes = make_pdf_bytes([(612, 792, 0, f"Cumulative page {i}") for i in range(page_count)])
        _, _, uploaded = self._upload_pdf(pdf_bytes, "cumulative_raster.pdf")
        status, _, body = self._post_json(
            "/export/start",
            {
                "order": [{"fileId": uploaded["fileId"], "pageIdx": i, "rotation": 0} for i in range(page_count)],
                "formMode": "raster",
                "dpi": 600,
            },
        )
        self.assertEqual(status, 413)
        self.assertEqual(json.loads(body)["error"], "raster_memory_limit")

    def test_13_watermark_page_numbers_and_source_toc_mapping(self) -> None:
        with pymupdf.open() as source:
            for idx in range(3):
                page = source.new_page(width=612, height=792)
                page.insert_text((72, 72), f"Source page {idx + 1}")
            source.set_toc([[1, "Keep chapter", 2], [1, "Deleted chapter", 3]])
            source_bytes = source.tobytes()
        _, _, uploaded = self._upload_pdf(source_bytes, "toc_source.pdf")
        _, output, _ = self._run_async_export(
            {
                "order": [
                    {"fileId": uploaded["fileId"], "pageIdx": 1, "rotation": 0},
                    {"fileId": uploaded["fileId"], "pageIdx": 0, "rotation": 0},
                ],
                "formMode": "editable",
                "watermarkText": "INTERNAL",
                "watermarkPosition": "diagonal",
                "watermarkOpacity": 0.25,
                "pageNumberText": "Page {n} of {total}",
                "pageNumberPosition": "footer",
                "pageNumberStart": 7,
                "mergeSourceToc": True,
            },
        )
        with pymupdf.open(stream=output, filetype="pdf") as result:
            self.assertIn("INTERNAL", result[0].get_text())
            self.assertIn("Page 7 of 2", result[0].get_text())
            self.assertIn("Page 8 of 2", result[1].get_text())
            toc = result.get_toc()
            self.assertTrue(any(row[1] == "Keep chapter" and row[2] == 1 for row in toc), toc)
            self.assertFalse(any(row[1] == "Deleted chapter" for row in toc), toc)


if __name__ == "__main__":
    unittest.main()
