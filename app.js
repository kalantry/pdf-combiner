const CSRF_TOKEN = document.querySelector('meta[name="csrf-token"]').content;
    const THEME_STORAGE_KEY = 'pdf-combiner-theme';
    const MAX_PASSWORD_BYTES = 127;
    const MAX_UNDO = 50;
    const FILE_COLOR_COUNT = 8;
    const MAX_THUMB_CONCURRENCY = 5;
    const MAX_PREVIEW_CACHE = 8;
    const DEFERRED_DELETE_MS = 8000;
    const EXPORT_POLL_MS = 250;
    const THUMB_MAX_DIM = 360;
    const PREVIEW_MAX_DIM = 1600;
    const utf8Encoder = new TextEncoder();

    const MODE_HELPERS = {
      editable: 'Keeps form fields and comments editable with searchable text.',
      bake: 'Locks forms and comments into vector graphics; text stays searchable.',
      raster: 'Converts every page to a static image. Removes selectable text and forms.',
    };

    const ZOOM_LEVELS = ['fit', '100', '200'];
    const FOCUSABLE_SELECTOR = 'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

    // --- DOM References ---
    const workspace = document.getElementById('workspace');
    const inspector = document.getElementById('inspector');
    const inspectorBackdrop = document.getElementById('inspectorBackdrop');
    const inspectorToggleBtn = document.getElementById('inspectorToggleBtn');
    const disconnectedBanner = document.getElementById('disconnectedBanner');

    const addPdfsBtn = document.getElementById('addPdfsBtn');
    const dropzone = document.getElementById('dropzone');
    const emptyState = document.getElementById('emptyState');
    const dragOverlay = document.getElementById('dragOverlay');
    const fileInput = document.getElementById('fileInput');
    const pageGrid = document.getElementById('pageGrid');
    const pageAnnouncements = document.getElementById('pageAnnouncements');

    const statusCounts = document.getElementById('statusCounts');
    const selectContextBar = document.getElementById('selectContextBar');
    const selectCountLabel = document.getElementById('selectCountLabel');
    const thumbSizeSlider = document.getElementById('thumbSizeSlider');
    const selectModeBtn = document.getElementById('selectModeBtn');
    const selectAllBtn = document.getElementById('selectAllBtn');
    const deselectAllBtn = document.getElementById('deselectAllBtn');
    const rotateSelectedBtn = document.getElementById('rotateSelectedBtn');
    const duplicateSelectedBtn = document.getElementById('duplicateSelectedBtn');
    const deleteSelectedBtn = document.getElementById('deleteSelectedBtn');
    const undoBtn = document.getElementById('undoBtn');
    const redoBtn = document.getElementById('redoBtn');
    const shortcutsBtn = document.getElementById('shortcutsBtn');
    const themeToggleBtn = document.getElementById('themeToggleBtn');
    const rasterStatus = document.getElementById('rasterStatus');
    const privacyStatus = document.getElementById('privacyStatus');
    const watermarkStatus = document.getElementById('watermarkStatus');

    const sourcesEmpty = document.getElementById('sourcesEmpty');
    const sourcesList = document.getElementById('sourcesList');
    const clearBtn = document.getElementById('clearBtn');
    const reverseBtn = document.getElementById('reverseBtn');
    const sortAZBtn = document.getElementById('sortAZBtn');
    const addBlankBtn = document.getElementById('addBlankBtn');

    const fileNameInput = document.getElementById('fileNameInput');
    const formMode = document.getElementById('formMode');
    const modeButtons = Array.from(document.querySelectorAll('.segmented button[data-mode]'));
    const modeHelper = document.getElementById('modeHelper');
    const fieldScopeWrap = document.getElementById('fieldScopeWrap');
    const fieldScope = document.getElementById('fieldScope');
    const rasterOptionsWrap = document.getElementById('rasterOptionsWrap');
    const dpiSelect = document.getElementById('dpiSelect');
    const rasterFormat = document.getElementById('rasterFormat');
    const rasterOverridesInput = document.getElementById('rasterOverridesInput');
    const rasterOverridesError = document.getElementById('rasterOverridesError');
    const grayscaleCheck = document.getElementById('grayscaleCheck');
    const dpiWarn = document.getElementById('dpiWarn');
    const stripMeta = document.getElementById('stripMeta');
    const stripEmbedded = document.getElementById('stripEmbedded');
    const addBookmarks = document.getElementById('addBookmarks');
    const mergeSourceToc = document.getElementById('mergeSourceToc');
    const presetSelect = document.getElementById('presetSelect');
    const presetNameInput = document.getElementById('presetNameInput');
    const applyPresetBtn = document.getElementById('applyPresetBtn');
    const savePresetBtn = document.getElementById('savePresetBtn');
    const renamePresetBtn = document.getElementById('renamePresetBtn');
    const deletePresetBtn = document.getElementById('deletePresetBtn');
    const watermarkTextInput = document.getElementById('watermarkTextInput');
    const watermarkPosition = document.getElementById('watermarkPosition');
    const watermarkOpacity = document.getElementById('watermarkOpacity');
    const pageNumberTextInput = document.getElementById('pageNumberTextInput');
    const pageNumberPosition = document.getElementById('pageNumberPosition');
    const pageNumberStart = document.getElementById('pageNumberStart');
    const compressCheck = document.getElementById('compressCheck');
    const encryptCheck = document.getElementById('encryptCheck');
    const pwWrap = document.getElementById('pwWrap');
    const passwordInput = document.getElementById('passwordInput');
    const togglePwBtn = document.getElementById('togglePwBtn');
    const pwByteCounter = document.getElementById('pwByteCounter');
    const mergeBtn = document.getElementById('mergeBtn');
    const exportSelectedBtn = document.getElementById('exportSelectedBtn');
    const postExportLine = document.getElementById('postExportLine');

    const previewModal = document.getElementById('previewModal');
    const previewImg = document.getElementById('previewImg');
    const previewTitle = document.getElementById('previewTitle');
    const prevPageBtn = document.getElementById('prevPageBtn');
    const nextPageBtn = document.getElementById('nextPageBtn');
    const rotatePreviewCcwBtn = document.getElementById('rotatePreviewCcwBtn');
    const rotatePreviewBtn = document.getElementById('rotatePreviewBtn');
    const deletePreviewBtn = document.getElementById('deletePreviewBtn');
    const zoomToggleBtn = document.getElementById('zoomToggleBtn');
    const closeModalBtn = document.getElementById('closeModalBtn');

    const pwModal = document.getElementById('pwModal');
    const pwQueueBadge = document.getElementById('pwQueueBadge');
    const pwModalMsg = document.getElementById('pwModalMsg');
    const pwModalInput = document.getElementById('pwModalInput');
    const pwModalEyeBtn = document.getElementById('pwModalEyeBtn');
    const pwModalError = document.getElementById('pwModalError');
    const pwCancelBtn = document.getElementById('pwCancelBtn');
    const pwSubmitBtn = document.getElementById('pwSubmitBtn');

    const exportModal = document.getElementById('exportModal');
    const exportModalTitle = document.getElementById('exportModalTitle');
    const exportModalStatus = document.getElementById('exportModalStatus');
    const exportRetryHint = document.getElementById('exportRetryHint');
    const exportProgressBar = document.getElementById('exportProgressBar');
    const exportProgressFill = document.getElementById('exportProgressFill');
    const exportProgressPages = document.getElementById('exportProgressPages');
    const exportProgressPct = document.getElementById('exportProgressPct');
    const exportWarningsBanner = document.getElementById('exportWarningsBanner');
    const exportWarningsList = document.getElementById('exportWarningsList');
    const dismissWarningsBtn = document.getElementById('dismissWarningsBtn');
    const exportCancelBtn = document.getElementById('exportCancelBtn');
    const exportCloseBtn = document.getElementById('exportCloseBtn');

    const shortcutsModal = document.getElementById('shortcutsModal');
    const shortcutsCloseBtn = document.getElementById('shortcutsCloseBtn');
    const toastContainer = document.getElementById('toastContainer');

    // --- State ---
    let docs = new Map(); // fileId -> { fileId, name, colorIdx, pageCount, fileSize, wasEncrypted, hasAcroform, hasXfa, hasSignatures, hasMetadata, hasEmbeddedFiles, hasJs, hasBookmarks, pages }
    let pages = [];       // { uid, fileId, pageIdx, rotation, isBlank, widthPt, heightPt, selected }
    let undoStack = [];
    let redoStack = [];
    let nextColorIdx = 0;
    let nextUid = 1;

    let selectMode = false;
    let highlightedFileId = null;
    let lastClickedIdx = null;
    let isBusy = false;

    // Drag-and-drop state
    let dragSrcIdx = null;
    let activeDropCard = null;
    let windowDragDepth = 0;
    let autoScrollRaf = null;
    let autoScrollSpeed = 0;

    // Deferred deletion state (keeps Undo honest with backend)
    const pendingDeletes = new Map(); // fileId -> timerId
    let deferredClear = null;         // { timerId, fileIds, docsSnapshot, pagesSnapshot, nextColorIdxSnapshot }

    // Thumbnail lazy loader & concurrency pool
    const thumbUrlCache = new Map();  // `${fileId}:${pageIdx}:${rot}` -> blobUrl
    const thumbInFlight = new Map();  // cacheKey -> Promise<string | null>
    const thumbQueue = [];            // { cacheKey, fileId, pageIdx, rotation, img, wrap }
    let thumbActiveCount = 0;

    // Preview state & small LRU cache
    const previewUrlCache = new Map(); // `${fileId}:${pageIdx}:${rot}` -> blobUrl (insertion ordered)
    const previewInFlight = new Map(); // cacheKey -> Promise<string | null>
    let currentPreviewIdx = 0;
    let previewRequestSeq = 0;
    let previewAbortCtrl = null;
    let zoomLevelIdx = 0;

    // Modal focus restoration
    const modalReturnFocus = new WeakMap();

    // Active async export job state
    let activeExportJobId = null;
    let activeExportPollTimer = null;
    let activeExportCancelRequested = false;

    // --- Theme ---
    function applyTheme(pref) {
      const val = pref === 'light' ? 'light' : 'dark';
      if (val === 'dark') document.documentElement.removeAttribute('data-theme');
      else document.documentElement.setAttribute('data-theme', val);
      themeToggleBtn.textContent = val === 'dark' ? 'Dark' : 'Light';
      themeToggleBtn.title = `Switch to ${val === 'dark' ? 'light' : 'dark'} theme`;
      themeToggleBtn.setAttribute('aria-label', `Switch to ${val === 'dark' ? 'light' : 'dark'} theme`);
      try { localStorage.setItem(THEME_STORAGE_KEY, val); } catch {}
    }

    (function initTheme() {
      let saved = 'dark';
      try { saved = localStorage.getItem(THEME_STORAGE_KEY) || 'dark'; } catch {}
      applyTheme(saved);
    })();

    themeToggleBtn.addEventListener('click', () => {
      const cur = (() => {
        try { return localStorage.getItem(THEME_STORAGE_KEY) || 'dark'; } catch { return 'dark'; }
      })();
      applyTheme(cur === 'dark' ? 'light' : 'dark');
    });

    // --- Utility Helpers ---
    function formatBytes(bytes) {
      if (!Number.isFinite(bytes) || bytes < 0) return '0 B';
      if (bytes < 1024) return `${bytes} B`;
      if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
      return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
    }

    function ptToIn(pt) {
      return (pt / 72).toFixed(1);
    }

    function sanitizeFilename(raw) {
      let name = (raw || '').trim() || 'combined.pdf';
      name = name.replace(/[<>:"/\\|?*\x00-\x1f]/g, '_').replace(/[. ]+$/g, '');
      if (!name) name = 'combined.pdf';
      if (!name.toLowerCase().endsWith('.pdf')) name += '.pdf';
      return name;
    }

    function parseContentDispositionFilename(headerValue, fallback) {
      if (!headerValue) return fallback;
      const utf8Match = headerValue.match(/filename\*\s*=\s*UTF-8''([^;]+)/i);
      if (utf8Match && utf8Match[1]) {
        try {
          const decoded = decodeURIComponent(utf8Match[1].trim());
          if (decoded) return sanitizeFilename(decoded);
        } catch {}
      }
      const asciiMatch = headerValue.match(/filename\s*=\s*"([^"]+)"/i) || headerValue.match(/filename\s*=\s*([^;\s]+)/i);
      if (asciiMatch && asciiMatch[1]) {
        return sanitizeFilename(asciiMatch[1].trim());
      }
      return fallback;
    }

    function markDisconnected(isDisconnected) {
      disconnectedBanner.classList.toggle('hidden', !isDisconnected);
    }

    function isNetworkError(err) {
      return err instanceof TypeError;
    }

    async function readErrorMessage(res) {
      try {
        const data = await res.json();
        return data.message || data.error || `HTTP ${res.status}`;
      } catch {
        return `HTTP ${res.status}`;
      }
    }

    function makeIconSvg(paths) {
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', '0 0 16 16');
      svg.setAttribute('fill', 'none');
      svg.setAttribute('stroke', 'currentColor');
      svg.setAttribute('stroke-width', '1.6');
      svg.setAttribute('stroke-linecap', 'round');
      svg.setAttribute('stroke-linejoin', 'round');
      svg.innerHTML = paths;
      return svg;
    }

    // --- Modal Focus Trap & Restore ---
    function getOpenModal() {
      if (!pwModal.classList.contains('hidden')) return pwModal;
      if (!exportModal.classList.contains('hidden')) return exportModal;
      if (!previewModal.classList.contains('hidden')) return previewModal;
      if (!shortcutsModal.classList.contains('hidden')) return shortcutsModal;
      return null;
    }

    function showModal(modalEl, initialFocusEl = null) {
      if (modalEl.classList.contains('hidden')) {
        modalReturnFocus.set(modalEl, document.activeElement);
        modalEl.classList.remove('hidden');
        document.body.classList.add('modal-open');
      }
      if (initialFocusEl && typeof initialFocusEl.focus === 'function') {
        initialFocusEl.focus();
      } else {
        const first = modalEl.querySelector(FOCUSABLE_SELECTOR);
        if (first) first.focus();
      }
    }

    function hideModal(modalEl) {
      if (modalEl.classList.contains('hidden')) return;
      modalEl.classList.add('hidden');
      if (!getOpenModal()) {
        document.body.classList.remove('modal-open');
      }
      const prev = modalReturnFocus.get(modalEl);
      modalReturnFocus.delete(modalEl);
      if (prev && prev.isConnected && typeof prev.focus === 'function') {
        prev.focus();
      }
    }

    function trapFocusInModal(e, modalEl) {
      if (e.key !== 'Tab') return;
      const focusables = Array.from(modalEl.querySelectorAll(FOCUSABLE_SELECTOR))
        .filter(el => el.offsetParent !== null);
      if (focusables.length === 0) return;
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey) {
        if (document.activeElement === first || !modalEl.contains(document.activeElement)) {
          e.preventDefault();
          last.focus();
        }
      } else {
        if (document.activeElement === last || !modalEl.contains(document.activeElement)) {
          e.preventDefault();
          first.focus();
        }
      }
    }

    // --- Toasts ---
    function showToast(message, { tone = 'info', actionLabel = null, onAction = null, duration = 4200 } = {}) {
      const el = document.createElement('div');
      el.className = 'toast' + (tone === 'error' ? ' error' : tone === 'warn' ? ' warn' : '');

      const text = document.createElement('span');
      text.textContent = message;
      el.appendChild(text);

      let timer = null;
      const dismiss = () => {
        if (timer) clearTimeout(timer);
        el.remove();
      };

      if (actionLabel && typeof onAction === 'function') {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'toast-action';
        btn.textContent = actionLabel;
        btn.addEventListener('click', () => {
          dismiss();
          onAction();
        });
        el.appendChild(btn);
      }

      toastContainer.appendChild(el);
      if (duration > 0) timer = setTimeout(dismiss, duration);
      return dismiss;
    }

    // --- Object URL & Cache Management (Zero Leaks) ---
    function imgCacheKey(fileId, pageIdx, rotation) {
      return `${fileId}:${pageIdx}:${rotation % 360}`;
    }

    function revokeThumbUrlsForFile(fileId) {
      const prefix = `${fileId}:`;
      for (const [key, url] of thumbUrlCache.entries()) {
        if (key.startsWith(prefix)) {
          URL.revokeObjectURL(url);
          thumbUrlCache.delete(key);
        }
      }
    }

    function revokeAllThumbUrls() {
      for (const url of thumbUrlCache.values()) {
        URL.revokeObjectURL(url);
      }
      thumbUrlCache.clear();
      thumbQueue.length = 0;
    }

    function revokePreviewUrlsForFile(fileId) {
      const prefix = `${fileId}:`;
      for (const [key, url] of previewUrlCache.entries()) {
        if (key.startsWith(prefix)) {
          URL.revokeObjectURL(url);
          previewUrlCache.delete(key);
        }
      }
    }

    function revokeAllPreviewUrls() {
      for (const url of previewUrlCache.values()) {
        URL.revokeObjectURL(url);
      }
      previewUrlCache.clear();
    }

    function cachePreviewUrl(key, url) {
      if (previewUrlCache.has(key)) {
        const old = previewUrlCache.get(key);
        if (old !== url) URL.revokeObjectURL(old);
        previewUrlCache.delete(key);
      }
      previewUrlCache.set(key, url);
      while (previewUrlCache.size > MAX_PREVIEW_CACHE) {
        const oldestKey = previewUrlCache.keys().next().value;
        const oldestUrl = previewUrlCache.get(oldestKey);
        URL.revokeObjectURL(oldestUrl);
        previewUrlCache.delete(oldestKey);
      }
    }

    // --- Lazy Thumbnail Observer + Concurrency Pool (max 5 parallel POST /thumb) ---
    function applyDynamicRotationScale(img, deltaRot) {
      const d = ((deltaRot % 360) + 360) % 360;
      if (d !== 90 && d !== 270) {
        img.style.removeProperty('--rot-scale');
        return;
      }
      const nw = img.naturalWidth;
      const nh = img.naturalHeight;
      if (!nw || !nh) return;
      const wrap = img.parentElement;
      if (!wrap) return;
      const availW = Math.max(wrap.clientWidth - 16, 1);
      const availH = Math.max(wrap.clientHeight - 16, 1);
      const renderedW = Math.min(availW, (availH * nw) / nh);
      const renderedH = Math.min(availH, (availW * nh) / nw);
      const scale = Math.min(availW / renderedH, availH / renderedW, 1);
      img.style.setProperty('--rot-scale', scale.toFixed(3));
    }

    function setImgRotationVisual(img, targetRot) {
      const renderedRot = Number(img.dataset.renderedRot || 0);
      const delta = ((targetRot - renderedRot) % 360 + 360) % 360;
      img.className = `rot-${delta}`;
      applyDynamicRotationScale(img, delta);
    }

    function fetchThumbUrl(fileId, pageIdx, rotation) {
      const key = imgCacheKey(fileId, pageIdx, rotation);
      if (thumbUrlCache.has(key)) {
        return Promise.resolve(thumbUrlCache.get(key));
      }
      if (thumbInFlight.has(key)) {
        return thumbInFlight.get(key);
      }
      const promise = (async () => {
        try {
          const res = await fetch('/thumb', {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              'X-CSRF-Token': CSRF_TOKEN,
            },
            body: JSON.stringify({ fileId, pageIdx, rot: rotation % 360, maxDim: THUMB_MAX_DIM }),
          });
          markDisconnected(false);
          if (!res.ok) return null;
          const blob = await res.blob();
          if (!docs.has(fileId)) return null;
          const url = URL.createObjectURL(blob);
          const existing = thumbUrlCache.get(key);
          if (existing) URL.revokeObjectURL(existing);
          thumbUrlCache.set(key, url);
          return url;
        } catch (err) {
          if (isNetworkError(err)) markDisconnected(true);
          return null;
        } finally {
          thumbInFlight.delete(key);
        }
      })();
      thumbInFlight.set(key, promise);
      return promise;
    }

    function pumpThumbQueue() {
      while (thumbActiveCount < MAX_THUMB_CONCURRENCY && thumbQueue.length > 0) {
        const job = thumbQueue.shift();
        if (!job.img.isConnected) continue;
        if (job.img.dataset.wantKey !== job.cacheKey) continue;
        if (thumbUrlCache.has(job.cacheKey)) {
          job.img.src = thumbUrlCache.get(job.cacheKey);
          job.img.dataset.renderedRot = String(job.rotation);
          job.img.className = 'rot-0';
          job.img.style.removeProperty('--rot-scale');
          job.wrap.classList.remove('is-loading');
          continue;
        }
        thumbActiveCount += 1;
        fetchThumbUrl(job.fileId, job.pageIdx, job.rotation)
          .then(url => {
            if (!url || !job.img.isConnected) return;
            if (job.img.dataset.wantKey !== job.cacheKey) return;
            job.img.src = url;
            job.img.dataset.renderedRot = String(job.rotation);
            job.img.className = 'rot-0';
            job.img.style.removeProperty('--rot-scale');
            job.wrap.classList.remove('is-loading');
          })
          .finally(() => {
            thumbActiveCount -= 1;
            pumpThumbQueue();
          });
      }
    }

    function enqueueThumbLoad(fileId, pageIdx, rotation, img, wrap) {
      const cacheKey = imgCacheKey(fileId, pageIdx, rotation);
      img.dataset.wantKey = cacheKey;
      if (thumbUrlCache.has(cacheKey)) {
        img.src = thumbUrlCache.get(cacheKey);
        img.dataset.renderedRot = String(rotation);
        img.className = 'rot-0';
        img.style.removeProperty('--rot-scale');
        wrap.classList.remove('is-loading');
        return;
      }
      if (!img.getAttribute('src')) {
        wrap.classList.add('is-loading');
      }
      thumbQueue.push({ cacheKey, fileId, pageIdx, rotation, img, wrap });
      pumpThumbQueue();
    }

    const thumbObserver = new IntersectionObserver(entries => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        const wrap = entry.target;
        thumbObserver.unobserve(wrap);
        const img = wrap.querySelector('img');
        if (!img) continue;
        const fileId = wrap.dataset.fileId;
        const pageIdx = Number(wrap.dataset.pageIdx);
        const rotation = Number(wrap.dataset.rotation || 0);
        if (fileId) enqueueThumbLoad(fileId, pageIdx, rotation, img, wrap);
      }
    }, { rootMargin: '300px' });

    // --- Backend File Lifecycle & Deferred Purge ---
    async function backendDeleteFile(fileId) {
      try {
        await fetch('/delete-file', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRF-Token': CSRF_TOKEN,
          },
          body: JSON.stringify({ fileId }),
        });
      } catch (err) {
        if (isNetworkError(err)) markDisconnected(true);
      }
    }

    async function backendDiscardPending(pendingId) {
      try {
        await fetch('/discard-pending', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRF-Token': CSRF_TOKEN,
          },
          body: JSON.stringify({ pendingId }),
        });
      } catch {
        // Best-effort cleanup
      }
    }

    function fileStillReferencedAnywhere(fileId) {
      if (pages.some(p => !p.isBlank && p.fileId === fileId)) return true;
      return false;
    }

    function pruneFileFromHistory(fileId) {
      const strip = stack => stack
        .map(snap => snap.filter(p => p.isBlank || p.fileId !== fileId))
        .filter((snap, i, arr) => i === 0 || snap.length !== arr[i - 1].length || snap.some((p, j) => p.uid !== arr[i - 1][j]?.uid));
      undoStack = strip(undoStack);
      redoStack = strip(redoStack);
      updateActionButtons();
    }

    function finalizePendingDelete(fileId) {
      const timerId = pendingDeletes.get(fileId);
      if (timerId !== undefined) {
        clearTimeout(timerId);
        pendingDeletes.delete(fileId);
      }
      if (fileStillReferencedAnywhere(fileId)) return;
      pruneFileFromHistory(fileId);
      docs.delete(fileId);
      revokeThumbUrlsForFile(fileId);
      revokePreviewUrlsForFile(fileId);
      backendDeleteFile(fileId);
    }

    function cancelPendingDelete(fileId) {
      const timerId = pendingDeletes.get(fileId);
      if (timerId !== undefined) {
        clearTimeout(timerId);
        pendingDeletes.delete(fileId);
      }
    }

    function scheduleDeferredDelete(fileId, fileName) {
      cancelPendingDelete(fileId);
      const timerId = setTimeout(() => finalizePendingDelete(fileId), DEFERRED_DELETE_MS);
      pendingDeletes.set(fileId, timerId);
      showToast(`Removed ${fileName}`, {
        duration: DEFERRED_DELETE_MS,
        actionLabel: 'Undo',
        onAction: () => {
          if (pendingDeletes.has(fileId)) {
            cancelPendingDelete(fileId);
            performUndo();
          }
        },
      });
    }

    async function finalizeDeferredClear() {
      if (!deferredClear) return;
      const pending = deferredClear;
      deferredClear = null;
      clearTimeout(pending.timerId);

      // If no new files were uploaded since Clear All, call /clear; otherwise delete only old unused fileIds.
      const stillActive = new Set(pages.filter(p => !p.isBlank).map(p => p.fileId));
      const allOldUnused = pending.fileIds.every(fid => !stillActive.has(fid));
      if (docs.size === 0 && allOldUnused) {
        for (const fid of pending.fileIds) {
          revokeThumbUrlsForFile(fid);
          revokePreviewUrlsForFile(fid);
        }
        try {
          await fetch('/clear', {
            method: 'POST',
            headers: { 'X-CSRF-Token': CSRF_TOKEN },
          });
        } catch (err) {
          if (isNetworkError(err)) markDisconnected(true);
        }
      } else {
        for (const fid of pending.fileIds) {
          if (!stillActive.has(fid)) {
            revokeThumbUrlsForFile(fid);
            revokePreviewUrlsForFile(fid);
            backendDeleteFile(fid);
          }
        }
      }
    }

    // --- State Mutations & Undo/Redo (capped at 50) ---
    function snapshotPages() {
      return pages.map(p => ({ ...p, selected: false }));
    }

    function pushUndo() {
      undoStack.push(snapshotPages());
      if (undoStack.length > MAX_UNDO) undoStack.shift();
      redoStack = [];
      updateActionButtons();
    }

    function performUndo() {
      if (isBusy || undoStack.length === 0) return;
      redoStack.push(snapshotPages());
      if (redoStack.length > MAX_UNDO) redoStack.shift();
      pages = undoStack.pop();
      // Cancel deferred delete for any file restored by Undo.
      for (const p of pages) {
        if (!p.isBlank && pendingDeletes.has(p.fileId)) {
          cancelPendingDelete(p.fileId);
        }
      }
      lastClickedIdx = null;
      if (pages.length === 0) setSelectMode(false);
      else renderAll();
      updateActionButtons();
    }

    function performRedo() {
      if (isBusy || redoStack.length === 0) return;
      undoStack.push(snapshotPages());
      if (undoStack.length > MAX_UNDO) undoStack.shift();
      pages = redoStack.pop();
      lastClickedIdx = null;
      if (pages.length === 0) setSelectMode(false);
      else renderAll();
      updateActionButtons();
    }

    function setBusy(busy) {
      isBusy = busy;
      fileInput.disabled = busy;
      addPdfsBtn.disabled = busy;
      updateActionButtons();
      // Disable card action buttons and arrange controls during active upload/export
      pageGrid.querySelectorAll('.pill-btn').forEach(btn => { btn.disabled = busy; });
      sourcesList.querySelectorAll('.source-remove').forEach(btn => { btn.disabled = busy; });
    }

    function updateActionButtons() {
      const hasPages = pages.length > 0;
      const selectedCount = pages.filter(p => p.selected).length;
      mergeBtn.disabled = isBusy || !hasPages;
      mergeBtn.textContent = hasPages ? `Export PDF (${pages.length})` : 'Export PDF';
      exportSelectedBtn.classList.toggle('hidden', selectedCount === 0);
      exportSelectedBtn.disabled = isBusy || selectedCount === 0;
      exportSelectedBtn.textContent = `Export ${selectedCount} selected`;
      clearBtn.disabled = isBusy || !hasPages;
      reverseBtn.disabled = isBusy || pages.length < 2;
      sortAZBtn.disabled = isBusy || pages.length < 2;
      addBlankBtn.disabled = isBusy;
      undoBtn.disabled = isBusy || undoStack.length === 0;
      redoBtn.disabled = isBusy || redoStack.length === 0;
      rotateSelectedBtn.disabled = isBusy || selectedCount === 0;
      duplicateSelectedBtn.disabled = isBusy || selectedCount === 0;
      deleteSelectedBtn.disabled = isBusy || selectedCount === 0;
    }

    function updateCounts() {
      const fileIds = new Set(pages.filter(p => !p.isBlank).map(p => p.fileId));
      const fCount = fileIds.size;
      const pCount = pages.length;
      statusCounts.textContent = `${fCount} ${fCount === 1 ? 'file' : 'files'} · ${pCount} ${pCount === 1 ? 'page' : 'pages'}`;
    }

    function syncModeControls() {
      const mode = formMode.value;
      modeButtons.forEach(btn => {
        const active = btn.dataset.mode === mode;
        btn.classList.toggle('active', active);
        btn.setAttribute('aria-checked', String(active));
      });
      modeHelper.textContent = MODE_HELPERS[mode] || '';
      fieldScopeWrap.classList.toggle('hidden', mode !== 'editable');
      rasterOptionsWrap.classList.toggle('hidden', mode !== 'raster');
      const highDpi = mode === 'raster' && Number(dpiSelect.value) >= 600;
      dpiWarn.classList.toggle('hidden', !highDpi);
      const rasterEstimate = document.getElementById('rasterEstimate');
      const rasterPages = pages.filter(p => !p.isBlank).length;
      const estimatedPixels = pages.reduce((sum, p, idx) => {
        if (p.isBlank) return sum;
        const override = parseRasterOverrideForPage(rasterOverridesInput.value, idx + 1);
        const pageDpi = override?.dpi || Number(dpiSelect.value);
        return sum + Math.ceil((p.widthPt || 612) * pageDpi / 72) * Math.ceil((p.heightPt || 792) * pageDpi / 72);
      }, 0);
      rasterEstimate.classList.toggle('hidden', mode !== 'raster' || !highDpi);
      rasterEstimate.textContent = mode === 'raster' && highDpi
        ? `Approx. ${(estimatedPixels / 1_000_000).toFixed(0)} megapixels across ${rasterPages} selected pages. Large exports may be rejected; lower DPI or export fewer pages.`
        : '';
      const overrideResult = validateRasterOverrides(rasterOverridesInput.value, pages.length);
      rasterOverridesError.textContent = overrideResult.error;
      rasterOverridesError.classList.toggle('hidden', !overrideResult.error || mode !== 'raster');
      updateExportDisclosureStatus();
    }

    function updateExportDisclosureStatus() {
      const statusCounts = [
        [rasterStatus, [formMode.value === 'raster', Number(dpiSelect.value) !== 300, rasterFormat.value !== 'jpeg', grayscaleCheck.checked, Boolean(rasterOverridesInput.value.trim())].filter(Boolean).length],
        [privacyStatus, [stripEmbedded.checked, addBookmarks.checked, mergeSourceToc.checked, encryptCheck.checked].filter(Boolean).length],
        [watermarkStatus, [Boolean(watermarkTextInput.value.trim()), Boolean(pageNumberTextInput.value.trim())].filter(Boolean).length],
      ];
      for (const [el, count] of statusCounts) {
        el.textContent = count ? String(count) : '';
        el.classList.toggle('is-active', count > 0);
        el.setAttribute('aria-label', count ? `${count} non-default settings enabled` : 'No non-default settings');
      }
    }

    const EXPORT_PRESETS_KEY = 'pdf-combiner-export-presets-v1';
    const presetControls = {
      mode: formMode, fieldScope, dpi: dpiSelect, rasterFormat, rasterOverrides: rasterOverridesInput,
      grayscale: grayscaleCheck, stripMeta, stripEmbedded, addBookmarks, mergeSourceToc,
      compress: compressCheck, encrypt: encryptCheck, watermarkText: watermarkTextInput,
      watermarkPosition, watermarkOpacity, pageNumberText: pageNumberTextInput,
      pageNumberPosition, pageNumberStart,
    };

    function readExportPresets() {
      try {
        const value = JSON.parse(localStorage.getItem(EXPORT_PRESETS_KEY) || '{}');
        return value && typeof value === 'object' && !Array.isArray(value) ? value : {};
      } catch (_) { return {}; }
    }

    function refreshPresetSelect(selectedName = '') {
      const presets = readExportPresets();
      presetSelect.replaceChildren(new Option('Choose preset…', ''));
      Object.keys(presets).sort((a, b) => a.localeCompare(b)).forEach(name => presetSelect.add(new Option(name, name)));
      presetSelect.value = Object.hasOwn(presets, selectedName) ? selectedName : '';
      const hasPreset = Boolean(presetSelect.value);
      applyPresetBtn.disabled = !hasPreset;
      renamePresetBtn.disabled = !hasPreset;
      deletePresetBtn.disabled = !hasPreset;
    }

    function captureExportPreset() {
      const result = {};
      Object.entries(presetControls).forEach(([key, el]) => {
        result[key] = el.type === 'checkbox' ? el.checked : el.value;
      });
      return result;
    }

    function applyExportPreset(name) {
      const presets = readExportPresets();
      const preset = presets[name];
      if (!preset || typeof preset !== 'object') return;
      Object.entries(presetControls).forEach(([key, el]) => {
        if (!Object.hasOwn(preset, key)) return;
        if (el.type === 'checkbox') el.checked = Boolean(preset[key]);
        else if (key === 'mode' && ['editable', 'bake', 'raster'].includes(preset[key])) el.value = preset[key];
        else if (typeof preset[key] === 'string' || typeof preset[key] === 'number') el.value = String(preset[key]);
      });
      if (preset.password) passwordInput.value = String(preset.password);
      syncModeControls();
      updatePasswordByteCounter();
      encryptCheck.dispatchEvent(new Event('change'));
      announcePageAction(`Export preset ${name} applied.`);
    }

    function savePresetStore(presets) {
      try {
        localStorage.setItem(EXPORT_PRESETS_KEY, JSON.stringify(presets));
        return true;
      } catch (_) {
        announcePageAction('Could not save export preset. Browser storage may be unavailable or full.');
        return false;
      }
    }

    savePresetBtn.addEventListener('click', () => {
      const name = presetNameInput.value.trim();
      if (!name) { announcePageAction('Enter a name for this export preset.'); presetNameInput.focus(); return; }
      const presets = readExportPresets();
      presets[name] = captureExportPreset();
      if (savePresetStore(presets)) { refreshPresetSelect(name); announcePageAction(`Export preset ${name} saved.`); }
    });
    applyPresetBtn.addEventListener('click', () => applyExportPreset(presetSelect.value));
    presetSelect.addEventListener('change', () => {
      const preset = readExportPresets()[presetSelect.value];
      presetNameInput.value = presetSelect.value && preset ? presetSelect.value : '';
    });
    renamePresetBtn.addEventListener('click', () => {
      const oldName = presetSelect.value;
      const newName = presetNameInput.value.trim();
      if (!oldName || !newName) { announcePageAction('Choose a preset and enter its new name.'); return; }
      const presets = readExportPresets();
      if (oldName !== newName && Object.hasOwn(presets, newName)) { announcePageAction('A preset with that name already exists.'); return; }
      presets[newName] = presets[oldName];
      if (newName !== oldName) delete presets[oldName];
      if (savePresetStore(presets)) { presetNameInput.value = newName; refreshPresetSelect(newName); announcePageAction(`Export preset renamed to ${newName}.`); }
    });
    deletePresetBtn.addEventListener('click', () => {
      const name = presetSelect.value;
      if (!name) return;
      const presets = readExportPresets();
      delete presets[name];
      if (savePresetStore(presets)) { presetNameInput.value = ''; refreshPresetSelect(); announcePageAction(`Export preset ${name} deleted.`); }
    });
    refreshPresetSelect();

    function validateRasterOverrides(raw, maxPage) {
      if (!raw.trim()) return { error: '' };
      const seen = new Set();
      for (const part of raw.split(';')) {
        const match = part.trim().match(/^(\d+)(?:\s*-\s*(\d+))?\s*:\s*(\d+)(?:\s*\/\s*(\d+))?$/);
        if (!match) return { error: 'Use ranges like 1-3:600/90; 8:300/80.' };
        const first = Number(match[1]);
        const last = Number(match[2] || first);
        const dpiValue = Number(match[3]);
        const qualityValue = Number(match[4] || 88);
        if (first < 1 || last < first || last > maxPage) return { error: `Page ranges must be within 1-${maxPage}.` };
        if (![150, 300, 600, 1200].includes(dpiValue) || qualityValue < 1 || qualityValue > 100) return { error: 'Use DPI 150, 300, 600, or 1200 and JPEG quality 1-100.' };
        for (let page = first; page <= last; page += 1) {
          if (seen.has(page)) return { error: 'Page ranges cannot overlap.' };
          seen.add(page);
        }
      }
      return { error: '' };
    }

    function parseRasterOverrideForPage(raw, targetPage) {
      for (const part of raw.split(';')) {
        const match = part.trim().match(/^(\d+)(?:\s*-\s*(\d+))?\s*:\s*(\d+)(?:\s*\/\s*(\d+))?$/);
        if (match && targetPage >= Number(match[1]) && targetPage <= Number(match[2] || match[1])) {
          return { dpi: Number(match[3]), quality: Number(match[4] || 88) };
        }
      }
      return null;
    }

    function updatePasswordByteCounter() {
      const bytes = utf8Encoder.encode(passwordInput.value || '').length;
      pwByteCounter.textContent = `${bytes} / ${MAX_PASSWORD_BYTES} bytes`;
      pwByteCounter.classList.toggle('over', bytes > MAX_PASSWORD_BYTES);
    }

    // --- Encrypted Upload & Unlock Flow (never re-uploads PDF bytes) ---
    function askPdfPassword(message, { errorText = '', queueLabel = '' } = {}) {
      return new Promise(resolve => {
        pwModalMsg.textContent = message;
        pwModalInput.value = '';
        pwModalInput.type = 'password';
        pwModalEyeBtn.setAttribute('aria-label', 'Show password');
        pwModalError.textContent = errorText;
        pwModalError.classList.toggle('hidden', !errorText);
        pwQueueBadge.textContent = queueLabel;
        pwQueueBadge.classList.toggle('hidden', !queueLabel);
        showModal(pwModal, pwModalInput);

        const cleanup = result => {
          pwSubmitBtn.removeEventListener('click', onSubmit);
          pwCancelBtn.removeEventListener('click', onCancel);
          pwModal.removeEventListener('keydown', onKey);
          hideModal(pwModal);
          resolve(result);
        };

        const onSubmit = () => cleanup(pwModalInput.value);
        const onCancel = () => cleanup(null);
        const onKey = e => {
          trapFocusInModal(e, pwModal);
          if (e.key === 'Enter' && e.target === pwModalInput) {
            e.preventDefault();
            onSubmit();
          } else if (e.key === 'Escape') {
            e.preventDefault();
            onCancel();
          }
        };

        pwSubmitBtn.addEventListener('click', onSubmit);
        pwCancelBtn.addEventListener('click', onCancel);
        pwModal.addEventListener('keydown', onKey);
      });
    }

    async function unlockPendingPdf(pendingId, name) {
      let errorText = '';
      for (let attempt = 0; attempt < 5; attempt++) {
        const entered = await askPdfPassword(
          `"${name}" is password-protected. Enter the password to unlock it:`,
          { errorText }
        );
        if (entered === null) {
          await backendDiscardPending(pendingId);
          return null;
        }
        const res = await fetch('/unlock', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRF-Token': CSRF_TOKEN,
          },
          body: JSON.stringify({ pendingId, password: entered }),
        });
        markDisconnected(false);
        if (res.ok) return await res.json();

        let errData = {};
        try { errData = await res.json(); } catch {}
        if (res.status === 401 && (errData.error === 'wrong_password' || errData.error === 'password_required')) {
          errorText = errData.error === 'password_required'
            ? 'Password cannot be empty.'
            : 'Incorrect password. Try again or skip.';
          continue;
        }
        throw new Error(errData.message || errData.error || `Failed to unlock ${name}`);
      }
      await backendDiscardPending(pendingId);
      throw new Error(`Too many failed password attempts for ${name}.`);
    }

    async function uploadOnePdf(file) {
      const res = await fetch('/upload', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/pdf',
          'X-CSRF-Token': CSRF_TOKEN,
          'X-Filename': encodeURIComponent(file.name),
        },
        body: file,
      });
      markDisconnected(false);
      if (res.ok) return await res.json();

      let errData = {};
      try { errData = await res.json(); } catch {}
      if (res.status === 401 && errData.pendingId) {
        return await unlockPendingPdf(errData.pendingId, errData.name || file.name);
      }
      throw new Error(errData.message || errData.error || `Failed to load ${file.name}`);
    }

    async function handleFiles(fileList) {
      if (isBusy || !fileList || fileList.length === 0) return;
      const files = Array.from(fileList);
      let skipped = 0;
      let loaded = 0;
      let lastError = '';

      setBusy(true);
      try {
        for (const file of files) {
          if (!file.name.toLowerCase().endsWith('.pdf')) {
            skipped += 1;
            continue;
          }
          try {
            const data = await uploadOnePdf(file);
            if (!data) continue;
            const colorIdx = nextColorIdx % FILE_COLOR_COUNT;
            nextColorIdx += 1;

            docs.set(data.fileId, {
              fileId: data.fileId,
              name: data.name,
              colorIdx,
              pageCount: data.pageCount,
              fileSize: data.fileSize || file.size || 0,
              wasEncrypted: Boolean(data.wasEncrypted),
              hasAcroform: Boolean(data.hasAcroform),
              hasXfa: Boolean(data.hasXfa),
              hasSignatures: Boolean(data.hasSignatures),
              hasMetadata: Boolean(data.hasMetadata),
              hasEmbeddedFiles: Boolean(data.hasEmbeddedFiles),
              hasJs: Boolean(data.hasJs),
              hasBookmarks: Boolean(data.hasBookmarks),
              pages: Array.isArray(data.pages) ? data.pages : [],
            });

            for (let pageIdx = 0; pageIdx < data.pageCount; pageIdx++) {
              const pMeta = (data.pages && data.pages[pageIdx]) || {};
              pages.push({
                uid: nextUid++,
                fileId: data.fileId,
                pageIdx,
                rotation: 0,
                isBlank: false,
                widthPt: pMeta.widthPt || 612,
                heightPt: pMeta.heightPt || 792,
                selected: false,
              });
            }
            loaded += 1;
            renderAll();
          } catch (err) {
            if (isNetworkError(err)) markDisconnected(true);
            lastError = err.message || `Error loading ${file.name}`;
          }
        }
      } finally {
        fileInput.value = '';
        setBusy(false);
      }

      if (lastError) {
        showToast(lastError, { tone: 'error', duration: 6000 });
      } else if (skipped > 0) {
        showToast(`Loaded ${loaded} PDF(s); skipped ${skipped} non-PDF file(s).`, { tone: 'warn' });
      } else if (loaded > 0) {
        showToast(`Added ${loaded} PDF${loaded === 1 ? '' : 's'}`);
      }
    }

    // --- Selection Helpers ---
    function setSelectMode(enabled) {
      selectMode = enabled;
      pageGrid.classList.toggle('select-mode', selectMode);
      selectModeBtn.classList.toggle('active', selectMode);
      selectModeBtn.setAttribute('aria-pressed', String(selectMode));
      selectContextBar.classList.toggle('hidden', !selectMode);
      statusCounts.classList.toggle('hidden', selectMode);

      if (!selectMode) {
        pages.forEach(p => { p.selected = false; });
        lastClickedIdx = null;
      }
      syncSelectionDOM();
      announcePageAction(enabled ? 'Select mode enabled.' : 'Select mode disabled.');
    }

    function announcePageAction(message) {
      pageAnnouncements.textContent = '';
      requestAnimationFrame(() => { pageAnnouncements.textContent = message; });
    }

    function focusLogicalPage(index) {
      const cards = pageGrid.querySelectorAll('.card');
      if (cards.length) cards[Math.max(0, Math.min(index, cards.length - 1))].focus();
      else addPdfsBtn.focus();
    }

    function syncSelectionDOM() {
      const cards = pageGrid.querySelectorAll('.card');
      let selectedCount = 0;
      pages.forEach((p, idx) => {
        if (p.selected) selectedCount += 1;
        if (cards[idx]) cards[idx].classList.toggle('selected', p.selected);
      });
      selectCountLabel.textContent = `${selectedCount} selected`;
      updateCounts();
      updateActionButtons();
    }

    function clearDropIndicators() {
      activeDropCard = null;
      pageGrid.querySelectorAll('.drop-before, .drop-after, .dragging').forEach(el => {
        el.classList.remove('drop-before', 'drop-after', 'dragging');
      });
    }

    // --- Edge Auto-Scrolling During Drag ---
    function stopAutoScroll() {
      autoScrollSpeed = 0;
      if (autoScrollRaf !== null) {
        cancelAnimationFrame(autoScrollRaf);
        autoScrollRaf = null;
      }
    }

    function autoScrollStep() {
      if (autoScrollSpeed === 0 || dragSrcIdx === null) {
        autoScrollRaf = null;
        return;
      }
      window.scrollBy(0, autoScrollSpeed);
      autoScrollRaf = requestAnimationFrame(autoScrollStep);
    }

    function updateAutoScroll(clientY) {
      const edge = 80;
      const vh = window.innerHeight;
      if (clientY < edge) {
        autoScrollSpeed = -Math.ceil(((edge - clientY) / edge) * 14);
      } else if (clientY > vh - edge) {
        autoScrollSpeed = Math.ceil(((clientY - (vh - edge)) / edge) * 14);
      } else {
        autoScrollSpeed = 0;
      }
      if (autoScrollSpeed !== 0 && autoScrollRaf === null) {
        autoScrollRaf = requestAnimationFrame(autoScrollStep);
      }
    }

    // --- Rendering ---
    function renderSources() {
      const pagesByFileId = new Map();
      for (const page of pages) {
        if (page.isBlank) continue;
        let filePages = pagesByFileId.get(page.fileId);
        if (!filePages) pagesByFileId.set(page.fileId, filePages = []);
        filePages.push(page);
      }
      const activeFileIds = new Set(pagesByFileId.keys());
      const activeSources = Array.from(docs.values()).filter(s => activeFileIds.has(s.fileId));
      sourcesList.textContent = '';
      sourcesEmpty.classList.toggle('hidden', activeSources.length > 0);

      activeSources.forEach(src => {
        const filePages = pagesByFileId.get(src.fileId) || [];
        const countInGrid = filePages.length;
        const row = document.createElement('div');
        row.className = 'source-row' + (highlightedFileId === src.fileId ? ' active' : '');
        row.title = `Click to highlight or select pages from ${src.name}`;

        const dot = document.createElement('span');
        dot.className = `dot dot-c${src.colorIdx}`;

        const info = document.createElement('div');
        info.className = 'source-info';

        const nameRow = document.createElement('div');
        nameRow.className = 'source-name-row';

        const name = document.createElement('span');
        name.className = 'source-name';
        name.textContent = src.name;
        name.title = src.name;

        const pgCount = document.createElement('span');
        pgCount.className = 'source-pages';
        pgCount.textContent = `${countInGrid}p`;

        nameRow.append(name, pgCount);
        info.appendChild(nameRow);

        const tags = [];
        if (src.hasAcroform) tags.push({ label: 'Form', cls: '' });
        if (src.hasXfa) tags.push({ label: 'XFA', cls: 'warn' });
        if (src.hasSignatures) tags.push({ label: 'Signed', cls: 'warn' });
        if (src.wasEncrypted) tags.push({ label: 'Unlocked', cls: '' });
        if (tags.length > 0) {
          const tagRow = document.createElement('div');
          tagRow.className = 'source-tags';
          tags.forEach(t => {
            const span = document.createElement('span');
            span.className = 'src-tag' + (t.cls ? ` ${t.cls}` : '');
            span.textContent = t.label;
            tagRow.appendChild(span);
          });
          info.appendChild(tagRow);
        }

        const removeBtn = document.createElement('button');
        removeBtn.type = 'button';
        removeBtn.className = 'btn-ghost source-remove';
        removeBtn.textContent = '×';
        removeBtn.disabled = isBusy;
        removeBtn.title = `Remove ${src.name}`;
        removeBtn.setAttribute('aria-label', `Remove all pages from ${src.name}`);
        removeBtn.addEventListener('click', e => {
          e.stopPropagation();
          if (isBusy) return;
          pushUndo();
          pages = pages.filter(p => p.isBlank || p.fileId !== src.fileId);
          if (highlightedFileId === src.fileId) highlightedFileId = null;
          lastClickedIdx = null;
          renderAll();
          scheduleDeferredDelete(src.fileId, src.name);
        });

        row.addEventListener('click', () => {
          if (selectMode) {
            const allSelected = filePages.length > 0 && filePages.every(p => p.selected);
            filePages.forEach(p => { p.selected = !allSelected; });
            highlightedFileId = allSelected ? null : src.fileId;
            syncSelectionDOM();
          } else {
            highlightedFileId = highlightedFileId === src.fileId ? null : src.fileId;
          }
          renderSources();
          pageGrid.querySelectorAll('.card').forEach((card, i) => {
            const p = pages[i];
            card.classList.toggle('source-highlight', Boolean(highlightedFileId && p && !p.isBlank && p.fileId === highlightedFileId));
          });
        });

        row.append(dot, info, removeBtn);
        sourcesList.appendChild(row);
      });
    }

    function renderGrid() {
      thumbObserver.disconnect();
      pageGrid.textContent = '';

      const hasPages = pages.length > 0;
      emptyState.classList.toggle('hidden', hasPages);
      pageGrid.classList.toggle('hidden', !hasPages);

      if (!hasPages && selectMode) {
        setSelectMode(false);
        return;
      }

      const frag = document.createDocumentFragment();
      pages.forEach((p, idx) => {
        const docMeta = p.isBlank ? null : docs.get(p.fileId);
        const docName = docMeta ? docMeta.name : 'Blank Page';
        const colorIdx = docMeta ? docMeta.colorIdx : -1;
        const pageMeta = docMeta && docMeta.pages ? (docMeta.pages[p.pageIdx] || {}) : {};

        const card = document.createElement('div');
        card.className = 'card'
          + (p.selected ? ' selected' : '')
          + (highlightedFileId && !p.isBlank && p.fileId === highlightedFileId ? ' source-highlight' : '');
        card.draggable = true;
        card.tabIndex = 0;

        // Top-left selection check badge
        const check = document.createElement('span');
        check.className = 'card-check';
        check.appendChild(makeIconSvg('<path d="M3.2 8.2 6.4 11.4 12.8 4.8"/>'));

        // Hover/focus overlay pill (top-right)
        const pill = document.createElement('div');
        pill.className = 'card-overlay-pill';

        const rotBtn = document.createElement('button');
        rotBtn.type = 'button';
        rotBtn.className = 'pill-btn';
        rotBtn.disabled = isBusy;
        rotBtn.title = 'Rotate 90° CW';
        rotBtn.setAttribute('aria-label', 'Rotate page 90 degrees clockwise');
        rotBtn.appendChild(makeIconSvg('<path d="M13 8a5 5 0 1 1-1.4-3.5L13 6"/><path d="M13 2.5V6H9.5"/>'));
        rotBtn.addEventListener('click', e => {
          e.stopPropagation();
          if (isBusy) return;
          pushUndo();
          p.rotation = (p.rotation + 90) % 360;
          if (img && thumbWrap) {
            setImgRotationVisual(img, p.rotation);
            thumbWrap.dataset.rotation = String(p.rotation);
            enqueueThumbLoad(p.fileId, p.pageIdx, p.rotation, img, thumbWrap);
          }
          renderSources();
          updateRotationBadge(badges, p.rotation);
          announcePageAction(`Page ${idx + 1} rotated to ${p.rotation} degrees.`);
        });

        const zoomBtn = document.createElement('button');
        zoomBtn.type = 'button';
        zoomBtn.className = 'pill-btn';
        zoomBtn.disabled = isBusy;
        zoomBtn.title = 'Preview page';
        zoomBtn.setAttribute('aria-label', 'Preview page');
        zoomBtn.appendChild(makeIconSvg('<circle cx="7" cy="7" r="4"/><path d="m10 10 3.2 3.2"/>'));
        zoomBtn.addEventListener('click', e => {
          e.stopPropagation();
          if (isBusy) return;
          openPreview(idx);
        });

        const dupBtn = document.createElement('button');
        dupBtn.type = 'button';
        dupBtn.className = 'pill-btn';
        dupBtn.disabled = isBusy;
        dupBtn.title = 'Duplicate page';
        dupBtn.setAttribute('aria-label', 'Duplicate page');
        dupBtn.appendChild(makeIconSvg('<rect x="5.5" y="5.5" width="7.5" height="7.5" rx="1.2"/><path d="M10.5 5.5V3.8a1 1 0 0 0-1-1H3.8a1 1 0 0 0-1 1v5.7a1 1 0 0 0 1 1h1.7"/>'));
        dupBtn.addEventListener('click', e => {
          e.stopPropagation();
          if (isBusy) return;
          pushUndo();
          pages.splice(idx + 1, 0, { ...p, uid: nextUid++, selected: false });
          lastClickedIdx = null;
          renderAll();
        });

        const delBtn = document.createElement('button');
        delBtn.type = 'button';
        delBtn.className = 'pill-btn del';
        delBtn.disabled = isBusy;
        delBtn.title = 'Remove page';
        delBtn.setAttribute('aria-label', 'Remove page');
        delBtn.appendChild(makeIconSvg('<path d="M4 4l8 8M12 4l-8 8"/>'));
        delBtn.addEventListener('click', e => {
          e.stopPropagation();
          if (isBusy) return;
          pushUndo();
          pages.splice(idx, 1);
          lastClickedIdx = null;
          renderAll();
          announcePageAction(`Page ${idx + 1} deleted.`);
          focusLogicalPage(Math.min(idx, pages.length - 1));
          showToast('Removed 1 page', { actionLabel: 'Undo', onAction: performUndo });
        });

        if (p.isBlank) pill.append(dupBtn, delBtn);
        else pill.append(rotBtn, zoomBtn, dupBtn, delBtn);

        // Aspect-safe thumbnail area (lazy loaded via IntersectionObserver)
        const thumbWrap = document.createElement('div');
        thumbWrap.className = 'thumb-wrap';

        let img = null;
        if (p.isBlank) {
          const blankArt = document.createElement('div');
          blankArt.className = 'blank-page-art';
          blankArt.textContent = 'Blank Page';
          thumbWrap.appendChild(blankArt);
        } else {
          img = document.createElement('img');
          img.alt = `${docName} page ${p.pageIdx + 1}`;
          img.draggable = false;
          const exactKey = imgCacheKey(p.fileId, p.pageIdx, p.rotation);
          const baseKey = imgCacheKey(p.fileId, p.pageIdx, 0);
          thumbWrap.dataset.fileId = p.fileId;
          thumbWrap.dataset.pageIdx = String(p.pageIdx);
          thumbWrap.dataset.rotation = String(p.rotation);

          if (thumbUrlCache.has(exactKey)) {
            img.src = thumbUrlCache.get(exactKey);
            img.dataset.renderedRot = String(p.rotation);
            img.dataset.wantKey = exactKey;
            img.className = 'rot-0';
          } else {
            thumbWrap.classList.add('is-loading');
            if (thumbUrlCache.has(baseKey)) {
              img.src = thumbUrlCache.get(baseKey);
              img.dataset.renderedRot = '0';
              img.addEventListener('load', () => setImgRotationVisual(img, p.rotation), { once: true });
              setImgRotationVisual(img, p.rotation);
            }
            thumbObserver.observe(thumbWrap);
          }
          thumbWrap.appendChild(img);
        }

        // Quiet bottom footer
        const footer = document.createElement('div');
        footer.className = 'card-footer';

        const metaLeft = document.createElement('div');
        metaLeft.className = 'card-meta-left';

        const num = document.createElement('span');
        num.className = 'card-num';
        num.textContent = String(idx + 1);

        const dot = document.createElement('span');
        dot.className = 'dot ' + (p.isBlank ? 'dot-blank' : `dot-c${colorIdx}`);

        const srcText = document.createElement('span');
        srcText.className = 'card-src';
        if (p.isBlank) {
          srcText.textContent = 'Blank';
          srcText.title = `Output page ${idx + 1} — Blank US Letter page`;
        } else {
          srcText.textContent = `${docName} #${p.pageIdx + 1}`;
          srcText.title = `Output page ${idx + 1} — ${docName} (original page ${p.pageIdx + 1})`;
        }

        metaLeft.append(num, dot, srcText);

        const badges = document.createElement('div');
        badges.className = 'card-badges';
        if (p.rotation % 360 !== 0) {
          const b = document.createElement('span');
          b.className = 'mini-glyph';
          b.dataset.rotBadge = '1';
          b.textContent = 'rot';
          b.title = `Rotated ${p.rotation}°`;
          badges.appendChild(b);
        }
        if (pageMeta.hasWidgets) {
          const b = document.createElement('span');
          b.className = 'mini-glyph';
          b.textContent = 'form';
          b.title = 'Contains form fields';
          badges.appendChild(b);
        }
        if (pageMeta.hasAnnots) {
          const b = document.createElement('span');
          b.className = 'mini-glyph';
          b.textContent = 'annot';
          b.title = 'Contains annotations';
          badges.appendChild(b);
        }

        footer.append(metaLeft, badges);

        // Card Click (Preview or Selection with Shift range / Ctrl+Cmd additive)
        card.addEventListener('click', e => {
          if (selectMode) {
            if (e.shiftKey && lastClickedIdx !== null && lastClickedIdx < pages.length) {
              const start = Math.min(lastClickedIdx, idx);
              const end = Math.max(lastClickedIdx, idx);
              const targetState = !p.selected;
              for (let i = start; i <= end; i++) pages[i].selected = targetState;
            } else if (e.ctrlKey || e.metaKey) {
              p.selected = !p.selected;
            } else {
              p.selected = !p.selected;
            }
            lastClickedIdx = idx;
            syncSelectionDOM();
            announcePageAction(`${pages.filter(page => page.selected).length} pages selected.`);
          } else if (!p.isBlank && !isBusy) {
            openPreview(idx);
          }
        });

        card.addEventListener('keydown', e => {
          if (e.target !== card) return;
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            card.click();
          }
        });

        // Bulletproof per-card drag handlers with nested dragenter/dragleave counter
        let cardDragDepth = 0;

        card.addEventListener('dragstart', e => {
          if (isBusy) {
            e.preventDefault();
            return;
          }
          dragSrcIdx = idx;
          e.dataTransfer.effectAllowed = 'move';
          e.dataTransfer.setData('text/plain', String(idx));
          if (p.selected) {
            pageGrid.querySelectorAll('.card.selected').forEach(el => el.classList.add('dragging'));
          } else {
            card.classList.add('dragging');
          }
        });

        card.addEventListener('dragend', () => {
          dragSrcIdx = null;
          cardDragDepth = 0;
          stopAutoScroll();
          clearDropIndicators();
        });

        card.addEventListener('dragenter', e => {
          if (dragSrcIdx === null) return;
          e.preventDefault();
          cardDragDepth += 1;
        });

        card.addEventListener('dragover', e => {
          if (dragSrcIdx === null) return;
          e.preventDefault();
          updateAutoScroll(e.clientY);

          const draggingSelectedGroup = Boolean(pages[dragSrcIdx] && pages[dragSrcIdx].selected);
          // Do NOT show drop indicators on self or on other selected cards during group drag
          if (dragSrcIdx === idx || (draggingSelectedGroup && p.selected)) {
            if (activeDropCard) activeDropCard.classList.remove('drop-before', 'drop-after');
            activeDropCard = null;
            return;
          }

          e.dataTransfer.dropEffect = 'move';
          const rect = card.getBoundingClientRect();
          const after = e.clientX > rect.left + rect.width / 2;
          if (activeDropCard && activeDropCard !== card) {
            activeDropCard.classList.remove('drop-before', 'drop-after');
          }
          activeDropCard = card;
          card.classList.toggle('drop-before', !after);
          card.classList.toggle('drop-after', after);
        });

        card.addEventListener('dragleave', () => {
          if (dragSrcIdx === null) return;
          cardDragDepth = Math.max(0, cardDragDepth - 1);
          if (cardDragDepth === 0) {
            card.classList.remove('drop-before', 'drop-after');
          }
        });

        card.addEventListener('drop', e => {
          if (dragSrcIdx === null) return;
          e.preventDefault();
          e.stopPropagation();
          const srcIdx = dragSrcIdx;
          const rect = card.getBoundingClientRect();
          const insertAfter = e.clientX > rect.left + rect.width / 2;
          dragSrcIdx = null;
          cardDragDepth = 0;
          stopAutoScroll();
          clearDropIndicators();

          if (srcIdx === idx) return;
          const draggedPage = pages[srcIdx];
          if (!draggedPage) return;

          if (draggedPage.selected) {
            if (pages[idx].selected) return;
            pushUndo();
            const targetPage = pages[idx];
            const selectedGroup = pages.filter(item => item.selected);
            const remaining = pages.filter(item => !item.selected);
            let insertAt = remaining.indexOf(targetPage);
            if (insertAfter) insertAt += 1;
            remaining.splice(insertAt, 0, ...selectedGroup);
            pages = remaining;
          } else {
            pushUndo();
            const [moved] = pages.splice(srcIdx, 1);
            let insertAt = idx;
            if (srcIdx < idx) insertAt -= 1;
            if (insertAfter) insertAt += 1;
            pages.splice(insertAt, 0, moved);
          }

          lastClickedIdx = null;
          renderAll();
          announcePageAction(`Page moved to position ${pages.findIndex(page => page.uid === draggedPage.uid) + 1} of ${pages.length}.`);
          focusLogicalPage(pages.findIndex(page => page.uid === draggedPage.uid));
        });

        card.append(check, pill, thumbWrap, footer);
        frag.appendChild(card);
      });

      pageGrid.appendChild(frag);
      syncSelectionDOM();
    }

    function updateRotationBadge(badgesEl, rotation) {
      const existing = badgesEl.querySelector('[data-rot-badge="1"]');
      if (rotation % 360 === 0) {
        if (existing) existing.remove();
      } else if (existing) {
        existing.title = `Rotated ${rotation}°`;
      } else {
        const b = document.createElement('span');
        b.className = 'mini-glyph';
        b.dataset.rotBadge = '1';
        b.textContent = 'rot';
        b.title = `Rotated ${rotation}°`;
        badgesEl.prepend(b);
      }
    }

    function renderAll() {
      renderGrid();
      renderSources();
      updateCounts();
      updateActionButtons();
    }

    // --- Preview Modal (Binary Blob URL + AbortController + Adjacent Prefetch) ---
    function applyZoomClass() {
      const level = ZOOM_LEVELS[zoomLevelIdx];
      previewImg.classList.remove('zoom-100', 'zoom-200');
      if (level === '100') {
        previewImg.classList.add('zoom-100');
        zoomToggleBtn.textContent = '100%';
      } else if (level === '200') {
        previewImg.classList.add('zoom-200');
        zoomToggleBtn.textContent = '200%';
      } else {
        zoomToggleBtn.textContent = 'Fit';
      }
    }

    function formatPreviewMeta(idx, p) {
      const docMeta = docs.get(p.fileId);
      const docName = docMeta ? docMeta.name : 'Document';
      const pageMeta = docMeta && docMeta.pages ? (docMeta.pages[p.pageIdx] || {}) : {};
      const parts = [`Page ${idx + 1} of ${pages.length}`, `${docName} #${p.pageIdx + 1}`];
      const w = (p.rotation === 90 || p.rotation === 270) ? (p.heightPt || 792) : (p.widthPt || 612);
      const h = (p.rotation === 90 || p.rotation === 270) ? (p.widthPt || 612) : (p.heightPt || 792);
      parts.push(`${ptToIn(w)} × ${ptToIn(h)} in`);
      if (pageMeta.hasWidgets) parts.push('forms');
      if (pageMeta.hasAnnots) parts.push('comments');
      return parts.join(' · ');
    }

    function fetchPreviewBlobUrl(fileId, pageIdx, rotation, signal = null) {
      const key = imgCacheKey(fileId, pageIdx, rotation);
      if (previewUrlCache.has(key)) {
        const url = previewUrlCache.get(key);
        previewUrlCache.delete(key);
        previewUrlCache.set(key, url); // LRU bump
        return Promise.resolve(url);
      }
      if (!signal && previewInFlight.has(key)) {
        return previewInFlight.get(key);
      }
      const promise = (async () => {
        try {
          const res = await fetch('/preview', {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              'X-CSRF-Token': CSRF_TOKEN,
            },
            body: JSON.stringify({ fileId, pageIdx, rot: rotation % 360, maxDim: PREVIEW_MAX_DIM }),
            signal: signal || undefined,
          });
          markDisconnected(false);
          if (!res.ok) throw new Error(await readErrorMessage(res));
          const blob = await res.blob();
          if (!docs.has(fileId)) return null;
          const url = URL.createObjectURL(blob);
          cachePreviewUrl(key, url);
          return url;
        } finally {
          previewInFlight.delete(key);
        }
      })();
      if (!signal) previewInFlight.set(key, promise);
      return promise;
    }

    function prefetchAdjacentPreviews(idx) {
      for (const adj of [idx - 1, idx + 1]) {
        if (adj < 0 || adj >= pages.length) continue;
        const ap = pages[adj];
        if (!ap || ap.isBlank) continue;
        const key = imgCacheKey(ap.fileId, ap.pageIdx, ap.rotation);
        if (previewUrlCache.has(key) || previewInFlight.has(key)) continue;
        fetchPreviewBlobUrl(ap.fileId, ap.pageIdx, ap.rotation).catch(() => {});
      }
    }

    async function openPreview(idx) {
      if (idx < 0 || idx >= pages.length) return;
      const p = pages[idx];
      if (!p || p.isBlank) return;

      if (previewAbortCtrl) {
        previewAbortCtrl.abort();
        previewAbortCtrl = null;
      }

      currentPreviewIdx = idx;
      const reqId = ++previewRequestSeq;
      const key = imgCacheKey(p.fileId, p.pageIdx, p.rotation);

      previewTitle.textContent = `Loading ${formatPreviewMeta(idx, p)}…`;
      const thumbFallback = thumbUrlCache.get(key) || thumbUrlCache.get(imgCacheKey(p.fileId, p.pageIdx, 0));
      if (previewUrlCache.has(key)) {
        previewImg.src = previewUrlCache.get(key);
      } else if (thumbFallback) {
        previewImg.src = thumbFallback;
      } else {
        previewImg.removeAttribute('src');
      }

      applyZoomClass();
      prevPageBtn.disabled = !hasNonBlankPage(idx, -1);
      nextPageBtn.disabled = !hasNonBlankPage(idx, 1);
      showModal(previewModal, closeModalBtn);

      if (previewUrlCache.has(key)) {
        previewTitle.textContent = formatPreviewMeta(idx, p);
        prefetchAdjacentPreviews(idx);
        return;
      }

      const ctrl = new AbortController();
      previewAbortCtrl = ctrl;
      try {
        const url = await fetchPreviewBlobUrl(p.fileId, p.pageIdx, p.rotation, ctrl.signal);
        if (reqId === previewRequestSeq && url && !previewModal.classList.contains('hidden')) {
          previewImg.src = url;
          applyZoomClass();
          previewTitle.textContent = formatPreviewMeta(idx, p);
          prefetchAdjacentPreviews(idx);
        }
      } catch (err) {
        if (err && err.name === 'AbortError') return;
        if (isNetworkError(err)) markDisconnected(true);
        if (reqId === previewRequestSeq) {
          previewTitle.textContent = `Preview failed: ${err.message}`;
        }
      } finally {
        if (previewAbortCtrl === ctrl) previewAbortCtrl = null;
      }
    }

    function hasNonBlankPage(fromIdx, step) {
      let i = fromIdx + step;
      while (i >= 0 && i < pages.length) {
        if (!pages[i].isBlank) return true;
        i += step;
      }
      return false;
    }

    function findAdjacentNonBlank(fromIdx, step) {
      let i = fromIdx + step;
      while (i >= 0 && i < pages.length) {
        if (!pages[i].isBlank) return i;
        i += step;
      }
      return -1;
    }

    function closePreview() {
      previewRequestSeq += 1;
      if (previewAbortCtrl) {
        previewAbortCtrl.abort();
        previewAbortCtrl = null;
      }
      hideModal(previewModal);
    }

    function setDrawerOpen(open) {
      inspector.classList.toggle('drawer-open', open);
      inspectorBackdrop.classList.toggle('hidden', !open);
      inspectorToggleBtn.setAttribute('aria-expanded', String(open));
    }

    // --- Async Export Job Flow (/export/start -> /export/status -> /export/download / /export/cancel) ---
    function stopExportPolling() {
      if (activeExportPollTimer !== null) {
        clearTimeout(activeExportPollTimer);
        activeExportPollTimer = null;
      }
    }

    function resetExportModalUI(totalPages, modeLabel) {
      exportModalTitle.textContent = 'Export queued';
      exportModalStatus.textContent = `${modeLabel} is waiting to start…`;
      exportRetryHint.classList.add('hidden');
      exportProgressFill.style.width = '0%';
      exportProgressBar.setAttribute('aria-valuenow', '0');
      exportProgressPages.textContent = `0 / ${totalPages}`;
      exportProgressPct.textContent = '0%';
      exportWarningsList.textContent = '';
      exportWarningsBanner.classList.add('hidden');
      exportCancelBtn.disabled = false;
      exportCancelBtn.classList.remove('hidden');
      exportCloseBtn.classList.add('hidden');
    }

    function showExportWarnings(warnings) {
      exportWarningsList.textContent = '';
      if (!Array.isArray(warnings) || warnings.length === 0) {
        exportWarningsBanner.classList.add('hidden');
        return;
      }
      warnings.forEach(msg => {
        const li = document.createElement('li');
        li.textContent = String(msg);
        exportWarningsList.appendChild(li);
      });
      exportWarningsBanner.classList.remove('hidden');
    }

    async function downloadExportJob(jobId, fallbackName) {
      const res = await fetch('/export/download', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRF-Token': CSRF_TOKEN,
        },
        body: JSON.stringify({ jobId }),
      });
      markDisconnected(false);
      if (!res.ok) throw new Error(await readErrorMessage(res));
      const dlName = parseContentDispositionFilename(res.headers.get('Content-Disposition'), fallbackName);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = dlName;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      return { dlName, size: blob.size };
    }

    async function pollExportJob(jobId, fallbackName, modeLabel) {
      if (activeExportJobId !== jobId) return;
      try {
        const res = await fetch(`/export/status?jobId=${encodeURIComponent(jobId)}`, {
          method: 'GET',
          headers: { 'X-CSRF-Token': CSRF_TOKEN },
        });
        markDisconnected(false);
        if (!res.ok) throw new Error(await readErrorMessage(res));
        const st = await res.json();

        const pct = Math.max(0, Math.min(100, Number(st.percent) || 0));
        const cur = Number(st.currentPage) || 0;
        const total = Number(st.totalPages) || 0;
        exportProgressFill.style.width = `${pct}%`;
        exportProgressBar.setAttribute('aria-valuenow', String(pct));
        exportProgressPages.textContent = `${cur} / ${total}`;
        exportProgressPct.textContent = `${pct}%`;

        if (st.state === 'queued' || st.state === 'running' || st.state === 'cancelling') {
          if (st.state === 'queued') {
            exportModalTitle.textContent = 'Export queued';
            exportModalStatus.textContent = `${modeLabel} is waiting to start…`;
          } else if (st.state === 'cancelling' || activeExportCancelRequested) {
            exportModalTitle.textContent = 'Cancelling export';
            exportModalStatus.textContent = 'Stopping the export and cleaning up…';
          } else {
            exportModalTitle.textContent = 'Export in progress';
            exportModalStatus.textContent = `${modeLabel} page ${Math.min(cur + 1, total)} of ${total}…`;
          }
          activeExportPollTimer = setTimeout(() => pollExportJob(jobId, fallbackName, modeLabel), EXPORT_POLL_MS);
          return;
        }

        stopExportPolling();
        activeExportJobId = null;
        setBusy(false);

        if (st.state === 'cancelled') {
          exportModalTitle.textContent = 'Export cancelled';
          exportModalStatus.textContent = 'No PDF was downloaded. You can start a new export whenever you are ready.';
          exportCancelBtn.classList.add('hidden');
          exportCloseBtn.classList.remove('hidden');
          exportCloseBtn.focus();
          return;
        }

        if (st.state === 'error') {
          exportModalTitle.textContent = 'Export Failed';
          exportModalStatus.textContent = st.error || 'An error occurred while exporting.';
          exportRetryHint.classList.remove('hidden');
          exportCancelBtn.classList.add('hidden');
          exportCloseBtn.classList.remove('hidden');
          exportCloseBtn.focus();
          return;
        }

        if (st.state === 'done') {
          exportModalTitle.textContent = 'Export complete';
          exportModalStatus.textContent = 'Preparing your download…';
          const { dlName, size } = await downloadExportJob(jobId, st.filename || fallbackName);
          postExportLine.textContent = `Saved ${dlName} · ${formatBytes(size)}`;
          const warnings = Array.isArray(st.warnings) ? st.warnings : [];
          if (warnings.length > 0) {
            exportModalTitle.textContent = 'Export complete with notes';
            exportModalStatus.textContent = `Saved ${dlName} · ${formatBytes(size)}`;
            showExportWarnings(warnings);
            exportCancelBtn.classList.add('hidden');
            exportCloseBtn.classList.remove('hidden');
            exportCloseBtn.focus();
          } else {
            hideModal(exportModal);
            showToast(`Saved ${dlName} (${formatBytes(size)})`);
          }
        }
      } catch (err) {
        stopExportPolling();
        activeExportJobId = null;
        setBusy(false);
        if (isNetworkError(err)) markDisconnected(true);
        exportModalTitle.textContent = 'Export Failed';
        exportModalStatus.textContent = err.message || 'Unable to reach local server.';
        exportRetryHint.textContent = isNetworkError(err)
          ? 'Restart the local server, reload this page, and try the export again.'
          : 'Review the message and export settings, then try again. If it keeps failing, restart the local server and retry.';
        exportRetryHint.classList.remove('hidden');
        exportCancelBtn.classList.add('hidden');
        exportCloseBtn.classList.remove('hidden');
        exportCloseBtn.focus();
      }
    }

    async function runExport(targetPages) {
      if (isBusy || targetPages.length === 0) return;
      const rasterOverrideCheck = validateRasterOverrides(rasterOverridesInput.value, targetPages.length);
      if (formMode.value === 'raster' && rasterOverrideCheck.error) {
        rasterOverridesError.textContent = rasterOverrideCheck.error;
        rasterOverridesError.classList.remove('hidden');
        rasterOverridesInput.focus();
        return;
      }

      // Flush any deferred deletes that are no longer needed before starting export
      if (encryptCheck.checked) {
        if (!passwordInput.value) {
          showToast('Enter a password or uncheck Encrypt.', { tone: 'error' });
          passwordInput.focus();
          return;
        }
        const pwBytes = utf8Encoder.encode(passwordInput.value).length;
        if (pwBytes > MAX_PASSWORD_BYTES) {
          showToast(`Password exceeds ${MAX_PASSWORD_BYTES} UTF-8 bytes.`, { tone: 'error' });
          passwordInput.focus();
          return;
        }
      }

      const outName = sanitizeFilename(fileNameInput.value);
      const mode = formMode.value;
      const dpi = Number(dpiSelect.value);
      const modeLabel = mode === 'raster'
        ? `Rasterizing (${dpi} DPI)`
        : mode === 'bake'
          ? 'Flattening'
          : 'Merging';

      setBusy(true);
      activeExportCancelRequested = false;
      resetExportModalUI(targetPages.length, modeLabel);
      showModal(exportModal, exportCancelBtn);

      try {
        const res = await fetch('/export/start', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRF-Token': CSRF_TOKEN,
          },
          body: JSON.stringify({
            order: targetPages.map(p => p.isBlank
              ? { isBlank: true, widthPt: p.widthPt || 612, heightPt: p.heightPt || 792, rotation: p.rotation || 0 }
              : { fileId: p.fileId, pageIdx: p.pageIdx, rotation: p.rotation }),
            formMode: mode,
            fieldScope: fieldScope.value,
            dpi,
            rasterOverrides: mode === 'raster' ? rasterOverridesInput.value : '',
            rasterFormat: rasterFormat.value,
            grayscale: grayscaleCheck.checked,
            stripMeta: stripMeta.checked,
            stripEmbedded: stripEmbedded.checked,
            addBookmarks: addBookmarks.checked,
            mergeSourceToc: mergeSourceToc.checked,
            watermarkText: watermarkTextInput.value,
            watermarkPosition: watermarkPosition.value,
            watermarkOpacity: Number(watermarkOpacity.value),
            pageNumberText: pageNumberTextInput.value,
            pageNumberPosition: pageNumberPosition.value,
            pageNumberStart: Number(pageNumberStart.value),
            compress: compressCheck.checked,
            password: encryptCheck.checked ? passwordInput.value : '',
            outputFilename: outName,
          }),
        });
        markDisconnected(false);
        if (!res.ok) throw new Error(await readErrorMessage(res));
        const data = await res.json();
        activeExportJobId = data.jobId;
        pollExportJob(data.jobId, outName, modeLabel);
      } catch (err) {
        activeExportJobId = null;
        setBusy(false);
        if (isNetworkError(err)) markDisconnected(true);
        hideModal(exportModal);
        showToast(`Export failed: ${err.message}${/memory|raster|worker/i.test(err.message) ? ' Try lower DPI, fewer pages, or retry after another export finishes.' : ''}`, { tone: 'error', duration: 7000 });
      }
    }

    // --- Event Wiring ---
    addPdfsBtn.addEventListener('click', () => { if (!isBusy) fileInput.click(); });
    dropzone.addEventListener('click', () => { if (!isBusy) fileInput.click(); });
    dropzone.addEventListener('keydown', e => {
      if ((e.key === 'Enter' || e.key === ' ') && !isBusy) {
        e.preventDefault();
        fileInput.click();
      }
    });
    fileInput.addEventListener('change', e => handleFiles(e.target.files));

    // Full-window drag-and-drop overlay for OS files (flicker-free depth counter)
    function isFileDrag(e) {
      return e.dataTransfer && Array.from(e.dataTransfer.types || []).includes('Files');
    }
    window.addEventListener('dragenter', e => {
      if (!isFileDrag(e)) return;
      e.preventDefault();
      windowDragDepth += 1;
      if (!isBusy) {
        dragOverlay.classList.remove('hidden');
        dropzone.classList.add('dragover');
      }
    });
    window.addEventListener('dragover', e => {
      if (!isFileDrag(e)) return;
      e.preventDefault();
    });
    window.addEventListener('dragleave', e => {
      if (!isFileDrag(e)) return;
      windowDragDepth = Math.max(0, windowDragDepth - 1);
      if (windowDragDepth === 0) {
        dragOverlay.classList.add('hidden');
        dropzone.classList.remove('dragover');
      }
    });
    window.addEventListener('drop', e => {
      if (!isFileDrag(e)) return;
      e.preventDefault();
      windowDragDepth = 0;
      dragOverlay.classList.add('hidden');
      dropzone.classList.remove('dragover');
      if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length > 0) {
        handleFiles(e.dataTransfer.files);
      }
    });

    window.addEventListener('beforeunload', () => {
      revokeAllThumbUrls();
      revokeAllPreviewUrls();
    });

    window.addEventListener('beforeunload', e => {
      if (pages.length > 0) {
        e.preventDefault();
        e.returnValue = '';
      }
    });

    // Thumbnail size slider
    thumbSizeSlider.addEventListener('input', () => {
      document.documentElement.style.setProperty('--card-min-width', `${thumbSizeSlider.value}px`);
    });

    // Mobile inspector toggle
    inspectorToggleBtn.addEventListener('click', () => {
      setDrawerOpen(!inspector.classList.contains('drawer-open'));
    });
    inspectorBackdrop.addEventListener('click', () => setDrawerOpen(false));

    // Segmented mode control
    modeButtons.forEach(btn => {
      btn.addEventListener('click', () => {
        formMode.value = btn.dataset.mode;
        syncModeControls();
      });
    });
    formMode.addEventListener('change', syncModeControls);
    dpiSelect.addEventListener('change', syncModeControls);
    rasterFormat.addEventListener('change', updateExportDisclosureStatus);
    grayscaleCheck.addEventListener('change', updateExportDisclosureStatus);
    rasterOverridesInput.addEventListener('input', updateExportDisclosureStatus);
    for (const control of [stripEmbedded, addBookmarks, mergeSourceToc, encryptCheck]) control.addEventListener('change', updateExportDisclosureStatus);
    watermarkTextInput.addEventListener('input', updateExportDisclosureStatus);
    pageNumberTextInput.addEventListener('input', updateExportDisclosureStatus);
    syncModeControls();

    // Encryption toggle + UTF-8 byte counter
    encryptCheck.addEventListener('change', () => {
      const on = encryptCheck.checked;
      pwWrap.classList.toggle('hidden', !on);
      passwordInput.disabled = !on;
      togglePwBtn.disabled = !on;
      if (on) {
        passwordInput.focus();
      } else {
        passwordInput.value = '';
        passwordInput.type = 'password';
        togglePwBtn.setAttribute('aria-label', 'Show password');
        togglePwBtn.title = 'Show password';
      }
      updatePasswordByteCounter();
    });
    passwordInput.addEventListener('input', updatePasswordByteCounter);
    togglePwBtn.addEventListener('click', () => {
      const hidden = passwordInput.type === 'password';
      passwordInput.type = hidden ? 'text' : 'password';
      togglePwBtn.setAttribute('aria-label', hidden ? 'Hide password' : 'Show password');
      togglePwBtn.title = hidden ? 'Hide password' : 'Show password';
    });

    pwModalEyeBtn.addEventListener('click', () => {
      const hidden = pwModalInput.type === 'password';
      pwModalInput.type = hidden ? 'text' : 'password';
      pwModalEyeBtn.setAttribute('aria-label', hidden ? 'Hide password' : 'Show password');
    });

    // Selection & Quick Arrange
    selectModeBtn.addEventListener('click', () => setSelectMode(!selectMode));
    selectAllBtn.addEventListener('click', () => {
      pages.forEach(p => { p.selected = true; });
      syncSelectionDOM();
      announcePageAction(`${pages.length} pages selected.`);
    });
    deselectAllBtn.addEventListener('click', () => {
      pages.forEach(p => { p.selected = false; });
      lastClickedIdx = null;
      syncSelectionDOM();
      announcePageAction('All pages deselected.');
    });
    rotateSelectedBtn.addEventListener('click', () => {
      if (isBusy || !pages.some(p => p.selected)) return;
      pushUndo();
      pages.forEach(p => {
        if (p.selected && !p.isBlank) p.rotation = (p.rotation + 90) % 360;
      });
      renderAll();
      announcePageAction('Selected pages rotated 90 degrees clockwise.');
    });
    duplicateSelectedBtn.addEventListener('click', () => {
      if (isBusy || !pages.some(p => p.selected)) return;
      pushUndo();
      const nextPages = [];
      pages.forEach(p => {
        nextPages.push(p);
        if (p.selected) nextPages.push({ ...p, uid: nextUid++, selected: false });
      });
      pages = nextPages;
      lastClickedIdx = null;
      renderAll();
    });
    deleteSelectedBtn.addEventListener('click', () => {
      if (isBusy) return;
      const count = pages.filter(p => p.selected).length;
      if (count === 0) return;
      pushUndo();
      pages = pages.filter(p => !p.selected);
      lastClickedIdx = null;
      renderAll();
      announcePageAction(`${count} page${count === 1 ? '' : 's'} deleted.`);
      focusLogicalPage(Math.min(pages.length ? pages.length - 1 : 0, pages.length));
      showToast(`Removed ${count} page${count === 1 ? '' : 's'}`, { actionLabel: 'Undo', onAction: performUndo });
    });

    reverseBtn.addEventListener('click', () => {
      if (isBusy || pages.length < 2) return;
      pushUndo();
      pages.reverse();
      renderAll();
      announcePageAction('Page order reversed.');
      focusLogicalPage(0);
      showToast('Reversed page order', { actionLabel: 'Undo', onAction: performUndo });
    });

    sortAZBtn.addEventListener('click', () => {
      if (isBusy || pages.length < 2) return;
      pushUndo();
      pages.sort((a, b) => {
        const na = a.isBlank ? '\uffff' : ((docs.get(a.fileId)?.name || '').toLowerCase());
        const nb = b.isBlank ? '\uffff' : ((docs.get(b.fileId)?.name || '').toLowerCase());
        if (na !== nb) return na.localeCompare(nb);
        return (a.pageIdx || 0) - (b.pageIdx || 0);
      });
      renderAll();
      announcePageAction('Pages sorted by source filename.');
      focusLogicalPage(0);
      showToast('Sorted pages A–Z', { actionLabel: 'Undo', onAction: performUndo });
    });

    addBlankBtn.addEventListener('click', () => {
      if (isBusy) return;
      pushUndo();
      pages.push({
        uid: nextUid++,
        fileId: '__blank__',
        pageIdx: 0,
        rotation: 0,
        isBlank: true,
        widthPt: 612,
        heightPt: 792,
        selected: false,
      });
      renderAll();
      showToast('Added blank page', { actionLabel: 'Undo', onAction: performUndo });
    });

    undoBtn.addEventListener('click', performUndo);
    redoBtn.addEventListener('click', performRedo);

    clearBtn.addEventListener('click', () => {
      if (isBusy || pages.length === 0) return;
      if (deferredClear) {
        clearTimeout(deferredClear.timerId);
        deferredClear = null;
      }
      const pagesSnapshot = snapshotPages();
      const docsSnapshot = new Map(docs);
      const fileIds = Array.from(docs.keys());
      const undoSnapshot = undoStack.slice();
      const redoSnapshot = redoStack.slice();
      const nextColorIdxSnapshot = nextColorIdx;

      pages = [];
      docs.clear();
      undoStack = [];
      redoStack = [];
      highlightedFileId = null;
      lastClickedIdx = null;
      fileInput.value = '';
      postExportLine.textContent = '';
      setSelectMode(false);
      renderAll();
      announcePageAction('Workspace cleared. Add files button focused.');
      addPdfsBtn.focus();

      const timerId = setTimeout(() => { finalizeDeferredClear(); }, DEFERRED_DELETE_MS);
      deferredClear = { timerId, fileIds };

      showToast(
        `Cleared ${pagesSnapshot.length} page${pagesSnapshot.length === 1 ? '' : 's'} from ${docsSnapshot.size} file${docsSnapshot.size === 1 ? '' : 's'}`,
        {
          duration: DEFERRED_DELETE_MS,
          actionLabel: 'Undo',
          onAction: () => {
            if (!deferredClear || deferredClear.timerId !== timerId) return;
            clearTimeout(timerId);
            deferredClear = null;
            // Restore previous docs & pages without clobbering any newly uploaded docs
            for (const [fid, meta] of docsSnapshot.entries()) {
              if (!docs.has(fid)) docs.set(fid, meta);
            }
            pages = pagesSnapshot.concat(pages);
            undoStack = undoSnapshot;
            redoStack = redoSnapshot;
            nextColorIdx = Math.max(nextColorIdx, nextColorIdxSnapshot);
            renderAll();
          },
        }
      );
    });

    mergeBtn.addEventListener('click', () => runExport(pages));
    exportSelectedBtn.addEventListener('click', () => runExport(pages.filter(p => p.selected)));

    exportCancelBtn.addEventListener('click', async () => {
      if (!activeExportJobId) return;
      activeExportCancelRequested = true;
      exportModalTitle.textContent = 'Cancelling export';
      exportCancelBtn.disabled = true;
      exportModalStatus.textContent = 'Cancelling export…';
      try {
        await fetch('/export/cancel', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRF-Token': CSRF_TOKEN,
          },
          body: JSON.stringify({ jobId: activeExportJobId }),
        });
      } catch (err) {
        if (isNetworkError(err)) markDisconnected(true);
      }
    });

    exportCloseBtn.addEventListener('click', () => hideModal(exportModal));
    exportModal.addEventListener('keydown', e => {
      trapFocusInModal(e, exportModal);
      if (e.key === 'Escape' && !activeExportJobId) {
        e.preventDefault();
        hideModal(exportModal);
      }
    });

    // Preview Modal Controls
    prevPageBtn.addEventListener('click', () => {
      const i = findAdjacentNonBlank(currentPreviewIdx, -1);
      if (i >= 0) openPreview(i);
    });
    nextPageBtn.addEventListener('click', () => {
      const i = findAdjacentNonBlank(currentPreviewIdx, 1);
      if (i >= 0) openPreview(i);
    });
    rotatePreviewCcwBtn.addEventListener('click', () => {
      const p = pages[currentPreviewIdx];
      if (!p || p.isBlank || isBusy) return;
      pushUndo();
      p.rotation = (p.rotation + 270) % 360;
      renderAll();
      openPreview(currentPreviewIdx);
    });
    rotatePreviewBtn.addEventListener('click', () => {
      const p = pages[currentPreviewIdx];
      if (!p || p.isBlank || isBusy) return;
      pushUndo();
      p.rotation = (p.rotation + 90) % 360;
      renderAll();
      openPreview(currentPreviewIdx);
    });
    deletePreviewBtn.addEventListener('click', () => {
      if (isBusy || currentPreviewIdx < 0 || currentPreviewIdx >= pages.length) return;
      pushUndo();
      pages.splice(currentPreviewIdx, 1);
      renderAll();
      announcePageAction('Page deleted.');
      showToast('Removed 1 page', { actionLabel: 'Undo', onAction: performUndo });
      if (pages.length === 0) {
        closePreview();
        addPdfsBtn.focus();
      } else {
        const nextIdx = Math.min(currentPreviewIdx, pages.length - 1);
        focusLogicalPage(nextIdx);
        if (!pages[nextIdx].isBlank) openPreview(nextIdx);
        else {
          const adj = findAdjacentNonBlank(nextIdx, 1);
          const adjPrev = adj >= 0 ? adj : findAdjacentNonBlank(nextIdx, -1);
          if (adjPrev >= 0) openPreview(adjPrev);
          else closePreview();
        }
      }
    });
    zoomToggleBtn.addEventListener('click', () => {
      zoomLevelIdx = (zoomLevelIdx + 1) % ZOOM_LEVELS.length;
      applyZoomClass();
    });
    closeModalBtn.addEventListener('click', closePreview);
    previewModal.addEventListener('click', e => {
      if (e.target === previewModal) closePreview();
    });
    previewModal.addEventListener('keydown', e => trapFocusInModal(e, previewModal));

    // Shortcuts Modal
    function openShortcuts() {
      showModal(shortcutsModal, shortcutsCloseBtn);
    }
    function closeShortcuts() {
      hideModal(shortcutsModal);
    }
    shortcutsBtn.addEventListener('click', openShortcuts);
    shortcutsCloseBtn.addEventListener('click', closeShortcuts);
    shortcutsModal.addEventListener('click', e => {
      if (e.target === shortcutsModal) closeShortcuts();
    });
    shortcutsModal.addEventListener('keydown', e => trapFocusInModal(e, shortcutsModal));

    dismissWarningsBtn.addEventListener('click', () => exportWarningsBanner.classList.add('hidden'));

    // Global Keyboard Shortcuts
    document.addEventListener('keydown', e => {
      const tag = (e.target && e.target.tagName) || '';
      const inField = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';

      if (!pwModal.classList.contains('hidden')) return;
      if (!exportModal.classList.contains('hidden')) return;

      if (!shortcutsModal.classList.contains('hidden')) {
        if (e.key === 'Escape' || e.key === '?') {
          e.preventDefault();
          closeShortcuts();
        }
        return;
      }

      if (!previewModal.classList.contains('hidden')) {
        if (e.key === 'Escape') {
          e.preventDefault();
          closePreview();
        } else if (e.key === 'ArrowLeft') {
          e.preventDefault();
          prevPageBtn.click();
        } else if (e.key === 'ArrowRight') {
          e.preventDefault();
          nextPageBtn.click();
        } else if (e.key.toLowerCase() === 'r' && !inField) {
          e.preventDefault();
          rotatePreviewBtn.click();
        } else if ((e.key === 'Delete' || e.key === 'Backspace') && !inField) {
          e.preventDefault();
          deletePreviewBtn.click();
        }
        return;
      }

      if (inField) return;

      if (e.key === '?') {
        e.preventDefault();
        openShortcuts();
      } else if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === 'z') {
        e.preventDefault();
        performRedo();
      } else if (e.ctrlKey && !e.metaKey && e.key.toLowerCase() === 'y') {
        e.preventDefault();
        performRedo();
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
        e.preventDefault();
        performUndo();
      } else if (selectMode && (e.key === 'Delete' || e.key === 'Backspace')) {
        if (pages.some(p => p.selected)) {
          e.preventDefault();
          deleteSelectedBtn.click();
        }
      } else if (selectMode && e.key === 'Escape') {
        setSelectMode(false);
      } else if (e.key === 'Escape' && inspector.classList.contains('drawer-open')) {
        setDrawerOpen(false);
      }
    });

    // Initial render
    renderAll();
