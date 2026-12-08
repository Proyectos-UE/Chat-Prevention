(function () {
  "use strict";

  const { buildApiUrl, bindFilterBar, escapeHtml } = window.QueryUrl;

  const filterForm = document.getElementById("filter-form");
  const clearFiltersBtn = document.getElementById("clear-filters");
  const statusEl = document.getElementById("status-message");
  const loadedBadgeEl = document.getElementById("loaded-badge");
  const sampleSizeSelect = document.getElementById("sample-size");
  const refreshBtn = document.getElementById("refresh-metrics");
  const kpiGrid = document.getElementById("kpi-grid");
  const chartsGrid = document.getElementById("charts-grid");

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

  function pct(part, total) {
    if (!total) return "0.0";
    return ((part / total) * 100).toFixed(1);
  }

  function groupTopEntries(entries, maxItems) {
    const list = Array.isArray(entries) ? entries : [];
    if (list.length <= maxItems) return list;
    const head = list.slice(0, maxItems);
    const othersCount = list
      .slice(maxItems)
      .reduce((acc, item) => acc + (Number(item.count) || 0), 0);
    if (othersCount > 0) {
      head.push({ label: "Otros", count: othersCount });
    }
    return head;
  }

  function renderKpis(data) {
    const sampleCount = Number(data.sample_count) || 0;
    const toxicCount = Number(data.toxic_count) || 0;
    const redactedCount = Number(data.redacted_count) || 0;
    const avgTurns = Number(data.average_turns) || 0;

    kpiGrid.innerHTML = `
      <article class="kpi-card">
        <div class="kpi-label">Muestra analizada</div>
        <div class="kpi-value">${sampleCount.toLocaleString("es-ES")}</div>
        <div class="kpi-sub">${data.complete ? "Muestra completa" : "Muestra parcial (hay más coincidencias)"}</div>
      </article>
      <article class="kpi-card">
        <div class="kpi-label">Conversaciones tóxicas</div>
        <div class="kpi-value">${toxicCount.toLocaleString("es-ES")}</div>
        <div class="kpi-sub">${pct(toxicCount, sampleCount)}% de la muestra</div>
      </article>
      <article class="kpi-card">
        <div class="kpi-label">Conversaciones redactadas</div>
        <div class="kpi-value">${redactedCount.toLocaleString("es-ES")}</div>
        <div class="kpi-sub">${pct(redactedCount, sampleCount)}% de la muestra</div>
      </article>
      <article class="kpi-card">
        <div class="kpi-label">Turnos promedio</div>
        <div class="kpi-value">${avgTurns.toFixed(2)}</div>
        <div class="kpi-sub">Turnos por conversación</div>
      </article>
    `;
  }

  function renderBarCard(title, rows, total, variantClass) {
    if (!rows || rows.length === 0) {
      return `
        <article class="chart-card">
          <h3>${escapeHtml(title)}</h3>
          <div class="empty-state">Sin datos disponibles para este filtro.</div>
        </article>
      `;
    }

    const maxVal = Math.max(...rows.map((r) => Number(r.count) || 0), 1);
    const barsHtml = rows
      .map((row) => {
        const count = Number(row.count) || 0;
        const barWidth = Math.max(2, Math.round((count / maxVal) * 100));
        const share = pct(count, total);
        const fillClass = row.variant || variantClass || "";

        return `
          <div class="bar-row" title="${escapeHtml(row.label)}: ${count} (${share}%)">
            <span class="bar-label">${escapeHtml(row.label)}</span>
            <div class="bar-track">
              <div class="bar-fill ${fillClass}" style="width: ${barWidth}%"></div>
            </div>
            <span class="bar-count">${count.toLocaleString("es-ES")} (${share}%)</span>
          </div>
        `;
      })
      .join("");

    return `
      <article class="chart-card">
        <h3>${escapeHtml(title)}</h3>
        <div class="bar-list">${barsHtml}</div>
      </article>
    `;
  }

  function renderModerationSvgCard(data) {
    const total = Number(data.sample_count) || 0;
    const toxic = Number(data.toxic_count) || 0;
    const redacted = Number(data.redacted_count) || 0;
    const clean = Math.max(total - toxic, 0);

    if (!total) {
      return renderBarCard("Moderación y seguridad", [], 0, "");
    }

    const rows = [
      { label: "No tóxicas", count: clean, variant: "is-success" },
      { label: "Tóxicas", count: toxic, variant: "is-danger" },
      { label: "Redactadas", count: redacted, variant: "is-warning" },
    ];

    const radius = 38;
    const circumference = 2 * Math.PI * radius;
    const toxicFrac = toxic / total;
    const toxicDash = toxicFrac * circumference;
    const cleanDash = Math.max(circumference - toxicDash, 0);

    return `
      <article class="chart-card">
        <h3>Moderación y seguridad</h3>
        <div style="display: flex; align-items: center; gap: 18px; flex-wrap: wrap;">
          <svg width="104" height="104" viewBox="0 0 104 104" aria-label="Proporción de toxicidad">
            <circle cx="52" cy="52" r="${radius}" fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="12" />
            <circle
              cx="52"
              cy="52"
              r="${radius}"
              fill="none"
              stroke="#10b981"
              stroke-width="12"
              stroke-dasharray="${cleanDash} ${circumference}"
              transform="rotate(-90 52 52)"
            />
            <circle
              cx="52"
              cy="52"
              r="${radius}"
              fill="none"
              stroke="#ef4444"
              stroke-width="12"
              stroke-dasharray="${toxicDash} ${circumference}"
              stroke-dashoffset="${-cleanDash}"
              transform="rotate(-90 52 52)"
            />
            <text x="52" y="56" text-anchor="middle" fill="#eef2ff" font-size="13" font-weight="700">
              ${pct(toxic, total)}%
            </text>
          </svg>
          <div class="bar-list" style="flex: 1; min-width: 210px;">
            ${rows
              .map((row) => {
                const width = Math.max(row.count > 0 ? 3 : 0, Math.round((row.count / total) * 100));
                return `
                  <div class="bar-row">
                    <span class="bar-label">${escapeHtml(row.label)}</span>
                    <div class="bar-track">
                      <div class="bar-fill ${row.variant}" style="width: ${width}%"></div>
                    </div>
                    <span class="bar-count">${row.count.toLocaleString("es-ES")} (${pct(row.count, total)}%)</span>
                  </div>
                `;
              })
              .join("")}
          </div>
        </div>
      </article>
    `;
  }

  function renderMetrics(data) {
    const sampleCount = Number(data.sample_count) || 0;
    renderKpis(data);

    const byModel = groupTopEntries(data.by_model, 8);
    const byLanguage = groupTopEntries(data.by_language, 8);
    const byCountry = groupTopEntries(data.by_country, 8);

    chartsGrid.innerHTML = [
      renderModerationSvgCard(data),
      renderBarCard("Distribución por Modelo", byModel, sampleCount, ""),
      renderBarCard("Distribución por Idioma", byLanguage, sampleCount, ""),
      renderBarCard("Distribución por País", byCountry, sampleCount, ""),
    ].join("");
  }

  async function loadMetrics() {
    if (activeController) {
      activeController.abort();
    }
    activeController = new AbortController();

    const sampleSize = Number.parseInt(sampleSizeSelect.value, 10) || 500;
    const filterState = filterController.getState();
    const url = buildApiUrl("/api/metrics", filterState, { sample_size: sampleSize });

    setStatus("Calculando métricas sobre los registros filtrados...", { loading: true });

    try {
      const response = await fetch(url, { signal: activeController.signal });
      if (!response.ok) {
        const errPayload = await response.json().catch(() => ({}));
        throw new Error(errPayload.detail || `Error HTTP ${response.status}`);
      }
      const data = await response.json();
      loadedBadgeEl.textContent = `Cargados: ${data.loaded ?? 0}${data.has_more ? "" : " (completo)"}`;
      renderMetrics(data);
      setStatus(`Métricas calculadas sobre ${data.sample_count} conversaciones.`);
      filterController.refreshFilters();
    } catch (err) {
      if (err.name === "AbortError") return;
      setStatus(err.message || "No se pudieron calcular las métricas.", { isError: true });
      kpiGrid.innerHTML = "";
      chartsGrid.innerHTML =
        '<div class="empty-state">Error al obtener métricas del backend.</div>';
    }
  }

  sampleSizeSelect.addEventListener("change", loadMetrics);
  refreshBtn.addEventListener("click", loadMetrics);

  filterController = bindFilterBar({
    form: filterForm,
    clearButton: clearFiltersBtn,
    onChange: loadMetrics,
    onStatus: (message, isError) => setStatus(message, { isError }),
  });

  loadMetrics();
})();
