(function () {
  "use strict";

  const FILTER_KEYS = ["q", "model", "language", "country", "toxic", "redacted"];

  function getApiBase() {
    if (typeof window.API_BASE === "string") {
      return window.API_BASE.replace(/\/$/, "");
    }
    return "";
  }

  function normalizeState(raw) {
    const input = raw || {};
    const boolVal = (value) => {
      if (value === true || value === "true") return "true";
      if (value === false || value === "false") return "false";
      return "";
    };
    return {
      q: typeof input.q === "string" ? input.q.trim() : "",
      model: typeof input.model === "string" ? input.model.trim() : "",
      language: typeof input.language === "string" ? input.language.trim() : "",
      country: typeof input.country === "string" ? input.country.trim() : "",
      toxic: boolVal(input.toxic),
      redacted: boolVal(input.redacted),
    };
  }

  function readStateFromUrl() {
    const params = new URLSearchParams(window.location.search);
    return normalizeState({
      q: params.get("q") || "",
      model: params.get("model") || "",
      language: params.get("language") || "",
      country: params.get("country") || "",
      toxic: params.get("toxic") || "",
      redacted: params.get("redacted") || "",
    });
  }

  function toSearchParams(state, extraParams) {
    const clean = normalizeState(state);
    const params = new URLSearchParams();
    for (const key of FILTER_KEYS) {
      if (clean[key]) {
        params.set(key, clean[key]);
      }
    }
    if (extraParams) {
      for (const [key, value] of Object.entries(extraParams)) {
        if (value !== null && value !== undefined && value !== "") {
          params.set(key, String(value));
        }
      }
    }
    return params;
  }

  function syncNavLinks(state) {
    const query = toSearchParams(state).toString();
    const links = document.querySelectorAll("a[data-preserve-query]");
    for (const link of links) {
      const baseHref = link.dataset.baseHref || link.getAttribute("href").split("?")[0];
      link.dataset.baseHref = baseHref;
      link.setAttribute("href", query ? `${baseHref}?${query}` : baseHref);
    }
  }

  function writeStateToUrl(state, options) {
    const opts = options || {};
    const clean = normalizeState(state);
    const params = toSearchParams(clean);
    const currentParams = new URLSearchParams(window.location.search);

    if (Array.isArray(opts.keepParams)) {
      for (const key of opts.keepParams) {
        const val = currentParams.get(key);
        if (val) params.set(key, val);
      }
    }

    const query = params.toString();
    const nextUrl = query ? `${window.location.pathname}?${query}` : window.location.pathname;
    if (opts.replace === false) {
      window.history.pushState(null, "", nextUrl);
    } else {
      window.history.replaceState(null, "", nextUrl);
    }
    syncNavLinks(clean);
    return clean;
  }

  function buildApiUrl(path, state, extraParams) {
    const params = toSearchParams(state, extraParams);
    const qs = params.toString();
    const base = getApiBase();
    return qs ? `${base}${path}?${qs}` : `${base}${path}`;
  }

  function readFormState(form) {
    const data = new FormData(form);
    return normalizeState({
      q: data.get("q"),
      model: data.get("model"),
      language: data.get("language"),
      country: data.get("country"),
      toxic: data.get("toxic"),
      redacted: data.get("redacted"),
    });
  }

  function applyStateToForm(form, state) {
    const clean = normalizeState(state);
    for (const key of FILTER_KEYS) {
      const control = form.elements.namedItem(key);
      if (!control) continue;
      if (control.tagName === "SELECT" && clean[key]) {
        const exists = Array.from(control.options).some((opt) => opt.value === clean[key]);
        if (!exists) {
          const fallbackOpt = document.createElement("option");
          fallbackOpt.value = clean[key];
          fallbackOpt.textContent = clean[key];
          control.appendChild(fallbackOpt);
        }
      }
      control.value = clean[key];
    }
  }

  function populateSelect(selectEl, values, selectedValue, emptyLabel) {
    if (!selectEl) return;
    const preserved = selectedValue || "";
    const unique = Array.from(new Set(values || []));
    if (preserved && !unique.some((v) => v.toLowerCase() === preserved.toLowerCase())) {
      unique.unshift(preserved);
    }

    selectEl.innerHTML = "";
    const defaultOpt = document.createElement("option");
    defaultOpt.value = "";
    defaultOpt.textContent = emptyLabel;
    selectEl.appendChild(defaultOpt);

    for (const value of unique) {
      const opt = document.createElement("option");
      opt.value = value;
      opt.textContent = value;
      selectEl.appendChild(opt);
    }

    if (preserved) {
      const match = Array.from(selectEl.options).find(
        (opt) => opt.value.toLowerCase() === preserved.toLowerCase()
      );
      selectEl.value = match ? match.value : preserved;
    } else {
      selectEl.value = "";
    }
  }

  async function fetchFilterOptions() {
    const response = await fetch(`${getApiBase()}/api/filters`);
    if (!response.ok) {
      throw new Error(`Error al cargar filtros (${response.status})`);
    }
    return response.json();
  }

  function bindFilterBar(config) {
    const { form, clearButton, onChange, onStatus } = config;
    let state = readStateFromUrl();
    applyStateToForm(form, state);
    syncNavLinks(state);

    async function refreshFilters() {
      try {
        const options = await fetchFilterOptions();
        populateSelect(form.elements.namedItem("model"), options.model, state.model, "Todos");
        populateSelect(form.elements.namedItem("language"), options.language, state.language, "Todos");
        populateSelect(form.elements.namedItem("country"), options.country, state.country, "Todos");
        return options;
      } catch (err) {
        if (typeof onStatus === "function") {
          onStatus(err.message, true);
        }
        return null;
      }
    }

    function commit(nextState, replace) {
      state = writeStateToUrl(nextState, { replace });
      applyStateToForm(form, state);
      onChange(state);
    }

    form.addEventListener("submit", (event) => {
      event.preventDefault();
      commit(readFormState(form), false);
    });

    for (const select of form.querySelectorAll("select")) {
      select.addEventListener("change", () => {
        commit(readFormState(form), false);
      });
    }

    if (clearButton) {
      clearButton.addEventListener("click", () => {
        commit(normalizeState({}), false);
      });
    }

    window.addEventListener("popstate", () => {
      state = readStateFromUrl();
      applyStateToForm(form, state);
      syncNavLinks(state);
      onChange(state);
    });

    refreshFilters();

    return {
      getState: () => ({ ...state }),
      refreshFilters,
    };
  }

  function isEditableTarget(target) {
    if (!target) return false;
    const tag = target.tagName;
    return (
      tag === "INPUT" ||
      tag === "TEXTAREA" ||
      tag === "SELECT" ||
      target.isContentEditable
    );
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  window.QueryUrl = {
    FILTER_KEYS,
    getApiBase,
    readStateFromUrl,
    writeStateToUrl,
    syncNavLinks,
    buildApiUrl,
    bindFilterBar,
    isEditableTarget,
    escapeHtml,
  };
})();
