# pdf-combiner

A local web GUI for combining, rearranging, rotating, and encrypting PDFs without uploading them anywhere. It runs a lightweight Python server (`app.py`) on `127.0.0.1:8765` (with automatic port fallback), serves a standalone local frontend (`index.html`), and uses PyMuPDF to process everything on your machine.

![pdf-combiner web interface](assets/screenshot.png)

## Why I built this

Most online PDF mergers require uploading files to a third-party server, which is compromising for documents with personal or sensitive information. Browser-only JS mergers often drop Adobe Acrobat comments or struggle with filled interactive AcroForm fields. This tool handles everything locally in Python and gives you a visual grid to organize pages before exporting.

> **Note:** Dynamic XFA XML forms (some legacy government/PDF forms) are not merged across PDFs by PyMuPDF; standard AcroForm fields and Acrobat comments are supported.

## What it does

* **Localhost only & hardened:** Runs strictly on `127.0.0.1` with zero external network requests or CDN dependencies, plus a per-session CSRF token, `Host`/`Origin` validation, `Cache-Control: no-store`, and a strict Content Security Policy.
* **Fast session caching:** Uploads each PDF once into local memory per session rather than re-sending base64 payloads on every preview or export. Encrypted input PDFs prompt for their password when loaded.
* **Page organization:** Color-coded source cards, drag-and-drop reordering with drop indicators, per-page rotation (90° CW), page duplication, single/bulk deletion, and **Select Pages** mode (`Shift + Click` for ranges). Includes **Undo** (`Ctrl + Z`).
* **Full-page preview:** Click any thumbnail to open a zoomed preview modal with `Fit`/`100%` toggle and rotate button.
* **Three form & comment modes:**
  * *Editable (default):* Keeps text fields, radio buttons, checkboxes, and Acrobat comments editable. Prefixes internal widget `/T` keys across the full `/Parent` chain—either **Per page** (safest for duplicate forms) or **Per file** (preserves multi-page linked fields within each copy of a PDF).
  * *Vector Flatten:* Uses PyMuPDF `bake()` to lock forms and comments directly into vector page content while keeping text searchable and selectable.
  * *Rasterize:* Renders each page to a static PNG at `150`, `300`, `600`, or `1200 DPI` to burn content permanently into images.
* **Privacy & encryption:** Strips both Info dictionary and XMP XML metadata (`Author`, `Title`, `Creator`, `Producer`, XMP packet) and supports optional AES-256 password encryption (up to 127 UTF-8 bytes) with a custom output filename (default: `combined.pdf`).

## Keyboard Shortcuts & Controls

* **Left / Right Arrow:** Navigate between pages in the preview modal.
* **R:** Rotate the current page 90° clockwise in the preview modal.
* **Esc:** Close the preview modal (or exit Select Pages mode).
* **Shift + Click (Select Mode):** Select a range of pages for bulk moving, rotation, duplication, or deletion.
* **Delete / Backspace (Select Mode):** Delete selected pages.
* **Ctrl + Z / Cmd + Z:** Undo the last page edit or reorder.

## Quick Start

### Windows (PowerShell)

If you don't have Git or Python installed yet, install both via `winget` (restart PowerShell afterward so `PATH` updates):

```powershell
winget install -e --id Git.Git
winget install -e --id Python.Python.3.13
```

Clone and launch (creates `.venv` and installs `pymupdf` only if missing—normal launches work offline):

```powershell
git clone https://github.com/kalantry/pdf-combiner
cd pdf-combiner
.\run.bat
```

### macOS / Linux

```bash
git clone https://github.com/kalantry/pdf-combiner
cd pdf-combiner
bash run.sh
```

*(On Debian/Ubuntu, make sure `python3-venv` is installed if `.venv` creation fails.)*

### Manual Setup

If you prefer to manage your own environment (requires Python 3.9+ and `pymupdf>=1.24.0,<2`):

```bash
pip install -r requirements.txt
python app.py
```

This starts the server at `http://127.0.0.1:8765` and opens it in your default browser. Press `Ctrl + C` in the terminal to stop it.

## License

Copyright © 2026 Krish Kalantry

Released under the [MIT License](LICENSE).
