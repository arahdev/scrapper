const targetUrlEl = document.querySelector("#targetUrl");
const headlessModeEl = document.querySelector("#headlessMode");
const openBtnEl = document.querySelector("#openBtn");
const refreshBtnEl = document.querySelector("#refreshBtn");
const prevTableBtnEl = document.querySelector("#prevTableBtn");
const nextTableBtnEl = document.querySelector("#nextTableBtn");
const findNextBtnEl = document.querySelector("#findNextBtn");
const nextButtonSelectEl = document.querySelector("#nextButtonSelect");
const applyNextBtnEl = document.querySelector("#applyNextBtn");
const clickNextBtnEl = document.querySelector("#clickNextBtn");
const minDelayEl = document.querySelector("#minDelay");
const maxDelayEl = document.querySelector("#maxDelay");
const startAutoScrollBtnEl = document.querySelector("#startAutoScrollBtn");
const stopAutoScrollBtnEl = document.querySelector("#stopAutoScrollBtn");
const stopWhenStableEl = document.querySelector("#stopWhenStable");
const stableRoundsEl = document.querySelector("#stableRounds");
const statusBannerEl = document.querySelector("#statusBanner");
const summaryBoxEl = document.querySelector("#summaryBox");
const pageTitleEl = document.querySelector("#pageTitle");
const pageMetaEl = document.querySelector("#pageMeta");
const resultTableEl = document.querySelector("#resultTable");
const resultHeadEl = resultTableEl.querySelector("thead");
const resultBodyEl = resultTableEl.querySelector("tbody");
const emptyStateEl = document.querySelector("#emptyState");
const rawOutputEl = document.querySelector("#rawOutput");
let autoScrollRunning = false;

function setStatus(message) {
  statusBannerEl.textContent = message;
}

function setBusy(isBusy) {
  [
    openBtnEl,
    refreshBtnEl,
    prevTableBtnEl,
    nextTableBtnEl,
    findNextBtnEl,
    applyNextBtnEl,
    clickNextBtnEl,
    startAutoScrollBtnEl,
  ].forEach((button) => {
    button.disabled = isBusy;
  });
  stopAutoScrollBtnEl.disabled = !autoScrollRunning;
}

async function postJson(url, payload = {}) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || `HTTP ${response.status}`);
  }
  return data;
}

function renderSummary(data) {
  if (!data || !data.active_candidate) {
    summaryBoxEl.textContent = data?.message || "Belum ada kandidat aktif.";
    return;
  }

  const candidate = data.active_candidate;
  const lines = [
    `Kandidat ${data.active_index + 1}/${data.candidate_count}`,
    `Rows terdeteksi: ${candidate.row_count || 0}`,
    `Rows ekstraksi: ${data.extracted_row_count || 0}`,
    `Area: ${candidate.area || 0}`,
    `Score: ${candidate.score || 0}`,
    `Selector: ${candidate.selector || "-"}`,
  ];

  const samples = Array.isArray(candidate.sample_texts) ? candidate.sample_texts : [];
  if (samples.length) {
    lines.push("");
    lines.push("Sample:");
    samples.forEach((sample, index) => {
      lines.push(`${index + 1}. ${sample}`);
    });
  }

  if (data?.scroll) {
    lines.push("");
    lines.push(`Scroll target: ${data.scroll.target || "-"}`);
    lines.push(`Pakai last row: ${data.scroll.used_last_row ? "ya" : "tidak"}`);
    lines.push(`Attempt: ${data.scroll.attempts || 0}`);
    lines.push(`Rows before/after: ${data.scroll.row_count_before || 0}/${data.scroll.row_count_after || 0}`);
    lines.push(`Wait growth: ${data.scroll.waited_for_growth ? "ya" : "tidak"}`);
    lines.push(`Moved: ${data.scroll.moved ? "ya" : "tidak"}`);
    lines.push(`Reached end: ${data.scroll.reached_end ? "ya" : "tidak"}`);
  }

  summaryBoxEl.textContent = lines.join("\n");
}

