(function () {
  const config = window.__PORTAL_CONFIG__ || {};
  const API_BASE_URL = (config.API_BASE_URL || "/api").replace(/\/$/, "");
  const GOOGLE_CLIENT_ID = config.GOOGLE_CLIENT_ID || "";
  const app = document.getElementById("app");

  const state = {
    user: null,
    authStatus: "loading",
    overview: null,
    analyticsStatus: "idle",
    analyticsError: "",
    activePath: window.location.pathname,
    filters: {
      dateRange: "7",
      platform: "",
      topic: "",
      entity: "",
      location: "",
      search: "",
    },
  };

  const pages = [
    ["Overview", "/analytics", "home"],
    ["Topics", "/analytics/topics", "hash"],
    ["Entities", "/analytics/entities", "users"],
    ["Locations", "/analytics/locations", "pin"],
    ["Sources", "/analytics/sources", "database"],
    ["Reports", "/analytics/reports", "report"],
  ];

  window.addEventListener("popstate", function () {
    state.activePath = window.location.pathname;
    render();
    if (isAnalyticsPath()) {
      ensureAnalytics();
    }
  });

  init();

  async function init() {
    renderShell("loading");
    await loadSession();
    render();
    if (isAnalyticsPath() && state.user) {
      await loadOverview();
    }
  }

  function isAnalyticsPath() {
    return state.activePath === "/analytics" || state.activePath.startsWith("/analytics/");
  }

  async function loadSession() {
    state.authStatus = "loading";
    try {
      const user = await apiGet("/auth/me");
      state.user = user;
      state.authStatus = "authenticated";
    } catch (error) {
      const refreshed = await refreshSession();
      if (refreshed) {
        try {
          state.user = await apiGet("/auth/me");
          state.authStatus = "authenticated";
          return;
        } catch {}
      }
      state.user = null;
      state.authStatus = "unauthenticated";
    }
  }

  async function refreshSession() {
    try {
      await apiPost("/auth/refresh", {});
      return true;
    } catch {
      return false;
    }
  }

  async function loadOverview() {
    state.analyticsStatus = "loading";
    state.analyticsError = "";
    render();
    try {
      state.overview = await apiGet("/analytics/overview" + buildQuery());
      state.analyticsStatus = "ready";
    } catch (error) {
      if (error.status === 401) {
        state.user = null;
        state.authStatus = "unauthenticated";
        navigate("/");
        return;
      }
      state.analyticsError = error.message || "Dashboard belum bisa dimuat.";
      state.analyticsStatus = "error";
    }
    render();
  }

  function buildQuery() {
    const params = new URLSearchParams();
    const days = Number(state.filters.dateRange || 7);
    const today = new Date();
    const dateTo = toISODate(today);
    const dateFrom = toISODate(new Date(today.getFullYear(), today.getMonth(), today.getDate() - days + 1));
    params.set("date_from", dateFrom);
    params.set("date_to", dateTo);
    ["platform", "topic", "entity", "location", "search"].forEach(function (key) {
      const value = (state.filters[key] || "").trim();
      if (value) params.set(key, value);
    });
    return "?" + params.toString();
  }

  function toISODate(date) {
    return date.toISOString().slice(0, 10);
  }

  async function apiGet(path) {
    return apiRequest(path, { method: "GET" });
  }

  async function apiPost(path, body) {
    return apiRequest(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  }

  async function apiRequest(path, init) {
    const response = await fetch(API_BASE_URL + path, {
      ...init,
      credentials: "include",
    });
    let payload = null;
    try {
      payload = await response.json();
    } catch {}
    if (!response.ok) {
      const error = new Error(payload?.message || payload?.detail || "Request gagal.");
      error.status = response.status;
      throw error;
    }
    return payload && Object.prototype.hasOwnProperty.call(payload, "data") ? payload.data : payload;
  }

  function render() {
    if (state.authStatus === "loading") {
      renderShell("loading");
      return;
    }
    if (isAnalyticsPath()) {
      if (!state.user) {
        navigate("/", { replace: true, skipRender: true });
        renderLanding();
        return;
      }
      renderAnalytics();
      return;
    }
    if (state.activePath === "/login") {
      renderLogin();
      return;
    }
    renderLanding();
  }

  function renderShell(message) {
    app.innerHTML = `<main class="loading-page"><div class="brand-mark">${logoSvg()}</div><strong>${message === "loading" ? "Memuat Social Intelligence" : message}</strong></main>`;
  }

  function renderLanding() {
    const signedIn = Boolean(state.user);
    app.innerHTML = `
      <div class="public-shell">
        <header class="public-nav">
          <button class="brand plain-button" data-route="/">
            <span class="brand-mark">${logoSvg()}</span>
            <span>Social Intelligence</span>
          </button>
          <nav>
            <a href="/" data-route="/">Home</a>
            <a href="#features">Features</a>
            <a href="#about">About</a>
          </nav>
          ${
            signedIn
              ? `<button class="google-button" data-route="/analytics"><span>${googleGlyph()}</span>Analytics</button>`
              : `<button class="google-button" data-route="/login"><span>${googleGlyph()}</span>Masuk dengan Google</button>`
          }
        </header>

        <main>
          <section class="hero-section">
            <div class="hero-copy">
              <span class="pill">AI-Powered Social Media Intelligence</span>
              <h1>Memahami Percakapan. Mengambil Keputusan. <strong>Dengan Kecerdasan AI.</strong></h1>
              <p>
                Social Intelligence memantau dan menganalisis percakapan di media sosial secara real-time,
                lalu memperkaya data dengan AI untuk memberikan insight yang akurat, cepat, dan relevan.
              </p>
              <div class="hero-actions">
                <button class="primary-action" data-route="${signedIn ? "/analytics" : "/login"}">
                  <span>${googleGlyph()}</span>${signedIn ? "Buka Analytics" : "Masuk dengan Google"}
                </button>
                <a class="secondary-action" href="#features">${icon("book")}Pelajari Lebih Lanjut</a>
              </div>
              <p class="security-note">${icon("shield")} Aman, privasi terjaga, dan data Anda terlindungi.</p>
            </div>
            <div class="summary-preview">
              <div class="preview-header">
                <strong>Ringkasan Percakapan</strong>
                <span>${icon("calendar")} 7 Hari Terakhir</span>
              </div>
              <div class="preview-chart">
                <div>
                  <small>Total Mentions</small>
                  <strong>24.562</strong>
                  <em>+ 18,6%</em>
                </div>
                ${sparkline([12, 25, 32, 29, 37, 48, 31, 35, 39, 24, 28, 36, 44, 40, 51])}
              </div>
              <div class="preview-grid">
                <div>${donut(62, "Positif", "#16b86a")}<span>Positif<br><b>62%</b></span></div>
                <div class="bar-list">${bars([
                  ["Pelayanan Publik", 88, "28%"],
                  ["Transportasi", 74, "21%"],
                  ["Kebijakan Pemerintah", 61, "17%"],
                  ["Ekonomi", 48, "14%"],
                ])}</div>
              </div>
            </div>
          </section>

          <section class="stat-strip" id="features">
            ${landingStat("chat", "24K+", "Konten Dianalisis", "Total percakapan yang telah dianalisis")}
            ${landingStat("globe", "20+", "Sumber Dipantau", "Platform dan kanal media sosial")}
            ${landingStat("hash", "15", "Kategori Topik", "Klasifikasi topik dengan AI")}
            ${landingStat("refresh", "Diperbarui Berkala", "", "Data diperbarui otomatis setiap beberapa menit")}
          </section>

          <section class="insight-panel" id="about">
            <h2>Sekilas Insight</h2>
            <div class="insight-grid">
              <article><h3>Tren Percakapan</h3>${sparkline([10, 22, 29, 25, 34, 42, 27, 31, 35, 20, 24, 33, 38, 34, 48])}</article>
              <article><h3>Distribusi Topik</h3>${bars([
                ["Pelayanan Publik", 90, "28%"],
                ["Transportasi", 72, "21%"],
                ["Kebijakan Pemerintah", 58, "17%"],
                ["Ekonomi", 45, "14%"],
                ["Pendidikan", 38, "11%"],
              ])}</article>
              <article><h3>Top Entities</h3>${entityList([
                ["Kementerian Perhubungan", "2.842"],
                ["Jasa Marga", "2.153"],
                ["Dirjen Dukcapil", "1.476"],
                ["Bank Indonesia", "1.231"],
              ])}</article>
            </div>
          </section>

          <section class="workflow-band">
            <h2>Cara Kerja Social Intelligence</h2>
            <div class="workflow-steps">
              ${workflowStep("bug", "1. Crawling", "Memantau berbagai sumber media sosial dan online secara real-time.")}
              ${workflowStep("brain", "2. AI Enrichment", "Mengklasifikasikan topik, entity, lokasi, dan relevansi percakapan.")}
              ${workflowStep("chart", "3. Analytics", "Insight disajikan dalam visualisasi untuk pengambilan keputusan.")}
            </div>
          </section>
        </main>

        <footer class="public-footer">
          <div><strong>Social Intelligence</strong><p>Platform analisis percakapan sosial dengan kecerdasan AI.</p></div>
          <div><strong>Privasi & Keamanan</strong><p>Kami menjaga keamanan data sesuai standar terbaik.</p></div>
        </footer>
      </div>
    `;
    bindNavigation();
  }

  function renderLogin() {
    app.innerHTML = `
      <main class="login-shell">
        <section class="login-panel">
          <button class="brand plain-button" data-route="/">
            <span class="brand-mark">${logoSvg()}</span>
            <span>Social Intelligence</span>
          </button>
          <h1>Masuk ke Analytics Portal</h1>
          <p>Gunakan akun Google terverifikasi untuk melihat dashboard analytics.</p>
          <div id="google-signin" class="google-signin-slot"></div>
          ${GOOGLE_CLIENT_ID ? "" : `<div class="inline-error">GOOGLE_OAUTH_CLIENT_ID belum tersedia di konfigurasi portal.</div>`}
        </section>
      </main>
    `;
    bindNavigation();
    mountGoogleButton();
  }

  function mountGoogleButton() {
    if (!GOOGLE_CLIENT_ID || !window.google?.accounts?.id) return;
    window.google.accounts.id.initialize({
      client_id: GOOGLE_CLIENT_ID,
      callback: async function (response) {
        try {
          await apiPost("/auth/google", { credential: response.credential });
          await loadSession();
          navigate("/analytics");
          await loadOverview();
        } catch (error) {
          const slot = document.getElementById("google-signin");
          slot.insertAdjacentHTML("afterend", `<div class="inline-error">${escapeHtml(error.message || "Login Google gagal.")}</div>`);
        }
      },
    });
    window.google.accounts.id.renderButton(document.getElementById("google-signin"), {
      theme: "outline",
      size: "large",
      text: "signin_with",
      shape: "rectangular",
      width: 280,
    });
  }

  function renderAnalytics() {
    const overview = state.overview;
    const options = overview?.options || { platforms: [], topics: [], entities: [], locations: [] };
    app.innerHTML = `
      <div class="analytics-shell">
        <aside class="sidebar">
          <button class="brand plain-button" data-route="/">
            <span class="brand-mark">${logoSvg()}</span>
            <span>Social Intelligence</span>
          </button>
          <nav class="side-nav">
            ${pages.map(function (page) {
              return `<button class="${isActive(page[1]) ? "active" : ""}" data-route="${page[1]}">${icon(page[2])}<span>${page[0]}</span></button>`;
            }).join("")}
          </nav>
          <div class="profile-box">
            <img src="${escapeHtml(state.user.picture_url || "")}" alt="" onerror="this.style.display='none'" />
            <div><strong>${escapeHtml(state.user.name || state.user.display_name || state.user.email)}</strong><span>${escapeHtml(state.user.role || "user")}</span></div>
            <button title="Keluar" data-logout>${icon("logout")}</button>
          </div>
        </aside>
        <main class="analytics-main">
          <header class="analytics-header">
            <h1>${pageTitle()}</h1>
            <label class="search-box">${icon("search")}<input data-filter="search" placeholder="Cari caption, entity, event, lokasi..." value="${escapeHtml(state.filters.search)}" /></label>
            <span class="updated">${icon("refresh")} Diperbarui berkala</span>
          </header>
          ${renderFilters(options)}
          ${renderAnalyticsContent(overview)}
        </main>
      </div>
    `;
    bindNavigation();
    bindAnalyticsEvents();
  }

  function renderFilters(options) {
    return `
      <section class="filters">
        ${selectFilter("dateRange", "Date Range", [["7", "7 Hari Terakhir"], ["14", "14 Hari Terakhir"], ["30", "30 Hari Terakhir"]])}
        ${selectFilter("platform", "Platform", [["", "Semua Platform"]].concat(options.platforms.map((item) => [item, item])))}
        ${selectFilter("topic", "Topic", [["", "Semua Topik"]].concat(options.topics.map((item) => [item, item])))}
        ${selectFilter("entity", "Main Entity", [["", "Semua Entity"]].concat(options.entities.map((item) => [item, item])))}
        ${selectFilter("location", "Location", [["", "Semua Lokasi"]].concat(options.locations.map((item) => [item, item])))}
        <button class="reset-button" data-reset>${icon("refresh")}Reset Filter</button>
      </section>
    `;
  }

  function renderAnalyticsContent(overview) {
    if (state.analyticsStatus === "loading" && !overview) {
      return `<section class="dashboard-grid skeletons">${Array.from({ length: 8 }, () => `<div class="skeleton-card"></div>`).join("")}</section>`;
    }
    if (state.analyticsStatus === "error") {
      return `<section class="state-panel"><h2>Dashboard belum bisa dimuat</h2><p>${escapeHtml(state.analyticsError)}</p><button class="primary-action" data-retry>Retry</button></section>`;
    }
    if (!overview) {
      return `<section class="state-panel"><h2>Belum ada data</h2><p>Analytics akan muncul saat data konten dan enrichment tersedia.</p></section>`;
    }
    if (state.activePath !== "/analytics") {
      return renderDimensionPage(overview);
    }
    return `
      <section class="kpi-grid">${overview.kpis.map(kpiCard).join("")}</section>
      <section class="dashboard-grid">
        <article class="panel wide"><div class="panel-title"><h2>Content Volume Over Time</h2><div class="tabs"><button class="active">Contents</button><button>Comments</button><button>Engagement</button></div></div>${lineChart(overview.content_volume, "contents")}</article>
        <article class="panel"><h2>Topic Distribution</h2>${bars(overview.topic_distribution.map((item) => [item.label, item.percent, item.percent + "%"]))}</article>
        <article class="panel wide"><h2>Topic Trend Over Time (Top 5)</h2>${multiLineChart(overview.topic_trend)}</article>
        <article class="panel"><h2>Top Main Entities</h2>${bars(overview.top_entities.map((item) => [item.label, item.percent, item.value]))}</article>
        <article class="panel"><h2>Top Locations</h2>${bars(overview.top_locations.map((item) => [item.label, item.percent, item.percent + "%"]))}</article>
        <article class="panel wide"><h2>Top Source Accounts</h2>${sourceTable(overview.top_sources)}</article>
        <article class="panel"><h2>AI Enrichment Coverage</h2>${coverageBlock(overview.enrichment_coverage)}</article>
        <article class="panel wide"><h2>Engagement Over Time</h2>${lineChart(overview.engagement_over_time, "engagement")}</article>
      </section>
    `;
  }

  function renderDimensionPage(overview) {
    const path = state.activePath;
    if (path.endsWith("/topics")) {
      return `<section class="panel page-panel"><h2>Topics</h2>${bars(overview.topic_distribution.map((item) => [item.label, item.percent, item.value]))}</section>`;
    }
    if (path.endsWith("/entities")) {
      return `<section class="panel page-panel"><h2>Entities</h2>${bars(overview.top_entities.map((item) => [item.label, item.percent, item.value]))}</section>`;
    }
    if (path.endsWith("/locations")) {
      return `<section class="panel page-panel"><h2>Locations</h2>${bars(overview.top_locations.map((item) => [item.label, item.percent, item.value]))}</section>`;
    }
    if (path.endsWith("/sources")) {
      return `<section class="panel page-panel"><h2>Sources</h2>${sourceTable(overview.top_sources)}</section>`;
    }
    return `<section class="panel page-panel"><h2>Reports</h2><div class="empty-state">Belum ada laporan terjadwal untuk filter ini.</div></section>`;
  }

  function bindNavigation() {
    document.querySelectorAll("[data-route]").forEach(function (element) {
      element.addEventListener("click", function (event) {
        event.preventDefault();
        navigate(element.getAttribute("data-route"));
      });
    });
  }

  function bindAnalyticsEvents() {
    document.querySelectorAll("[data-filter]").forEach(function (element) {
      element.addEventListener("change", updateFilter);
      element.addEventListener("keydown", function (event) {
        if (event.key === "Enter") updateFilter(event);
      });
    });
    document.querySelector("[data-reset]")?.addEventListener("click", function () {
      state.filters = { dateRange: "7", platform: "", topic: "", entity: "", location: "", search: "" };
      loadOverview();
    });
    document.querySelector("[data-retry]")?.addEventListener("click", loadOverview);
    document.querySelector("[data-logout]")?.addEventListener("click", logout);
  }

  function updateFilter(event) {
    const key = event.currentTarget.getAttribute("data-filter");
    state.filters[key] = event.currentTarget.value;
    loadOverview();
  }

  async function ensureAnalytics() {
    if (!state.user) return;
    if (!state.overview) await loadOverview();
  }

  async function logout() {
    try {
      await apiPost("/auth/logout", {});
    } catch {}
    state.user = null;
    state.authStatus = "unauthenticated";
    state.overview = null;
    navigate("/");
  }

  function navigate(path, options) {
    if (state.activePath !== path) {
      if (options?.replace) window.history.replaceState({}, "", path);
      else window.history.pushState({}, "", path);
      state.activePath = path;
    }
    if (!options?.skipRender) render();
    if (isAnalyticsPath() && state.user) ensureAnalytics();
  }

  function isActive(path) {
    return state.activePath === path;
  }

  function pageTitle() {
    const current = pages.find((page) => page[1] === state.activePath);
    return current ? (current[0] === "Overview" ? "Analytics Overview" : current[0]) : "Analytics Overview";
  }

  function selectFilter(key, label, options) {
    return `<label><span>${label}</span><select data-filter="${key}">${options.map(([value, text]) => `<option value="${escapeHtml(value)}" ${state.filters[key] === value ? "selected" : ""}>${escapeHtml(text)}</option>`).join("")}</select></label>`;
  }

  function kpiCard(kpi) {
    const value = kpi.key === "relevance_rate" ? formatPercent(kpi.value) : formatNumber(kpi.value);
    const delta = kpi.delta_points ?? kpi.delta_percent ?? 0;
    return `<article class="kpi-card"><span>${icon(kpiIcon(kpi.key))}</span><div><small>${escapeHtml(kpi.label)}</small><strong>${value}</strong><em class="${delta < 0 ? "down" : ""}">${delta >= 0 ? "+" : ""}${formatNumber(delta)}${kpi.delta_points == null ? "%" : " pp"}</em><p>vs periode sebelumnya</p></div></article>`;
  }

  function kpiIcon(key) {
    return { total_content: "chat", relevant_content: "check", relevance_rate: "target", total_comments: "message", total_engagement: "like" }[key] || "chart";
  }

  function landingStat(iconName, value, title, desc) {
    return `<article><span>${icon(iconName)}</span><div><strong>${value || title}</strong>${value ? `<h3>${title}</h3>` : ""}<p>${desc}</p></div></article>`;
  }

  function workflowStep(iconName, title, desc) {
    return `<article><span>${icon(iconName)}</span><div><h3>${title}</h3><p>${desc}</p></div></article>`;
  }

  function sourceTable(items) {
    if (!items.length) return `<div class="empty-state">Tidak ada source untuk filter ini.</div>`;
    return `<table><thead><tr><th>Account</th><th>Content</th><th>Relevant</th><th>Rate</th><th>Engagement</th></tr></thead><tbody>${items.map((item) => `<tr><td>${escapeHtml(item.account)}</td><td>${formatNumber(item.content)}</td><td>${formatNumber(item.relevant)}</td><td>${formatPercent(item.relevance_rate)}</td><td>${formatNumber(item.engagement)}</td></tr>`).join("")}</tbody></table>`;
  }

  function coverageBlock(coverage) {
    return `<div class="coverage"><div>${donut(coverage.coverage_rate, "Tercakup", "#16b86a")}</div><ul><li><b>Relevant</b><span>${formatNumber(coverage.relevant)}</span></li><li><b>Skipped / Tidak Relevan</b><span>${formatNumber(coverage.skipped)}</span></li><li><b>Pending</b><span>${formatNumber(coverage.pending)}</span></li></ul></div>`;
  }

  function bars(items) {
    if (!items.length) return `<div class="empty-state">Tidak ada data untuk filter ini.</div>`;
    return items.map(function (item, index) {
      const width = Math.max(4, Math.min(Number(item[1]) || 0, 100));
      return `<div class="bar-row"><span>${escapeHtml(String(item[0]))}</span><div><i style="width:${width}%;--bar:${barColor(index)}"></i></div><b>${escapeHtml(String(item[2]))}</b></div>`;
    }).join("");
  }

  function entityList(items) {
    return items.map((item) => `<div class="entity-row"><span>${escapeHtml(item[0])}</span><b>${escapeHtml(item[1])} mentions</b></div>`).join("");
  }

  function lineChart(points, key) {
    const values = points.map((point) => Number(point[key]) || 0);
    return sparkline(values, points.map((point) => formatShortDate(point.date)));
  }

  function multiLineChart(series) {
    if (!series.length) return `<div class="empty-state">Belum ada tren topik.</div>`;
    const max = Math.max(1, ...series.flatMap((item) => item.points.map((point) => point.contents)));
    const colors = ["#2563eb", "#7c3aed", "#16a34a", "#f59e0b", "#db2777"];
    const lines = series.map(function (item, index) {
      const values = item.points.map((point, pointIndex) => {
        const x = (pointIndex / Math.max(item.points.length - 1, 1)) * 100;
        const y = 84 - (point.contents / max) * 68;
        return `${x},${y}`;
      }).join(" ");
      return `<polyline points="${values}" fill="none" stroke="${colors[index % colors.length]}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" />`;
    }).join("");
    const legend = series.map((item, index) => `<span><i style="background:${colors[index % colors.length]}"></i>${escapeHtml(item.topic)}</span>`).join("");
    return `<div class="chart-legend">${legend}</div><svg class="chart" viewBox="0 0 100 92" preserveAspectRatio="none">${gridLines()}${lines}</svg>`;
  }

  function sparkline(values, labels) {
    const max = Math.max(1, ...values);
    const points = values.map(function (value, index) {
      const x = (index / Math.max(values.length - 1, 1)) * 100;
      const y = 84 - (value / max) * 68;
      return `${x},${y}`;
    }).join(" ");
    return `<svg class="chart" viewBox="0 0 100 92" preserveAspectRatio="none">${gridLines()}<polyline points="${points}" fill="none" stroke="#2563eb" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round" /><polygon points="0,92 ${points} 100,92" fill="rgba(37,99,235,.08)" /></svg>${labels ? `<div class="axis">${labels.map((label) => `<span>${escapeHtml(label)}</span>`).join("")}</div>` : ""}`;
  }

  function gridLines() {
    return `<path d="M0 16H100M0 38H100M0 60H100M0 82H100" stroke="rgba(20,31,65,.08)" stroke-width=".7" />`;
  }

  function donut(percent, label, color) {
    const safePercent = Math.max(0, Math.min(Number(percent) || 0, 100));
    return `<div class="donut" style="--percent:${safePercent};--donut:${color}"><strong>${formatPercent(safePercent)}</strong><span>${escapeHtml(label)}</span></div>`;
  }

  function icon(name) {
    const paths = {
      home: "M3 10.5 12 3l9 7.5V21a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z",
      hash: "M10 3 8 21M16 3l-2 18M4 9h17M3 15h17",
      users: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75",
      pin: "M12 22s7-4.5 7-11a7 7 0 1 0-14 0c0 6.5 7 11 7 11zM12 11.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z",
      database: "M4 6c0-2 16-2 16 0v12c0 2-16 2-16 0zM4 6v6c0 2 16 2 16 0M4 12v6",
      report: "M6 2h9l5 5v15H6zM14 2v6h6M9 13h7M9 17h5",
      logout: "M10 17l5-5-5-5M15 12H3M21 3v18",
      search: "M21 21l-4.3-4.3M10.8 18a7.2 7.2 0 1 1 0-14.4 7.2 7.2 0 0 1 0 14.4z",
      refresh: "M21 12a9 9 0 0 1-15.5 6.2M3 12A9 9 0 0 1 18.5 5.8M18 3v5h-5M6 21v-5h5",
      calendar: "M8 2v4M16 2v4M3 10h18M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z",
      shield: "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z",
      book: "M4 19.5A2.5 2.5 0 0 1 6.5 17H20M4 4.5A2.5 2.5 0 0 1 6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5zM4 4.5v15",
      chat: "M21 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4z",
      globe: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM2 12h20M12 2a15 15 0 0 1 0 20M12 2a15 15 0 0 0 0 20",
      check: "M20 6 9 17l-5-5",
      target: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 18a6 6 0 1 0 0-12 6 6 0 0 0 0 12zM12 14a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
      message: "M21 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4zM8 10h8M8 14h5",
      like: "M7 22H4a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2h3M7 22V10l5-8 1 1a4 4 0 0 1 1 3l-1 3h5a3 3 0 0 1 3 3l-2 7a4 4 0 0 1-4 3z",
      bug: "M8 2l1.5 2M16 2l-1.5 2M3 13h4M17 13h4M5 20l3-3M19 20l-3-3M8 8a4 4 0 0 1 8 0v5a4 4 0 0 1-8 0z",
      brain: "M8 6a3 3 0 0 1 6-1 3 3 0 0 1 4 4 3 3 0 0 1 0 6 3 3 0 0 1-4 4 3 3 0 0 1-6-1 3 3 0 0 1-2-5 3 3 0 0 1 2-7z",
      chart: "M4 19V5M9 19v-7M14 19V9M19 19V3M3 21h18",
    };
    return `<svg aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[name] || paths.chart}" /></svg>`;
  }

  function logoSvg() {
    return `<svg viewBox="0 0 32 32" aria-hidden="true"><path d="M6.5 20.5c2.6-8 6.4-12 11.4-12 4.2 0 7 2.9 7.6 7.4.6 4.4-2.5 7.6-7.4 7.6-2 0-3.7-.5-5-1.4l-5.8 2.4 1.9-4.7z" fill="currentColor"/><path d="m11 17 3.1-4.2 3.4 3 3.5-5.1v7.8l-3.3 2.1-3.3-3.2-3.4 3.9z" fill="#fff"/></svg>`;
  }

  function googleGlyph() {
    return `<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="#4285F4" d="M22.6 12.2c0-.7-.1-1.3-.2-1.9H12v3.6h6c-.3 1.4-1 2.5-2.1 3.2v2.7h3.4c2-1.8 3.3-4.6 3.3-7.6z"/><path fill="#34A853" d="M12 23c3 0 5.5-1 7.3-3.2l-3.4-2.7c-.9.6-2.2 1-3.9 1-3 0-5.5-2-6.4-4.8H2.1v2.8C3.9 20.2 7.7 23 12 23z"/><path fill="#FBBC05" d="M5.6 13.3a6.7 6.7 0 0 1 0-4.3V6.2H2.1a11 11 0 0 0 0 9.8z"/><path fill="#EA4335" d="M12 5.9c1.6 0 3.1.6 4.2 1.7l3.2-3.2A10.8 10.8 0 0 0 12 1 11 11 0 0 0 2.1 6.2L5.6 9C6.5 6.9 9 5.9 12 5.9z"/></svg>`;
  }

  function barColor(index) {
    return ["#2563eb", "#3b82f6", "#6366f1", "#7c3aed", "#a855f7"][index % 5];
  }

  function formatNumber(value) {
    return new Intl.NumberFormat("id-ID", { maximumFractionDigits: 1 }).format(Number(value) || 0);
  }

  function formatPercent(value) {
    return `${formatNumber(value)}%`;
  }

  function formatShortDate(value) {
    return new Intl.DateTimeFormat("id-ID", { day: "2-digit", month: "short" }).format(new Date(value));
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
})();
