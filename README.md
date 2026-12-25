# pdf-combiner

A local web GUI for combining, rearranging, and encrypting PDFs without uploading them anywhere. It runs a lightweight Python HTTP server on `127.0.0.1:8765` (with automatic port fallback), serves a standalone `index.html` frontend, and uses PyMuPDF to process everything on your machine.

![pdf-combiner web interface](assets/screenshot.png)

## Why I built this

Most online PDF mergers require uploading files to a third-party server, which is compromising for documents with personal or sensitive information. Browser-only JS mergers often struggle with filled interactive forms (like XFA radio buttons) or drop Adobe Acrobat comments. This script handles everything locally in Python and gives you a visual grid to organize pages before exporting.

## What it does

* **Localhost only:** Runs strictly on `127.0.0.1` with zero external network requests or CDN dependencies.
* **Page organization:** Drag and drop single pages to reorder them across multiple PDFs, or toggle **Select Pages** (`Shift + Click` supported) to bulk-delete or drag multiple pages at once.
* **Full-page preview:** Click any thumbnail to open a zoomed preview modal.
* **Form and comment handling:**
  * *Unflattened (default):* Keeps text fields, radio buttons, checkboxes, and Acrobat comments editable. Automatically prefixes internal widget `/T` keys (`p0_`, `p1_`, etc.) via `xref_set_key` so fields from duplicate forms don't overwrite each other.
  * *Flattened:* Renders each page to an image at `300`, `600`, or `1200 DPI` to lock form selections and annotations permanently in place.
* **Privacy options:** Strips hidden document metadata (`Author`, `Title`, `Creator`, `Producer`) and supports optional AES-256 password encryption (up to 40 characters) with a custom output filename (default: `combined.pdf`).

## Keyboard Shortcuts & Controls

* **Left / Right Arrow:** Navigate between pages in the full-page preview modal.
* **Esc:** Close the preview modal.
* **Shift + Click (Select Mode):** Select a range of pages for bulk dragging or deletion.

## Quick Start

### Windows (PowerShell)

If you don't have Git or Python installed yet, install both via `winget` (restart PowerShell afterward so `PATH` updates):

```powershell
winget install -e --id Git.Git
winget install -e --id Python.Python.3.13
```

Clone and launch (creates a local `.venv`, installs `pymupdf`, and opens the browser):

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

### Manual Setup

If you prefer to manage your own environment (requires Python 3.9+ and `pymupdf>=1.24.0`):

```bash
pip install -r requirements.txt
python app.py
```

This starts the server at `http://127.0.0.1:8765` and opens it in your default browser. Press `Ctrl + C` in the terminal to stop it.

## License

Copyright © 2026 Krish Kalantry

Released under the [MIT License](LICENSE).