function renderTable(columns, rows) {
  resultHeadEl.innerHTML = "";
  resultBodyEl.innerHTML = "";

  if (!Array.isArray(columns) || !columns.length || !Array.isArray(rows) || !rows.length) {
    emptyStateEl.style.display = "block";
    resultTableEl.style.display = "none";
    return;
  }

  emptyStateEl.style.display = "none";
  resultTableEl.style.display = "table";

  const headRow = document.createElement("tr");
  columns.forEach((column) => {
    const th = document.createElement("th");
    th.textContent = column;
    headRow.appendChild(th);
  });
  resultHeadEl.appendChild(headRow);

  rows.forEach((row) => {
    const tr = document.createElement("tr");
    row.forEach((value) => {
      const td = document.createElement("td");
      td.textContent = value || "";
      tr.appendChild(td);
    });
    resultBodyEl.appendChild(tr);
  });
}

function renderPreview(data) {
  pageTitleEl.textContent = data.title || "Tanpa Judul";
  pageMetaEl.textContent = `${data.url || "-"} | kandidat ${data.candidate_count || 0}`;
  renderSummary(data);
  renderTable(data.columns || [], data.rows || []);
  rawOutputEl.textContent = JSON.stringify(data.raw_rows || [], null, 2);
}

function renderNextCandidates(data) {
  const items = Array.isArray(data.items) ? data.items : [];
  nextButtonSelectEl.innerHTML = "";

  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = items.length ? "Pilih selector next" : "Tidak ada kandidat tombol next";
  nextButtonSelectEl.appendChild(placeholder);

  items.forEach((item) => {
    const option = document.createElement("option");
    option.value = item.selector || "";
    option.textContent = `${item.text || "(tanpa teks)"} | ${item.selector || ""}`;
    if (item.selector && item.selector === data.selected) {
      option.selected = true;
    }
    nextButtonSelectEl.appendChild(option);
  });

  if (data.selected && !items.some((item) => item.selector === data.selected)) {
    const option = document.createElement("option");
    option.value = data.selected;
    option.textContent = `Dipakai sekarang | ${data.selected}`;
    option.selected = true;
    nextButtonSelectEl.appendChild(option);
  }
}

async function openPage() {
  const url = targetUrlEl.value.trim();
  if (!url) {
    setStatus("Target URL wajib diisi.");
    return;
  }

  setBusy(true);
  setStatus("Membuka halaman via Playwright dan memindai kandidat area...");
  try {
    const data = await postJson("/api/open", {
      url,
      headless: headlessModeEl.checked,
    });
    renderPreview(data);
    setStatus("Preview siap. Gunakan `Coba Tabel Lain` untuk pindah kandidat.");
  } catch (error) {
    setStatus(`Gagal membuka halaman: ${String(error.message || error)}`);
  } finally {
    setBusy(false);
  }
}

async function changeCandidate(url) {
  setBusy(true);
  setStatus("Memindahkan kandidat area...");
  try {
    const data = await postJson(url);
    renderPreview(data);
    setStatus("Kandidat area diperbarui.");
  } catch (error) {
    setStatus(`Gagal memindahkan kandidat: ${String(error.message || error)}`);
  } finally {
    setBusy(false);
  }
}

async function refreshPreview() {
  setBusy(true);
  setStatus("Mengambil ulang preview dari halaman aktif...");
  try {
    const data = await postJson("/api/refresh");
    renderPreview(data);
    setStatus("Preview berhasil diperbarui.");
  } catch (error) {
    setStatus(`Gagal refresh preview: ${String(error.message || error)}`);
  } finally {
    setBusy(false);
  }
}

async function findNextButtons() {
  setBusy(true);
  setStatus("Mencari kandidat tombol next di halaman...");
  try {
    const data = await postJson("/api/find-next-buttons");
    renderNextCandidates(data);
    setStatus("Daftar kandidat tombol next diperbarui.");
  } catch (error) {
    setStatus(`Gagal mencari tombol next: ${String(error.message || error)}`);
  } finally {
    setBusy(false);
  }
}

async function applyNextSelector() {
  const selector = nextButtonSelectEl.value.trim();
  if (!selector) {
    setStatus("Pilih selector next lebih dulu.");
    return;
  }

  setBusy(true);
  setStatus("Menyimpan selector next aktif...");
  try {
    await postJson("/api/set-next-button", { selector });
    setStatus("Selector next aktif sudah disimpan.");
  } catch (error) {
    setStatus(`Gagal menyimpan selector next: ${String(error.message || error)}`);
  } finally {
    setBusy(false);
  }
}

