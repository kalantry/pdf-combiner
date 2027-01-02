# pdf-combiner

A local web GUI for combining, rearranging, and encrypting PDFs without uploading them anywhere. It runs a lightweight Python HTTP server on `127.0.0.1:8765` (with automatic port fallback), serves a local HTML/CSS/JavaScript frontend, and uses PyMuPDF to process everything on your machine.

![pdf-combiner web interface](assets/screenshot.png)

## Why I built this

Most online PDF mergers require uploading files to a third-party server, which is compromising for documents with personal or sensitive information. Browser-only JS mergers often struggle with filled interactive forms or drop Adobe Acrobat comments. This tool handles everything locally in Python and gives you a clean visual workspace to organize pages before exporting.

## What it does

* **Localhost only:** Runs strictly on `127.0.0.1` with zero external network requests, CDNs, or build tools.
* **Page organization:** Drag and drop single pages or selected groups across multiple PDFs (with edge auto-scrolling), rotate pages, duplicate pages, insert blank US Letter pages, reverse or sort A–Z, and undo/redo (`Ctrl/Cmd+Z`, `Ctrl/Cmd+Shift+Z` / `Ctrl+Y`).
* **Sources rail & lazy rendering:** Thumbnails load lazily on scroll with a bounded concurrency pool. The inspector rail lists loaded PDFs with status badges (`Form`, `XFA`, `Signed`, `Unlocked`), click-to-highlight/select, and deferred remove/clear with inline Undo.
* **Encrypted input PDFs:** Unlock password-protected PDFs in place without re-uploading large files on wrong-password retries.
* **Full-page preview:** Click any thumbnail to open a zoomed preview (`Fit` / `100%` / `200%`) with adjacent-page prefetching, rotation, deletion, and a page metadata strip.
* **Form and comment handling:**
  * *Editable (default):* Keeps text fields, radio buttons, checkboxes, and comments editable with searchable text. Choose **Per page** isolation (safest when duplicating the same form) or **Per file** isolation (keeps multi-page linked fields connected within each copy).
  * *Vector Flatten (`bake`):* Locks form selections and comments permanently into vector graphics while keeping text searchable.
  * *Rasterize:* Converts each page to a static image at `150`, `300`, `600`, or `1200 DPI` in **JPEG** or **PNG** (with optional **Grayscale**). Removes selectable text and interactive forms.
* **Raster controls:** Rasterize at `150`, `300`, `600`, or `1200 DPI` with JPEG/PNG and optional grayscale. Selective output-page overrides use `1-3:600/90; 8:300/80` (range:DPI/JPEG quality); page and cumulative pixel safeguards reject unsafe exports.
* **Watermarks, numbering & TOCs:** Add diagonal/header/footer text watermarks with opacity, page numbering using `{n}` and `{total}`, source-file bookmarks, or remapped source PDF TOCs.
* **Privacy & output options:** Strip document Info/XMP metadata, embedded files, JavaScript, page/annotation actions and attachment annotations. Choose compression and a sanitized filename; optionally encrypt with AES-256 (up to **127 UTF-8 bytes**).
* **Export presets:** Save, apply, rename, or delete settings presets in browser `localStorage`. Presets remain in that browser and are not sent to the local server.
* **Managed exports:** Jobs report progress and support cancellation. Completed PDFs are written to temporary files, streamed on download, and cleaned up on download, failure, cancellation, expiry, clear, and normal server shutdown. Stale files older than one day are removed at startup.
* **Async export & Export Selected Only:** Non-blocking export progress bar with real-time page counts, cooperative **Cancel**, and an option to export only selected pages. Includes **System / Light / Dark** theme support.

## Caveats & Honest Notes

* **Dynamic XFA forms:** PyMuPDF detects XFA forms and warns on export. Dynamic XFA forms may lose interactive behavior when merged and require Adobe Acrobat (or flattening/printing to PDF beforehand).
* **Digital signatures:** Merging, rotating, or flattening a digitally signed PDF invalidates existing cryptographic signatures. The app flags signed PDFs in the Sources rail and warns during export.

## Keyboard Shortcuts & Controls

* **Left / Right Arrow:** Navigate between pages in the preview modal.
* **R:** Rotate the current page 90° clockwise in the preview modal.
* **Delete / Backspace:** Remove the current page (in preview) or selected pages (in Select mode).
* **Ctrl / Cmd + Z:** Undo.
* **Ctrl / Cmd + Shift + Z** (or **Ctrl + Y**): Redo.
* **Shift + Click (Select mode):** Select a range of pages.
* **Ctrl / Cmd + Click (Select mode):** Toggle individual pages in the selection.
* **?:** Toggle the keyboard shortcuts overlay.
* **Enter / Space on a page card:** Open its preview.
* **Esc:** Close open modals, exit Select mode, or close the mobile inspector drawer.

## Quick Start

### Windows (PowerShell)

The launcher supports Python 3.9 or newer. Python 3.13 is the recommended version for a fresh Windows setup. If you don't have Git or Python installed yet, install both via `winget`. If Python isn't visible to the current PowerShell session yet, `run.bat` also checks Python's registered install location:

```powershell
winget install -e --id Git.Git
winget install -e --id Python.Python.3.13
```

Clone and launch. On first run, the launcher creates a local `.venv` and installs the dependencies from `requirements.txt`; later runs reinstall only when that file changes. The app opens in your browser automatically:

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

### Manual Setup & CLI Flags

If you prefer to manage your own environment (requires Python 3.9+ and `pymupdf>=1.24.0,<2`):

```bash
pip install -r requirements.txt
python app.py
```

Optional CLI flags (also forwarded by `run.bat` and `run.sh`):

* `--port <number>`: Preferred localhost port (default `8765`; automatically increments up to 10 ports before falling back to an ephemeral port).
* `--no-browser`: Start the server without automatically opening a browser tab.

This starts the server at `http://127.0.0.1:8765`. Press `Ctrl + C` in the terminal to stop it.

## License

Copyright © 2027 Krish Kalantry

Released under the [MIT License](LICENSE).
