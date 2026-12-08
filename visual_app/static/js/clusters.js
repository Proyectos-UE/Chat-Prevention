(function () {
  "use strict";

  const PALETTE = [
    "#6366f1", "#22d3ee", "#10b981", "#f59e0b", "#f43f5e",
    "#a855f7", "#3b82f6", "#14b8a6", "#eab308", "#ec4899",
    "#84cc16", "#f97316", "#06b6d4", "#8b5cf6", "#ef4444",
    "#0ea5e9", "#22c55e", "#d946ef", "#fb7185", "#94a3b8",
  ];

  const {
    buildApiUrl,
    bindFilterBar,
    escapeHtml,
    getApiBase,
    syncNavLinks,
  } = window.QueryUrl;

  const filterForm = document.getElementById("filter-form");
  const clearFiltersBtn = document.getElementById("clear-filters");
  const statusEl = document.getElementById("status-message");
  const loadedBadgeEl = document.getElementById("loaded-badge");
  const nClustersRange = document.getElementById("n-clusters-range");
  const nClustersInput = document.getElementById("n-clusters");
  const sampleSizeSelect = document.getElementById("cluster-sample-size");
  const reclusterBtn = document.getElementById("recluster-btn");
  const resetZoomBtn = document.getElementById("reset-zoom-btn");
  const canvas = document.getElementById("clusters-canvas");
  const legendEl = document.getElementById("cluster-legend");
  const inspectorEl = document.getElementById("cluster-inspector");
  const tooltipEl = document.getElementById("cluster-tooltip");

  const ctx = canvas.getContext("2d");

  const view = {
    points: [],
    bounds: { minX: -1, maxX: 1, minY: -1, maxY: 1 },
    zoom: 1,
    panX: 0,
    panY: 0,
    hoveredPoint: null,
    selectedPoint: null,
    activeCluster: null,
    dragging: false,
    dragMoved: false,
    dragStartX: 0,
    dragStartY: 0,
    dragOriginPanX: 0,
    dragOriginPanY: 0,
  };

  let clusterController = null;
  let inspectorController = null;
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

  function clusterColor(clusterId) {
    return PALETTE[Math.abs(clusterId) % PALETTE.length];
  }

  function computeBounds(points) {
    if (!points.length) {
      return { minX: -1, maxX: 1, minY: -1, maxY: 1 };
    }
    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;
    for (const p of points) {
      if (p.x < minX) minX = p.x;
      if (p.x > maxX) maxX = p.x;
      if (p.y < minY) minY = p.y;
      if (p.y > maxY) maxY = p.y;
    }
    const spanX = maxX - minX || 1;
    const spanY = maxY - minY || 1;
    const padX = spanX * 0.1;
    const padY = spanY * 0.1;
    return {
      minX: minX - padX,
      maxX: maxX + padX,
      minY: minY - padY,
      maxY: maxY + padY,
    };
  }

  function dataToScreen(x, y, width, height) {
    const { minX, maxX, minY, maxY } = view.bounds;
    const normX = (x - minX) / (maxX - minX || 1);
    const normY = 1 - (y - minY) / (maxY - minY || 1);
    const pad = 28;
    const drawW = Math.max(width - pad * 2, 1);
    const drawH = Math.max(height - pad * 2, 1);
    const baseX = pad + normX * drawW;
    const baseY = pad + normY * drawH;
    return {
      sx: (baseX - width / 2) * view.zoom + width / 2 + view.panX,
      sy: (baseY - height / 2) * view.zoom + height / 2 + view.panY,
    };
  }

  function resizeCanvas() {
    const rect = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const targetW = Math.max(Math.round(rect.width * dpr), 1);
    const targetH = Math.max(Math.round(rect.height * dpr), 1);
    if (canvas.width !== targetW || canvas.height !== targetH) {
      canvas.width = targetW;
      canvas.height = targetH;
    }
  }

  function drawScatter() {
    resizeCanvas();
    const dpr = window.devicePixelRatio || 1;
    const width = canvas.width / dpr;
    const height = canvas.height / dpr;

    ctx.save();
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);

    // Cuadrícula sutil de fondo
    ctx.strokeStyle = "rgba(154, 167, 204, 0.12)";
    ctx.lineWidth = 1;
    for (let i = 1; i < 6; i += 1) {
      const gx = (width / 6) * i;
      const gy = (height / 6) * i;
      ctx.beginPath();
      ctx.moveTo(gx, 0);
      ctx.lineTo(gx, height);
      ctx.stroke();

      ctx.beginPath();
      ctx.moveTo(0, gy);
      ctx.lineTo(width, gy);
      ctx.stroke();
    }

    // Ejes de origen (0, 0) si caen en la vista
    const origin = dataToScreen(0, 0, width, height);
    ctx.strokeStyle = "rgba(154, 167, 204, 0.28)";
    ctx.setLineDash([4, 4]);
    if (origin.sx >= 0 && origin.sx <= width) {
      ctx.beginPath();
      ctx.moveTo(origin.sx, 0);
      ctx.lineTo(origin.sx, height);
      ctx.stroke();
    }
    if (origin.sy >= 0 && origin.sy <= height) {
      ctx.beginPath();
      ctx.moveTo(0, origin.sy);
      ctx.lineTo(width, origin.sy);
      ctx.stroke();
    }
    ctx.setLineDash([]);

    if (view.points.length === 0) {
      ctx.fillStyle = "#9aa7cc";
      ctx.font = "14px Inter, Segoe UI, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("Sin puntos para mostrar.", width / 2, height / 2);
      ctx.restore();
      return;
    }

    for (const point of view.points) {
      const { sx, sy } = dataToScreen(point.x, point.y, width, height);
      point._sx = sx;
      point._sy = sy;

      const isDimmed =
        view.activeCluster !== null && point.cluster !== view.activeCluster;
      const isSelected = view.selectedPoint && view.selectedPoint.id === point.id;
      const isHovered = view.hoveredPoint && view.hoveredPoint.id === point.id;

      ctx.globalAlpha = isDimmed ? 0.18 : 0.9;
      ctx.fillStyle = clusterColor(point.cluster);
      ctx.beginPath();
      ctx.arc(sx, sy, isSelected || isHovered ? 7 : 5, 0, Math.PI * 2);
      ctx.fill();

      if (isSelected || isHovered) {
        ctx.globalAlpha = 1;
        ctx.strokeStyle = "#ffffff";
        ctx.lineWidth = isSelected ? 2.5 : 1.5;
        ctx.beginPath();
        ctx.arc(sx, sy, isSelected ? 9 : 8, 0, Math.PI * 2);
        ctx.stroke();
      }
    }

    ctx.globalAlpha = 1;
    ctx.fillStyle = "rgba(154, 167, 204, 0.7)";
    ctx.font = "11px Inter, Segoe UI, sans-serif";
    ctx.textAlign = "left";
    ctx.fillText("PCA Componente 1 / 2", 12, height - 10);
    ctx.restore();
  }

  function renderLegend() {
    const counts = new Map();
    for (const p of view.points) {
      counts.set(p.cluster, (counts.get(p.cluster) || 0) + 1);
    }

    const clusters = Array.from(counts.keys()).sort((a, b) => a - b);
    if (clusters.length === 0) {
      legendEl.innerHTML = "";
      return;
    }

    legendEl.innerHTML = clusters
      .map((clusterId) => {
        const isActive = view.activeCluster === clusterId;
        const isDimmed = view.activeCluster !== null && !isActive;
        return `
          <button
            type="button"
            class="legend-chip ${isActive ? "is-active" : ""} ${isDimmed ? "is-dimmed" : ""}"
            data-cluster="${clusterId}"
          >
            <span class="legend-dot" style="background: ${clusterColor(clusterId)}"></span>
            <span>Grupo ${clusterId} (${counts.get(clusterId)})</span>
          </button>
        `;
      })
      .join("");

    for (const chip of legendEl.querySelectorAll(".legend-chip")) {
      chip.addEventListener("click", () => {
        const id = Number.parseInt(chip.dataset.cluster, 10);
        view.activeCluster = view.activeCluster === id ? null : id;
        renderLegend();
        drawScatter();
      });
    }
  }

  async function inspectPoint(point) {
    view.selectedPoint = point;
    drawScatter();

    if (inspectorController) {
      inspectorController.abort();
    }
    inspectorController = new AbortController();

    inspectorEl.innerHTML = `
      <h3>Conversación #${escapeHtml(point.id)}</h3>
      <p class="status-message"><span class="spinner" aria-hidden="true"></span>Cargando contenido...</p>
    `;

    try {
      const response = await fetch(`${getApiBase()}/api/chats/${point.id}`, {
        signal: inspectorController.signal,
      });
      if (!response.ok) {
        const errPayload = await response.json().catch(() => ({}));
        throw new Error(errPayload.detail || `Error HTTP ${response.status}`);
      }
      const record = await response.json();
      const turns = Array.isArray(record.conversation) ? record.conversation : [];

      inspectorEl.innerHTML = `
        <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px;">
          <h3 style="margin: 0;">Conversación #${escapeHtml(record.id)}</h3>
          <span class="badge" style="border-color: ${clusterColor(point.cluster)}; color: #fff;">
            Grupo ${escapeHtml(point.cluster)}
          </span>
        </div>
        <div style="display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px;">
          <span class="badge">${escapeHtml(record.model || "—")}</span>
          <span class="badge">${escapeHtml(record.language || "—")}</span>
          <span class="badge">${escapeHtml(record.country || "—")}</span>
          ${record.toxic ? '<span class="badge badge-danger">Tóxico</span>' : ""}
          ${record.redacted ? '<span class="badge badge-warning">Redactado</span>' : ""}
        </div>
        <div class="chat-thread">
          ${
            turns.length
              ? turns
                  .slice(0, 6)
                  .map(
                    (turn) => `
                <article class="turn-card ${
                  turn.role === "user"
                    ? "role-user"
                    : turn.role === "assistant"
                    ? "role-assistant"
                    : ""
                }">
                  <div class="turn-header">
                    <span class="turn-role">${escapeHtml(turn.role || "unknown")}</span>
                  </div>
                  <p class="turn-content">${escapeHtml(turn.content || "")}</p>
                </article>
              `
                  )
                  .join("")
              : '<div class="empty-state">Sin turnos registrados.</div>'
          }
        </div>
        ${
          turns.length > 6
            ? `<p style="font-size: 0.8rem; color: var(--text-dim);">Mostrando primeros 6 de ${turns.length} turnos.</p>`
            : ""
        }
      `;
    } catch (err) {
      if (err.name === "AbortError") return;
      inspectorEl.innerHTML = `
        <h3>Conversación #${escapeHtml(point.id)}</h3>
        <p class="status-message is-error">${escapeHtml(err.message)}</p>
      `;
    }
  }

  function findNearestPoint(clientX, clientY) {
    const rect = canvas.getBoundingClientRect();
    const mx = clientX - rect.left;
    const my = clientY - rect.top;
    let nearest = null;
    let bestDist = 14;

    for (const point of view.points) {
      if (view.activeCluster !== null && point.cluster !== view.activeCluster) continue;
      if (typeof point._sx !== "number" || typeof point._sy !== "number") continue;
      const dist = Math.hypot(point._sx - mx, point._sy - my);
      if (dist <= bestDist) {
        bestDist = dist;
        nearest = point;
      }
    }
    return nearest;
  }

  canvas.addEventListener("mousemove", (event) => {
    if (view.dragging) {
      const dx = event.clientX - view.dragStartX;
      const dy = event.clientY - view.dragStartY;
      if (Math.hypot(dx, dy) > 3) {
        view.dragMoved = true;
      }
      view.panX = view.dragOriginPanX + dx;
      view.panY = view.dragOriginPanY + dy;
      tooltipEl.hidden = true;
      drawScatter();
      return;
    }

    const hit = findNearestPoint(event.clientX, event.clientY);
    if (hit !== view.hoveredPoint) {
      view.hoveredPoint = hit;
      drawScatter();
    }

    if (hit) {
      tooltipEl.hidden = false;
      tooltipEl.style.left = `${event.clientX + 12}px`;
      tooltipEl.style.top = `${event.clientY + 12}px`;
      tooltipEl.innerHTML = `
        <strong>ID #${escapeHtml(hit.id)}</strong> · Grupo ${escapeHtml(hit.cluster)}<br />
        (${hit.x.toFixed(3)}, ${hit.y.toFixed(3)})
      `;
    } else {
      tooltipEl.hidden = true;
    }
  });

  canvas.addEventListener("mouseleave", () => {
    view.hoveredPoint = null;
    view.dragging = false;
    tooltipEl.hidden = true;
    drawScatter();
  });

  canvas.addEventListener("mousedown", (event) => {
    view.dragging = true;
    view.dragMoved = false;
    view.dragStartX = event.clientX;
    view.dragStartY = event.clientY;
    view.dragOriginPanX = view.panX;
    view.dragOriginPanY = view.panY;
  });

  window.addEventListener("mouseup", (event) => {
    if (!view.dragging) return;
    const wasMoved = view.dragMoved;
    view.dragging = false;
    if (!wasMoved) {
      const hit = findNearestPoint(event.clientX, event.clientY);
      if (hit) {
        inspectPoint(hit);
      }
    }
  });

  canvas.addEventListener(
    "wheel",
    (event) => {
      event.preventDefault();
      const factor = event.deltaY < 0 ? 1.15 : 0.87;
      view.zoom = Math.min(Math.max(view.zoom * factor, 0.5), 12);
      drawScatter();
    },
    { passive: false }
  );

  resetZoomBtn.addEventListener("click", () => {
    view.zoom = 1;
    view.panX = 0;
    view.panY = 0;
    drawScatter();
  });

  function syncClusterInputs(value) {
    const clamped = Math.min(Math.max(Number.parseInt(value, 10) || 5, 1), 20);
    nClustersRange.value = String(clamped);
    nClustersInput.value = String(clamped);
    return clamped;
  }

  nClustersRange.addEventListener("input", () => {
    syncClusterInputs(nClustersRange.value);
  });

  nClustersRange.addEventListener("change", () => {
    syncClusterInputs(nClustersRange.value);
    loadClusters();
  });

  nClustersInput.addEventListener("change", () => {
    syncClusterInputs(nClustersInput.value);
    loadClusters();
  });

  sampleSizeSelect.addEventListener("change", loadClusters);
  reclusterBtn.addEventListener("click", loadClusters);
  window.addEventListener("resize", drawScatter);

  async function loadClusters() {
    if (clusterController) {
      clusterController.abort();
    }
    clusterController = new AbortController();

    const nClusters = syncClusterInputs(nClustersInput.value);
    const sampleSize = Number.parseInt(sampleSizeSelect.value, 10) || 250;
    const filterState = filterController.getState();
    const url = buildApiUrl("/api/clusters", filterState, {
      sample_size: sampleSize,
      n_clusters: nClusters,
    });

    reclusterBtn.disabled = true;
    setStatus("Calculando embeddings y agrupación 2D (puede tardar unos segundos)...", {
      loading: true,
    });

    try {
      const response = await fetch(url, { signal: clusterController.signal });
      if (!response.ok) {
        const errPayload = await response.json().catch(() => ({}));
        throw new Error(errPayload.detail || `Error HTTP ${response.status}`);
      }
      const data = await response.json();
      view.points = Array.isArray(data.points) ? data.points : [];
      view.bounds = computeBounds(view.points);
      view.activeCluster = null;
      view.selectedPoint = null;
      view.hoveredPoint = null;
      view.zoom = 1;
      view.panX = 0;
      view.panY = 0;

      loadedBadgeEl.textContent = `Cargados: ${data.loaded ?? 0}${data.has_more ? "" : " (completo)"}`;
      renderLegend();
      drawScatter();
      setStatus(
        `${data.sample_count} conversaciones agrupadas en ${nClusters} clusters.`
      );
      filterController.refreshFilters();
      syncNavLinks(filterState);
    } catch (err) {
      if (err.name === "AbortError") return;
      view.points = [];
      view.activeCluster = null;
      renderLegend();
      drawScatter();
      setStatus(err.message || "No se pudo calcular el mapa de clusters.", {
        isError: true,
      });
    } finally {
      reclusterBtn.disabled = false;
    }
  }

  filterController = bindFilterBar({
    form: filterForm,
    clearButton: clearFiltersBtn,
    onChange: loadClusters,
    onStatus: (message, isError) => setStatus(message, { isError }),
  });

  loadClusters();
})();
