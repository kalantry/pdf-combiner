import base64
import io
import json
import secrets
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
import pymupdf

HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Local Python PDF Studio</title>
  <style>
    body { font-family: system-ui, sans-serif; background: #0f172a; color: #f8fafc; margin: 0; padding: 24px; }
    .container { max-width: 1100px; margin: 0 auto; }
    header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; border-bottom: 1px solid #334155; padding-bottom: 16px; }
    h1 { font-size: 1.4rem; margin: 0; }
    .badge { background: #065f46; color: #6ee7b7; padding: 4px 10px; border-radius: 999px; font-size: 0.8rem; font-weight: 600; }
    .dropzone { border: 2px dashed #475569; border-radius: 12px; padding: 26px; text-align: center; background: #1e293b; cursor: pointer; }
    .dropzone:hover, .dropzone.dragover { border-color: #38bdf8; background: #1e3a5f; }
    .controls { display: flex; gap: 14px; align-items: center; margin: 16px 0; flex-wrap: wrap; }
    .export-bar { display: flex; gap: 12px; align-items: center; background: #1e293b; border: 1px solid #334155; padding: 12px 16px; border-radius: 10px; margin: 16px 0; flex-wrap: wrap; }
    .bulk-bar { display: flex; gap: 10px; align-items: center; background: #1e293b; border: 1px solid #334155; padding: 10px 14px; border-radius: 8px; margin-bottom: 14px; flex-wrap: wrap; }
    .bulk-bar.hidden { display: none; }
    button { background: #2563eb; color: white; border: none; padding: 9px 16px; border-radius: 8px; font-weight: 600; cursor: pointer; font-size: 0.88rem; }
    button:hover { background: #1d4ed8; }
    button:disabled { background: #475569; cursor: not-allowed; }
    button.secondary { background: #334155; }
    button.secondary:hover { background: #475569; }
    button.active-mode { background: #0284c7; box-shadow: 0 0 0 2px #38bdf8; }
    button.danger { background: #dc2626; }
    button.danger:hover { background: #b91c1c; }
    label { display: flex; align-items: center; gap: 6px; font-size: 0.9rem; cursor: pointer; }
    select, input[type="text"], input[type="password"] {
      background: #0f172a; color: #f8fafc; border: 1px solid #475569;
      padding: 7px 10px; border-radius: 6px; font-size: 0.85rem;
    }
    input[type="text"]:focus, input[type="password"]:focus { outline: none; border-color: #38bdf8; }
    select:disabled, input:disabled { opacity: 0.5; cursor: not-allowed; }

    .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(165px, 1fr)); gap: 16px; margin-top: 12px; }
    .card { background: #1e293b; border: 2px solid #334155; border-radius: 8px; padding: 10px; text-align: center; cursor: grab; position: relative; user-select: none; transition: border-color 0.15s, transform 0.1s; }
    .card.selected { border-color: #38bdf8; background: #172e4d; box-shadow: 0 0 0 1px #38bdf8; }
    .card.dragging { opacity: 0.4; border: 2px dashed #38bdf8; }
    .card img { width: 100%; height: auto; border-radius: 4px; background: white; display: block; margin-bottom: 8px; cursor: zoom-in; pointer-events: auto; }
    .select-mode .card img { cursor: pointer; }
    .card-info { font-size: 0.75rem; color: #94a3b8; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .sel-badge { position: absolute; top: 6px; left: 6px; background: #0284c7; color: white; border-radius: 6px; padding: 2px 7px; font-size: 0.72rem; font-weight: 700; display: none; }
    .card.selected .sel-badge { display: block; }
    .del-btn { position: absolute; top: 6px; right: 6px; background: #ef4444; color: white; border: none; border-radius: 50%; width: 22px; height: 22px; font-size: 12px; cursor: pointer; padding: 0; z-index: 2; }

    /* Full-page Preview Modal */
    .modal { position: fixed; inset: 0; background: rgba(2, 6, 23, 0.88); display: flex; flex-direction: column; align-items: center; justify-content: center; z-index: 100; padding: 20px; }
    .modal.hidden { display: none; }
    .modal-header { display: flex; align-items: center; gap: 14px; background: #1e293b; padding: 10px 18px; border-radius: 10px; margin-bottom: 12px; border: 1px solid #334155; }
    .modal-body { max-width: 92vw; max-height: 82vh; overflow: auto; background: #1e293b; padding: 12px; border-radius: 10px; border: 1px solid #334155; }
    .modal-body img { display: block; max-width: 100%; height: auto; background: white; border-radius: 4px; }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <h1>Local PDF Combiner & Page Organizer</h1>
      <span class="badge">100% Localhost • Zero External Requests</span>
    </header>

    <div class="dropzone" id="dropzone">
      <p><strong>Click to select PDFs</strong> or drag and drop multiple files here</p>
      <p style="font-size: 0.85rem; color: #94a3b8;">Click a page to preview • Toggle "Select Pages" to bulk-delete or drag multiple pages together</p>
      <input type="file" id="fileInput" accept=".pdf,application/pdf" multiple hidden>
    </div>

    <div class="controls">
      <label><input type="checkbox" id="flattenForms"> Flatten into static image (locks forms/comments)</label>
      <label>
        Burn DPI:
        <select id="dpiSelect" disabled>
          <option value="300" selected>300 DPI (Standard - Recommended)</option>
          <option value="600">600 DPI (High / Slower)</option>
          <option value="1200">1200 DPI (Ultra / Large File)</option>
        </select>
      </label>
      <label><input type="checkbox" id="stripMeta" checked> Strip hidden metadata</label>
    </div>

    <div class="export-bar">
      <label>
        Filename:
        <input type="text" id="fileNameInput" value="combined.pdf" placeholder="combined.pdf" style="width: 190px;">
      </label>
      <label>
        <input type="checkbox" id="encryptCheck"> Encrypt (AES-256)
      </label>
      <input type="password" id="passwordInput" maxlength="40" placeholder="Max 40 chars..." disabled style="width: 180px;">
      <button id="togglePwBtn" type="button" class="secondary" disabled style="padding: 7px 10px; font-size: 0.8rem;">Show</button>

      <div style="margin-left: auto; display: flex; gap: 10px; align-items: center;">
        <span id="status" style="font-size: 0.9rem; color: #38bdf8;"></span>
        <button id="clearBtn" class="secondary" disabled>Clear All</button>
        <button id="mergeBtn" disabled>Export Combined PDF</button>
      </div>
    </div>

    <div class="bulk-bar hidden" id="bulkBar">
      <button id="selectModeBtn" type="button" class="secondary" style="padding: 6px 14px; font-size: 0.84rem;">Select Pages: OFF</button>
      <button id="selectAllBtn" type="button" class="secondary hidden" style="padding: 6px 12px; font-size: 0.82rem;">Select All</button>
      <button id="deselectAllBtn" type="button" class="secondary hidden" style="padding: 6px 12px; font-size: 0.82rem;">Clear Selection</button>
      <button id="deleteSelectedBtn" type="button" class="danger hidden" disabled style="padding: 6px 12px; font-size: 0.82rem;">Delete Selected (0)</button>
      <span id="bulkHint" style="font-size: 0.82rem; color: #94a3b8; margin-left: auto;">Click any page to view full-size preview</span>
    </div>

    <div class="grid" id="pageGrid"></div>

    <div class="grid" id="pageGrid"></div>
        <footer style="margin-top: 40px; padding-top: 16px; border-top: 1px solid #334155; text-align: center; font-size: 0.82rem; color: #64748b;">
          Copyright © 2026 Krish Kalantry
        </footer>
    </div>

  </div>

  <!-- Full-Page Preview Modal -->
  <div class="modal hidden" id="previewModal">
    <div class="modal-header">
      <button id="prevPageBtn" type="button" class="secondary" style="padding: 6px 12px;">← Prev</button>
      <span id="previewTitle" style="font-size: 0.9rem; font-weight: 600;">Page Preview</span>
      <button id="nextPageBtn" type="button" class="secondary" style="padding: 6px 12px;">Next →</button>
      <button id="closeModalBtn" type="button" class="danger" style="padding: 6px 12px;">Close (Esc)</button>
    </div>
    <div class="modal-body">
      <img id="previewImg" src="" alt="Full page preview">
    </div>
  </div>

  <script>
    const dropzone = document.getElementById('dropzone');
    const fileInput = document.getElementById('fileInput');
    const pageGrid = document.getElementById('pageGrid');
    const mergeBtn = document.getElementById('mergeBtn');
    const clearBtn = document.getElementById('clearBtn');
    const flattenForms = document.getElementById('flattenForms');
    const dpiSelect = document.getElementById('dpiSelect');
    const fileNameInput = document.getElementById('fileNameInput');
    const encryptCheck = document.getElementById('encryptCheck');
    const passwordInput = document.getElementById('passwordInput');
    const togglePwBtn = document.getElementById('togglePwBtn');
    const statusEl = document.getElementById('status');

    const bulkBar = document.getElementById('bulkBar');
    const selectModeBtn = document.getElementById('selectModeBtn');
    const selectAllBtn = document.getElementById('selectAllBtn');
    const deselectAllBtn = document.getElementById('deselectAllBtn');
    const deleteSelectedBtn = document.getElementById('deleteSelectedBtn');
    const bulkHint = document.getElementById('bulkHint');

    const previewModal = document.getElementById('previewModal');
    const previewImg = document.getElementById('previewImg');
    const previewTitle = document.getElementById('previewTitle');
    const prevPageBtn = document.getElementById('prevPageBtn');
    const nextPageBtn = document.getElementById('nextPageBtn');
    const closeModalBtn = document.getElementById('closeModalBtn');

    const filesData = [];
    let pages = []; // { fileIdx, pageIdx, name, thumb, selected }
    let selectMode = false;
    let lastClickedIdx = null;
    let dragSrcIdx = null;
    let currentPreviewIdx = 0;

    flattenForms.onchange = () => { dpiSelect.disabled = !flattenForms.checked; };

    encryptCheck.onchange = () => {
      passwordInput.disabled = !encryptCheck.checked;
      togglePwBtn.disabled = !encryptCheck.checked;
      if (encryptCheck.checked) passwordInput.focus();
      else passwordInput.value = '';
    };

    togglePwBtn.onclick = () => {
      const isHidden = passwordInput.type === 'password';
      passwordInput.type = isHidden ? 'text' : 'password';
      togglePwBtn.textContent = isHidden ? 'Hide' : 'Show';
    };

    dropzone.onclick = () => fileInput.click();
    dropzone.ondragover = e => { e.preventDefault(); dropzone.classList.add('dragover'); };
    dropzone.ondragleave = () => dropzone.classList.remove('dragover');
    dropzone.ondrop = e => { e.preventDefault(); dropzone.classList.remove('dragover'); handleFiles(e.dataTransfer.files); };
    fileInput.onchange = e => handleFiles(e.target.files);

    async function handleFiles(files) {
      for (const file of files) {
        if (!file.name.toLowerCase().endsWith('.pdf')) continue;
        statusEl.textContent = `Rendering ${file.name}...`;
        const buf = await file.arrayBuffer();
        const b64 = btoa(new Uint8Array(buf).reduce((d, b) => d + String.fromCharCode(b), ''));
        const fileIdx = filesData.length;
        filesData.push({ name: file.name, b64 });

        const res = await fetch('/render', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ b64 })
        });
        const data = await res.json();
        data.thumbs.forEach((thumb, pageIdx) => {
          pages.push({ fileIdx, pageIdx, name: file.name, thumb, selected: false });
        });
      }
      statusEl.textContent = `${pages.length} page(s) ready`;
      renderGrid();
    }

    function setSelectMode(enabled) {
      selectMode = enabled;
      pageGrid.classList.toggle('select-mode', selectMode);
      selectModeBtn.textContent = selectMode ? 'Select Pages: ON' : 'Select Pages: OFF';
      selectModeBtn.classList.toggle('active-mode', selectMode);
      selectAllBtn.classList.toggle('hidden', !selectMode);
      deselectAllBtn.classList.toggle('hidden', !selectMode);
      deleteSelectedBtn.classList.toggle('hidden', !selectMode);

      if (!selectMode) {
        pages.forEach(p => p.selected = false);
        lastClickedIdx = null;
        bulkHint.textContent = 'Click any page to view full-size preview';
      } else {
        bulkHint.textContent = 'Click cards to select (Shift+Click for range) • Drag any selected card to move group';
      }
      renderGrid();
    }

    selectModeBtn.onclick = () => setSelectMode(!selectMode);

    function updateBulkControls() {
      bulkBar.classList.toggle('hidden', pages.length === 0);
      const selectedCount = pages.filter(p => p.selected).length;
      deleteSelectedBtn.disabled = selectedCount === 0;
      deleteSelectedBtn.textContent = `Delete Selected (${selectedCount})`;
    }

    selectAllBtn.onclick = () => { pages.forEach(p => p.selected = true); renderGrid(); };
    deselectAllBtn.onclick = () => { pages.forEach(p => p.selected = false); lastClickedIdx = null; renderGrid(); };
    deleteSelectedBtn.onclick = () => {
      pages = pages.filter(p => !p.selected);
      lastClickedIdx = null;
      statusEl.textContent = `${pages.length} page(s) ready`;
      renderGrid();
    };

    async function openPreview(idx) {
      if (idx < 0 || idx >= pages.length) return;
      currentPreviewIdx = idx;
      const p = pages[idx];
      previewTitle.textContent = `Loading P.${idx + 1} (${p.name} #${p.pageIdx + 1})...`;
      previewImg.src = 'data:image/png;base64,' + p.thumb;
      prevPageBtn.disabled = idx === 0;
      nextPageBtn.disabled = idx === pages.length - 1;
      previewModal.classList.remove('hidden');

      const res = await fetch('/preview', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ b64: filesData[p.fileIdx].b64, pageIdx: p.pageIdx })
      });
      const data = await res.json();
      if (currentPreviewIdx === idx) {
        previewImg.src = 'data:image/png;base64,' + data.image;
        previewTitle.textContent = `Page ${idx + 1} of ${pages.length} — ${p.name} (Original #${p.pageIdx + 1})`;
      }
    }

    prevPageBtn.onclick = () => openPreview(currentPreviewIdx - 1);
    nextPageBtn.onclick = () => openPreview(currentPreviewIdx + 1);
    closeModalBtn.onclick = () => previewModal.classList.add('hidden');
    previewModal.onclick = e => { if (e.target === previewModal) previewModal.classList.add('hidden'); };
    document.addEventListener('keydown', e => {
      if (previewModal.classList.contains('hidden')) return;
      if (e.key === 'Escape') previewModal.classList.add('hidden');
      if (e.key === 'ArrowLeft') openPreview(currentPreviewIdx - 1);
      if (e.key === 'ArrowRight') openPreview(currentPreviewIdx + 1);
    });

    function renderGrid() {
      pageGrid.innerHTML = '';
      mergeBtn.disabled = pages.length === 0;
      clearBtn.disabled = pages.length === 0;
      updateBulkControls();

      pages.forEach((p, idx) => {
        const card = document.createElement('div');
        card.className = 'card' + (p.selected ? ' selected' : '');
        card.draggable = true;

        const badge = document.createElement('span');
        badge.className = 'sel-badge';
        badge.textContent = '✓ Selected';

        const del = document.createElement('button');
        del.className = 'del-btn';
        del.textContent = '×';
        del.title = 'Remove page';
        del.onclick = e => { e.stopPropagation(); pages.splice(idx, 1); statusEl.textContent = `${pages.length} page(s) ready`; renderGrid(); };

        const img = document.createElement('img');
        img.src = 'data:image/png;base64,' + p.thumb;
        img.draggable = false;

        const info = document.createElement('div');
        info.className = 'card-info';
        info.textContent = `P.${idx + 1} (${p.name} #${p.pageIdx + 1})`;

        card.onclick = e => {
          if (selectMode) {
            if (e.shiftKey && lastClickedIdx !== null) {
              const [start, end] = [Math.min(lastClickedIdx, idx), Math.max(lastClickedIdx, idx)];
              const targetState = !p.selected;
              for (let i = start; i <= end; i++) pages[i].selected = targetState;
            } else {
              p.selected = !p.selected;
            }
            lastClickedIdx = idx;
            renderGrid();
          } else {
            openPreview(idx);
          }
        };

        card.append(badge, del, img, info);

        card.ondragstart = () => {
          dragSrcIdx = idx;
          if (p.selected) {
            document.querySelectorAll('.card.selected').forEach(el => el.classList.add('dragging'));
          } else {
            card.classList.add('dragging');
          }
        };

        card.ondragend = () => {
          document.querySelectorAll('.card.dragging').forEach(el => el.classList.remove('dragging'));
        };

        card.ondragover = e => e.preventDefault();

        card.ondrop = e => {
          e.preventDefault();
          if (dragSrcIdx === null || dragSrcIdx === idx) return;

          const draggedPage = pages[dragSrcIdx];
          if (draggedPage.selected) {
            // Bulk-move all selected pages together to the drop position
            if (pages[idx].selected) return; // Dropping onto another selected card does nothing
            const targetPage = pages[idx];
            const selectedGroup = pages.filter(item => item.selected);
            const remaining = pages.filter(item => !item.selected);
            let insertAt = remaining.indexOf(targetPage);
            if (dragSrcIdx < idx) insertAt += 1;
            remaining.splice(insertAt, 0, ...selectedGroup);
            pages = remaining;
          } else {
            // Single-page move
            const moved = pages.splice(dragSrcIdx, 1)[0];
            pages.splice(idx, 0, moved);
          }

          dragSrcIdx = null;
          renderGrid();
        };

        pageGrid.appendChild(card);
      });
    }

    clearBtn.onclick = () => {
      filesData.length = 0;
      pages = [];
      fileInput.value = '';
      statusEl.textContent = '';
      setSelectMode(false);
    };

    mergeBtn.onclick = async () => {
      if (encryptCheck.checked && !passwordInput.value.trim()) {
        statusEl.textContent = 'Please enter a password or uncheck Encrypt.';
        passwordInput.focus();
        return;
      }

      let outName = fileNameInput.value.trim() || 'combined.pdf';
      if (!outName.toLowerCase().endsWith('.pdf')) outName += '.pdf';

      const dpi = parseInt(dpiSelect.value, 10);
      statusEl.textContent = flattenForms.checked ? `Merging & flattening at ${dpi} DPI...` : 'Merging PDF...';

      const res = await fetch('/merge', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          files: filesData.map(f => f.b64),
          order: pages.map(p => [p.fileIdx, p.pageIdx]),
          flattenForms: flattenForms.checked,
          dpi: dpi,
          stripMeta: document.getElementById('stripMeta').checked,
          password: encryptCheck.checked ? passwordInput.value : ''
        })
      });
      if (!res.ok) {
        statusEl.textContent = `Error: ${await res.text()}`;
        return;
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = outName;
      a.click();
      URL.revokeObjectURL(url);
      statusEl.textContent = `Downloaded ${outName}!`;
    };
  </script>
</body>
</html>
"""

def escape_pdf_str(s):
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

def prefix_widget_names(doc, page, prefix):
    visited_parents = set()
    for widget in page.widgets():
        xref = widget.xref
        t_val = doc.xref_get_key(xref, "T")
        if t_val[0] == "string":
            new_t = escape_pdf_str(f"{prefix}_{t_val[1]}")
            doc.xref_set_key(xref, "T", f"({new_t})")

        parent_val = doc.xref_get_key(xref, "Parent")
        if parent_val[0] == "xref":
            p_xref = int(parent_val[1].split()[0])
            if p_xref not in visited_parents:
                visited_parents.add(p_xref)
                pt_val = doc.xref_get_key(p_xref, "T")
                if pt_val[0] == "string":
                    new_pt = escape_pdf_str(f"{prefix}_{pt_val[1]}")
                    doc.xref_set_key(p_xref, "T", f"({new_pt})")

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(HTML.encode("utf-8"))

    def do_POST(self):
        length = int(self.headers["Content-Length"])
        payload = json.loads(self.rfile.read(length))

        if self.path == "/render":
            pdf_bytes = base64.b64decode(payload["b64"])
            doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
            thumbs = []
            for page in doc:
                pix = page.get_pixmap(matrix=pymupdf.Matrix(0.4, 0.4), annots=True)
                thumbs.append(base64.b64encode(pix.tobytes("png")).decode("ascii"))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"thumbs": thumbs}).encode("utf-8"))

        elif self.path == "/preview":
            pdf_bytes = base64.b64decode(payload["b64"])
            doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
            page = doc[int(payload["pageIdx"])]
            pix = page.get_pixmap(matrix=pymupdf.Matrix(1.6, 1.6), annots=True)
            img_b64 = base64.b64encode(pix.tobytes("png")).decode("ascii")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"image": img_b64}).encode("utf-8"))

        elif self.path == "/merge":
            raw_bytes = [base64.b64decode(b) for b in payload["files"]]
            src_docs = [pymupdf.open(stream=rb, filetype="pdf") for rb in raw_bytes]
            out_doc = pymupdf.open()
            dpi = int(payload.get("dpi", 300))
            zoom = dpi / 72.0

            for out_idx, (file_idx, page_idx) in enumerate(payload["order"]):
                if payload.get("flattenForms"):
                    src_page = src_docs[file_idx][page_idx]
                    pix = src_page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), annots=True)
                    new_page = out_doc.new_page(width=src_page.rect.width, height=src_page.rect.height)
                    new_page.insert_image(src_page.rect, stream=pix.tobytes("png"))
                else:
                    cloned = pymupdf.open(stream=raw_bytes[file_idx], filetype="pdf")
                    prefix_widget_names(cloned, cloned[page_idx], f"p{out_idx}")
                    out_doc.insert_pdf(cloned, from_page=page_idx, to_page=page_idx)

            if payload.get("stripMeta"):
                out_doc.set_metadata({})
            elif src_docs:
                out_doc.set_metadata(src_docs[0].metadata)

            password = payload.get("password", "")[:40]
            if password:
                owner_pw = secrets.token_urlsafe(24)
                perms = pymupdf.PDF_PERM_ACCESSIBILITY | pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_COPY
                pdf_out = out_doc.tobytes(
                    garbage=2,
                    deflate=True,
                    encryption=pymupdf.PDF_ENCRYPT_AES_256,
                    user_pw=password,
                    owner_pw=owner_pw,
                    permissions=perms,
                )
            else:
                pdf_out = out_doc.tobytes(garbage=2, deflate=True)

            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.end_headers()
            self.wfile.write(pdf_out)

    def log_message(self, format, *args):
        pass

if __name__ == "__main__":
    try:
        server = HTTPServer(("127.0.0.1", 8765), Handler)
    except OSError:
        server = HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}"
    print(f"Running locally at {url} (Press Ctrl+C to stop)")
    webbrowser.open(url)
    server.serve_forever()
