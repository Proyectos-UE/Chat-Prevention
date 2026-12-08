(function () {
  "use strict";

  const PAGE_LIMIT = 20;
  const {
    buildApiUrl,
    bindFilterBar,
    escapeHtml,
    getApiBase,
    isEditableTarget,
  } = window.QueryUrl;

  const filterForm = document.getElementById("filter-form");
  const clearFiltersBtn = document.getElementById("clear-filters");
  const statusEl = document.getElementById("status-message");
  const loadedBadgeEl = document.getElementById("loaded-badge");
  const prevBtn = document.getElementById("prev-btn");
  const nextBtn = document.getElementById("next-btn");
  const pointerLabel = document.getElementById("pointer-label");
  const chatViewer = document.getElementById("chat-viewer");
  const jumpForm = document.getElementById("jump-form");
  const jumpIdInput = document.getElementById("jump-id");

  const state = {
    items: [],
    pointer: 0,
    hasMore: false,
    total: null,
    loaded: 0,
    complete: false,
    loading: false,
    pinnedRecord: null,
  };

  let activeController = null;
  let filterController = null;

  function setStatus(text, options) {
    const opts = options || {};
    statusEl.classList.toggle("is-error", Boolean(opts.isError));
    if (opts.loading) {
      statusEl.innerHTML = `<span class="spinner" aria-hidden="true"></span><span>${escapeHtml(text)}</span>`;
    } else {
      statusEl.textContent = text;
    }
  }

  function updateLoadedBadge() {
    const suffix = state.complete ? " (completo)" : "";
    loadedBadgeEl.textContent = `Cargados: ${state.loaded}${suffix}`;
  }

  function highlightQuery(text, query) {
    const safe = escapeHtml(text || "");
    const term = (query || "").trim();
    if (!term) return safe;

    const escapedTerm = term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const regex = new RegExp(`(${escapedTerm})`, "gi");
    return safe.replace(
      regex,
      '<mark style="background: rgba(99, 102, 241, 0.38); color: #fff; padding: 0 2px; border-radius: 3px;">$1</mark>'
    );
  }

  function formatTimestamp(ts) {
    if (!ts) return "—";
    const date = new Date(ts);
    if (Number.isNaN(date.getTime())) return String(ts);
    return date.toLocaleString("es-ES");
  }

  function updateControls() {
    if (state.pinnedRecord) {
      prevBtn.disabled = state.items.length === 0 || state.loading;
      nextBtn.disabled = state.items.length === 0 || state.loading;
      pointerLabel.textContent = `ID #${state.pinnedRecord.id}`;
      return;
    }

    if (state.items.length === 0) {
      prevBtn.disabled = true;
      nextBtn.disabled = true;
      pointerLabel.textContent = "0 de 0";
      return;
    }

    const totalText =
      state.total !== null ? String(state.total) : `${state.items.length}${state.hasMore ? "+" : ""}`;
    pointerLabel.textContent = `${state.pointer + 1} de ${totalText}`;
    prevBtn.disabled = state.loading || state.pointer <= 0;
    nextBtn.disabled =
      state.loading || (state.pointer + 1 >= state.items.length && !state.hasMore);
  }

  function renderRecord(record, pinned) {
    if (!record) {
      chatViewer.innerHTML =
        '<div class="empty-state">No se encontraron conversaciones para los filtros actuales.</div>';
      updateControls();
      return;
    }

    const currentQuery = filterController ? filterController.getState().q : "";
    const turns = Array.isArray(record.conversation) ? record.conversation : [];

    const metaBadges = [
      `<span class="badge badge-accent">ID #${escapeHtml(record.id)}</span>`,
      pinned ? '<span class="badge badge-warning">Búsqueda directa por ID</span>' : "",
      `<span class="badge">Modelo: ${escapeHtml(record.model || "—")}</span>`,
      `<span class="badge">Idioma: ${escapeHtml(record.language || "—")}</span>`,
      `<span class="badge">País: ${escapeHtml(record.country || "—")}</span>`,
      `<span class="badge">Turnos: ${escapeHtml(record.turn ?? turns.length)}</span>`,
      `<span class="badge">Fecha: ${escapeHtml(formatTimestamp(record.timestamp))}</span>`,
      record.toxic
        ? '<span class="badge badge-danger">Tóxico</span>'
        : '<span class="badge badge-success">No tóxico</span>',
      record.redacted ? '<span class="badge badge-warning">Redactado</span>' : "",
    ]
      .filter(Boolean)
      .join("");

    const turnsHtml =
      turns.length > 0
        ? turns
            .map((turn, index) => {
              const role = String(turn.role || "unknown").toLowerCase();
              const roleClass =
                role === "user"
                  ? "role-user"
                  : role === "assistant"
                  ? "role-assistant"
                  : "";
              const turnFlags = [
                turn.toxic ? '<span class="badge badge-danger">Tóxico</span>' : "",
                turn.redacted ? '<span class="badge badge-warning">Redactado</span>' : "",
              ]
                .filter(Boolean)
                .join(" ");

              return `
                <article class="turn-card ${roleClass}">
                  <div class="turn-header">
                    <span class="turn-role">${escapeHtml(turn.role || "unknown")} · #${index + 1}</span>
                    <span>${turnFlags} ${escapeHtml(formatTimestamp(turn.timestamp))}</span>
                  </div>
                  <p class="turn-content">${highlightQuery(turn.content || "", currentQuery)}</p>
                </article>
              `;
            })
            .join("")
        : '<div class="empty-state">Esta conversación no tiene turnos registrados.</div>';

    const hasModeration =
      (Array.isArray(record.openai_moderation) && record.openai_moderation.length > 0) ||
      (Array.isArray(record.detoxify_moderation) && record.detoxify_moderation.length > 0);

    const moderationHtml = hasModeration
      ? `
        <details class="moderation-details">
          <summary>Ver metadatos de moderación</summary>
          <pre>${escapeHtml(
            JSON.stringify(
              {
                openai_moderation: record.openai_moderation || [],
                detoxify_moderation: record.detoxify_moderation || [],
              },
              null,
              2
            )
          )}</pre>
        </details>
      `
      : "";

    chatViewer.innerHTML = `
      <div class="chat-meta">${metaBadges}</div>
      <div class="chat-thread">${turnsHtml}</div>
      ${moderationHtml}
    `;

    updateControls();
  }

  function renderCurrent() {
    if (state.pinnedRecord) {
      renderRecord(state.pinnedRecord, true);
      return;
    }
    renderRecord(state.items[state.pointer] || null, false);
  }

  async function fetchPage(offset, reset) {
    if (activeController) {
      activeController.abort();
    }
    activeController = new AbortController();
    const { signal } = activeController;

    state.loading = true;
    updateControls();
    setStatus(reset ? "Buscando conversaciones..." : "Cargando más conversaciones...", {
      loading: true,
    });

    const filterState = filterController.getState();
    const url = buildApiUrl("/api/chats", filterState, {
      offset,
      limit: PAGE_LIMIT,
    });

    try {
      const response = await fetch(url, { signal });
      if (!response.ok) {
        const errPayload = await response.json().catch(() => ({}));
        throw new Error(errPayload.detail || `Error HTTP ${response.status}`);
      }
      const data = await response.json();
      const incoming = Array.isArray(data.items) ? data.items : [];

      if (reset) {
        state.items = incoming;
        state.pointer = 0;
        state.pinnedRecord = null;
      } else {
        state.items = state.items.concat(incoming);
        if (incoming.length > 0 && state.pointer + 1 < state.items.length) {
          state.pointer += 1;
        }
      }

      state.hasMore = Boolean(data.has_more);
      state.total = typeof data.total === "number" ? data.total : null;
      state.loaded = typeof data.loaded === "number" ? data.loaded : state.loaded;
      state.complete = Boolean(data.complete);

      updateLoadedBadge();
      renderCurrent();

      if (state.items.length === 0) {
        setStatus("Sin coincidencias para los filtros actuales.");
      } else {
        setStatus("Conversación cargada.");
      }
      filterController.refreshFilters();
    } catch (err) {
      if (err.name === "AbortError") return;
      setStatus(err.message || "Error al consultar conversaciones.", { isError: true });
      if (reset) {
        state.items = [];
        state.pointer = 0;
        renderCurrent();
      }
    } finally {
      state.loading = false;
      updateControls();
    }
  }

  async function goPrev() {
    if (state.loading) return;
    if (state.pinnedRecord) {
      state.pinnedRecord = null;
      renderCurrent();
      return;
    }
    if (state.pointer > 0) {
      state.pointer -= 1;
      renderCurrent();
    }
  }

  async function goNext() {
    if (state.loading) return;
    if (state.pinnedRecord) {
      state.pinnedRecord = null;
      renderCurrent();
      return;
    }
    if (state.pointer + 1 < state.items.length) {
      state.pointer += 1;
      renderCurrent();
      return;
    }
    if (state.hasMore) {
      await fetchPage(state.items.length, false);
    }
  }

  async function jumpToRecord(recordId) {
    if (activeController) {
      activeController.abort();
    }
    activeController = new AbortController();
    state.loading = true;
    updateControls();
    setStatus(`Cargando conversación #${recordId}...`, { loading: true });

    try {
      const response = await fetch(`${getApiBase()}/api/chats/${recordId}`, {
        signal: activeController.signal,
      });
      if (!response.ok) {
        const errPayload = await response.json().catch(() => ({}));
        throw new Error(errPayload.detail || `Error HTTP ${response.status}`);
      }
      const record = await response.json();
      const existingIndex = state.items.findIndex((item) => item.id === record.id);
      if (existingIndex >= 0) {
        state.pinnedRecord = null;
        state.pointer = existingIndex;
      } else {
        state.pinnedRecord = record;
      }
      renderCurrent();
      setStatus(`Mostrando conversación #${record.id}.`);
    } catch (err) {
      if (err.name === "AbortError") return;
      setStatus(err.message || "No se pudo cargar la conversación.", { isError: true });
    } finally {
      state.loading = false;
      updateControls();
    }
  }

  prevBtn.addEventListener("click", goPrev);
  nextBtn.addEventListener("click", goNext);

  jumpForm.addEventListener("submit", (event) => {
    event.preventDefault();
    const id = Number.parseInt(jumpIdInput.value, 10);
    if (!Number.isInteger(id) || id < 1) {
      setStatus("Introduce un ID válido mayor o igual que 1.", { isError: true });
      return;
    }
    jumpToRecord(id);
  });

  document.addEventListener("keydown", (event) => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (isEditableTarget(event.target)) return;

    if (event.key === "ArrowLeft") {
      event.preventDefault();
      goPrev();
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      goNext();
    }
  });

  filterController = bindFilterBar({
    form: filterForm,
    clearButton: clearFiltersBtn,
    onChange: () => {
      fetchPage(0, true);
    },
    onStatus: (message, isError) => setStatus(message, { isError }),
  });

  fetchPage(0, true);
})();