async function clickNext() {
  setBusy(true);
  setStatus("Mengklik tombol next lalu memindai ulang kandidat...");
  try {
    const data = await postJson("/api/click-next");
    renderPreview(data);
    setStatus("Halaman berikutnya berhasil dibuka.");
  } catch (error) {
    setStatus(`Gagal klik next: ${String(error.message || error)}`);
  } finally {
    setBusy(false);
  }
}

function parseDelayValue(inputEl, fallback) {
  const parsed = Number.parseFloat(inputEl.value);
  if (Number.isNaN(parsed) || parsed < 0) {
    return fallback;
  }
  return parsed;
}

function parsePositiveInteger(inputEl, fallback) {
  const parsed = Number.parseInt(inputEl.value, 10);
  if (Number.isNaN(parsed) || parsed < 1) {
    return fallback;
  }
  return parsed;
}

async function scrollOnce() {
  const minDelay = parseDelayValue(minDelayEl, 1);
  const maxDelay = Math.max(minDelay, parseDelayValue(maxDelayEl, 2));
  const data = await postJson("/api/scroll-once", {
    min_delay: minDelay,
    max_delay: maxDelay,
  });
  renderPreview(data);
  return data;
}

async function startAutoScroll() {
  if (autoScrollRunning) {
    return;
  }

  const stopWhenStable = stopWhenStableEl.checked;
  const stableRoundsLimit = parsePositiveInteger(stableRoundsEl, 2);
  let lastExtractedRowCount = -1;
  let stableRounds = 0;

  autoScrollRunning = true;
  setBusy(true);
  stopAutoScrollBtnEl.disabled = false;
  setStatus("Scroll otomatis berjalan...");

  try {
    while (autoScrollRunning) {
      const data = await scrollOnce();
      const scrollInfo = data.scroll || {};
      const extractedRowCount = data.extracted_row_count || 0;

      if (stopWhenStable) {
        if (extractedRowCount <= lastExtractedRowCount) {
          stableRounds += 1;
        } else {
          stableRounds = 0;
        }
        lastExtractedRowCount = extractedRowCount;

        if (stableRounds >= stableRoundsLimit) {
          setStatus(
            `Scroll otomatis selesai: data tidak bertambah selama ${stableRoundsLimit} putaran.`
          );
          break;
        }
      }

      if (!scrollInfo.moved || scrollInfo.reached_end) {
        setStatus("Scroll otomatis selesai: area scroll sudah mencapai akhir.");
        break;
      }
      setStatus(
        `Scroll otomatis berjalan... top ${scrollInfo.after_top || 0}/${scrollInfo.max_top || 0} | rows ${extractedRowCount} | delta ${scrollInfo.row_count_before || 0}->${scrollInfo.row_count_after || 0} | stagnan ${stableRounds}/${stableRoundsLimit}`
      );
    }
  } catch (error) {
    setStatus(`Gagal scroll otomatis: ${String(error.message || error)}`);
  } finally {
    autoScrollRunning = false;
    setBusy(false);
    stopAutoScrollBtnEl.disabled = true;
  }
}

function stopAutoScroll() {
  autoScrollRunning = false;
  stopAutoScrollBtnEl.disabled = true;
  setStatus("Scroll otomatis dihentikan.");
}

openBtnEl.addEventListener("click", openPage);
refreshBtnEl.addEventListener("click", refreshPreview);
prevTableBtnEl.addEventListener("click", () => changeCandidate("/api/prev-table"));
nextTableBtnEl.addEventListener("click", () => changeCandidate("/api/next-table"));
findNextBtnEl.addEventListener("click", findNextButtons);
applyNextBtnEl.addEventListener("click", applyNextSelector);
clickNextBtnEl.addEventListener("click", clickNext);
startAutoScrollBtnEl.addEventListener("click", startAutoScroll);
stopAutoScrollBtnEl.addEventListener("click", stopAutoScroll);

targetUrlEl.value = "https://example.com";
stopAutoScrollBtnEl.disabled = true;
