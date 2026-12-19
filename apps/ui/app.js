// Timing marks: the boot shell is already painted by the time this script runs,
// so "app" measures parse and execute time, not the first frame.
function bootMark(name) {
  if (window.CABoot) window.CABoot.mark(name);
}

bootMark("app");

const welcomeEl = document.getElementById("welcome");
const setupEl = document.getElementById("setup");
const deskEl = document.getElementById("desk");
const firmNameEl = document.getElementById("firm-name");
const libraryPathEl = document.getElementById("library-path");
const setupErrorEl = document.getElementById("setup-error");
const saveFirmBtn = document.getElementById("save-firm");
const firmLabelEl = document.getElementById("firm-label");
const navLabelEl = document.getElementById("nav-label");
const clientCountEl = document.getElementById("client-count");
const clientListEl = document.getElementById("client-list");
const emptyEl = document.getElementById("empty");
const clientSearchEl = document.getElementById("client-search");
const clientSearchClearEl = document.getElementById("client-search-clear");
const clientSearchNoteEl = document.getElementById("client-search-note");
const clientSearchEmptyEl = document.getElementById("client-search-empty");
const clientSearchWrapEl = clientSearchEl ? clientSearchEl.closest(".client-search") : null;
const addForm = document.getElementById("add-form");
const clientNameEl = document.getElementById("client-name");
const clientGstinEl = document.getElementById("client-gstin");
const clientProfessionEl = document.getElementById("client-profession");
const clientEntityEl = document.getElementById("client-entity");
const clientProfessionCustomWrap = document.getElementById("client-profession-custom-wrap");
const clientProfessionCustomEl = document.getElementById("client-profession-custom");
const deskErrorEl = document.getElementById("desk-error");
const paneClients = document.getElementById("pane-clients");
const panePeriods = document.getElementById("pane-periods");
const paneDump = document.getElementById("pane-dump");
const paneDashboard = document.getElementById("pane-dashboard");
const paneRecon = document.getElementById("pane-recon");
const paneReports = document.getElementById("pane-reports");
const periodClientNameEl = document.getElementById("period-client-name");
const profileForm = document.getElementById("profile-form");
const profileProfessionEl = document.getElementById("profile-profession");
const profileEntityEl = document.getElementById("profile-entity");
const profileGstEl = document.getElementById("profile-gst");
const profileProfessionCustomWrap = document.getElementById("profile-profession-custom-wrap");
const profileProfessionCustomEl = document.getElementById("profile-profession-custom");
const profileSummaryEl = document.getElementById("profile-summary");
const profileStateEl = document.getElementById("profile-state");
const profileNoteEl = document.getElementById("profile-note");
const profileErrorEl = document.getElementById("profile-error");
const periodForm = document.getElementById("period-form");
const periodLabelEl = document.getElementById("period-label");
const periodErrorEl = document.getElementById("period-error");
const periodListEl = document.getElementById("period-list");
const periodEmptyEl = document.getElementById("period-empty");
const dumpTitleEl = document.getElementById("dump-title");
const dumpEyebrowEl = document.getElementById("dump-eyebrow");
const dumpStatusEl = document.getElementById("dump-status");
const dumpErrorEl = document.getElementById("dump-error");
const dropZone = document.getElementById("drop-zone");
const addFilesBtn = document.getElementById("add-files");
const addFolderBtn = document.getElementById("add-folder");
const fileListEl = document.getElementById("file-list");
const fileEmptyEl = document.getElementById("file-empty");
const reviewBlock = document.getElementById("review-block");
const reviewListEl = document.getElementById("review-list");
const reviewPackNoteEl = document.getElementById("review-pack-note");
const packBlock = document.getElementById("pack-block");
const packMetaEl = document.getElementById("pack-meta");
const packFilesEl = document.getElementById("pack-files");
const packHistoryEl = document.getElementById("pack-history");
const packHistoryListEl = document.getElementById("pack-history-list");
const treatmentBlock = document.getElementById("treatment-block");
const treatmentMetaEl = document.getElementById("treatment-meta");
const treatmentCountEl = document.getElementById("treatment-count");
const treatmentListEl = document.getElementById("treatment-list");
const treatmentNoteEl = document.getElementById("treatment-note");
const fileReviewBlock = document.getElementById("file-review-block");
const fileReviewMetaEl = document.getElementById("file-review-meta");
const fileReviewCountEl = document.getElementById("file-review-count");
const fileReviewListEl = document.getElementById("file-review-list");
const fileReviewNoteEl = document.getElementById("file-review-note");
const reconBlock = document.getElementById("recon-block");
const reconCountsEl = document.getElementById("recon-counts");
const reconTableEl = document.getElementById("recon-table");
const reconMonthEl = document.getElementById("recon-month");
const reconMoneyEl = document.getElementById("recon-money");
const reconTolDaysEl = document.getElementById("recon-tol-days");
const reconTolAmountEl = document.getElementById("recon-tol-amount");
const reconTolMonthlyEl = document.getElementById("recon-tol-monthly");
const reconTolSaveEl = document.getElementById("recon-tol-save");
const reconTolNoteEl = document.getElementById("recon-tol-note");
const reconExportExceptionsEl = document.getElementById("recon-export-exceptions");
const reconExportSummaryEl = document.getElementById("recon-export-summary");
const reconExportNoteEl = document.getElementById("recon-export-note");
const reconFiltersEl = document.getElementById("recon-filters");
const dashboardLoadingEl = document.getElementById("dashboard-loading");
const dashboardContentEl = document.getElementById("dashboard-content");
const dashboardEmptyEl = document.getElementById("dashboard-empty");
const dashboardErrorEl = document.getElementById("dashboard-error");
const reconPageErrorEl = document.getElementById("recon-page-error");
const reconLoadingEl = document.getElementById("recon-loading");
const reconWorkspaceEl = document.getElementById("recon-workspace");
const reconEmptyEl = document.getElementById("recon-empty");
const reconWorkflowsEl = document.getElementById("recon-workflows");
const reconMissingEl = document.getElementById("recon-missing");
const reconCalculatingEl = document.getElementById("recon-calculating");
const reconResultsEl = document.getElementById("recon-results");
const reconPeriodEl = document.getElementById("recon-period");
const reconResultTitleEl = document.getElementById("recon-result-title");
const reconResultSubEl = document.getElementById("recon-result-sub");
const reconResultStampEl = document.getElementById("recon-result-stamp");
const reconRulesEl = document.getElementById("recon-rules");
const reconSummaryEl = document.getElementById("recon-summary");
const reconTotalsEl = document.getElementById("recon-totals");
const reconTableHeadEl = document.getElementById("recon-table-head");
const reconTableBodyEl = document.getElementById("recon-table-body");
const reconTableEmptyEl = document.getElementById("recon-table-empty");
const reconPageFiltersEl = document.getElementById("recon-page-filters");
const reconSearchEl = document.getElementById("recon-search");
const reconDetailModal = document.getElementById("recon-detail-modal");
const reconDetailTitleEl = document.getElementById("recon-detail-title");
const reconDetailStatusEl = document.getElementById("recon-detail-status");
const reconDetailExplanationEl = document.getElementById("recon-detail-explanation");
const reconDetailDiffsEl = document.getElementById("recon-detail-diffs");
const reconDetailBodyEl = document.getElementById("recon-detail-body");
const reconDetailErrorEl = document.getElementById("recon-detail-error");
const reportsLoadingEl = document.getElementById("reports-loading");
const reportsErrorEl = document.getElementById("reports-error");
const reportsListEl = document.getElementById("reports-list");
const reportsEmptyEl = document.getElementById("reports-empty");
const reportsClientFilterEl = document.getElementById("reports-client-filter");
const reportsTypeFilterEl = document.getElementById("reports-type-filter");
const reportsClearFiltersEl = document.getElementById("reports-clear-filters");
const reportsFilterNoteEl = document.getElementById("reports-filter-note");
const previewBlock = document.getElementById("preview-block");
const previewListEl = document.getElementById("preview-list");
const scanNoteEl = document.getElementById("scan-note");
const cropModal = document.getElementById("crop-modal");
const cropCaptionEl = document.getElementById("crop-caption");
const cropImageEl = document.getElementById("crop-image");
const cropTitleEl = document.getElementById("crop-title");
const cropReadoutEl = document.getElementById("crop-readout");
const cropValueEl = document.getElementById("crop-value");
const previewPaneEl = document.getElementById("preview-pane");
const previewBodyEl = document.getElementById("preview-body");
const previewFootEl = document.getElementById("preview-foot");
const previewTitleEl = document.getElementById("preview-title");


const previewMetaEl = document.getElementById("preview-meta");
const unlockModal = document.getElementById("unlock-modal");
const unlockFilenameEl = document.getElementById("unlock-filename");
const unlockPasswordEl = document.getElementById("unlock-password");
const unlockErrorEl = document.getElementById("unlock-error");
const removeFileModal = document.getElementById("remove-file-modal");
const removeFileCopyEl = document.getElementById("remove-file-copy");
const removeFileErrorEl = document.getElementById("remove-file-error");
const removeFileConfirmBtn = document.getElementById("remove-file-confirm");
const removeDuplicatesBtn = document.getElementById("remove-duplicates");
const duplicateNoteEl = document.getElementById("duplicate-note");
const clientIdentityModal = document.getElementById("client-identity-modal");
const clientIdentityForm = document.getElementById("client-identity-form");
const clientIdentityNameEl = document.getElementById("client-identity-name");
const clientIdentityGstinEl = document.getElementById("client-identity-gstin");
const clientIdentityErrorEl = document.getElementById("client-identity-error");
const editClientIdentityBtn = document.getElementById("edit-client-identity");
const authGateEl = document.getElementById("auth-gate");
const quotaBannerEl = document.getElementById("profile");
const quotaTextEl = document.getElementById("quota-text");
const profileButtonEl = document.getElementById("profile-button");
const profilePanelEl = document.getElementById("profile-panel");
const profileInitialEl = document.getElementById("profile-initial");
const profileEmailEl = document.getElementById("profile-email");
const profileRailEmailEl = document.getElementById("profile-rail-email");
const profilePlanEl = document.getElementById("profile-plan");
const profileMeterEl = document.getElementById("profile-meter");
const profileMeterFillEl = document.getElementById("profile-meter-fill");
const updateCardEl = document.getElementById("update-card");
const updateBannerEl = document.getElementById("update-banner");
const updateTitleEl = document.getElementById("update-title");
const updateProgressEl = document.getElementById("update-progress");
const updateErrorEl = document.getElementById("update-error");
const updateNotesEl = document.getElementById("update-notes");
const updateVersionEl = document.getElementById("update-version");
const updateCheckBtn = document.getElementById("update-check");
const updateDownloadBtn = document.getElementById("update-download");
const updateCancelBtn = document.getElementById("update-cancel");
const updateInstallBtn = document.getElementById("update-install");
const updateRetryBtn = document.getElementById("update-retry");
const updateLaterBtn = document.getElementById("update-later");
const updatePopupEl = document.getElementById("update-popup");
const updatePopupLineEl = document.getElementById("update-popup-line");
const updatePopupInstallBtn = document.getElementById("update-popup-install");
const updatePopupLaterBtn = document.getElementById("update-popup-later");
const authErrorEl = document.getElementById("auth-error");
const authNoticeEl = document.getElementById("auth-notice");

let currentClient = null;
let currentPeriod = null;
let periodRequest = 0;
let packVersions = [];
let kindOptions = [];
let currencyOptions = [];
const importJobs = new Map();
const pendingImports = new Set();

function periodBusy(periodId) {
  return importJobs.has(periodId) || pendingImports.has(periodId);
}

function viewingPeriod(periodId) {
  return currentPeriod?.id === periodId && !paneDump.classList.contains("hidden");
}
let lastFileCount = 0;
let lastFiles = [];
let lastPreviewFiles = [];
let packVisible = false;
let packHasBank = false;
let packOpenKey = "";
let lastPack = null;
let reconFilter = "all";
let unlockFile = null;
let removeFileTarget = null;
let cropSource = null;
let tesseractChecked = false;
let tesseractFound = true;
let guideDismissed = false;
let lastGuideHighlight = null;
let lastPeriodCount = 0;
let authState = null;
let devMode = false;
let lastAppState = null;
// The updater card can describe a different, not-yet-installed build.
window.CAWorkspaceSettings?.bindWorkspaceSettings(document, () => lastAppState?.app_version);
let previewFile = null;
let previewPage = 1;
let previewPassword = "";
let previewFormatted = true;
let previewSheet = "";
let previewFit = true;
let previewPageCount = 0;
let previewSeq = 0;
let previewTrigger = null;
let previewReviewFileId = null;
let profileOptions = { professions: [], entity_types: [] };
let uiSessionActive = false;
let navHistory = [];
let navIndex = -1;
let navSilent = false;
let navBusy = false;
// Incremented by every pane change. A document-workspace click that is still
// waiting on the bridge compares its token before it paints, so a slow reply
// can never re-activate a rail item the user has already left.
let docsNavToken = 0;
let dashboardData = null;
let reconWorkspaceData = null;
let selectedReconPeriodId = null;
let activeReconWorkflowId = "";
let lastReconPageResult = null;
let reconPageFilter = "all";
let reconPageSearch = "";
let reconPageBusy = false;
let reportsData = null;
let clientsCache = [];
let clientQuery = "";
let reportsFilters = { client: "", kind: "" };
let updateState = null;
let updatePollTimer = null;
let updateCheckTimer = null;
let updateLaterDismissed = false;
let updateAutoInstallVersion = "";
let updatePopupDismissedVersion = "";

const UPDATE_CHECK_INTERVAL_MS = 5 * 60 * 1000;

const UI_SESSION_KEY = "caUnpackerUiSession";

function desktopApi() {
  return (window.pywebview && window.pywebview.api) || null;
}

const exportWarning = window.CAExportWarning
  ? window.CAExportWarning.bindExportWarning(document, desktopApi)
  : null;

function guardExportWrite(call) {
  return exportWarning ? exportWarning.guard(call) : call();
}

// Dev mode runs without the packaged bridge. Keep the update calls answered so
// the Profile panel never hangs on a missing method.
function installDevUpdateMocks() {
  const api = desktopApi();
  if (!api) return;
  const idleUpdate = () => ({
    ok: true,
    update: {
      status: "idle",
      version: "",
      title: "",
      notes: "",
      mandatory: false,
      progress: 0,
      error: "",
      available: false,
    },
  });
  try {
    if (typeof api.get_update_state !== "function") {
      api.get_update_state = async () => idleUpdate();
    }
    if (typeof api.download_update !== "function") {
      api.download_update = async () => ({ ok: true });
    }
    if (typeof api.cancel_update_download !== "function") {
      api.cancel_update_download = async () => ({ ok: true });
    }
    if (typeof api.install_update !== "function") {
      api.install_update = async () => ({ ok: true });
    }
  } catch {
    // Mocking is best-effort; a real bridge always wins.
  }
}

function showError(el, message) {
  if (!message) {
    el.hidden = true;
    el.textContent = "";
    return;
  }
  el.hidden = false;
  el.textContent = message;
}

// The support drawer belongs to the screen it was opened on. Nothing else in
// the app can close it, so this is the hook navigation uses.
function closeSupportChat() {
  const bot = window.CASupportBot;
  if (bot && typeof bot.close === "function") bot.close();
}

function showPane(name) {
  // Any navigation supersedes a document-workspace load that is still waiting
  // on the bridge; without this a slow reply could re-activate the rail item
  // the user just left.
  docsNavToken += 1;
  paneClients.classList.toggle("hidden", name !== "clients");
  panePeriods.classList.toggle("hidden", name !== "periods");
  paneDump.classList.toggle("hidden", name !== "dump");
  if (name !== "dump" && previewFile?.evidenceSource) closeFilePreview();
  if (paneDashboard) paneDashboard.classList.toggle("hidden", name !== "dashboard");
  if (paneRecon) paneRecon.classList.toggle("hidden", name !== "recon");
  if (paneReports) paneReports.classList.toggle("hidden", name !== "reports");
  // The support drawer is about the screen you were on; it must not follow you.
  closeSupportChat();
  if (name === "clients") navLabelEl.textContent = "Clients";
  if (name === "periods") navLabelEl.textContent = "Periods";
  if (name === "dump") navLabelEl.textContent = "Document Workspace";
  if (name === "dashboard") navLabelEl.textContent = "Dashboard";
  if (name === "recon") navLabelEl.textContent = "Reconciliation";
  if (name === "reports") navLabelEl.textContent = "Reports";
  setRailPage(name);
  updateDeskContext(name);
}

function setRailPage(page) {
  const items = {
    documents: "nav-documents",
    dashboard: "nav-dashboard",
    recon: "nav-recon",
    reports: "nav-reports",
  };
  // The map is the single source of truth: exactly one page is current, and
  // every other rail item loses both the marker and `aria-current`. Reading the
  // live list as well clears a marker left behind by anything else that touched
  // a row, which is how two items could look active at once.
  const state = window.CADeskUI.railNavState(page);
  for (const [name, id] of Object.entries(items)) {
    const button = document.getElementById(id);
    if (!button) continue;
    const active = Boolean(state[name]);
    button.classList.toggle("is-active", active);
    if (active) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  for (const button of document.querySelectorAll(".rail-nav-item")) {
    if (Object.values(items).includes(button.id)) continue;
    button.classList.remove("is-active");
    button.removeAttribute("aria-current");
  }
}

function updateDeskContext(pane) {
  const el = document.getElementById("desk-context");
  if (!el) return;
  const current = pane || currentDeskPane();
  if (current === "dashboard") {
    el.textContent = "Practice / Dashboard";
    return;
  }
  if (current === "recon") {
    el.textContent = "Practice / Reconciliation";
    return;
  }
  if (current === "reports") {
    el.textContent = "Practice / Reports";
    return;
  }
  const parts = ["Clients"];
  if (current === "periods" || current === "dump") {
    const clientName =
      (currentClient && currentClient.name) ||
      (periodClientNameEl && periodClientNameEl.textContent) ||
      (dumpEyebrowEl && dumpEyebrowEl.textContent);
    if (clientName && clientName !== "Document Workspace") parts.push(clientName);
  }
  if (current === "dump") {
    const periodLabel =
      (currentPeriod && currentPeriod.label) ||
      (dumpTitleEl && dumpTitleEl.textContent);
    if (periodLabel) parts.push(periodLabel);
  }
  el.textContent = parts.join(" / ");
}

function currentDeskPane() {
  if (paneDashboard && !paneDashboard.classList.contains("hidden")) return "dashboard";
  if (paneRecon && !paneRecon.classList.contains("hidden")) return "recon";
  if (paneReports && !paneReports.classList.contains("hidden")) return "reports";
  if (paneDump && !paneDump.classList.contains("hidden")) return "dump";
  if (panePeriods && !panePeriods.classList.contains("hidden")) return "periods";
  return "clients";
}

function navEntryKey(entry) {
  if (!entry) return "";
  return `${entry.pane}:${entry.clientId || ""}:${entry.periodId || ""}:${entry.reconPeriodId || ""}`;
}

function currentNavEntry() {
  const pane = currentDeskPane();
  const entry = { pane };
  if (pane === "periods" && currentClient) entry.clientId = currentClient.id;
  if (pane === "dump") {
    if (currentClient) entry.clientId = currentClient.id;
    if (currentPeriod) entry.periodId = currentPeriod.id;
  }
  if (pane === "recon" && selectedReconPeriodId) {
    entry.reconPeriodId = selectedReconPeriodId;
  }
  return entry;
}

function updateNavButtons() {
  const backBtn = document.getElementById("nav-back");
  const forwardBtn = document.getElementById("nav-forward");
  if (backBtn) backBtn.disabled = navBusy || navIndex <= 0;
  if (forwardBtn) forwardBtn.disabled = navBusy || navIndex < 0 || navIndex >= navHistory.length - 1;
}

let navPersistTimer = null;

function persistNavLocation(entry) {
  const api = window.pywebview && window.pywebview.api;
  if (!api || !api.save_ui_location || !entry) return;
  if (navPersistTimer) clearTimeout(navPersistTimer);
  // Best effort: losing the last screen is not worth interrupting the user for.
  navPersistTimer = setTimeout(() => {
    navPersistTimer = null;
    try {
      api.save_ui_location(entry);
    } catch {
      /* ignore */
    }
  }, 600);
}

function recordNav(entry) {
  if (navSilent || !entry) return;
  const last = navHistory[navIndex];
  if (last && navEntryKey(last) === navEntryKey(entry)) {
    updateNavButtons();
    return;
  }
  navHistory = navHistory.slice(0, navIndex + 1);
  navHistory.push(entry);
  navIndex = navHistory.length - 1;
  updateNavButtons();
  persistNavLocation(entry);
}

async function applyNavEntry(entry) {
  if (!entry) return;
  if (entry.pane === "clients") {
    const api = desktopApi();
    let state = lastAppState;
    if (api && api.get_state) state = await api.get_state();
    if (state) showDesk(state);
    return;
  }
  if (entry.pane === "dashboard") {
    await showDashboard({ record: false });
    return;
  }
  if (entry.pane === "recon") {
    await showReconciliation({
      record: false,
      periodId: entry.reconPeriodId || selectedReconPeriodId,
    });
    return;
  }
  if (entry.pane === "reports") {
    await showReports({ record: false });
    return;
  }
  if (entry.pane === "periods" && entry.clientId) {
    await openClient(entry.clientId);
    return;
  }
  if (entry.pane === "dump" && entry.periodId) {
    await openPeriod(entry.periodId);
  }
}

async function goNavBack() {
  if (navBusy || navIndex <= 0) return;
  navBusy = true;
  updateNavButtons();
  navSilent = true;
  navIndex -= 1;
  try {
    await applyNavEntry(navHistory[navIndex]);
  } finally {
    navSilent = false;
    navBusy = false;
    updateNavButtons();
  }
}

async function goNavForward() {
  if (navBusy || navIndex < 0 || navIndex >= navHistory.length - 1) return;
  navBusy = true;
  updateNavButtons();
  navSilent = true;
  navIndex += 1;
  try {
    await applyNavEntry(navHistory[navIndex]);
  } finally {
    navSilent = false;
    navBusy = false;
    updateNavButtons();
  }
}

async function refreshCurrentView() {
  if (navBusy || !deskIsVisible()) return;
  navBusy = true;
  updateNavButtons();
  navSilent = true;
  try {
    const pane = currentDeskPane();
    if (pane === "dashboard") {
      await loadDashboard();
    } else if (pane === "recon") {
      // When the React screen owns the pane its own Refresh button is the
      // control; the legacy module's DOM is no longer in the document.
      if (window.CAReactRecon && window.CAReactRecon.ownsPane()) return;
      if (window.CAReconCentre && window.CAReconCentre.refresh) {
        await window.CAReconCentre.refresh();
      }
    } else if (pane === "reports") {
      await loadReports();
    } else if (pane === "dump" && currentPeriod) {
      await openPeriod(currentPeriod.id);
    } else if (pane === "periods" && currentClient) {
      await openClient(currentClient.id);
    } else {
      const api = desktopApi();
      let state = lastAppState;
      if (api && api.get_state) state = await api.get_state();
      if (state) {
        lastAppState = state;
        firmLabelEl.textContent = state.firm ? state.firm.name : "";
        setOutputLabel(state.output_path || "");
        setPathWarnings(state.path_warnings || []);
        renderLicense(state.license);
        renderProfileOptions(state.profile_options);
        renderClients(state.clients || []);
        syncGuide();
      }
    }
  } finally {
    navSilent = false;
    navBusy = false;
    updateNavButtons();
  }
}

function isTypingTarget(el) {
  if (!el) return false;
  const tag = (el.tagName || "").toLowerCase();
  if (tag === "input" || tag === "textarea" || tag === "select") return true;
  return Boolean(el.isContentEditable);
}

function showScreen(name) {
  setupEl.classList.toggle("hidden", name !== "setup");
  if (welcomeEl) welcomeEl.classList.toggle("hidden", name !== "welcome");
  deskEl.classList.toggle("hidden", name !== "desk");
  // The first-paint shell stays up until a real screen is chosen, then leaves
  // in the same frame so the person never sees a bare window or a half desk.
  if (window.CABoot) window.CABoot.settleBootShell(name);
}

function markDeskReady() {
  if (!window.CABoot) return;
  window.CABoot.markOnce("desk-ready");
  window.CABoot.measure("desk-render", "screen-desk", "desk-ready");
}

function firmIsConfigured(state) {
  return Boolean(state && state.firm && state.output_path);
}

function setUiSession() {
  uiSessionActive = true;
  try {
    sessionStorage.setItem(UI_SESSION_KEY, "1");
  } catch {
    /* sessionStorage is optional in this host */
  }
}

function fillWelcome(state) {
  const firmEl = document.getElementById("welcome-firm");
  if (firmEl) {
    firmEl.textContent = (state && state.firm && state.firm.name) || "CA Unpacker";
  }

  const licenseRow = document.getElementById("welcome-license-row");
  const licenseEl = document.getElementById("welcome-license");
  const license = state && state.license;
  if (licenseRow && licenseEl) {
    let text = "";
    if (license && license.plan_label) {
      if (license.file_limit == null) {
        text = `${license.plan_label} · unlimited files imported this month`;
      } else {
        text = `${license.plan_label} · ${license.files_used} of ${license.file_limit} files imported across all clients this month`;
      }
    }
    licenseEl.textContent = text;
    licenseRow.hidden = !text;
  }

  const outputRow = document.getElementById("welcome-output-row");
  const outputEl = document.getElementById("welcome-output");
  const outputPath = (state && state.output_path) || "";
  if (outputRow && outputEl) {
    outputEl.textContent = outputPath;
    outputRow.hidden = !outputPath;
  }
}

function routeAfterLogin(state) {
  lastAppState = state;
  if (firmIsConfigured(state)) {
    fillWelcome(state);
    showScreen("welcome");
    syncGuide();
    return;
  }
  showSetup(state);
}

function renderProfileOptions(options) {
  if (!options) return;
  profileOptions = options;
  const professions = options.professions || [];
  const groups = new Map();
  for (const item of professions) {
    if (!groups.has(item.group || "Other")) groups.set(item.group || "Other", []);
    groups.get(item.group || "Other").push(item);
  }

  for (const select of [clientProfessionEl, profileProfessionEl]) {
    if (!select) continue;
    const previous = select.value;
    select.innerHTML = "";
    const none = document.createElement("option");
    none.value = "";
    none.textContent = "Not set";
    select.append(none);
    for (const [group, items] of groups) {
      const optgroup = document.createElement("optgroup");
      optgroup.label = group;
      for (const item of items) {
        const option = document.createElement("option");
        option.value = item.key;
        option.textContent = item.label;
        optgroup.append(option);
      }
      select.append(optgroup);
    }
    const custom = document.createElement("option");
    custom.value = "custom";
    custom.textContent = "Other (type below)";
    select.append(custom);
    select.value = previous || "";
  }

  for (const select of [clientEntityEl, profileEntityEl]) {
    if (!select) continue;
    const previous = select.value;
    select.innerHTML = "";
    const none = document.createElement("option");
    none.value = "";
    none.textContent = "Not set";
    select.append(none);
    for (const item of options.entity_types || []) {
      const option = document.createElement("option");
      option.value = item.key;
      option.textContent = item.label;
      select.append(option);
    }
    select.value = previous || "";
  }
  syncProfileCustomFields();
}

async function ensureProfileOptions() {
  if ((profileOptions.professions || []).length) return;
  try {
    const options = await window.pywebview.api.get_profile_options();
    if (options && options.professions) renderProfileOptions(options);
  } catch (error) {
    /* the form still works without the catalog */
  }
}

function syncProfileCustomFields() {
  if (clientProfessionCustomWrap) {
    clientProfessionCustomWrap.classList.toggle(
      "hidden",
      !clientProfessionEl || clientProfessionEl.value !== "custom"
    );
  }
  if (profileProfessionCustomWrap) {
    profileProfessionCustomWrap.classList.toggle(
      "hidden",
      !profileProfessionEl || profileProfessionEl.value !== "custom"
    );
  }
}

function readProfile(professionEl, entityEl, gstEl, customEl) {
  const key = professionEl ? professionEl.value : "";
  const profile = {
    profession_key: key,
    profession_label: key === "custom" ? (customEl ? customEl.value.trim() : "") : "",
    entity_type: entityEl ? entityEl.value : "",
    gst_registered: null,
  };
  if (gstEl && gstEl.value === "yes") profile.gst_registered = true;
  if (gstEl && gstEl.value === "no") profile.gst_registered = false;
  return profile;
}

// A GSTIN typed on the create form infers GST registration, and the engine
// counts that alone as a set profile. The badge promises treatment checks, and
// those need a profession or an entity, so it follows what was actually chosen.
// The rule itself lives in desk-ui.js so the card and the rail agree.
function profileIsChosen(client) {
  return window.CADeskUI.profileCard(client).chosen;
}

function fillProfileForm(client) {
  const profile = (client && client.profile) || {};
  if (profileProfessionEl) profileProfessionEl.value = profile.profession_key || "";
  if (profileEntityEl) profileEntityEl.value = profile.entity_type || "";
  if (profileGstEl) {
    profileGstEl.value =
      profile.gst_registered === true ? "yes" : profile.gst_registered === false ? "no" : "";
  }
  if (profileProfessionCustomEl) {
    profileProfessionCustomEl.value =
      profile.profession_key === "custom" ? profile.profession_label || "" : "";
  }
  syncProfileCustomFields();
  renderProfileCard(client);
  if (profileNoteEl) profileNoteEl.textContent = "";
}

// The card, the badge and their wording all come from one helper so a save can
// repaint them without waiting for a refresh.
function renderProfileCard(client) {
  const card = window.CADeskUI.profileCard(client);
  if (profileSummaryEl) profileSummaryEl.textContent = card.summary;
  if (profileStateEl) {
    profileStateEl.textContent = card.badge;
    profileStateEl.className = card.tone ? `pill ${card.tone}` : "pill";
  }
}

function renderTreatment(pack) {
  if (!treatmentBlock) return;
  const treatment = pack && !pack.profile_review_stale && pack.treatment;
  if (!treatment) {
    treatmentBlock.classList.add("hidden");
    return;
  }
  treatmentBlock.classList.remove("hidden");
  const profile = treatment.profile || {};
  treatmentMetaEl.textContent = profile.summary
    ? `${profile.summary}${profile.gst_rate ? " · GST " + profile.gst_rate : ""}`
    : "Treatment notes for this period";
  const counts = treatment.counts || {};
  const total = counts.total || 0;
  treatmentCountEl.textContent = total
    ? `${counts.review || 0} to review · ${counts.check || 0} to check · ${counts.info || 0} notes`
    : "No flags";
  treatmentCountEl.className =
    "pill" + (counts.review ? " mismatch" : counts.check ? " unknown" : " match");

  treatmentListEl.innerHTML = "";
  for (const flag of treatment.flags || []) {
    const row = document.createElement("div");
    row.className = "treatment-row";
    const head = document.createElement("div");
    head.className = "treatment-row-head";
    const chip = document.createElement("span");
    chip.className = "pill " + window.CAFormat.severityClass(flag.severity);
    chip.textContent = window.CAFormat.severityLabel(flag.severity);
    const title = document.createElement("span");
    title.className = "treatment-title";
    title.textContent = flag.title || flag.code;
    head.append(chip, title);
    const detail = document.createElement("p");
    detail.className = "treatment-detail";
    detail.textContent = flag.detail || "";
    row.append(head, detail);

    const meta = [];
    if (flag.area) meta.push(flag.area);
    const observed = window.CAFormat.observedText(flag.observed);
    if (observed) meta.push(observed);
    const threshold = window.CAFormat.thresholdText(flag.threshold);
    if (threshold) meta.push(`limit ${threshold}`);
    if (flag.law_ref) meta.push(flag.law_ref);
    if (meta.length) {
      const metaEl = document.createElement("p");
      metaEl.className = "treatment-meta";
      metaEl.textContent = meta.join(" · ");
      row.append(metaEl);
    }
    if (flag.action) {
      const actionEl = document.createElement("p");
      actionEl.className = "treatment-action";
      actionEl.textContent = flag.action;
      row.append(actionEl);
    }
    treatmentListEl.append(row);
  }
  if (!(treatment.flags || []).length) {
    const empty = document.createElement("p");
    empty.className = "treatment-empty";
    empty.textContent = "Nothing in this period triggered a treatment check for this profile.";
    treatmentListEl.append(empty);
  }
  treatmentNoteEl.textContent = profile.watch
    ? `For this profession: ${profile.watch}`
    : treatment.disclaimer || "";
}

function renderFileReview(pack) {
  if (!fileReviewBlock) return;
  const review = pack && !pack.profile_review_stale && pack.file_review;
  if (!review) {
    fileReviewBlock.classList.add("hidden");
    return;
  }
  fileReviewBlock.classList.remove("hidden");
  const profile = review.profile || {};
  fileReviewMetaEl.textContent = profile.summary || "File review for this period";
  const counts = review.counts || {};
  const missing = (counts.essential_missing || 0) + (counts.recommended_missing || 0);
  const parts = [];
  if (missing) parts.push(`${missing} document(s) missing`);
  if (counts.attached_not_read) parts.push(`${counts.attached_not_read} attached, not read`);
  if (counts.review) parts.push(`${counts.review} to review`);
  if (counts.check) parts.push(`${counts.check} to check`);
  if (!parts.length) parts.push("File looks complete");
  fileReviewCountEl.textContent = parts.join(" · ");
  fileReviewCountEl.className =
    "pill" +
    (review.readiness === "gaps" ? " mismatch" : review.readiness === "check" ? " unknown" : " match");

  fileReviewListEl.innerHTML = "";
  const statusChip = { missing: "mismatch", attached: "unknown", verified: "match" };
  const statusLabel = { missing: "Missing", attached: "Attached", verified: "Read" };
  for (const item of review.checklist || []) {
    const row = document.createElement("div");
    row.className = "treatment-row";
    const head = document.createElement("div");
    head.className = "treatment-row-head";
    const chip = document.createElement("span");
    chip.className = "pill " + (statusChip[item.status] || "mute");
    chip.textContent = statusLabel[item.status] || item.status;
    const title = document.createElement("span");
    title.className = "treatment-title";
    title.textContent = item.label || item.key;
    head.append(chip, title);
    const detail = document.createElement("p");
    detail.className = "treatment-detail";
    detail.textContent = item.evidence || "";
    row.append(head, detail);
    const meta = [];
    meta.push(item.grade === "essential" ? "Essential" : "Nice to have");
    if (item.escalated) meta.push("became essential this period");
    if (item.why) meta.push(item.why);
    if (meta.length) {
      const metaEl = document.createElement("p");
      metaEl.className = "treatment-meta";
      metaEl.textContent = meta.join(" · ");
      row.append(metaEl);
    }
    if (item.action) {
      const actionEl = document.createElement("p");
      actionEl.className = "treatment-action";
      actionEl.textContent = item.action;
      row.append(actionEl);
    }
    fileReviewListEl.append(row);
  }

  for (const flag of review.checks || []) {
    const row = document.createElement("div");
    row.className = "treatment-row";
    const head = document.createElement("div");
    head.className = "treatment-row-head";
    const chip = document.createElement("span");
    chip.className = "pill " + window.CAFormat.severityClass(flag.severity);
    chip.textContent = window.CAFormat.severityLabel(flag.severity);
    const title = document.createElement("span");
    title.className = "treatment-title";
    title.textContent = flag.title || flag.code;
    head.append(chip, title);
    const detail = document.createElement("p");
    detail.className = "treatment-detail";
    detail.textContent = flag.detail || "";
    row.append(head, detail);
    const meta = [];
    if (flag.area) meta.push(flag.area);
    const observed = window.CAFormat.observedText(flag.observed);
    if (observed) meta.push(observed);
    if (flag.law_ref) meta.push(flag.law_ref);
    if (!flag.law_ref && flag.basis) meta.push(flag.basis);
    if (meta.length) {
      const metaEl = document.createElement("p");
      metaEl.className = "treatment-meta";
      metaEl.textContent = meta.join(" · ");
      row.append(metaEl);
    }
    if (flag.action) {
      const actionEl = document.createElement("p");
      actionEl.className = "treatment-action";
      actionEl.textContent = flag.action;
      row.append(actionEl);
    }
    fileReviewListEl.append(row);
  }

  fileReviewNoteEl.textContent = review.disclaimer || "";
}

function renderFileReviewHint(client, pack) {
  if (!fileReviewBlock) return;
  if (!pack || !pack.exists) return;
  if (pack.file_review && !pack.profile_review_stale) return;
  if (!client || (!client.profile_is_set && !pack.profile_review_stale)) return;
  fileReviewBlock.classList.remove("hidden");
  fileReviewMetaEl.textContent = client.profile_summary || "No profile set";
  fileReviewCountEl.textContent = "Not generated";
  fileReviewCountEl.className = "pill mute";
  fileReviewListEl.innerHTML = "";
  const note = document.createElement("p");
  note.className = "treatment-empty";
  note.textContent =
    "This pack was built before the profile was set or last changed. Re-parse the period to generate its file review.";
  fileReviewListEl.append(note);
  fileReviewNoteEl.textContent = "";
}

function renderTreatmentHint(client, pack) {
  if (!treatmentBlock) return;
  if (!pack || !pack.exists) return;
  if (pack.treatment && !pack.profile_review_stale) return;
  if (!client || (!client.profile_is_set && !pack.profile_review_stale)) return;
  treatmentBlock.classList.remove("hidden");
  treatmentMetaEl.textContent = client.profile_summary || "Profile set";
  treatmentCountEl.textContent = "Not generated";
  treatmentCountEl.className = "pill mute";
  treatmentListEl.innerHTML = "";
  const note = document.createElement("p");
  note.className = "treatment-empty";
  note.textContent =
    "This pack was built before the profile was set or last changed. Re-parse the period to generate its treatment notes.";
  treatmentListEl.append(note);
  treatmentNoteEl.textContent = "";
}

function renderClients(clients) {
  clientsCache = Array.isArray(clients) ? clients.slice() : [];
  if (!clientQuery) {
    // A fresh list (after an add or a delete) should not keep a stale filter
    // unless the user is actively typing in the search box.
    if (clientSearchEl) clientSearchEl.value = "";
  }
  retireAddConfirmation(clientsCache);
  renderClientRows();
}

function renderClientRows() {
  const view = window.CAClientsView;
  const visible = view ? view.filterClients(clientsCache, clientQuery) : clientsCache;
  const total = clientsCache.length;
  const filtering = Boolean(clientQuery.trim());

  clientListEl.innerHTML = "";
  clientCountEl.textContent = String(total);
  emptyEl.classList.toggle("hidden", total > 0);
  if (clientSearchWrapEl) clientSearchWrapEl.classList.toggle("hidden", total === 0);
  if (clientSearchClearEl) clientSearchClearEl.hidden = !filtering;
  if (clientSearchNoteEl) {
    clientSearchNoteEl.textContent = filtering
      ? view
        ? view.filterSummary(total, visible.length)
        : `${visible.length} of ${total} clients match`
      : "";
  }
  if (clientSearchEmptyEl) {
    clientSearchEmptyEl.classList.toggle("hidden", !(total > 0 && visible.length === 0));
    if (total > 0 && visible.length === 0) {
      clientSearchEmptyEl.textContent = `No clients match “${clientQuery.trim()}”. Clear the search to see all ${total} ${total === 1 ? "client" : "clients"}.`;
    }
  }

  for (const client of visible) {
    const row = document.createElement("div");
    row.className = "client-row";
    row.setAttribute("role", "listitem");
    // The row is addressable so a client that was just added can be scrolled
    // to and marked, instead of only the count changing.
    row.dataset.clientId = String(client.id);
    // A real button, so Enter, Space, a mouse click and the accessibility
    // invoke path all do the same thing. Delete sits beside it, not inside it.
    const open = document.createElement("button");
    open.type = "button";
    open.className = "client-open";
    open.title = `Open ${client.name}`;
    const name = document.createElement("span");
    name.className = "name";
    name.textContent = client.name;
    name.title = client.name;
    const profile = document.createElement("span");
    const profileChosen = profileIsChosen(client);
    profile.className = "client-profile" + (profileChosen ? "" : " muted");
    profile.textContent = profileChosen
      ? client.profile_summary || "Profile set"
      : "No profile";
    profile.title = profile.textContent;
    const gstin = document.createElement("span");
    gstin.className = "gstin";
    gstin.textContent = client.gstin || "—";
    gstin.title = client.gstin ? `GSTIN ${client.gstin}` : "No GSTIN recorded";
    const docs = document.createElement("span");
    docs.className = "client-docs";
    const docCount = view ? view.documentCount(client) : Number(client.document_count) || 0;
    docs.textContent = String(docCount);
    docs.title = docCount
      ? `${docCount} ${docCount === 1 ? "document" : "documents"} on this PC`
      : "No documents imported yet";
    const latest = document.createElement("span");
    latest.className = "client-latest";
    latest.textContent = view ? view.latestPeriodLabel(client) : client.latest_period || "No periods yet";
    latest.title = client.latest_period
      ? `Latest month worked: ${client.latest_period}`
      : "No periods yet";
    open.append(name, profile, gstin, docs, latest);
    const docsText = docCount
      ? `${docCount} ${docCount === 1 ? "document" : "documents"} on this PC`
      : "no documents yet";
    const periodText = client.latest_period
      ? `latest month ${client.latest_period}`
      : "no periods yet";
    open.setAttribute(
      "aria-label",
      `Open ${client.name}${client.gstin ? `, GSTIN ${client.gstin}` : ""}. ${docsText}, ${periodText}.`
    );
    open.addEventListener("click", () => openClient(client.id));
    const del = document.createElement("button");
    del.type = "button";
    del.className = "row-delete";
    del.textContent = "Delete";
    del.setAttribute("aria-label", `Delete ${client.name}`);
    del.addEventListener("click", (event) => {
      event.stopPropagation();
      deleteClientRow(client);
    });
    // Clicking the empty part of the row still opens it, but the button owns
    // the keyboard and accessibility path.
    row.append(open, del);
    row.addEventListener("click", (event) => {
      if (event.target === row) openClient(client.id);
    });
    clientListEl.append(row);
  }
}

function clearClientSearch() {
  clientQuery = "";
  if (clientSearchEl) clientSearchEl.value = "";
  renderClientRows();
  if (clientSearchEl) clientSearchEl.focus();
}

function setFieldInvalid(input, invalid) {
  if (!input) return;
  if (invalid) {
    input.setAttribute("aria-invalid", "true");
    input.classList.add("is-error");
  } else {
    input.removeAttribute("aria-invalid");
    input.classList.remove("is-error");
  }
}

/** Report a rejected add against the field the bridge is complaining about. */
function showAddClientError(message) {
  // The engine decides what is wrong; point at that field rather than leaving
  // the sentence under the whole card, where it is easy to miss.
  const gstinProblem = /gstin/i.test(message || "");
  setFieldInvalid(clientNameEl, !gstinProblem);
  setFieldInvalid(clientGstinEl, gstinProblem);
  if (!deskErrorEl) return;
  deskErrorEl.hidden = false;
  deskErrorEl.classList.remove("field-ok");
  deskErrorEl.classList.add("error");
  deskErrorEl.textContent = message || "";
  const target = gstinProblem ? clientGstinEl : clientNameEl;
  if (target) target.focus();
}

// The client the "added" line is about, so it can be retired once that client
// has documents.
let revealedClientId = null;

/** Show the client that was just added, and say so. */
function revealNewClient(client) {
  if (!client) return;
  // A search filter or a long list used to hide the new client completely, so
  // the only sign it worked was the count going up by one.
  if (clientQuery.trim()) {
    clientQuery = "";
    if (clientSearchEl) clientSearchEl.value = "";
    renderClientRows();
  }
  const row = clientListEl.querySelector(`[data-client-id="${client.id}"]`);
  if (row) {
    row.classList.add("client-row-new");
    row.scrollIntoView({ block: "center" });
  }
  if (!deskErrorEl) return;
  revealedClientId = Number(client.id);
  deskErrorEl.hidden = false;
  deskErrorEl.classList.remove("error");
  deskErrorEl.classList.add("field-ok");
  deskErrorEl.textContent = `${client.name} added. Open it to add this month's documents.`;
}

/**
 * Retire the "added. Open it to add this month's documents." line once it has
 * done its job. It used to survive every navigation, so a client with a whole
 * processed month still carried an invitation to add documents — and it sat in
 * the error colour while it did.
 */
function retireAddConfirmation(clients) {
  if (!deskErrorEl || deskErrorEl.hidden) return;
  if (!deskErrorEl.classList.contains("field-ok")) return;
  if (revealedClientId === null) return;
  const client = (clients || []).find((item) => Number(item.id) === revealedClientId);
  const docs = client
    ? window.CAClientsView
      ? window.CAClientsView.documentCount(client)
      : Number(client.document_count) || 0
    : 0;
  if (docs <= 0) return;
  revealedClientId = null;
  showError(deskErrorEl, "");
}

function renderPeriods(periods) {
  periodListEl.innerHTML = "";
  periodEmptyEl.classList.toggle("hidden", periods.length > 0);
  for (const period of periods) {
    const row = document.createElement("div");
    row.className = "period-row";
    const name = document.createElement("span");
    name.className = "name";
    name.textContent = period.label;
    const hint = document.createElement("span");
    hint.className = "period-action";
    hint.textContent = "Open Document Workspace";
    // A real button, so Enter, Space, a mouse click and the accessibility
    // invoke path all open the month. The row used to be a clickable div with
    // Enter only, which screen readers announced as plain text.
    const open = document.createElement("button");
    open.type = "button";
    open.className = "period-open";
    open.append(name, hint);
    open.title = `Open ${period.label}`;
    open.setAttribute("aria-label", `${period.label}. Open Document Workspace.`);
    open.addEventListener("click", () => openPeriod(period.id));
    // A mistyped month used to be permanent. Deleting the month leaves the
    // client and their other months alone.
    const del = document.createElement("button");
    del.type = "button";
    del.className = "row-delete";
    del.textContent = "Delete";
    del.setAttribute("aria-label", `Delete ${period.label}`);
    del.addEventListener("click", (event) => {
      event.stopPropagation();
      deletePeriodRow(period);
    });
    row.append(open, del);
    periodListEl.append(row);
  }
}

let pendingPeriodDelete = null;

function closePeriodDeleteModal() {
  const modal = document.getElementById("delete-period-modal");
  if (modal) modal.classList.add("hidden");
  pendingPeriodDelete = null;
}

async function deletePeriodRow(period) {
  const modal = document.getElementById("delete-period-modal");
  const titleEl = document.getElementById("delete-period-title");
  const copyEl = document.getElementById("delete-period-copy");
  const errorEl = document.getElementById("delete-period-error");
  const confirmBtn = document.getElementById("delete-period-confirm");
  if (!modal || !titleEl || !copyEl || !confirmBtn) return;
  const clientName = (currentClient && currentClient.name) || "this client";
  pendingPeriodDelete = period;
  titleEl.textContent = `Delete ${period.label}?`;
  copyEl.textContent =
    `This removes ${clientName}'s ${period.label} records from the app and attempts to remove its current files. ` +
    "Backups, logs, earlier output folders, synced copies and files shared elsewhere may remain.";
  showError(errorEl, "");
  confirmBtn.disabled = false;
  modal.classList.remove("hidden");
  confirmBtn.focus();
}

async function confirmPeriodDelete() {
  const period = pendingPeriodDelete;
  if (!period) return;
  const confirmBtn = document.getElementById("delete-period-confirm");
  const errorEl = document.getElementById("delete-period-error");
  if (confirmBtn) confirmBtn.disabled = true;
  showError(errorEl, "");
  let result;
  try {
    result = await window.pywebview.api.delete_period_desk(period.id);
  } catch (err) {
    result = { ok: false, error: "Could not delete this period." };
  }
  if (confirmBtn) confirmBtn.disabled = false;
  if (!result.ok) {
    showError(errorEl, result.error);
    return;
  }
  closePeriodDeleteModal();
  renderPeriods(result.periods || []);
  syncGuide();
}

function kindSelect(file, compact) {
  const select = document.createElement("select");
  select.className = "kind-pick";
  for (const kind of kindOptions) {
    const option = document.createElement("option");
    option.value = kind.id;
    option.textContent = kind.label;
    if (kind.id === file.kind) option.selected = true;
    select.append(option);
  }
  select.addEventListener("change", async () => {
    const api = desktopApi();
    if (!api || !api.override_kind || !currentPeriod) return;
    const periodId = currentPeriod.id;
    const result = await api.override_kind(file.id, select.value);
    if (!result.ok) {
      showError(dumpErrorEl, result.error);
      return;
    }
    if (!viewingPeriod(periodId)) return;
    if (api.reparse_period) {
      const r = await guardExportWrite(() => api.reparse_period(periodId));
      if (r && r.cancelled) return;
      if (r.ok && r.job_id) {
        pollJob(r.job_id, periodId);
      } else if (viewingPeriod(periodId)) {
        await openPeriod(periodId);
      }
    } else {
      await openPeriod(periodId);
    }
  });
  if (compact && file.kind !== "unknown") {
    const wrap = document.createElement("div");
    const pill = document.createElement("span");
    pill.className = "pill";
    pill.textContent = file.kind_label;
    wrap.append(pill);
    return wrap;
  }
  return select;
}

function currencySelect(file) {
  const api = desktopApi();
  if (!api || !api.set_file_currency) {
    const pill = document.createElement("span");
    pill.className = "pill mute";
    pill.textContent = file.currency_label || "Currency unknown";
    return pill;
  }
  const select = document.createElement("select");
  select.className = "kind-pick currency-pick";
  select.title =
    "Currency is detected from the statement. Choosing a code only labels amounts; it never converts them.";
  const auto = document.createElement("option");
  auto.value = "";
  const detected = file.currency_detected_code
    ? `${file.currency_detected_code}${file.currency_detected_status && file.currency_detected_status !== "confirmed" ? ` (${file.currency_detected_status})` : ""}`
    : "not detected";
  auto.textContent = `Detected: ${detected}`;
  select.append(auto);
  for (const option of currencyOptions) {
    const item = document.createElement("option");
    item.value = option.code;
    item.textContent = option.label;
    if (option.code === file.currency_code) item.selected = true;
    select.append(item);
  }
  if (file.currency_override) select.value = file.currency_override;
  select.addEventListener("change", async () => {
    if (!currentPeriod) return;
    const periodId = currentPeriod.id;
    const result = await api.set_file_currency(file.id, select.value);
    if (!result.ok) {
      showError(dumpErrorEl, result.error);
      select.value = file.currency_override || "";
      return;
    }
    if (!viewingPeriod(periodId)) return;
    if (api.reparse_period) {
      const r = await guardExportWrite(() => api.reparse_period(periodId));
      if (r && r.cancelled) return;
      if (r.ok && r.job_id) {
        pollJob(r.job_id, periodId);
      } else if (viewingPeriod(periodId)) {
        await openPeriod(periodId);
      }
    } else {
      await openPeriod(periodId);
    }
  });
  return select;
}

function setDumpBusy() {
  const busy = periodBusy(currentPeriod?.id);
  const authLocked = !devMode && authState && !authState.signed_in;
  addFilesBtn.disabled = busy || authLocked;
  addFolderBtn.disabled = busy || authLocked;
  window.CAStatusSummary?.renderImportProgress?.(
    document,
    busy ? (importJobs.get(currentPeriod?.id)?.snapshot || {
      status: "queued", intake: pendingImports.has(currentPeriod?.id) ||
        Boolean(importJobs.get(currentPeriod?.id)?.intake),
    }) : null
  );
  const cancelBtn = document.getElementById("dump-cancel");
  if (cancelBtn) cancelBtn.classList.toggle("hidden", !importJobs.has(currentPeriod?.id));
  updateDuplicateCleanup();
}

// The engine refuses to touch a period while it is still importing, so the
// control says the same thing before the click instead of after it.
function updateDuplicateCleanup() {
  if (!removeDuplicatesBtn) return;
  removeDuplicatesBtn.disabled = periodBusy(currentPeriod?.id);
  removeDuplicatesBtn.classList.toggle("hidden", lastFiles.length === 0);
}

function setDuplicateNote(text) {
  if (!duplicateNoteEl) return;
  if (!text) {
    duplicateNoteEl.hidden = true;
    duplicateNoteEl.textContent = "";
    return;
  }
  duplicateNoteEl.hidden = false;
  duplicateNoteEl.textContent = text;
}

// status-summary.js prints the count and the label next to each other, so two
// files read as "2 needs review". The label has to stay "Needs review" because
// it is also a standalone pill, so the agreement is fixed on the sentence, at
// the one place every import summary reaches the screen.
function summaryText(summary) {
  const text = (summary && summary.text) || "";
  return text.replace(/(\d+)\s+needs review/g, (match, count) =>
    count === "1" ? match : `${count} need review`
  );
}

function setDumpStatus(summary) {
  dumpStatusEl.textContent = summaryText(summary);
  dumpStatusEl.classList.remove("status-success", "status-warning", "status-failure");
  if (summary.tone === "success") dumpStatusEl.classList.add("status-success");
  if (summary.tone === "warning") dumpStatusEl.classList.add("status-warning");
  if (summary.tone === "failure") dumpStatusEl.classList.add("status-failure");
}

// The engine stores at most 50 duplicate examples. Older jobs without
// a total can report only a lower bound when that sample is full.
function duplicateIntakeCount(items, exactCount) {
  const sampleCount = Array.isArray(items) ? items.length : 0;
  const exact = Number.isSafeInteger(exactCount) && exactCount >= sampleCount;
  const count = exact ? exactCount : sampleCount;
  return { count, label: !exact && sampleCount >= 50 ? `at least ${count}` : String(count) };
}

// Files whose bytes were already in this period are skipped, not imported a
// second time - otherwise a re-dropped folder doubles every total. Name them
// so nothing disappears silently.
function setSkippedNotice(items, exactCount) {
  const el = document.getElementById("dump-skipped");
  if (!el) return;
  const list = Array.isArray(items) ? items : [];
  const { count, label } = duplicateIntakeCount(list, exactCount);
  if (!count) {
    el.hidden = true;
    el.textContent = "";
    return;
  }
  const seen = new Set();
  const names = [];
  for (const item of list) {
    const name = (item && item.name) || String(item || "");
    const of = item && item.of;
    const label = of && of !== name ? `${name} (same as ${of})` : name;
    // The same name can arrive from more than one subfolder; say it once.
    if (seen.has(label)) continue;
    seen.add(label);
    names.push(label);
  }
  const leadingLabel = label[0].toUpperCase() + label.slice(1);
  const samplePrefix = count > list.length || list.length >= 50 ? "Examples: " : "";
  const fileNames = names.length ? ` ${samplePrefix}${names.join(", ")}.` : "";
  el.textContent =
    `${leadingLabel} ${count === 1 ? "file matched a copy already counted" : "files matched a copy already counted"}` +
    ` in this period, so ${count === 1 ? "it was" : "they were"} not imported again.${fileNames} ` +
    "Remove the earlier copy first if you need to replace it.";
  el.hidden = false;
}

function reviewFiles(files) {
  return (files || []).filter((file) => file.needs_review);
}

function updateReviewNote() {
  const hasUnclassifiedFile = lastFiles.some((file) =>
    file.parse_outcome === "unclassified" || file.kind === "unknown"
  );
  const show = (hasUnclassifiedFile && !packVisible) || reviewFiles(lastFiles).length > 0;
  if (reviewPackNoteEl) reviewPackNoteEl.hidden = !show;
}

function fileNeedsPassword(file) {
  if (!file) return false;
  if (file.needs_password) return true;
  return (file.classify_reason || "").toLowerCase().includes("password");
}

function reviewPreviewButtons() {
  if (!reviewListEl) return [];
  return [...reviewListEl.querySelectorAll("[data-review-file-id]")].filter(
    (button) => !button.disabled && !button.closest("[hidden], .hidden")
  );
}

function reviewKeyBlocked(event) {
  return event.defaultPrevented || event.isComposing ||
    event.altKey || event.ctrlKey || event.metaKey || event.shiftKey ||
    isTypingTarget(event.target) ||
    Boolean(document.querySelector("dialog[open], .modal:not(.hidden):not([hidden])"));
}

function onReviewListKeydown(event) {
  if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
  if (reviewKeyBlocked(event) || !deskIsVisible()) return;
  const buttons = reviewPreviewButtons();
  const index = buttons.indexOf(event.target);
  if (index < 0) return;

  const next = buttons[index + (event.key === "ArrowDown" ? 1 : -1)];
  if (!next) return;
  event.preventDefault();
  next.focus();
}

function appendFileRow(container, file, className) {
  const row = document.createElement("div");
  row.className = className;
  const details = document.createElement("div");
  details.className = "file-details";
  // An empty key is an intake record with no registered document. Older
  // bridges without this field keep their existing behavior.
  const hasLibraryCopy = file.storage_key !== "";
  const name = document.createElement(hasLibraryCopy ? "button" : "span");
  name.className = "name";
  name.textContent = file.original_name;
  if (hasLibraryCopy) {
    name.type = "button";
    name.classList.add("file-preview-open");
    name.title = "Preview this file";
    if (container === reviewListEl) {
      name.dataset.reviewFileId = String(file.id ?? file.file_id ?? "");
      name.setAttribute("aria-describedby", "review-shortcuts");
      name.setAttribute("aria-keyshortcuts", "ArrowUp ArrowDown Enter");
      // Enter on a native button activates the existing preview click handler.
      name.addEventListener("click", () => openFilePreview(file, 1, name));
    } else {
      name.addEventListener("click", () => openFilePreview(file, 1));
    }
  }
  const outcome = document.createElement("span");
  const outcomeKey = window.CAStatusSummary.isUnreadFile(file) ? "unread" : file.parse_outcome;
  const outcomeName = window.CAStatusSummary.outcomeLabel(outcomeKey, file.parse_reason_code);
  outcome.className = `pill outcome-${outcomeKey || "unclassified"}`;
  outcome.textContent = outcomeName;
  outcome.setAttribute("aria-label", `Outcome: ${outcomeName}`);
  details.append(name, outcome);
  if (file.parse_outcome === "processed" && Number.isFinite(Number(file.parse_row_count))) {
    const rows = document.createElement("span");
    const count = Number(file.parse_row_count);
    rows.className = "file-meta";
    rows.textContent = `${count} ${count === 1 ? "row" : "rows"}`;
    details.append(rows);
  }
  if (file.kind === "bank" && file.currency_label) {
    const currency = document.createElement("span");
    currency.className = "file-meta";
    currency.textContent = `Currency: ${file.currency_label}`;
    currency.title = file.currency_source
      ? `Source: ${file.currency_source.replaceAll("_", " ")}`
      : "";
    details.append(currency);
  }
  const reasonLine = document.createElement("p");
  reasonLine.className = "file-reason";
  reasonLine.textContent = file.parse_reason_message || file.classify_reason || "";
  if (reasonLine.textContent) details.append(reasonLine);
  const actions = document.createElement("div");
  actions.className = "file-actions";
  if (hasLibraryCopy) {
    if (fileNeedsPassword(file)) {
      const unlock = document.createElement("button");
      unlock.type = "button";
      unlock.className = "text-btn unlock-btn";
      unlock.textContent = "Unlock";
      unlock.addEventListener("click", (event) => {
        event.preventDefault();
        openUnlockModal(file);
      });
      actions.append(unlock);
    }
    actions.append(kindSelect(file, false));
    if (file.kind === "bank") actions.append(currencySelect(file));
  } else if (file.parse_outcome === "failed") {
    const retry = document.createElement("button");
    retry.type = "button";
    retry.className = "text-btn";
    retry.textContent = "Choose files to re-add";
    retry.addEventListener("click", () => pickFilesForPeriod(file.period_id));
    actions.append(retry);
  }
  actions.append(removeFileButton(file));
  row.append(details, actions);
  container.append(row);
}

function removeFileButton(file) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "file-remove";
  button.title = `Remove ${file.original_name} from this period`;
  button.setAttribute(
    "aria-label",
    `Remove ${file.original_name} from this period`
  );
  button.innerHTML =
    '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" focusable="false">' +
    '<path d="M6.5 1.5h3a1 1 0 0 1 1 1V3H11a.75.75 0 0 1 0 1.5H5A.75.75 0 0 1 5 3h.5v-.5a1 1 0 0 1 1-1Z" fill="currentColor"/>' +
    '<path d="M4 5.5h8l-.6 8a1.5 1.5 0 0 1-1.5 1.4H6.1A1.5 1.5 0 0 1 4.6 13.5L4 5.5Zm2.4 1.6.3 6h.9l-.3-6h-.9Zm2.9 0-.3 6h.9l.3-6h-.9Z" fill="currentColor"/>' +
    "</svg>";
  button.addEventListener("click", (event) => {
    event.preventDefault();
    openRemoveFileModal(file);
  });
  return button;
}

function renderFiles(files) {
  lastFiles = files || [];
  lastFileCount = lastFiles.length;
  const review = lastFiles.filter((file) =>
    !window.CAStatusSummary.isUnreadFile(file) && window.CAStatusSummary.isReviewOutcome(file.parse_outcome)
  );
  const rest = lastFiles.filter((file) =>
    window.CAStatusSummary.isUnreadFile(file) || !window.CAStatusSummary.isReviewOutcome(file.parse_outcome)
  );
  reviewBlock.classList.toggle("hidden", review.length === 0);
  updateReviewNote();
  reviewListEl.innerHTML = "";
  for (const file of review) {
    appendFileRow(reviewListEl, file, "review-row");
  }

  fileListEl.innerHTML = "";
  fileEmptyEl.classList.toggle("hidden", lastFiles.length > 0);
  for (const file of rest) {
    appendFileRow(fileListEl, file, "file-row");
  }
  updateDuplicateCleanup();
  updateScanNote();
}

function setOutputLabel(path) {
  const label = document.getElementById("output-label");
  const field = document.getElementById("output-path");
  if (field) field.value = path || "";
  if (label) label.textContent = path ? path : "No output folder";
}

function setPathWarnings(warnings) {
  const text = (warnings || []).join(" ");
  for (const id of ["path-warnings", "desk-path-warnings"]) {
    const node = document.getElementById(id);
    if (!node) continue;
    node.textContent = text;
    node.hidden = !text;
  }
}

function renderLicense(license) {
  const el = document.getElementById("license-label");
  const nameEl = document.getElementById("license-plan-name");
  if (!el) return;
  if (!license) {
    el.textContent = "";
    if (nameEl) nameEl.textContent = "";
    return;
  }
  if (nameEl) nameEl.textContent = license.plan_label || "";
  const usage = window.CADeskUI.monthlyUsageText({
    used: license.files_used,
    limit: license.file_limit,
    month: license.month,
    signedIn: license.signed_in,
  });
  el.textContent = usage.text;
  el.title = usage.title;
  const copy = document.getElementById("license-copy");
  if (copy) {
    copy.textContent =
      "Starter is ₹999 for 100 files a month. Pro is ₹2,500 unlimited. All four modules. Suite (₹6,000) is coming. Client files never leave this PC.";
  }
}

function closeProfilePanel() {
  if (!profilePanelEl || !profileButtonEl) return;
  profilePanelEl.hidden = true;
  profileButtonEl.setAttribute("aria-expanded", "false");
}

function renderQuotaBanner(state) {
  if (!quotaBannerEl || !quotaTextEl) return;
  const auth = state || authState;
  const expiry = document.getElementById("plan-expiry-notice");
  if (expiry) {
    const notice = auth?.signed_in && auth.plan !== "suspended" ? auth.plan_expiry_notice || "" : "";
    if (expiry.textContent !== notice) expiry.textContent = notice;
    expiry.hidden = !notice;
  }
  if (!auth || !auth.signed_in) {
    quotaBannerEl.classList.add("hidden");
    closeProfilePanel();
    document.body.classList.remove("auth-signed-in");
    return;
  }
  document.body.classList.add("auth-signed-in");
  quotaBannerEl.classList.remove("hidden");

  const email = auth.email || "";
  if (profileInitialEl) {
    profileInitialEl.textContent = email.trim().charAt(0) || "·";
  }
  if (profileButtonEl) {
    profileButtonEl.setAttribute(
      "aria-label",
      email ? `Account - ${email}` : "Account",
    );
  }
  if (profileEmailEl) profileEmailEl.textContent = email;
  if (profileRailEmailEl) {
    profileRailEmailEl.textContent = email || "Signed in";
  }

  const offline = auth.offline ? " · offline" : "";
  if (profilePlanEl) {
    profilePlanEl.textContent = `${auth.plan || "pro"} plan${offline}`;
  }

  const used = Number(auth.files_used || 0);
  const limit = auth.file_limit;
  const suspended = auth.plan === "suspended";
  const usage = window.CADeskUI.monthlyUsageText({
    used,
    limit,
    month: auth.usage_month,
    signedIn: true,
    pending: auth.usage_pending,
    heldFromPreviousMonths: auth.usage_previous_month_pending,
    suspended,
  });
  quotaTextEl.textContent = usage.text;
  quotaTextEl.title = usage.title;
  if (limit == null || suspended) {
    if (profileMeterEl) profileMeterEl.hidden = true;
  } else if (profileMeterEl && profileMeterFillEl) {
    profileMeterEl.hidden = false;
    const ratio = limit > 0 ? Math.min(1, used / limit) : 0;
    profileMeterFillEl.style.width = `${Math.round(ratio * 100)}%`;
    profileMeterFillEl.classList.toggle("near-limit", ratio >= 0.8 && ratio < 1);
    profileMeterFillEl.classList.toggle("at-limit", ratio >= 1);
  }

}

// The rail quota and the client list counts are computed by the bridge. A new
// import changes both, and the rail used to keep the number from the last
// navigation (it read 47 while the library already held 54).
async function refreshCabinetCounts() {
  const api = desktopApi();
  if (!api || typeof api.get_state !== "function") return;
  let state;
  try {
    state = await api.get_state();
  } catch {
    return;
  }
  if (!state) return;
  lastAppState = state;
  renderLicense(state.license);
  if (state.auth) {
    authState = state.auth;
    renderQuotaBanner(state.auth);
    if (authGateEl && !authGateEl.classList.contains("hidden")) renderSavedLoginNotice();
  }
  if (Array.isArray(state.clients)) {
    clientsCache = state.clients;
    if (paneClients && !paneClients.classList.contains("hidden")) renderClientRows();
  }
}

let usageSyncRunning = false;
async function syncDisplayedUsage() {
  const api = desktopApi();
  const email = authState?.email;
  if (usageSyncRunning || !authState?.signed_in || !api?.sync_usage) return;
  usageSyncRunning = true;
  try {
    const state = await api.sync_usage();
    if (state?.signed_in && authState?.signed_in && state.email === email && state.email === authState.email) {
      authState = state;
      renderQuotaBanner(state);
    }
  } catch {
    // Keep the pending indicator until a later sync succeeds.
  } finally {
    usageSyncRunning = false;
  }
}
window.addEventListener("online", syncDisplayedUsage);
window.setInterval(syncDisplayedUsage, 60_000);

function setAuthLocked(locked) {
  document.body.classList.toggle("auth-locked", Boolean(locked));
  if (authGateEl) authGateEl.classList.toggle("hidden", !locked);
  if (dropZone) dropZone.classList.toggle("disabled", Boolean(locked));
  setDumpBusy();
  if (locked) renderSavedLoginNotice();
  // The gate is a real screen: it replaces the first-paint shell, and a
  // signed-in user never sees either because their desk opens instead.
  if (locked && window.CABoot) window.CABoot.settleBootShell("login");
}

function renderSavedLoginNotice() {
  if (!authNoticeEl || !authState || !authState.saved_login_unreadable) return;
  if (authNoticeEl.textContent) return;
  // The saved login is still on disk but cannot be unlocked on this PC. Saying
  // so beats a bare card that looks like the account was lost.
  showError(
    authNoticeEl,
    "Your saved sign-in could not be read on this PC, so it has been cleared. Sign in once and tick \u201cKeep me signed in\u201d to save it again.",
  );
}

function updateNeedsPolling(update) {
  if (!update) return false;
  return ["checking", "downloading", "installing"].indexOf(update.status) >= 0;
}

function stopUpdatePolling() {
  if (updatePollTimer) {
    clearInterval(updatePollTimer);
    updatePollTimer = null;
  }
}

function syncUpdatePolling() {
  if (!updateNeedsPolling(updateState)) {
    stopUpdatePolling();
    return;
  }
  if (updatePollTimer) return;
  updatePollTimer = setInterval(() => {
    refreshUpdateState(false);
  }, 1000);
}

function isUpdateSignedIn() {
  return devMode || Boolean(authState && authState.signed_in);
}

function scheduleUpdateChecks() {
  if (updateCheckTimer || !isUpdateSignedIn()) return;
  updateCheckTimer = setInterval(() => {
    if (!isUpdateSignedIn()) {
      clearUpdateTimers();
      return;
    }
    // Never discard an in-flight or verified download just to poll.
    if (["checking", "downloading", "ready", "installing"].includes(updateState?.status)) return;
    // Poll the published manifest but never download in the background.
    refreshUpdateState(true);
  }, UPDATE_CHECK_INTERVAL_MS);
}

function clearUpdateTimers() {
  if (updateCheckTimer) {
    clearInterval(updateCheckTimer);
    updateCheckTimer = null;
  }
  stopUpdatePolling();
  updateAutoInstallVersion = "";
}

function setUpdateButton(button, visible) {
  if (!button) return;
  button.classList.toggle("hidden", !visible);
}

function renderUpdateCard(update) {
  if (!updateCardEl) return;
  const helper = window.CAUpdateState;
  const view = helper
    ? helper.viewModelForUpdateState(update)
    : {
        visible: false,
        status: "idle",
        version: "",
        title: "",
        notes: "",
        mandatory: false,
        progressText: "",
        error: "",
        canCheck: false,
        canDownload: false,
        canCancel: false,
        canInstall: false,
        canRetry: false,
        canLater: false,
        banner: "",
      };
  const show = Boolean(view.visible) && !updateLaterDismissed;
  updateCardEl.classList.toggle("hidden", !show);

  if (updateBannerEl) {
    updateBannerEl.textContent = view.banner;
    updateBannerEl.classList.toggle("hidden", !view.banner);
  }
  if (updateTitleEl) updateTitleEl.textContent = view.title;
  if (updateProgressEl) updateProgressEl.textContent = view.progressText;
  if (updateErrorEl) {
    updateErrorEl.textContent = view.error;
    updateErrorEl.classList.toggle("hidden", !view.error);
  }
  if (updateNotesEl) {
    updateNotesEl.textContent = "";
    const lines = helper ? helper.notesLines(view.notes) : [];
    for (const line of lines) {
      const note = document.createElement("p");
      note.className = "update-note-line";
      note.textContent = line;
      updateNotesEl.appendChild(note);
    }
    updateNotesEl.classList.toggle("hidden", lines.length === 0);
  }

  const version = view.version || (lastAppState && lastAppState.app_version) || "";
  if (updateVersionEl) updateVersionEl.textContent = version;

  setUpdateButton(updateCheckBtn, view.canCheck);
  setUpdateButton(updateDownloadBtn, view.canDownload);
  setUpdateButton(updateCancelBtn, view.canCancel);
  setUpdateButton(updateInstallBtn, view.canInstall);
  setUpdateButton(updateRetryBtn, view.canRetry);
  setUpdateButton(updateLaterBtn, view.canLater);
  renderUpdatePopup(view);
}

// The floating prompt: asks "new update available" out in the open instead of
// hiding the offer inside the account panel. Once the user picks Later for a
// version, that same version stops popping up until a different one arrives.
function renderUpdatePopup(view) {
  if (!updatePopupEl) return;
  const popupEligible =
    (view.status === "available" || view.status === "ready") &&
    !updateAutoInstallVersion &&
    (view.mandatory || view.version !== updatePopupDismissedVersion);
  if (!popupEligible) {
    updatePopupEl.classList.add("hidden");
    return;
  }
  const line =
    view.status === "ready"
      ? "Downloaded and verified. Install it now and the app will restart."
      : `Version ${view.version || ""} is ready to download.`;
  if (updatePopupLineEl) updatePopupLineEl.textContent = line.trim();
  if (updatePopupLaterBtn) {
    setUpdateButton(updatePopupLaterBtn, !view.mandatory);
  }
  if (updatePopupInstallBtn) {
    updatePopupInstallBtn.disabled = Boolean(updateAutoInstallVersion);
  }
  updatePopupEl.classList.remove("hidden");
}

function applyUpdateResult(result) {
  if (result && result.ok === false) {
    updateState = {
      status: "error",
      error: result.error ? String(result.error) : "",
    };
  } else {
    updateState = (result && result.update) || null;
  }
  considerAutoInstall();
  renderUpdateCard(updateState);
  syncUpdatePolling();
}

async function refreshUpdateState(force) {
  const api = desktopApi();
  if (!api || typeof api.get_update_state !== "function") {
    renderUpdateCard(null);
    return null;
  }
  if (!isUpdateSignedIn()) {
    updateAutoInstallVersion = "";
    updateState = null;
    renderUpdateCard(null);
    stopUpdatePolling();
    return null;
  }
  // The card's wording lives in a deferred module; load it on first use so the
  // first frame never waits for it.
  if (window.CABoot) await window.CABoot.ensureModules("update-state");
  if (force) updateLaterDismissed = false;
  try {
    const result = await api.get_update_state(Boolean(force));
    if (!result || result.ok === false) {
      const message = result && result.error ? String(result.error) : "";
      updateState = force && message ? { status: "error", error: message } : null;
      considerAutoInstall();
      renderUpdateCard(updateState);
      syncUpdatePolling();
      return updateState;
    }
    updateLaterDismissed = false;
    updateState = result.update || null;
    considerAutoInstall();
    renderUpdateCard(updateState);
    syncUpdatePolling();
    return updateState;
  } catch {
    updateAutoInstallVersion = "";
    updateState = null;
    renderUpdateCard(null);
    stopUpdatePolling();
    return null;
  }
}

async function runUpdateAction(method) {
  if (method === "cancel_update_download") updateAutoInstallVersion = "";
  const api = desktopApi();
  if (!api || typeof api[method] !== "function") {
    updateAutoInstallVersion = "";
    renderUpdateCard(updateState);
    return;
  }
  try {
    applyUpdateResult(await api[method]());
  } catch {
    // A new attempt needs a new decision if the bridge did not acknowledge this one.
    updateAutoInstallVersion = "";
    renderUpdateCard(updateState);
  }
}

async function installUpdate() {
  return installUpdateWithConfirm(true);
}

// The floating prompt already counts as consent, so it skips the dialog.
async function installUpdateWithConfirm(confirmFirst) {
  const api = desktopApi();
  if (!api || typeof api.install_update !== "function") return;
  let confirmed = true;
  if (confirmFirst) {
    confirmed = window.confirm(
      "CA Unpacker will close, install the verified update, and reopen automatically."
    );
  }
  if (!confirmed) return;
  try {
    const result = await api.install_update();
    if (result && result.ok === false) {
      updateState = {
        status: "error",
        error: result.error ? String(result.error) : "",
      };
    } else {
      updateState = { ...(updateState || {}), status: "installing" };
    }
    renderUpdateCard(updateState);
    syncUpdatePolling();
  } catch {
    // Leave the card as-is; install can be retried.
  }
}

function considerAutoInstall() {
  if (!updateAutoInstallVersion) return;
  if (updateState?.version === updateAutoInstallVersion &&
      updateState.status === "downloading") return;
  const ready = updateState?.version === updateAutoInstallVersion &&
    updateState.status === "ready";
  // One decision applies only to the active attempt for this exact version.
  updateAutoInstallVersion = "";
  if (ready) installUpdateWithConfirm(false);
}

function dismissUpdateCard() {
  updateLaterDismissed = true;
  renderUpdateCard(updateState);
}

function applyDevMode(license) {
  devMode = Boolean(license && license.auth_mode === "dev");
  for (const node of document.querySelectorAll(".dev-only")) {
    node.classList.toggle("hidden", !devMode);
  }
  if (devMode) installDevUpdateMocks();
}

let workspaceWasAllowed = false;
const switchWorkspaceAccount = document.getElementById("workspace-switch-account");
switchWorkspaceAccount?.addEventListener("click", async () => {
  try {
    await desktopApi().logout();
    window.location.reload();
  } catch {
    showError(authErrorEl, "Could not switch accounts. Close the app and try again.");
  }
});
async function refreshAuthState() {
  const api = desktopApi();
  if (!api || !api.get_auth_state) return null;
  const prevSigned = workspaceWasAllowed;
  try {
    authState = await api.get_auth_state();
  } catch {
    authState = { signed_in: false };
  }
  const denied = Boolean(authState?.workspace_access && authState.workspace_access !== "allowed");
  workspaceWasAllowed = !denied && (devMode || Boolean(authState?.signed_in));
  setAuthLocked(!workspaceWasAllowed);
  const workspaceMessage = denied && authState?.signed_in ? authState.workspace_error : "";
  showError(document.getElementById("workspace-error"), workspaceMessage);
  if (switchWorkspaceAccount) switchWorkspaceAccount.hidden = !workspaceMessage;
  if (prevSigned && !workspaceWasAllowed) {
    renderInterruptedImport(null, false);
    window.location.reload();
    return authState;
  }
  renderQuotaBanner(authState);
  if (isUpdateSignedIn()) {
    scheduleUpdateChecks();
    // The startup snapshot is useful but never urgent. Run it once the desk is
    // painted, so the update bridge call cannot delay the first working frame.
    const snapshot = () => {
      refreshUpdateState(false);
    };
    if (window.CABoot) window.CABoot.whenIdle(snapshot, 900);
    else snapshot();
  } else {
    clearUpdateTimers();
    updateState = null;
    renderUpdateCard(null);
  }
  if (!prevSigned && workspaceWasAllowed) {
    const api2 = desktopApi();
    if (api2 && api2.get_state) {
      api2.get_state().then((s) => {
        if (!workspaceWasAllowed || (s?.workspace_access && s.workspace_access !== "allowed")) return;
        if (s && s.firm && s.output_path) showDesk(s);
        else showSetup(s || lastAppState);
      }).catch(() => {});
    }
  }
  return authState;
}

async function ensurePostAuth() {
  try {
    await refreshAuthState();
    if (!workspaceWasAllowed) return;
    const api = desktopApi();
    if (api && api.get_state) {
      const state = await api.get_state();
      if (!workspaceWasAllowed || (state?.workspace_access && state.workspace_access !== "allowed")) return;
      if (state && state.firm && state.output_path) {
        if (typeof showDesk === "function") showDesk(state);
        else if (typeof showScreen === "function") showScreen("desk");
      } else if (typeof showSetup === "function") {
        showSetup(state || {});
      }
    }
  } catch (e) {
    if (typeof refreshAuthState === "function") {
      try { await refreshAuthState(); } catch {}
    }
  }
}

function showDesk(state) {
  lastAppState = state;
  showScreen("desk");
  // Landing on the client list always starts from the full list; a filter the
  // user left behind yesterday should not hide half their clients.
  clientQuery = "";
  if (clientSearchEl) clientSearchEl.value = "";
  firmLabelEl.textContent = state.firm ? state.firm.name : "";
  setOutputLabel(state.output_path || "");
  setPathWarnings(state.path_warnings || []);
  applyDevMode(state.license);
  renderLicense(state.license);
  renderQuotaBanner(state.auth || authState);
  if (state.profile_options) {
    renderProfileOptions(state.profile_options);
  } else {
    ensureProfileOptions();
  }
  renderClients(state.clients || []);
  showPane("clients");
  recordNav({ pane: "clients" });
  syncGuide();
  markDeskReady();
}

let restoredLastLocation = false;

function showSetup(state) {
  lastAppState = state;
  showScreen("setup");
  const lib = document.getElementById("library-path");
  if (lib) lib.textContent = state.library_path || "";
  setOutputLabel(state.output_path || "");
  setPathWarnings(state.path_warnings || []);
  applyDevMode(state.license);
  renderLicense(state.license);
  renderQuotaBanner(state.auth || authState);
  if (state.firm && state.firm.name) firmNameEl.value = state.firm.name;
  firmNameEl.focus();
  syncGuide();
}

async function openClient(clientId) {
  periodRequest += 1;
  showError(periodErrorEl, "");
  const result = await window.pywebview.api.get_client_desk(clientId);
  if (!result.ok) {
    showError(deskErrorEl, result.error);
    return;
  }
  await ensureProfileOptions();
  currentClient = result.client;
  periodClientNameEl.textContent = result.client.name;
  fillProfileForm(currentClient);
  periodLabelEl.value = result.suggested_period || "";
  renderPeriods(result.periods);
  lastPeriodCount = (result.periods || []).length;
  showPane("periods");
  recordNav({ pane: "periods", clientId: currentClient.id });
  syncGuide();
}

function renderInterruptedImport(periodId, available) {
  const notice = document.getElementById("interrupted-import");
  const button = document.getElementById("check-interrupted-copy");
  const status = document.getElementById("interrupted-copy-result");
  if (!notice || !button || !status) return;
  const bridge = window.pywebview?.api;
  const enabled = available === true && typeof bridge?.check_interrupted_import === "function";
  notice.hidden = !enabled;
  status.textContent = "";
  button.disabled = false;
  const check = async () => {
    if (!viewingPeriod(periodId) || button.disabled) return;
    if (periodBusy(periodId)) {
      status.textContent = "Wait for the current import to finish before checking.";
      return;
    }
    button.disabled = true;
    status.textContent = "Checking the local copy…";
    let result;
    try {
      result = await bridge.check_interrupted_import(periodId);
    } catch {
      result = null;
    }
    if (button.onclick !== check) return;
    button.disabled = false;
    if (!viewingPeriod(periodId)) return;
    if (!result?.ok) {
      status.textContent = "The local copy could not be checked. Nothing was changed.";
      return;
    }
    const outcome = result.verified_local_copy === true
      ? "A verified local copy is still on this PC. This check has not added it to the period."
      : "No verified local copy was found for the latest interrupted file.";
    status.textContent = `${outcome} Check the file list first, then re-add any missing originals you still have.`;
  };
  button.onclick = enabled ? check : null;
}

async function openPeriod(periodId, { onlyIfViewing = false } = {}) {
  if (onlyIfViewing && !viewingPeriod(periodId)) return;
  if (previewFile?.evidenceSource && previewFile.evidenceSource.periodId !== periodId) closeFilePreview();
  const request = onlyIfViewing ? periodRequest : ++periodRequest;
  showError(dumpErrorEl, "");
  setSkippedNotice([]);
  setDuplicateNote("");
  // The pack renderer needs the preflight helper. Start that load alongside the
  // bridge call rather than before it, so opening a period is not serialised
  // behind a script fetch. An early click still waits for the module below.
  const preflightReady = window.CABoot
    ? window.CABoot.ensureModules(["preflight-summary"])
    : null;
  const result = await window.pywebview.api.get_period_desk(periodId);
  if (request !== periodRequest || (onlyIfViewing && !viewingPeriod(periodId))) return;
  if (!result.ok) {
    showError(periodErrorEl, result.error);
    return;
  }
  if (preflightReady) await preflightReady;
  if (request !== periodRequest || (onlyIfViewing && !viewingPeriod(periodId))) return;
  currentPeriod = result.period;
  if (result.client) currentClient = result.client;
  packVersions = result.pack_versions || [];
  kindOptions = result.kinds || [];
  currencyOptions = result.currencies || [];
  dumpTitleEl.textContent = result.period.label;
  dumpEyebrowEl.textContent = result.client ? result.client.name : "Document Workspace";
  renderInterruptedImport(result.period.id, result.interrupted_copy_check_available);
  renderFiles(result.files || []);
  renderPack(result.pack);
  renderFileReviewHint(result.client, result.pack);
  renderTreatmentHint(result.client, result.pack);
  renderPreview(lastFiles.some(window.CAStatusSummary.isUnreadFile) || result.pack?.historical ? null : result.preview);
  setDumpStatus(window.CAStatusSummary.summarizeFiles(result.files || []));
  showPane("dump");
  window.CAClientReminders?.open(result.period.id, result.pack?.evidence_review?.expected_missing || []);
  setDumpBusy();
  refreshTesseractNote();
  recordNav({
    pane: "dump",
    clientId: currentClient ? currentClient.id : result.client && result.client.id,
    periodId: currentPeriod.id,
  });
  syncGuide();
  checkExportNotice();
}

function textCell(value, className) {
  const td = document.createElement("td");
  if (className) td.className = className;
  const text = window.CAFormat.dash(value);
  td.textContent = text;
  // Every cell can be truncated by the fixed column widths, so the full text
  // stays one hover away.
  if (value !== null && value !== undefined && value !== "") td.title = text;
  return td;
}

function moneyCell(value, currency) {
  const td = document.createElement("td");
  td.className = "num";
  // Tables speak the same currency as the prose around them: ₹1,500.00, not
  // "INR 1,500.00". The dash keeps empty cells aligned.
  const text = window.CAFormat.tableMoney(value, currency);
  td.textContent = text;
  if (value !== null && value !== undefined && value !== "") td.title = text;
  return td;
}

function renderEvidenceReview(pack) {
  const block = document.getElementById("evidence-review-block");
  const list = document.getElementById("evidence-review-items");
  if (!block || !list) return;
  clearNode(list);
  const review = pack?.evidence_review;
  block.classList.toggle("hidden", !review);
  if (!review) return;
  const counts = review.finding_counts || {};
  const total = (counts.review || 0) + (counts.needs_evidence || 0);
  setText("evidence-review-summary", total
    ? `${counts.review || 0} to review · ${counts.needs_evidence || 0} need evidence${review.truncated ? " · list capped" : ""}`
    : "No findings from the checks run. This does not mean all documents are present.");
  if (review.expected_missing?.length) {
    const missing = document.createElement("p");
    missing.className = "mute-note";
    missing.textContent = "Expected by the client checklist: " + review.expected_missing.join(" · ");
    list.append(missing);
  }
  for (const finding of review.findings || []) {
    const item = document.createElement("details");
    item.className = "practice-row";
    const heading = document.createElement("summary");
    heading.textContent = finding.title || "Evidence review";
    const detail = document.createElement("p");
    detail.textContent = finding.detail || "";
    const question = document.createElement("p");
    question.textContent = finding.question || "";
    const source = document.createElement("p");
    source.className = "mute-note";
    source.textContent = (finding.sources || []).length ? "Sources: " + finding.sources.join(" · ") : "";
    item.append(heading, detail, question, source);
    list.append(item);
  }
}

function renderPack(pack) {
  const unread = lastFiles.some(window.CAStatusSummary.isUnreadFile);
  if (unread) pack = { rebuild_required: true, outputs: [] };
  renderEvidenceReview(pack);
  renderFileReview(pack);
  renderTreatment(pack);
  packHasBank = false;
  packOpenKey = "";
  const preflightApi = window.CAPreflightSummary;
  const blocked = Boolean(preflightApi && preflightApi.preflightBlocked(pack));
  packVisible = Boolean(pack && pack.exists);
  packBlock.classList.remove("match", "mismatch");
  packBlock.classList.toggle("blocked", blocked);
  if (!pack || (!pack.exists && !blocked && !pack.rebuild_required)) {
    packBlock.classList.add("hidden");
    renderRecon(null);
    updateReviewNote();
    // The reconciliation panel has to be re-evaluated here too. Returning
    // early left the previous period's totals on screen under this period's
    // heading, so an empty month appeared to show another client's money.
    renderRecon(pack);
    return;
  }
  packBlock.classList.remove("hidden");
  const packTitleEl = document.getElementById("pack-title");
  if (packTitleEl) {
    packTitleEl.textContent = unread ? "Reading incomplete" : pack.rebuild_required ? "Pack needs rebuilding"
      : pack.historical ? "Restored Excel pack"
      : blocked ? "Pack stopped before writing" : "Normalized Excel Data Pack";
  }
  const openPackBtn = document.getElementById("open-pack");
  if (openPackBtn) openPackBtn.disabled = !packVisible;
  const openFolderBtn = document.getElementById("open-folder");
  if (openFolderBtn) openFolderBtn.disabled = unread;
  const bankOut = (pack.outputs || []).find((out) => out.key === "bank");
  const purchaseOut = (pack.outputs || []).find((out) => out.key === "purchase");
  packHasBank = Boolean(bankOut);
  packOpenKey = bankOut ? "bank" : purchaseOut ? "purchase" : "";
  if (pack.balance_status === "match") packBlock.classList.add("match");
  if (pack.balance_status === "mismatch") packBlock.classList.add("mismatch");
  const packRows = Number(pack.row_count || 0);
  const preflightNote = preflightApi ? preflightApi.summaryText(pack.preflight) : "";
  if (pack.rebuild_required) {
    packMetaEl.textContent = unread
      ? "Any previous Excel is out of date. Resume reading saved files to make a current pack."
      : "Rebuild from the period's source files to open the current Excel.";
  } else if (pack.historical) {
    packMetaEl.textContent = `Earlier version · ${window.CAFormat.rowsLabel(packRows)}. The live source preview and reconciliation are hidden so they can’t be mistaken for this Excel.`;
  } else if (blocked) {
    packMetaEl.textContent = preflightApi
      ? preflightApi.blockedHeadline(pack.preflight)
      : "Stopped before writing. Nothing was packed.";
  } else {
    packMetaEl.textContent = `Excel ready · ${packRows} ${packRows === 1 ? "row" : "rows"}${preflightNote ? " · " + preflightNote : ""}`;
  }
  packFilesEl.innerHTML = "";
  if (pack.rebuild_required || pack.historical) {
    const rebuild = document.createElement("button");
    rebuild.type = "button";
    rebuild.className = "ui-btn ui-btn-secondary";
    rebuild.textContent = unread ? "Resume reading saved files" : "Rebuild pack from source files";
    rebuild.addEventListener("click", () => rebuildCurrentPack(rebuild));
    packFilesEl.append(rebuild);
  }
  if (preflightApi) {
    for (const issue of preflightApi.visibleIssues(pack)) {
      const sourcePeriod = pack.historical || pack.rebuild_required ? null : pack.period_id;
      packFilesEl.append(preflightLine(issue, preflightApi, sourcePeriod));
    }
    if (blocked && (pack.outputs || []).length) {
      const note = document.createElement("p");
      note.className = "pack-preflight-line";
      note.textContent = "The pack below is from an earlier run and was left unchanged.";
      packFilesEl.append(note);
    }
  }
  if (bankOut && !pack.balance_status) {
    const note = document.createElement("p");
    note.className = "file-flag";
    note.textContent = "Balance not checked";
    packFilesEl.append(note);
  }
  for (const out of pack.outputs || []) {
    const line = document.createElement("p");
    line.className = "file-flag";
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "text-btn";
    const statusText = window.CAReportsView
      ? window.CAReportsView.packStatusLabel(out.status)
      : "";
    btn.textContent = `${out.label} · ${window.CAFormat.rowsLabel(out.rows)}${statusText ? " · " + statusText : ""}`;
    btn.addEventListener("click", async () => {
      const opened = await window.pywebview.api.open_bank_pack(currentPeriod.id, out.key);
      if (!opened.ok) showError(dumpErrorEl, opened.error);
    });
    line.append(btn);
    packFilesEl.append(line);
  }
  for (const file of pack.files || []) {
    const line = document.createElement("div");
    line.className = "file-flag";
    const head = document.createElement("div");
    head.className = "pack-file-head";
    const name = document.createElement("span");
    const withheld = Number(file.withheld_row_count) || 0;
    name.textContent = `${file.filename} · ${window.CAFormat.countLabel(file.row_count, "line", "lines")}${withheld ? ` · ${withheld} inferred rows excluded` : ""}`;
    const chip = document.createElement("span");
    chip.className = "pill";
    if (file.status === "match") {
      chip.classList.add("match");
      chip.textContent = "MATCH";
    } else if (file.status === "mismatch") {
      chip.classList.add("mismatch");
      chip.textContent = "MISMATCH";
    } else if (file.status === "unverified") {
      chip.textContent = "COULD NOT VERIFY";
    } else {
      chip.textContent = "Balance not checked";
    }
    head.append(name, chip);
    const moneyLine = document.createElement("p");
    moneyLine.textContent = `Opening ${window.CAFormat.tableMoney(file.opening_balance, file.currency_code)} · Stated close ${window.CAFormat.tableMoney(file.stated_closing, file.currency_code)} · Computed close ${window.CAFormat.tableMoney(file.computed_closing, file.currency_code)}`;
    if (file.currency_label) {
      const currencyLine = document.createElement("p");
      currencyLine.className = "file-meta";
      currencyLine.textContent = `Currency: ${file.currency_label}`;
      line.append(head, moneyLine, currencyLine);
    } else {
      line.append(head, moneyLine);
    }
    packFilesEl.append(line);
  }
  updateReviewNote();
  renderPackHistory();
  renderRecon(pack);
}

function preflightLine(issue, preflightApi, periodId = null) {
  const line = document.createElement("p");
  line.className = "pack-preflight-line";
  const chip = document.createElement("span");
  chip.className = "pill";
  chip.classList.add(issue && issue.level === "blocking" ? "mismatch" : "unknown");
  chip.textContent = preflightApi.levelLabel(issue && issue.level);
  const text = document.createElement("span");
  // The message says what is wrong; every sample says where. One sample used to
  // be appended to the sentence, which read as a run-on and hid the rest.
  text.textContent = (issue && issue.message) || "";
  const samples = (issue && issue.samples) || [];
  if (samples.length) {
    const list = document.createElement("span");
    list.className = "pack-preflight-samples";
    for (const sample of samples.slice(0, 5)) {
      const item = document.createElement("span");
      item.className = "pack-preflight-sample";
      item.textContent = preflightApi.sampleText([sample]);
      const id = sample?.workspace_file_id;
      const digest = sample?.source_content_sha256;
      if (Number.isSafeInteger(periodId) && periodId > 0 && Number.isSafeInteger(id) && id > 0
          && typeof digest === "string" && /^[a-f0-9]{64}$/i.test(digest)) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "text-btn preflight-source-button";
        button.textContent = `Preview original · #${id}`;
        button.setAttribute("aria-label", `Preview original: ${sample.file || "source document"} (file ${id})`);
        button.addEventListener("click", () => {
          if (!viewingPeriod(periodId)) return;
          openFilePreview({
            id,
            original_name: sample.file,
            evidenceSource: { periodId, digest },
          }, 1, button);
        });
        item.append(button);
      }
      list.append(item);
    }
    text.append(list);
  }
  line.append(chip, text);
  return line;
}

function reconStatusPill(status) {
  const chip = document.createElement("span");
  chip.className = "pill";
  if (status === "matched") chip.classList.add("match");
  else if (status === "likely") chip.classList.add("mute");
  else chip.classList.add("mismatch");
  chip.textContent = window.CAReconSummary.reconStatusLabel(status);
  return chip;
}

function packVersionLabel(version) {
  const when = version && version.created_at ? new Date(version.created_at) : null;
  const stamp =
    when && !Number.isNaN(when.getTime())
      ? when.toLocaleString("en-IN", {
          day: "2-digit",
          month: "short",
          year: "numeric",
          hour: "2-digit",
          minute: "2-digit",
        })
      : "Earlier version";
  const reason = String((version && version.reason) || "");
  const why = reason.startsWith("before-restore") ? "before a restore" : "before a re-run";
  return `${stamp} — ${why}`;
}

function renderPackHistory() {
  if (!packHistoryEl || !packHistoryListEl) return;
  packHistoryListEl.innerHTML = "";
  if (!packVersions.length) {
    packHistoryEl.classList.add("hidden");
    return;
  }
  packHistoryEl.classList.remove("hidden");
  for (const version of packVersions) {
    const line = document.createElement("div");
    line.className = "file-flag";
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "text-btn";
    btn.textContent = packVersionLabel(version);
    let armed = false;
    let disarmTimer = null;
    btn.addEventListener("click", async () => {
      if (!armed) {
        armed = true;
        btn.textContent = "Click again to put this version back";
        disarmTimer = setTimeout(() => {
          armed = false;
          btn.textContent = packVersionLabel(version);
        }, 6000);
        return;
      }
      armed = false;
      if (disarmTimer) clearTimeout(disarmTimer);
      btn.disabled = true;
      btn.textContent = "Putting the earlier pack back.";
      const result = await guardExportWrite(() => window.pywebview.api.restore_pack_version(
        currentPeriod.id,
        version.id
      ));
      if (result && result.cancelled) {
        btn.disabled = false;
        btn.textContent = packVersionLabel(version);
        return;
      }
      if (!result.ok) {
        btn.disabled = false;
        btn.textContent = packVersionLabel(version);
        showError(dumpErrorEl, result.error);
        return;
      }
      await openPeriod(currentPeriod.id);
    });
    line.append(btn);
    packHistoryListEl.append(line);
  }
}

function renderReconFilters(pack) {
  if (!reconFiltersEl) return;
  const api = window.CAReconSummary;
  const rows = (pack && pack.recon && pack.recon.rows) || [];
  const groups = api && api.reconFilterGroups ? api.reconFilterGroups(rows) : [];
  // Only categories the run actually contains become chips, so a chip can
  // never open an empty table. A remembered filter that no longer has rows
  // would strand the user with no chip to click back from.
  if (reconFilter !== "all" && !groups.some((group) => group.key === reconFilter)) {
    reconFilter = "all";
  }
  reconFiltersEl.innerHTML = "";
  const addChip = (key, label, count) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.setAttribute("data-recon-filter", key);
    btn.textContent = `${label} ${count}`;
    btn.title = `${label}: ${count} ${count === 1 ? "row" : "rows"}`;
    if (key !== reconFilter) btn.classList.add("ghost");
    reconFiltersEl.append(btn);
  };
  addChip("all", "All", rows.length);
  for (const group of groups) addChip(group.key, group.label, group.count);
}

function renderRecon(pack) {
  lastPack = pack;
  if (!reconBlock) return;
  const api = window.CAReconSummary;
  if (!api || !api.hasRecon(pack)) {
    reconBlock.classList.add("hidden");
    if (reconTableEl) reconTableEl.innerHTML = "";
    return;
  }
  reconBlock.classList.remove("hidden");
  if (reconCountsEl) reconCountsEl.textContent = api.reconCountsText(pack.recon.counts);
  renderReconFilters(pack);
  if (!reconTableEl) return;
  reconTableEl.innerHTML = "";
  const table = document.createElement("table");
  table.className = "preview-table";
  table.innerHTML =
    "<thead><tr><th>Status</th><th>Party</th><th>GSTIN</th><th>Invoice</th><th>Amount (2B)</th><th>Amount (books)</th><th>Bank hint</th><th>Why</th><th>Decision</th></tr></thead>";
  const body = document.createElement("tbody");
  const periodId = pack.period_id;
  const rows = api.filterReconRows(pack.recon.rows || [], reconFilter);
  for (const row of rows) {
    const tr = document.createElement("tr");
    const statusTd = document.createElement("td");
    statusTd.append(reconStatusPill(row.status));
    const gstinTd = document.createElement("td");
    gstinTd.className = "gstin";
    gstinTd.textContent = window.CAFormat.dash(row.gstin);
    tr.append(
      statusTd,
      textCell(row.party),
      gstinTd,
      textCell(api.reconInvoiceDisplay(row)),
      moneyCell(row.amount_2b),
      moneyCell(row.amount_books),
      textCell(row.bank_hint),
      textCell(row.decision_reason || row.reason || ""),
      reconDecisionCell(row, periodId)
    );
    body.append(tr);
  }
  table.append(body);
  reconTableEl.append(table);
  renderReconMonth(pack);
}

function reconDecisionCell(row, periodId) {
  const td = document.createElement("td");
  td.className = "recon-decision-cell";
  if (!row.row_key) {
    td.textContent = window.CAFormat.dash("");
    return td;
  }
  if (row.decision) {
    const pillEl = document.createElement("span");
    pillEl.className = "recon-decision-pill";
    pillEl.textContent = row.decision_label || row.decision;
    const clearBtn = document.createElement("button");
    clearBtn.type = "button";
    clearBtn.className = "ghost recon-decision-clear";
    clearBtn.textContent = "Undo";
    clearBtn.addEventListener("click", () =>
      saveReconDecision(periodId, row.row_key, "")
    );
    td.append(pillEl, clearBtn);
    return td;
  }
  for (const [value, label] of [
    ["accepted", "Accept"],
    ["rejected", "Reject"],
    ["noted", "Note"],
  ]) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "ghost recon-decision-btn";
    btn.textContent = label;
    btn.addEventListener("click", () =>
      saveReconDecision(periodId, row.row_key, value)
    );
    td.append(btn);
  }
  return td;
}

async function saveReconDecision(periodId, rowKey, decision) {
  const bridge = window.pywebview && window.pywebview.api;
  if (!bridge || typeof bridge.set_recon_decision !== "function") {
    setReconNote(reconTolNoteEl, "This build cannot save decisions yet.");
    return;
  }
  const result = await bridge.set_recon_decision(periodId, rowKey, decision);
  if (!result || !result.ok) {
    setReconNote(reconTolNoteEl, (result && result.error) || "Could not save that decision.");
    return;
  }
  if (result.pack) renderRecon(result.pack);
  setReconNote(
    reconTolNoteEl,
    decision ? "Decision saved with this month." : "Decision cleared."
  );
}

function setReconNote(el, message) {
  if (!el) return;
  el.textContent = message || "";
}

function renderReconMonth(pack) {
  if (!reconMonthEl) return;
  reconMonthEl.classList.remove("hidden");
  const totals = (pack.recon && pack.recon.totals) || {};
  if (reconMoneyEl) {
    reconMoneyEl.innerHTML = "";
    const figures = [
      ["On the portal (2B)", totals.portal_total],
      ["In the books", totals.books_total],
      ["Difference", totals.gap],
      ["Credit at risk", totals.credit_at_risk],
      ["Credit without support", totals.unsupported_credit],
      ["Credit notes", totals.credit_note_total],
    ];
    for (const [label, value] of figures) {
      const cell = document.createElement("div");
      cell.className = "recon-money-cell";
      const k = document.createElement("span");
      k.className = "recon-money-label";
      k.textContent = label;
      const v = document.createElement("strong");
      v.className = "recon-money-value";
      v.textContent = window.CAFormat.formatReconMoney(value);
      cell.append(k, v);
      reconMoneyEl.append(cell);
    }
  }
  loadReconTolerances(pack.period_id);
}

let reconToleranceCache = { periodId: null, clientId: null };

async function loadReconTolerances(periodId) {
  if (!periodId || reconToleranceCache.periodId === periodId) return;
  const bridge = window.pywebview && window.pywebview.api;
  if (!bridge || typeof bridge.get_period_desk !== "function") return;
  const desk = await bridge.get_period_desk(periodId);
  if (!desk || !desk.ok) return;
  const client = desk.client || {};
  const period = desk.period || {};
  const days =
    period.tolerance_days_override ?? client.tolerance_days ?? 0;
  const amount =
    period.tolerance_amount_override ?? client.tolerance_amount ?? 1;
  reconToleranceCache = { periodId, clientId: client.id ?? null };
  if (reconTolDaysEl) reconTolDaysEl.value = String(days);
  if (reconTolAmountEl) reconTolAmountEl.value = String(amount);
  if (reconTolMonthlyEl) reconTolMonthlyEl.checked = period.tolerance_days_override != null;
}

async function saveReconTolerances() {
  const bridge = window.pywebview && window.pywebview.api;
  const periodId = reconToleranceCache.periodId;
  if (!bridge || !periodId) {
    setReconNote(reconTolNoteEl, "Open a month first.");
    return;
  }
  const days = Number((reconTolDaysEl && reconTolDaysEl.value) || 0);
  const amount = Number((reconTolAmountEl && reconTolAmountEl.value) || 0);
  const monthly = Boolean(reconTolMonthlyEl && reconTolMonthlyEl.checked);
  let result;
  if (monthly) {
    result = await bridge.set_period_tolerances(periodId, days, amount);
  } else {
    const clientId = reconToleranceCache.clientId;
    if (clientId == null) {
      setReconNote(reconTolNoteEl, "This month has no client yet.");
      return;
    }
    result = await bridge.set_client_tolerances(clientId, days, amount);
  }
  if (!result || !result.ok) {
    setReconNote(reconTolNoteEl, (result && result.error) || "Could not save the allowance.");
    return;
  }
  setReconNote(
    reconTolNoteEl,
    monthly ? "Saved for this month only." : "Saved as this client's usual allowance."
  );
  if (result.pack) renderRecon(result.pack);
}

async function exportReconFile(kind) {
  const bridge = window.pywebview && window.pywebview.api;
  const periodId = reconToleranceCache.periodId;
  if (!bridge || !periodId) {
    setReconNote(reconExportNoteEl, "Open a month first.");
    return;
  }
  const fn =
    kind === "exceptions" ? bridge.export_recon_exceptions : bridge.export_recon_audit_summary;
  if (typeof fn !== "function") {
    setReconNote(reconExportNoteEl, "This build cannot export yet.");
    return;
  }
  // Saving outside the library is refused once with export_warning_required;
  // the shared guard shows the sharing notice, records the acknowledgement and
  // retries the same export instead of surfacing a generic failure.
  const result = await guardExportWrite(() => fn(periodId));
  if (result && result.cancelled) {
    setReconNote(reconExportNoteEl, "Export cancelled. Nothing was written.");
    return;
  }
  if (!result || !result.ok) {
    setReconNote(reconExportNoteEl, (result && result.error) || "Could not write the file.");
    return;
  }
  setReconNote(reconExportNoteEl, "Saved and opened: " + (result.path || ""));
  checkExportNotice();
}

/* ------------------------------------------------------------------ */
/* Dashboard                                                          */
/* ------------------------------------------------------------------ */

function setText(id, value) {
  const el = document.getElementById(id);
  if (el) el.textContent = value === null || value === undefined ? "" : String(value);
}

function clearNode(node) {
  if (node) node.innerHTML = "";
}

async function openDocumentWorkspace() {
  const api = desktopApi();
  const token = ++docsNavToken;
  let state = lastAppState;
  if (api && api.get_state) {
    try {
      state = await api.get_state();
    } catch {
      state = lastAppState;
    }
  }
  // The user may have clicked Dashboard (or another rail item) while this was
  // in flight. Their choice wins; this reply is stale.
  if (token !== docsNavToken) return;
  if (state && state.firm && state.output_path) {
    showDesk(state);
    return;
  }
  showPane("clients");
  recordNav({ pane: "clients" });
  syncGuide();
}

async function showDashboard(options = {}) {
  showPane("dashboard");
  if (options.record !== false) recordNav({ pane: "dashboard" });
  syncGuide();
  await loadDashboard();
}

async function loadDashboard() {
  if (!dashboardLoadingEl) return;
  dashboardLoadingEl.classList.remove("hidden");
  dashboardContentEl.classList.add("hidden");
  dashboardEmptyEl.classList.add("hidden");
  showError(dashboardErrorEl, "");
  const api = desktopApi();
  if (!api || !api.get_dashboard) {
    dashboardLoadingEl.classList.add("hidden");
    showError(dashboardErrorEl, "Update the app to open the dashboard.");
    return;
  }
  // The dashboard's labels live in a deferred module; load it on first use.
  // The loading line is already on screen, so this is never a blank wait.
  if (window.CABoot) await window.CABoot.ensureModules(["practice-summary"]);
  let result;
  try {
    result = await api.get_dashboard();
  } catch {
    result = { ok: false, error: "Could not load the dashboard." };
  }
  dashboardLoadingEl.classList.add("hidden");
  if (!result || !result.ok) {
    showError(
      dashboardErrorEl,
      (result && result.error) || "Could not load the dashboard."
    );
    return;
  }
  dashboardData = result;
  renderDashboard(result);
}

function renderDashboard(data) {
  const totals = data.totals || {};
  dashboardContentEl.classList.remove("hidden");
  setText("dash-documents", Number(totals.documents) || 0);
  setText(
    "dash-documents-note",
    `${window.CAFormat.rowsLabel(Number(totals.rows_extracted) || 0)} extracted`
  );
  setText("dash-processed", Number(totals.processed) || 0);
  setText("dash-attention-count", Number(totals.attention) || 0);
  setText(
    "dash-attention-summary",
    `${Number(totals.needs_review) || 0} review · ${Number(totals.failed) || 0} failed · ${Number(totals.unclassified) || 0} unclassified`
  );
  setText("dash-periods", Number(totals.periods) || 0);
  setText(
    "dash-periods-note",
    `${Number(totals.recon_ready_periods) || 0} with a comparison`
  );
  setText("dash-clients", Number(totals.clients) || 0);
  const generated = window.CAFormat.formatWhen(data.generated_at);
  setText(
    "dashboard-sub",
    generated
      ? `Live counts from this PC’s document library · updated ${generated}`
      : "Live counts from this PC’s document library."
  );
  renderDashboardActivity(data.recent_activity || []);
  renderDashboardAttention(data.attention || []);
  renderEvidenceQueue(data.evidence_queue || [], data.evidence_period_count || 0);
  renderDashboardTypes(data.document_types || []);
  renderDashboardRecon(data.latest_reconciliation);
  dashboardEmptyEl.classList.toggle(
    "hidden",
    (Number(totals.documents) || 0) > 0
  );
}

function renderEvidenceQueue(items, total) {
  const list = document.getElementById("evidence-queue");
  if (!list) return;
  clearNode(list);
  setText("evidence-queue-note", total > items.length
    ? `Showing ${items.length} of ${total} periods`
    : "Review prompts, not filing clearance");
  if (!items.length) {
    const line = document.createElement("p");
    line.className = "empty";
    line.textContent = "Add client documents and build a pack to run the checks.";
    list.append(line);
    return;
  }
  for (const item of items) {
    const row = document.createElement("button");
    row.type = "button";
    row.className = "practice-row";
    const name = document.createElement("span");
    name.className = "practice-row-title";
    name.textContent = `${item.client_name || "Client"} · ${item.period_label || "Period"}`;
    const state = document.createElement("span");
    state.className = "practice-row-meta";
    state.textContent = !item.checked ? "Not checked against current files"
      : item.review || item.needs_evidence
      ? `${item.review} to review · ${item.needs_evidence} need evidence`
      : "No findings from checks run";
    if (item.checked && item.expected_missing?.length) {
      state.textContent = `Expected: ${item.expected_missing.slice(0, 2).join(", ")}${item.expected_missing.length > 2 ? " and more" : ""} · ${item.review} to review · ${item.needs_evidence} need evidence`;
    }
    row.append(name, state);
    row.addEventListener("click", () => openPeriod(item.period_id));
    list.append(row);
  }
}

function renderDashboardActivity(activity) {
  const list = document.getElementById("dashboard-activity");
  if (!list) return;
  clearNode(list);
  const empty = document.getElementById("dashboard-activity-empty");
  if (!activity.length) {
    if (empty) empty.classList.remove("hidden");
    return;
  }
  if (empty) empty.classList.add("hidden");
  for (const item of activity) {
    const row = document.createElement("button");
    row.type = "button";
    row.className = "practice-row";
    const main = document.createElement("span");
    main.className = "practice-row-main";
    const title = document.createElement("span");
    title.className = "practice-row-title";
    title.textContent = `${item.client_name || "Client"} · ${item.period_label || "Period"}`;
    const meta = document.createElement("span");
    meta.className = "practice-row-meta";
    const when = window.CAFormat.formatWhen(item.finished_at || item.created_at);
    meta.textContent = `${window.CAPracticeSummary.jobStatusLabel(item.status)} · ${window.CAFormat.countLabel(item.files, "file", "files")}${when ? ` · ${when}` : ""}`;
    main.append(title, meta);
    const side = document.createElement("span");
    side.className = "practice-row-side";
    const count = document.createElement("span");
    count.className = "num";
    count.textContent = `${Number(item.processed) || 0} / ${Number(item.files) || 0}`;
    const note = document.createElement("span");
    note.className = "practice-note";
    const attention =
      (Number(item.needs_review) || 0) +
      (Number(item.failed) || 0) +
      (Number(item.unclassified) || 0);
    note.textContent = attention ? `${attention} need attention` : "Processed";
    side.append(count, note);
    row.append(main, side);
    row.addEventListener("click", () => openPeriod(item.period_id));
    list.append(row);
  }
}

function renderDashboardAttention(items) {
  const list = document.getElementById("dashboard-attention");
  if (!list) return;
  clearNode(list);
  const empty = document.getElementById("dashboard-attention-empty");
  if (!items.length) {
    if (empty) empty.classList.remove("hidden");
    return;
  }
  if (empty) empty.classList.add("hidden");
  for (const item of items) {
    const row = document.createElement("button");
    row.type = "button";
    row.className = "practice-row";
    const main = document.createElement("span");
    main.className = "practice-row-main";
    const title = document.createElement("span");
    title.className = "practice-row-title";
    title.textContent = item.file_name || "Document";
    const meta = document.createElement("span");
    meta.className = "practice-row-meta";
    meta.textContent = `${item.client_name || "Client"} · ${item.period_label || "Period"} · ${item.kind_label || item.kind || ""}`;
    const reason = document.createElement("span");
    reason.className = "practice-row-meta";
    reason.textContent = item.reason || "";
    main.append(title, meta, reason);
    const side = document.createElement("span");
    side.className = "practice-row-side";
    const pill = document.createElement("span");
    const outcome = item.outcome || "needs_review";
    pill.className = `pill outcome-${outcome}`;
    pill.textContent = window.CAStatusSummary.outcomeLabel(outcome);
    side.append(pill);
    row.append(main, side);
    row.addEventListener("click", () => openPeriod(item.period_id));
    list.append(row);
  }
}

function renderDashboardTypes(types) {
  const body = document.getElementById("dashboard-types");
  if (!body) return;
  clearNode(body);
  const empty = document.getElementById("dashboard-types-empty");
  if (!types.length) {
    if (empty) empty.classList.remove("hidden");
    return;
  }
  if (empty) empty.classList.add("hidden");
  for (const item of types) {
    const tr = document.createElement("tr");
    const name = document.createElement("td");
    name.textContent = item.label || item.kind;
    const count = document.createElement("td");
    count.className = "num";
    count.textContent = String(Number(item.count) || 0);
    const processed = document.createElement("td");
    processed.className = "num";
    processed.textContent = String(Number(item.processed) || 0);
    const attention = document.createElement("td");
    attention.className = "num";
    attention.textContent = String(
      (Number(item.needs_review) || 0) +
        (Number(item.failed) || 0) +
        (Number(item.unclassified) || 0)
    );
    tr.append(name, count, processed, attention);
    body.append(tr);
  }
}

function renderDashboardRecon(latest) {
  const box = document.getElementById("dashboard-recon");
  if (!box) return;
  clearNode(box);
  if (!latest || !latest.available) {
    const message = document.createElement("p");
    message.className = "practice-note";
    message.textContent =
      (latest && latest.message) ||
      "No period has two compatible processed datasets yet.";
    const button = document.createElement("button");
    button.type = "button";
    button.className = "ui-btn ui-btn-secondary";
    button.textContent = "Open Reconciliation";
    button.addEventListener("click", () => showReconciliation());
    box.append(message, button);
    return;
  }
  const title = document.createElement("p");
  title.className = "practice-recon-title";
  title.textContent = latest.workflow_label || "Reconciliation";
  const line = document.createElement("p");
  line.className = "practice-recon-line";
  line.textContent = `${latest.client_name || "Client"} · ${latest.period_label || "Period"}${latest.generated_at ? ` · ${window.CAFormat.formatWhen(latest.generated_at)}` : ""}`;
  const counts = document.createElement("p");
  counts.className = "practice-recon-counts";
  let summary = "";
  if (latest.metrics) {
    summary = [
      `Matched ${Number(latest.metrics.matched) || 0}`,
      `Unmatched ${Number(latest.metrics.unmatched) || 0}`,
      `Review ${Number(latest.metrics.review) || 0}`,
      `Match rate ${Number(latest.metrics.match_rate || 0).toFixed(1)}%`,
    ].join(" · ");
  } else {
    summary = window.CAPracticeSummary.countsText(latest.counts || {}, latest);
  }
  for (const part of summary.split(" · ")) {
    const span = document.createElement("span");
    span.textContent = part;
    counts.append(span);
  }
  const button = document.createElement("button");
  button.type = "button";
  button.className = "ui-btn ui-btn-secondary";
  button.textContent = "Open this reconciliation";
  button.addEventListener("click", () =>
    showReconciliation({
      runId: latest.run_id,
      periodId: latest.period_id,
      workflowId: latest.workflow_id,
    })
  );
  box.append(title, line, counts, button);
}

/* ------------------------------------------------------------------ */
/* Reconciliation page                                                */
/* ------------------------------------------------------------------ */

// The client and month the desk was left in, for Reconciliation to land on.
// `currentPeriod` can lag behind a newly opened client (opening another client's
// months does not clear it), so a month is only trusted when it belongs to the
// client that is open now.
function reconDeskContext() {
  const client = currentClient || null;
  const period = currentPeriod || null;
  const clientId = client && client.id != null ? String(client.id) : "";
  const periodClientId = period && period.client_id != null ? String(period.client_id) : "";
  const sameClient = !clientId || !periodClientId || clientId === periodClientId;
  return {
    clientId: clientId || periodClientId,
    periodId: sameClient && period && period.id != null ? String(period.id) : "",
  };
}

async function showReconciliation(options = {}) {
  showPane("recon");
  if (options.record !== false) {
    recordNav({
      pane: "recon",
      reconPeriodId: options.periodId || selectedReconPeriodId,
    });
  }
  syncGuide();
  // The React control centre is opt-in (see react-recon.js). It loads its
  // bundle on this first open — never on boot — and replaces the pane's
  // contents only after it has mounted. `open` resolves false for "not opted
  // in", "bundle missing" or "mount failed", and every one of those falls
  // through to the legacy screen below, untouched.
  if (window.CAReactRecon) {
    const reactMounted = await window.CAReactRecon.open({
      runId: options.runId,
      periodId: options.periodId,
      tab: options.tab,
    });
    if (reactMounted) return;
  }
  // The reconciliation surface is a deferred module: load it before opening,
  // so the very first click on Reconciliation is not a race.
  if (window.CABoot) {
    await window.CABoot.ensureModules(["practice-summary", "recon-centre"]);
  }
  if (window.CAReconCentre && window.CAReconCentre.open) {
    await window.CAReconCentre.open({
      runId: options.runId,
      periodId: options.periodId,
      tab: options.tab,
      // So the filters open on the client and month the user just left instead
      // of a period a previous reconciliation left behind.
      context: reconDeskContext(),
    });
    return;
  }
  showError(
    document.getElementById("recon-page-error"),
    "The reconciliation workspace could not load."
  );
}

async function loadReconciliationWorkspace(options = {}) {
  if (!reconLoadingEl) return;
  reconLoadingEl.classList.remove("hidden");
  reconEmptyEl.classList.add("hidden");
  reconWorkspaceEl.classList.add("hidden");
  showError(reconPageErrorEl, "");
  const api = desktopApi();
  if (!api || !api.get_reconciliation_workspace) {
    reconLoadingEl.classList.add("hidden");
    showError(reconPageErrorEl, "Update the app to open reconciliation.");
    return;
  }
  let result;
  try {
    result = await api.get_reconciliation_workspace();
  } catch {
    result = { ok: false, error: "Could not load reconciliation data." };
  }
  reconLoadingEl.classList.add("hidden");
  if (!result || !result.ok) {
    showError(
      reconPageErrorEl,
      (result && result.error) || "Could not load reconciliation data."
    );
    return;
  }
  reconWorkspaceData = result;
  const periods = result.periods || [];
  if (!periods.length) {
    reconEmptyEl.classList.remove("hidden");
    return;
  }
  const requested = Number(options.periodId || selectedReconPeriodId || 0);
  const chosen =
    periods.find((item) => item.id === requested) ||
    periods.find((item) => item.id === result.selected_period_id) ||
    periods[0];
  selectedReconPeriodId = chosen.id;
  renderReconPeriodOptions(periods);
  reconWorkspaceEl.classList.remove("hidden");

  const periodChanged = requested !== chosen.id;
  if (periodChanged) {
    lastReconPageResult = null;
    reconResultsEl.classList.add("hidden");
    reconMissingEl.classList.add("hidden");
  }

  const workflowId = options.workflowId || "";
  renderReconWorkspaceForSelection(workflowId || activeReconWorkflowId);
  const active = findReconWorkflow(chosen, workflowId || activeReconWorkflowId);
  if (active && active.available) {
    await runReconPage(active.id, { periodId: chosen.id });
  } else if (active && !active.available) {
    activeReconWorkflowId = active.id;
    showReconMissing(chosen, active);
  } else if (options.keepSelection && activeReconWorkflowId) {
    const kept = findReconWorkflow(chosen, activeReconWorkflowId);
    if (kept && kept.available) {
      await runReconPage(kept.id, { periodId: chosen.id });
    }
  }
}

function renderReconPeriodOptions(periods) {
  if (!reconPeriodEl) return;
  reconPeriodEl.innerHTML = "";
  for (const period of periods) {
    const option = document.createElement("option");
    option.value = String(period.id);
    option.textContent = `${period.client_name} · ${period.label}`;
    if (period.id === selectedReconPeriodId) option.selected = true;
    reconPeriodEl.append(option);
  }
}

function currentReconPeriod() {
  const periods = (reconWorkspaceData && reconWorkspaceData.periods) || [];
  return periods.find((item) => item.id === selectedReconPeriodId) || null;
}

function findReconWorkflow(period, workflowId) {
  if (!period || !workflowId) return null;
  return (
    (period.workflows || []).find((item) => item.id === workflowId) || null
  );
}

function renderReconWorkspaceForSelection(activeId) {
  const period = currentReconPeriod();
  if (!period) return;
  setText(
    "recon-period-meta",
    `${period.client_name} · ${window.CAFormat.countLabel(period.file_count, "file", "files")} · GSTR-2B ${Number(period.datasets.gstr_2b) || 0} · Invoices ${Number(period.datasets.invoices) || 0} · Purchase register ${Number(period.datasets.purchase_register) || 0} · Bank ${Number(period.datasets.bank) || 0} · Ledger ${Number(period.datasets.bank_ledger) || 0}`
  );
  renderReconWorkflowCards(period, activeId);
}

function renderReconWorkflowCards(period, activeId) {
  if (!reconWorkflowsEl) return;
  clearNode(reconWorkflowsEl);
  const definitions = (reconWorkspaceData && reconWorkspaceData.workflows) || [];
  const statusById = {};
  for (const status of period.workflows || []) statusById[status.id] = status;
  for (const definition of definitions) {
    const status = statusById[definition.id] || {
      available: false,
      missing: [definition.left_label, definition.right_label],
      left_count: 0,
      right_count: 0,
    };
    const button = document.createElement("button");
    button.type = "button";
    button.className = "recon-workflow";
    if (definition.id === activeId) button.classList.add("is-active");
    if (!status.available) button.classList.add("is-unavailable");
    const title = document.createElement("span");
    title.className = "recon-workflow-title";
    title.textContent = definition.label;
    const pill = document.createElement("span");
    pill.className = `pill ${status.available ? "match" : "review"}`;
    pill.textContent = status.available ? "Ready" : "Missing input";
    const desc = document.createElement("span");
    desc.className = "recon-workflow-desc";
    desc.textContent = definition.description;
    const meta = document.createElement("span");
    meta.className = "recon-workflow-meta";
    const left = document.createElement("span");
    left.textContent = `${definition.left_label} ${Number(status.left_count) || 0}`;
    const right = document.createElement("span");
    right.textContent = `${definition.right_label} ${Number(status.right_count) || 0}`;
    meta.append(left, right);
    button.append(title, pill, desc, meta);
    button.addEventListener("click", () => {
      if (reconPageBusy) return;
      activeReconWorkflowId = definition.id;
      renderReconWorkflowCards(period, definition.id);
      if (status.available) {
        runReconPage(definition.id, { periodId: period.id });
      } else {
        lastReconPageResult = null;
        reconResultsEl.classList.add("hidden");
        showReconMissing(period, status);
      }
    });
    reconWorkflowsEl.append(button);
  }
}

function showReconMissing(period, status) {
  if (!reconMissingEl) return;
  reconMissingEl.innerHTML = "";
  const title = document.createElement("strong");
  title.textContent = "Required input is missing";
  const message = document.createElement("p");
  const missing = (status && status.missing) || [];
  message.textContent = missing.length
    ? `This period does not have ${missing.join(" and ")} data. Process the source documents in the Document Workspace, then refresh. No reconciliation is calculated until both datasets are available.`
    : "This comparison needs more processed data.";
  reconMissingEl.append(title, message);
  reconMissingEl.classList.remove("hidden");
  reconResultsEl.classList.add("hidden");
  reconCalculatingEl.classList.add("hidden");
}

async function runReconPage(workflowId, options = {}) {
  if (reconPageBusy) return;
  const periodId = Number(options.periodId || selectedReconPeriodId || 0);
  if (!periodId) return;
  const period = currentReconPeriod();
  const status = findReconWorkflow(period, workflowId);
  if (status && !status.available) {
    showReconMissing(period, status);
    return;
  }
  const api = desktopApi();
  if (!api || !api.run_reconciliation) {
    showError(reconPageErrorEl, "Update the app to run reconciliation.");
    return;
  }
  reconPageBusy = true;
  activeReconWorkflowId = workflowId;
  reconPageFilter = "all";
  reconPageSearch = "";
  if (reconSearchEl) reconSearchEl.value = "";
  updateReconFilterButtons();
  showError(reconPageErrorEl, "");
  reconMissingEl.classList.add("hidden");
  reconResultsEl.classList.add("hidden");
  reconCalculatingEl.classList.remove("hidden");
  renderReconWorkflowCards(period, workflowId);
  let result;
  try {
    result = await api.run_reconciliation(periodId, workflowId);
  } catch {
    result = { ok: false, error: "Could not calculate this reconciliation." };
  }
  reconPageBusy = false;
  reconCalculatingEl.classList.add("hidden");
  if (Number(selectedReconPeriodId) !== periodId) return;
  if (!result || !result.ok) {
    showError(
      reconPageErrorEl,
      (result && result.error) || "Could not calculate this reconciliation."
    );
    return;
  }
  if (!result.available) {
    lastReconPageResult = null;
    showReconMissing(
      period,
      {
        available: false,
        missing: result.missing || [],
      }
    );
    return;
  }
  lastReconPageResult = result;
  renderReconPageResult(result);
}

function updateReconFilterButtons() {
  const filters = document.getElementById("recon-page-filters");
  if (!filters) return;
  for (const button of filters.querySelectorAll("[data-recon-page-filter]")) {
    const active =
      (button.getAttribute("data-recon-page-filter") || "all") === reconPageFilter;
    button.setAttribute("aria-pressed", active ? "true" : "false");
  }
}

function renderReconPageResult(result) {
  const workflow = result.workflow || {};
  if (reconResultTitleEl) reconResultTitleEl.textContent = workflow.label || "Reconciliation";
  setText(
    "recon-result-sub",
    `${result.period?.client_name || "Client"} · ${result.period?.label || "Period"} · ${window.CAFormat.formatWhen(result.generated_at)}`
  );
  if (reconResultStampEl) {
    const left = Number(result.datasets?.left?.count) || 0;
    const right = Number(result.datasets?.right?.count) || 0;
    reconResultStampEl.textContent = `${window.CAFormat.rowsLabel(left + right)} in this comparison (${left} + ${right})`;
  }
  if (reconRulesEl) {
    reconRulesEl.textContent = `Rules: ${(workflow.rules || []).join(" ")}`;
  }
  renderReconDatasets(result);
  renderReconSummary(result);
  renderReconTotals(result);
  renderReconTableHead(result);
  updateReconFilterButtons();
  renderReconPageRows();
  reconResultsEl.classList.remove("hidden");
}

function renderReconDatasets(result) {
  const box = document.getElementById("recon-datasets");
  if (!box) return;
  clearNode(box);
  for (const side of ["left", "right"]) {
    const data = (result.datasets && result.datasets[side]) || {};
    const item = document.createElement("div");
    item.className = "recon-dataset";
    const label = document.createElement("strong");
    label.textContent = `${data.label || (side === "left" ? "Left" : "Right")} · ${window.CAFormat.rowsLabel(data.count)}`;
    const files = (data.sources || [])
      .map((source) => source.file_name)
      .filter(Boolean);
    const text = document.createElement("span");
    text.textContent = files.length ? files.join(" · ") : "No source file recorded";
    item.append(label, text);
    box.append(item);
  }
}

function renderReconSummary(result) {
  if (!reconSummaryEl) return;
  clearNode(reconSummaryEl);
  const counts = result.counts || {};
  const workflow = result.workflow || {};
  const order = window.CAPracticeSummary.STATUS_KEYS;
  let shown = 0;
  for (const key of order) {
    const value = Number(counts[key]) || 0;
    if (!value) continue;
    shown += 1;
    const span = document.createElement("span");
    span.append(
      document.createTextNode(
        `${window.CAPracticeSummary.statusLabel(key, workflow)} `
      )
    );
    const strong = document.createElement("strong");
    strong.textContent = String(value);
    span.append(strong);
    reconSummaryEl.append(span);
  }
  if (!shown) {
    const span = document.createElement("span");
    span.textContent = "No rows";
    reconSummaryEl.append(span);
  }
}

function renderReconTotals(result) {
  if (!reconTotalsEl) return;
  clearNode(reconTotalsEl);
  const totals = result.totals || {};
  const workflow = result.workflow || {};
  const items = [
    [`${workflow.left_label || "Left"} total`, totals.left_amount],
    [`${workflow.right_label || "Right"} total`, totals.right_amount],
    ["Matched amount", totals.matched_amount],
    ["Difference (left − right)", totals.difference],
  ];
  for (const [label, value] of items) {
    const box = document.createElement("div");
    box.className = "recon-total";
    const key = document.createElement("span");
    key.className = "recon-total-k";
    key.textContent = label;
    const amount = document.createElement("span");
    amount.className = "recon-total-v";
    amount.textContent = window.CAFormat.tableMoney(value);
    box.append(key, amount);
    reconTotalsEl.append(box);
  }
}

function renderReconTableHead(result) {
  if (!reconTableHeadEl) return;
  clearNode(reconTableHeadEl);
  const workflow = result.workflow || {};
  const row = document.createElement("tr");
  const labels = [
    "Status",
    "Reference",
    "Party",
    "Date",
    `${workflow.left_label || "Left"} amount`,
    `${workflow.right_label || "Right"} amount`,
    "Difference",
    "Explanation",
  ];
  for (const label of labels) {
    const th = document.createElement("th");
    th.scope = "col";
    th.textContent = label;
    row.append(th);
  }
  reconTableHeadEl.append(row);
}

function reconReference(row) {
  const left = row.left && row.left.reference ? row.left.reference : "";
  const right = row.right && row.right.reference ? row.right.reference : "";
  if (left && right && left !== right) return `${left} / ${right}`;
  return left || right || "—";
}

function reconParty(row) {
  const left = row.left && row.left.party ? row.left.party : "";
  const right = row.right && row.right.party ? row.right.party : "";
  if (left && right && left !== right) return `${left} / ${right}`;
  return left || right || "—";
}

function reconDate(row) {
  const left = row.left && row.left.date ? row.left.date : "";
  const right = row.right && row.right.date ? row.right.date : "";
  if (left && right && left !== right) return `${left} / ${right}`;
  return left || right || "—";
}

function reconAmountCell(value, currency) {
  const td = document.createElement("td");
  td.className = "num";
  // The same rupee form as the summary prose above the table.
  td.textContent = window.CAFormat.tableMoney(value, currency);
  return td;
}

function reconStatusPillForPage(status, workflow) {
  const pill = document.createElement("span");
  const tone = window.CAPracticeSummary.statusTone(status);
  pill.className = `pill ${tone === "muted" ? "mute" : tone}`;
  pill.textContent = window.CAPracticeSummary.statusLabel(status, workflow);
  return pill;
}

function renderReconPageRows() {
  if (!reconTableBodyEl || !lastReconPageResult) return;
  const result = lastReconPageResult;
  const workflow = result.workflow || {};
  const rows = window.CAPracticeSummary.filterRows(
    result.rows || [],
    reconPageFilter,
    reconPageSearch
  );
  clearNode(reconTableBodyEl);
  reconTableEmptyEl.classList.toggle("hidden", rows.length > 0);
  for (const row of rows) {
    const tr = document.createElement("tr");
    tr.className = "is-clickable";
    const status = document.createElement("td");
    status.append(reconStatusPillForPage(row.status, workflow));
    const reference = document.createElement("td");
    reference.className = "practice-mono";
    reference.textContent = reconReference(row);
    const party = document.createElement("td");
    party.className = "practice-wrap recon-party";
    party.textContent = reconParty(row);
    const date = document.createElement("td");
    date.className = "practice-mono";
    date.textContent = reconDate(row);
    const leftAmount = reconAmountCell(
      row.left ? row.left.amount : null,
      row.left ? row.left.currency : ""
    );
    const rightAmount = reconAmountCell(
      row.right ? row.right.amount : null,
      row.right ? row.right.currency : ""
    );
    const difference = reconAmountCell(
      row.differences ? row.differences.amount : null
    );
    const explanation = document.createElement("td");
    explanation.className = "recon-explanation";
    explanation.textContent = row.explanation || "";
    tr.append(
      status,
      reference,
      party,
      date,
      leftAmount,
      rightAmount,
      difference,
      explanation
    );
    const open = () => openReconDetail(row);
    // The whole row is the control, so it carries button semantics, a tab stop,
    // Enter and Space, and the shared focus ring — not just a mouse handler.
    window.CADeskUI.makeActivatable(tr, open, {
      label: `Open the detail for ${reconReference(row)}`,
    });
    reconTableBodyEl.append(tr);
  }
}

/* ------------------------------------------------------------------ */
/* Reconciliation detail                                              */
/* ------------------------------------------------------------------ */

function sourceFieldValue(value) {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "number") {
    return value.toLocaleString("en-IN", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
  }
  if (Array.isArray(value)) return value.length ? value.join(", ") : "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function appendReconFieldGrid(container, record) {
  const fields = [
    ["Reference", record.reference],
    ["Date", record.date],
    ["Party", record.party],
    ["GSTIN", record.gstin],
    ["Amount", record.amount],
    ["Taxable", record.taxable],
    ["Tax", record.tax],
    ["Currency", record.currency],
    ["Description", record.description],
    ["Source row", record.source],
  ];
  const list = document.createElement("dl");
  list.className = "recon-field-grid";
  for (const [label, value] of fields) {
    if (value === null || value === undefined || value === "") continue;
    const dt = document.createElement("dt");
    dt.textContent = label;
    const dd = document.createElement("dd");
    dd.textContent = sourceFieldValue(value);
    list.append(dt, dd);
  }
  if (!list.children.length) {
    const empty = document.createElement("p");
    empty.className = "recon-empty-side";
    empty.textContent = "No readable fields on this side.";
    container.append(empty);
    return;
  }
  container.append(list);
}

function isPageSource(record) {
  const name = String((record && record.file_name) || "").toLowerCase();
  return /\.(pdf|png|jpe?g|webp|tiff?|bmp)$/.test(name);
}

function appendReconSourceSide(label, record) {
  const panel = document.createElement("section");
  panel.className = "recon-source";
  const title = document.createElement("h2");
  title.textContent = label;
  panel.append(title);
  if (!record) {
    const empty = document.createElement("p");
    empty.className = "recon-empty-side";
    empty.textContent = "No record on this side.";
    panel.append(empty);
    return panel;
  }
  const meta = document.createElement("p");
  meta.className = "recon-source-meta";
  const bits = [
    record.file_name || "Source file",
    record.kind || "",
    record.source_page ? `page ${record.source_page}` : "",
  ].filter(Boolean);
  meta.textContent = bits.join(" · ");
  panel.append(meta);

  const actions = document.createElement("div");
  actions.className = "recon-source-actions";
  if (record.file_id) {
    const open = document.createElement("button");
    open.type = "button";
    open.className = "ui-btn ui-btn-secondary";
    open.textContent = "Open original file";
    open.addEventListener("click", () => openReconSourceFile(record));
    actions.append(open);
  }
  if (record.file_id && record.source_page && isPageSource(record)) {
    const crop = document.createElement("button");
    crop.type = "button";
    crop.className = "ui-btn ui-btn-secondary";
    crop.textContent = "Show source page";
    crop.addEventListener("click", () => openReconSourceCrop(record, label));
    actions.append(crop);
  }
  if (actions.children.length) panel.append(actions);
  appendReconFieldGrid(panel, record);

  const extracted = document.createElement("div");
  extracted.className = "recon-extracted";
  const heading = document.createElement("p");
  heading.className = "practice-note";
  heading.textContent = "Extracted record";
  const detail = document.createElement("div");
  detail.textContent = "Loading…";
  extracted.append(heading, detail);
  panel.append(extracted);
  if (record.row_id) {
    loadReconExtractedRecord(record.row_id, detail);
  } else {
    detail.textContent = "No extracted-row id is available.";
  }
  return panel;
}

async function loadReconExtractedRecord(rowId, container) {
  const api = desktopApi();
  if (!api || !api.get_extracted_record) {
    container.textContent = "Update the app to inspect extracted records.";
    return;
  }
  let result;
  try {
    result = await api.get_extracted_record(rowId);
  } catch {
    result = { ok: false };
  }
  if (!result || !result.ok) {
    container.textContent = "Could not load the extracted record.";
    return;
  }
  container.innerHTML = "";
  const record = result.record || {};
  const list = document.createElement("dl");
  list.className = "recon-field-grid";
  for (const [key, value] of Object.entries(record)) {
    if (key === "fields" || key === "source_bbox") continue;
    if (value === null || value === undefined || value === "") continue;
    const dt = document.createElement("dt");
    dt.textContent = key.replaceAll("_", " ");
    const dd = document.createElement("dd");
    dd.textContent = sourceFieldValue(value);
    list.append(dt, dd);
  }
  if (list.children.length) container.append(list);
  else container.textContent = "The extracted record is empty.";
}

async function openReconSourceFile(record) {
  const api = desktopApi();
  if (!api || !api.open_source_file) {
    showError(reconDetailErrorEl, "Update the app to open source files.");
    return;
  }
  showError(reconDetailErrorEl, "");
  let result;
  try {
    result = await api.open_source_file(record.file_id);
  } catch {
    result = { ok: false, error: "Could not open the source file." };
  }
  if (!result || !result.ok) {
    showError(
      reconDetailErrorEl,
      (result && result.error) || "Could not open the source file."
    );
  }
}

async function openReconSourceCrop(record, label) {
  const api = desktopApi();
  if (!api || !api.get_source_crop) {
    showError(reconDetailErrorEl, "Update the app to show source pages.");
    return;
  }
  let result;
  try {
    result = await api.get_source_crop(
      record.file_id,
      Number(record.source_page) || 1,
      record.source_bbox || ""
    );
  } catch {
    result = { ok: false, error: "Could not load the source page." };
  }
  if (!result || !result.ok) {
    showError(
      reconDetailErrorEl,
      (result && result.error) || "Could not load the source page."
    );
    return;
  }
  const src = result.data_url || result.path || "";
  if (!src) {
    showError(reconDetailErrorEl, "Could not load the source page.");
    return;
  }
  showError(reconDetailErrorEl, "");
  cropImageEl.src = src;
  cropImageEl.alt = `${record.file_name || label} page ${record.source_page || 1}`;
  cropCaptionEl.textContent = `${record.file_name || label} · page ${record.source_page || 1} · ${label}`;
  cropModal.classList.remove("hidden");
}

function openReconDetail(row) {
  if (!reconDetailModal) return;
  const result = lastReconPageResult || {};
  const workflow = result.workflow || {};
  reconDetailTitleEl.textContent = reconReference(row);
  reconDetailStatusEl.innerHTML = "";
  reconDetailStatusEl.append(reconStatusPillForPage(row.status, workflow));
  reconDetailExplanationEl.textContent = row.explanation || "";
  showError(reconDetailErrorEl, "");

  clearNode(reconDetailDiffsEl);
  const diffs = row.differences || {};
  const items = [
    ["Amount difference", diffs.amount],
    ["Tax difference", diffs.tax],
    ["Taxable difference", diffs.taxable],
    ["Date gap", diffs.date_days === null || diffs.date_days === undefined ? null : `${diffs.date_days} days`],
  ];
  for (const [label, value] of items) {
    const box = document.createElement("div");
    box.className = "recon-total";
    const key = document.createElement("span");
    key.className = "recon-total-k";
    key.textContent = label;
    const shown = document.createElement("span");
    shown.className = "recon-total-v";
    shown.textContent =
      typeof value === "number" && label !== "Date gap"
        ? window.CAFormat.tableMoney(value)
        : sourceFieldValue(value);
    box.append(key, shown);
    reconDetailDiffsEl.append(box);
  }

  clearNode(reconDetailBodyEl);
  reconDetailBodyEl.append(
    appendReconSourceSide(workflow.left_label || "Left dataset", row.left),
    appendReconSourceSide(workflow.right_label || "Right dataset", row.right)
  );
  reconDetailModal.classList.remove("hidden");
  const closeButton = document.getElementById("recon-detail-close");
  if (closeButton) closeButton.focus();
}

function closeReconDetail() {
  if (!reconDetailModal) return;
  reconDetailModal.classList.add("hidden");
  showError(reconDetailErrorEl, "");
}

/* ------------------------------------------------------------------ */
/* Reports                                                            */
/* ------------------------------------------------------------------ */

async function showReports(options = {}) {
  showPane("reports");
  if (options.record !== false) recordNav({ pane: "reports" });
  syncGuide();
  await loadReports();
}

async function loadReports() {
  if (!reportsLoadingEl) return;
  reportsLoadingEl.classList.remove("hidden");
  reportsEmptyEl.classList.add("hidden");
  reportsListEl.classList.add("hidden");
  showError(reportsErrorEl, "");
  const api = desktopApi();
  if (!api || !api.get_reports) {
    reportsLoadingEl.classList.add("hidden");
    showError(reportsErrorEl, "Update the app to open reports.");
    return;
  }
  let result;
  try {
    result = await api.get_reports();
  } catch {
    result = { ok: false, error: "Could not load generated packs." };
  }
  reportsLoadingEl.classList.add("hidden");
  if (!result || !result.ok) {
    showError(
      reportsErrorEl,
      (result && result.error) || "Could not load generated packs."
    );
    return;
  }
  reportsData = result;
  renderReports(result.packs || []);
}

function renderReports(packs) {
  const all = Array.isArray(packs) ? packs : [];
  const view = window.CAReportsView;
  syncReportFilters(all, view);
  const filtered = view ? view.filterPacks(all, reportsFilters) : all;
  clearNode(reportsListEl);
  const filtering = view ? view.anyFilterActive(reportsFilters) : false;

  const emptyTitle = reportsEmptyEl ? reportsEmptyEl.querySelector("h2") : null;
  const emptyCopy = reportsEmptyEl ? reportsEmptyEl.querySelector("p") : null;
  const emptyButton = document.getElementById("reports-go-workspace");
  if (emptyTitle && emptyCopy) {
    if (filtering && all.length > 0) {
      emptyTitle.textContent = "No packs match these filters";
      emptyCopy.textContent =
        "Try another client or pack type, or clear the filters to see every generated pack.";
      if (emptyButton) emptyButton.classList.add("hidden");
    } else {
      emptyTitle.textContent = "No generated packs yet";
      emptyCopy.textContent =
        "Process a period in the Document Workspace. Excel packs appear here after the files are parsed.";
      if (emptyButton) emptyButton.classList.remove("hidden");
    }
  }
  reportsEmptyEl.classList.toggle("hidden", filtered.length > 0);
  reportsListEl.classList.toggle("hidden", filtered.length === 0);
  if (reportsFilterNoteEl) {
    reportsFilterNoteEl.textContent = filtering
      ? `${filtered.length} of ${all.length} ${all.length === 1 ? "pack" : "packs"} shown`
      : "";
  }

  const groups = view ? view.groupByClient(filtered) : [];
  for (const group of groups) {
    const groupSection = document.createElement("section");
    groupSection.className = "report-client";
    const groupHead = document.createElement("div");
    groupHead.className = "report-client-head";
    const groupTitle = document.createElement("h2");
    groupTitle.textContent = group.name;
    const groupCount = document.createElement("span");
    groupCount.className = "practice-note";
    groupCount.textContent = `${group.packs.length} ${group.packs.length === 1 ? "pack" : "packs"}`;
    groupHead.append(groupTitle, groupCount);
    groupSection.append(groupHead);

    for (const pack of group.packs) {
      const section = document.createElement("section");
      section.className = "report-pack";
      const head = document.createElement("div");
      head.className = "report-pack-head";
      const titleWrap = document.createElement("div");
      const title = document.createElement("h3");
      title.className = "report-pack-title";
      title.textContent = (pack.period_label || "Period") + (pack.historical ? " · Restored version" : "");
      const meta = document.createElement("p");
      meta.className = "practice-note";
      const when = window.CAFormat.formatWhen(pack.created_at);
      meta.textContent = `${window.CAFormat.rowsLabel(pack.row_count)}${when ? ` · ${when}` : ""}`;
      if (pack.retained_unread) {
        meta.textContent = "Previous Excel is out of date. Open the period to resume reading saved files.";
        titleWrap.append(title, meta);
        const resume = document.createElement("button");
        resume.type = "button";
        resume.className = "ui-btn ui-btn-primary";
        resume.textContent = "Open period";
        resume.addEventListener("click", () => openPeriod(pack.period_id));
        head.append(titleWrap, resume);
        section.append(head);
        groupSection.append(section);
        continue;
      }
      titleWrap.append(title, meta);
      const folder = document.createElement("button");
      folder.type = "button";
      // The one filled action on this surface: open the pack's folder.
      folder.className = "ui-btn ui-btn-primary";
      folder.textContent = "Open folder";
      folder.setAttribute("aria-label", `Open the pack folder for ${group.name} ${pack.period_label || ""}`.trim());
      folder.addEventListener("click", () => openReportFolder(pack.period_id));
      head.append(titleWrap, folder);
      section.append(head);
      for (const output of pack.outputs || []) {
        const row = document.createElement("div");
        row.className = "report-output";
        const name = document.createElement("span");
        name.className = "report-output-name";
        name.textContent = output.label || output.key || "Excel";
        name.title = name.textContent;
        const statusText = view ? view.packStatusLabel(output.status) : "";
        const details = document.createElement("span");
        details.className = "report-output-meta";
        details.textContent = `${window.CAFormat.rowsLabel(output.rows)}${statusText ? ` · ${statusText}` : ""}`;
        const open = document.createElement("button");
        open.type = "button";
        // A row action, not a page action: quiet accent ink, no fill.
        open.className = "ui-btn ui-btn-quiet";
        open.textContent = "Open";
        open.setAttribute("aria-label", `Open ${name.textContent} for ${group.name} ${pack.period_label || ""}`.trim());
        open.addEventListener("click", () =>
          openReportOutput(pack.period_id, output.key)
        );
        row.append(name, details, open);
        section.append(row);
      }
      groupSection.append(section);
    }
    reportsListEl.append(groupSection);
  }
}

// Rebuild the two dropdowns from the packs on hand, keeping the current choice
// when it still exists.
function syncReportFilters(packs, view) {
  if (!view) return;
  fillReportFilter(
    reportsClientFilterEl,
    view.clientOptions(packs),
    "All clients",
    "client"
  );
  fillReportFilter(
    reportsTypeFilterEl,
    view.kindOptions(packs),
    "All pack types",
    "kind"
  );
  updateReportsClearButton();
}

function fillReportFilter(select, options, blankLabel, key) {
  if (!select) return;
  const current = reportsFilters[key] || "";
  clearNode(select);
  const blank = document.createElement("option");
  blank.value = "";
  blank.textContent = blankLabel;
  select.append(blank);
  let kept = !current;
  for (const option of options) {
    const node = document.createElement("option");
    node.value = option.value;
    node.textContent = option.label;
    if (option.value === current) kept = true;
    select.append(node);
  }
  if (!kept) {
    // The filtered client or type no longer exists after a refresh.
    reportsFilters[key] = "";
    select.value = "";
  } else {
    select.value = current;
  }
}

function updateReportsClearButton() {
  if (!reportsClearFiltersEl) return;
  const active = window.CAReportsView
    ? window.CAReportsView.anyFilterActive(reportsFilters)
    : Boolean(reportsFilters.client || reportsFilters.kind);
  reportsClearFiltersEl.hidden = !active;
}

function applyReportFilters() {
  reportsFilters = {
    client: reportsClientFilterEl ? reportsClientFilterEl.value : "",
    kind: reportsTypeFilterEl ? reportsTypeFilterEl.value : "",
  };
  updateReportsClearButton();
  renderReports((reportsData && reportsData.packs) || []);
}

async function openReportOutput(periodId, key) {
  const api = desktopApi();
  if (!api || !api.open_bank_pack) return;
  let result;
  try {
    result = await api.open_bank_pack(periodId, key || "");
  } catch {
    result = { ok: false, error: "Could not open that pack." };
  }
  if (!result || !result.ok) {
    showError(reportsErrorEl, (result && result.error) || "Could not open that pack.");
  }
}

async function openReportFolder(periodId) {
  const api = desktopApi();
  if (!api || !api.open_pack_folder) return;
  let result;
  try {
    result = await api.open_pack_folder(periodId);
  } catch {
    result = { ok: false, error: "Could not open the pack folder." };
  }
  if (!result || !result.ok) {
    showError(
      reportsErrorEl,
      (result && result.error) || "Could not open the pack folder."
    );
  }
}

async function rebuildCurrentPack(button) {
  const api = desktopApi();
  if (!api || !api.reparse_period || !currentPeriod || periodBusy(currentPeriod.id)) return;
  if (!devMode && authState && !authState.signed_in) {
    showError(dumpErrorEl, "Sign in to process files.");
    return;
  }
  const periodId = currentPeriod.id;
  button.disabled = true;
  showError(dumpErrorEl, "");
  try {
    const job = await guardExportWrite(() => api.reparse_period(periodId));
    if (job && job.cancelled) return;
    if (!job || !job.ok || !job.job_id) {
      showError(dumpErrorEl, (job && job.error) || "Could not rebuild this pack.");
      return;
    }
    pollJob(job.job_id, periodId);
  } catch {
    showError(dumpErrorEl, "Could not rebuild this pack.");
  } finally {
    button.disabled = false;
  }
}

async function decideApproval(row, decision, button) {
  const api = desktopApi();
  if (!api || !api.approve_bank_row || !row.row_id || periodBusy(currentPeriod?.id)) return;
  const periodId = currentPeriod && currentPeriod.id;
  const cell = button.closest("td");
  const buttons = cell ? cell.querySelectorAll(".approval-actions button") : [button];
  for (const control of buttons) control.disabled = true;
  try {
    const result = await api.approve_bank_row(row.row_id, decision, "");
    if (!result || !result.ok) {
      showError(dumpErrorEl, (result && result.error) || "Could not save that decision.");
      return;
    }
    if (!currentPeriod || currentPeriod.id !== periodId) return;
    row.approval = decision;
    if (cell) {
      cell.querySelectorAll(".approval-actions, .approval-note").forEach((node) => node.remove());
      maybeApprovalControl(cell, row);
    }
    renderPack({ rebuild_required: true, outputs: [] });
    showError(dumpErrorEl, "");
  } catch {
    showError(dumpErrorEl, "Could not save that decision.");
  } finally {
    for (const control of buttons) control.disabled = false;
  }
}

function maybeApprovalControl(cell, row) {
  if (!window.CAFormat.isInferredRow(row)) return;
  const note = document.createElement("div");
  note.className = "approval-note";
  note.textContent = window.CAFormat.approvalText(row);
  cell.append(note);
  const approval = String(row.approval || "").toLowerCase();
  const actions = document.createElement("div");
  actions.className = "approval-actions";
  const approve = document.createElement("button");
  approve.type = "button";
  approve.className = "approval-btn";
  approve.textContent = "Approve this row";
  approve.addEventListener("click", () => decideApproval(row, "approved", approve));
  const reject = document.createElement("button");
  reject.type = "button";
  reject.className = "approval-btn ghost";
  reject.textContent = "Leave it out";
  reject.addEventListener("click", () => decideApproval(row, "rejected", reject));
  if (approval !== "approved") actions.append(approve);
  if (approval !== "rejected") actions.append(reject);
  cell.append(actions);
}

function flagsCell(row) {
  const td = document.createElement("td");
  td.className = "flags";
  const flags = window.CAFormat.flagList(row);
  if (!flags.length) {
    td.textContent = "—";
    return td;
  }
  const wrap = document.createElement("div");
  wrap.className = "flag-list";
  for (const flag of flags) {
    const pill = document.createElement("span");
    pill.className = "pill mute";
    pill.textContent = window.CAFormat.flagLabel(flag);
    pill.title = flag;
    wrap.append(pill);
  }
  td.append(wrap);
  return td;
}

function amountCell(file, row, field, value, currency) {
  const td = document.createElement("td");
  const gstinish = field === "supplier_gstin" || window.CAFormat.looksLikeGstin(value);
  td.className = gstinish ? "gstin" : "num";
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "source-amt";
  // Rupees, so an amount in the table reads the same as an amount in the prose.
  const text = window.CAFormat.cropCaptionValue(field, value, currency);
  btn.textContent = text;
  btn.title = text && text !== "—" ? `${text} · click to see it on the page` : "View source";
  btn.addEventListener("click", () => openSourceCrop(file, row, field, value));
  td.append(btn);
  return td;
}

/* A compact clickable source reference, in the NotebookLM sense: small,
   labelled, always opens the crop of the exact spot the value came from. */
function citationChip(file, row, field, value, label, title) {
  const chip = document.createElement("button");
  chip.type = "button";
  chip.className = "cite-chip";
  chip.textContent = label || "SRC";
  chip.title = title || "View source";
  chip.addEventListener("click", () => openSourceCrop(file, row, field, value));
  return chip;
}

function renderPreview(preview) {
  const files = (preview && preview.files) || [];
  lastPreviewFiles = files;
  if (!files.length) {
    previewBlock.classList.add("hidden");
    updateScanNote();
    return;
  }
  previewBlock.classList.remove("hidden");
  previewListEl.innerHTML = "";
  for (const file of files) {
    const currencyCode = (file.currency && file.currency.currency_code) || "";
    const title = document.createElement("p");
    title.className = "eyebrow";
    const currencyNote = file.currency && file.currency.currency_label
      ? ` · ${file.currency.currency_label}`
      : "";
    // The engine may name a group itself (display_name); when it does not, the
    // filename is still the label, exactly as before.
    const groupLabel = window.CADeskUI.previewGroupLabel(file);
    title.textContent = `${groupLabel} · ${file.kind || ""} · ${window.CAFormat.rowsLabel(file.row_count)}${currencyNote}`;
    if (file.flagged_rows) {
      const hiddenFlags = Number(file.more_flagged_rows) || 0;
      title.textContent += ` · ${file.flagged_rows} flagged or pending${hiddenFlags ? ` (${hiddenFlags} not shown)` : ""}`;
    }
    const table = document.createElement("table");
    table.className = "preview-table";
    const isBank = file.kind === "bank";
    const isInvoice = file.kind === "invoice";
    const isGstrInv =
      file.kind === "gstr_2b" || file.kind === "gstr_2a" || file.kind === "gstr_1";
    const isGstr3b = file.kind === "gstr_3b";
    const isBooks = file.kind === "tally" || file.kind === "zoho";
    const isSap = file.kind === "sap";
    // Fixed column widths keep the table inside a 1280px laptop screen. The
    // percentages match the number of columns in each shape below.
    const shape = isGstrInv
      ? "gstrInv"
      : isGstr3b
        ? "gstr3b"
        : isInvoice
          ? "invoice"
          : isBank
            ? "bank"
            : isSap
              ? "sap"
              : isBooks
                ? "books"
                : "default";
    const colWidths = {
      gstrInv: ["9%", "14%", "24%", "12%", "12%", "12%", "17%"],
      gstr3b: ["20%", "20%", "15%", "15%", "15%", "15%"],
      invoice: ["9%", "16%", "13%", "10%", "11%", "9%", "12%", "20%"],
      bank: ["10%", "34%", "15%", "15%", "17%", "9%"],
      sap: ["11%", "9%", "18%", "12%", "12%", "12%", "12%", "14%"],
      books: ["12%", "10%", "19%", "13%", "12%", "13%", "21%"],
      default: ["12%", "48%", "14%", "13%", "13%"],
    }[shape];
    table.classList.add("preview-table--cols");
    const colgroup = document.createElement("colgroup");
    for (const width of colWidths) {
      const col = document.createElement("col");
      col.style.width = width;
      colgroup.append(col);
    }
    table.append(colgroup);
    const thead = document.createElement("thead");
    thead.innerHTML = isGstrInv
      ? "<tr><th>Date</th><th>GSTIN</th><th>Trade</th><th>Invoice no</th><th>Taxable</th><th>Value</th><th>Flags</th></tr>"
      : isGstr3b
        ? "<tr><th>Section</th><th>Taxable</th><th>IGST</th><th>CGST</th><th>SGST</th><th>Cess</th></tr>"
        : isInvoice
          ? "<tr><th>Date</th><th>Supplier</th><th>GSTIN</th><th>Invoice no</th><th>Taxable</th><th>Tax</th><th>Value</th><th>Flags</th></tr>"
          : isBank
            ? "<tr><th>Date</th><th>Detail</th><th>Debit</th><th>Credit</th><th>Balance</th><th>Page</th></tr>"
            : isSap
              ? "<tr><th>Report</th><th>Date</th><th>Account / party</th><th>Document</th><th>Debit</th><th>Credit</th><th>Balance</th><th>Flags</th></tr>"
              : isBooks
                ? "<tr><th>Register</th><th>Date</th><th>Party</th><th>GSTIN</th><th>Invoice no</th><th>Value</th><th>Flags</th></tr>"
                : "<tr><th>Date</th><th>Detail</th><th>Debit / Taxable</th><th>Credit / Tax</th><th>Balance / Value</th></tr>";
    table.append(thead);
    const body = document.createElement("tbody");
    const rows = file.preview || [];
    for (const row of rows) {
      const tr = document.createElement("tr");
      if (isGstrInv) {
        tr.append(
          textCell(row.invoice_date),
          textCell(row.gstin, "gstin"),
          textCell(row.trade_name),
          textCell(row.invoice_number),
          moneyCell(row.taxable, currencyCode),
          moneyCell(row.invoice_value, currencyCode),
          flagsCell(row)
        );
      } else if (isGstr3b) {
        tr.append(
          textCell(row.section),
          moneyCell(row.taxable, currencyCode),
          moneyCell(row.igst, currencyCode),
          moneyCell(row.cgst, currencyCode),
          moneyCell(row.sgst, currencyCode),
          moneyCell(row.cess, currencyCode)
        );
      } else if (isSap) {
        tr.append(
          textCell(row.report_type_label || row.report_type),
          textCell(row.posting_date || row.document_date || row.date),
          textCell(row.gl_account || row.account_name || row.party_name),
          textCell(row.document_number || row.invoice_number),
          moneyCell(row.debit, currencyCode || row.currency),
          moneyCell(row.credit, currencyCode || row.currency),
          moneyCell(row.balance, currencyCode || row.currency),
          flagsCell(row)
        );
      } else if (isBooks) {
        tr.append(
          textCell(row.register),
          textCell(row.invoice_date || row.date),
          textCell(row.supplier_name || row.party_name),
          textCell(row.supplier_gstin || row.gstin, "gstin"),
          textCell(row.invoice_number || row.voucher_number),
          moneyCell(row.invoice_value ?? row.amount, currencyCode),
          flagsCell(row)
        );
      } else {
        const detail = row.description || row.trade_name || row.party_name || row.section || row.invoice_number || "";
        const dateText = row.date || row.invoice_date || "";
        const dateTd = document.createElement("td");
        dateTd.textContent = dateText;
        if (dateText) dateTd.title = dateText;
        if (isInvoice) {
          const supplierTd = document.createElement("td");
          supplierTd.textContent = row.supplier_name || row.trade_name || row.party_name || "";
          const invTd = document.createElement("td");
          invTd.textContent = row.invoice_number || "";
          const gstin = row.supplier_gstin || row.gstin || "";
          const taxable = row.taxable_value ?? row.taxable;
          const value = row.invoice_value ?? row.amount;
          tr.append(
            dateTd,
            supplierTd,
            amountCell(file, row, "supplier_gstin", gstin, currencyCode),
            invTd,
            amountCell(file, row, "taxable_value", taxable, currencyCode),
            amountCell(file, row, "tax", row.tax, currencyCode),
            amountCell(file, row, "invoice_value", value, currencyCode),
            flagsCell(row)
          );
        } else {
          const detailTd = document.createElement("td");
          detailTd.textContent = detail;
          if (detail) detailTd.title = detail;
          if (isBank) {
            const flags = flagsCell(row).querySelector(".flag-list");
            if (flags) detailTd.append(flags);
            maybeApprovalControl(detailTd, row);
          }
          if (isBank) {
            const page = row.source_page == null ? "" : String(row.source_page);
            const pageTd = document.createElement("td");
            pageTd.className = "num";
            if (page) {
              pageTd.append(
                citationChip(
                  file,
                  row,
                  "page",
                  null,
                  `p${page}`,
                  `${file.filename || "Statement"} · page ${page}`
                )
              );
            } else {
              pageTd.textContent = "—";
            }
            tr.append(
              dateTd,
              detailTd,
              amountCell(file, row, "Debit", row.debit, row.currency_code || currencyCode),
              amountCell(file, row, "Credit", row.credit, row.currency_code || currencyCode),
              amountCell(file, row, "Balance", row.balance, row.currency_code || currencyCode),
              pageTd
            );
          } else {
            const left = row.debit ?? row.taxable_value ?? row.taxable;
            const mid = row.credit ?? row.tax;
            const right = row.balance ?? row.invoice_value ?? row.amount;
            const leftTd = document.createElement("td");
            leftTd.className = "num";
            leftTd.textContent = window.CAFormat.tableMoney(left);
            const midTd = document.createElement("td");
            midTd.className = "num";
            midTd.textContent = window.CAFormat.tableMoney(mid);
            const rightTd = document.createElement("td");
            rightTd.className = "num";
            rightTd.textContent = window.CAFormat.tableMoney(right);
            tr.append(dateTd, detailTd, leftTd, midTd, rightTd);
          }
        }
      }
      body.append(tr);
    }
    if (rows.length < (file.row_count || 0)) {
      const omitted = (file.row_count || 0) - rows.length;
      const spacer = document.createElement("tr");
      const cell = document.createElement("td");
      cell.colSpan = isGstrInv || isBooks ? 7 : isSap || isInvoice ? 8 : isGstr3b || isBank ? 6 : 5;
      cell.className = "omit";
      cell.textContent = `${omitted} rows not shown in this preview.`;
      spacer.append(cell);
      body.append(spacer);
    }
    table.append(body);
    previewListEl.append(title, table);
    if (isInvoice) {
      const note = document.createElement("p");
      note.className = "preview-note";
      note.textContent = "Click a GSTIN or amount to see it on the bill.";
      previewListEl.append(note);
    }
    if (isGstrInv || isGstr3b) {
      const note = document.createElement("p");
      note.className = "preview-note";
      note.textContent = window.CAReconSummary.gstrPreviewNote(window.CAReconSummary.hasRecon(lastPack));
      previewListEl.append(note);
    }
    if (isSap) {
      const note = document.createElement("p");
      note.className = "preview-note";
      note.textContent =
        "SAP report rows keep source debit, credit and balance values. Validation flags appear in the Excel.";
      previewListEl.append(note);
    }
    if (isBooks) {
      const note = document.createElement("p");
      note.className = "preview-note";
      note.textContent = "Purchase and sales also go into the register Excels.";
      previewListEl.append(note);
    }
  }
  updateScanNote();
}

function closeCropModal() {
  if (!cropModal) return;
  cropModal.classList.add("hidden");
  cropSource = null;
  if (cropImageEl) {
    cropImageEl.removeAttribute("src");
    cropImageEl.alt = "Page crop";
  }
}

async function openSourceCrop(file, row, field, value) {
  const api = desktopApi();
  if (!api || !api.get_source_crop) return;
  const fieldBox = row.fields && row.fields[field];
  const page = (fieldBox && fieldBox.page) || row.source_page || 1;
  const bbox = (fieldBox && fieldBox.bbox) || row.source_bbox || "";
  let result;
  try {
    result = await api.get_source_crop(file.file_id || file.id, page, bbox);
  } catch {
    showError(dumpErrorEl, "Could not load the page crop.");
    return;
  }
  if (!result || !result.ok) {
    showError(dumpErrorEl, (result && result.error) || "Could not load the page crop.");
    return;
  }
  const src = result.data_url || result.path || "";
  if (!src) {
    showError(dumpErrorEl, "Could not load the page crop.");
    return;
  }
  const fieldName =
    field && field !== "page" ? String(field).replace(/_/g, " ") : "";
  cropTitleEl.textContent = file.filename || "Source file";
  cropCaptionEl.textContent = `Page ${page}${fieldName ? ` · ${fieldName}` : ""}`;
  const hasValue = Boolean(fieldName) && value !== null && value !== undefined;
  cropReadoutEl.hidden = !hasValue;
  cropValueEl.textContent = hasValue ? window.CAFormat.cropCaptionValue(field, value) : "";
  cropImageEl.src = src;
  cropImageEl.alt = `${file.filename || "Statement"} page ${page}`;
  cropSource = { file, page, bbox };
  cropModal.classList.remove("hidden");
}

async function copyCitationText(text, button) {
  let copied = false;
  try {
    await navigator.clipboard.writeText(text);
    copied = true;
  } catch {
    try {
      const scratch = document.createElement("textarea");
      scratch.value = text;
      scratch.setAttribute("readonly", "");
      scratch.style.position = "fixed";
      scratch.style.opacity = "0";
      document.body.append(scratch);
      scratch.select();
      copied = document.execCommand("copy");
      scratch.remove();
    } catch {
      copied = false;
    }
  }
  const original = button.textContent;
  button.textContent = copied ? "Copied" : "Copy failed";
  setTimeout(() => {
    button.textContent = original;
  }, 1400);
}

/* ---------------------------------------------------------------- preview */

function previewElement(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

function previewButton(label, onClick, className) {
  const button = previewElement("button", className || "ghost", label);
  button.type = "button";
  button.addEventListener("click", onClick);
  return button;
}

function previewMetaText(result) {
  const parts = [];
  if (result.kind_label) parts.push(result.kind_label);
  if (result.preview_type === "pdf" && result.page_count) {
    parts.push(`${result.page_count} ${result.page_count === 1 ? "page" : "pages"}`);
  }
  const size = window.CAFormat.formatFileSize(result.size);
  if (size) parts.push(size);
  return parts.join(" · ");
}

function openFilePreview(file, page = 1, reviewButton = null) {
  if (!file || !previewPaneEl) return;
  previewTrigger = reviewButton || document.activeElement;
  previewReviewFileId = reviewButton?.dataset.reviewFileId || null;
  previewFile = file;
  previewPage = Math.max(1, Number(page) || 1);
  previewPassword = "";
  previewFormatted = true;
  previewSheet = "";
  previewFit = true;
  setPreviewTitle(file.original_name || file.filename || "File");
  previewMetaEl.textContent = "";
  previewPaneEl.classList.remove("hidden");
  document.getElementById("preview-external")?.classList.toggle("hidden", Boolean(file.evidenceSource));
  if (reviewButton) document.getElementById("preview-close")?.focus();
  loadFilePreview();
}

function closeFilePreview() {
  if (!previewPaneEl || previewPaneEl.classList.contains("hidden")) return;
  previewPaneEl.classList.add("hidden");
  previewBodyEl.innerHTML = "";
  previewBodyEl.className = "preview-body";
  previewFootEl.innerHTML = "";
  previewFootEl.hidden = true;
  previewFile = null;
  previewPassword = "";
  previewSeq += 1;
  const target = previewTrigger;
  const fileId = previewReviewFileId;
  previewTrigger = null;
  previewReviewFileId = null;
  if (target && typeof target.focus === "function" && document.contains(target)) {
    target.focus();
  } else if (fileId !== null) {
    // A live refresh can replace the button while the preview is open.
    reviewPreviewButtons().find((button) => button.dataset.reviewFileId === fileId)?.focus();
  }
}


function setPreviewTitle(name) {
  previewTitleEl.textContent = name;
  previewTitleEl.title = name;
}

function renderPreviewLoading() {
  previewBodyEl.innerHTML = "";
  previewBodyEl.className = "preview-body";
  previewFootEl.innerHTML = "";
  previewFootEl.hidden = true;
  previewBodyEl.append(previewElement("p", "preview-message", "Opening file…"));
}

async function loadFilePreview() {
  if (!previewFile) return;
  const api = desktopApi();
  const evidence = previewFile.evidenceSource;
  if (evidence && !viewingPeriod(evidence.periodId)) return;
  if (!api || (evidence ? !api.get_evidence_source_preview : !api.get_file_preview)) {
    renderPreviewError("Update the app to preview files here.");
    return;
  }
  const fileId = previewFile.id || previewFile.file_id;
  const seq = ++previewSeq;
  renderPreviewLoading();
  let result;
  const options = [previewPage, previewPassword, previewSheet, previewFormatted];
  try {
    result = evidence
      ? await api.get_evidence_source_preview(evidence.periodId, fileId, evidence.digest, ...options)
      : await api.get_file_preview(fileId, ...options);
  } catch {
    result = { ok: false, error: "Could not open this file." };
  }
  if (seq !== previewSeq || (evidence && !viewingPeriod(evidence.periodId))) return;
  if (!result || !result.ok) {
    if (result && result.reason === "password_required") {
      renderPreviewPassword(result.error);
      return;
    }
    renderPreviewError((result && result.error) || "Could not open this file.");
    return;
  }
  if (result.name) setPreviewTitle(result.name);
  previewMetaEl.textContent = previewMetaText(result);
  renderPreviewResult(result);
}

function renderPreviewError(message) {
  previewBodyEl.innerHTML = "";
  previewBodyEl.className = "preview-body";
  previewFootEl.innerHTML = "";
  previewFootEl.hidden = true;
  previewPageCount = 0;
  const note = previewElement("p", "preview-message error");
  note.append(previewElement("strong", null, "This file cannot be shown."));
  note.append(document.createTextNode(message));
  previewBodyEl.append(note);
}

function renderPreviewPassword(message) {
  previewBodyEl.innerHTML = "";
  previewBodyEl.className = "preview-body";
  previewFootEl.innerHTML = "";
  previewFootEl.hidden = true;
  previewPageCount = 0;

  const form = previewElement("form", "preview-password");
  form.autocomplete = "off";
  const heading = previewElement("p", "preview-message", message || "This PDF needs a password.");
  form.append(heading);

  const label = previewElement("label", null, "PDF password");
  label.setAttribute("for", "preview-password");
  const input = document.createElement("input");
  input.id = "preview-password";
  input.type = "password";
  input.autocomplete = "off";
  form.append(label, input);

  const submit = previewElement("button", null, "Preview page");
  submit.type = "submit";
  form.append(submit, previewElement("p", "fine", "Used once for this preview. Not saved."));

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    previewPassword = input.value;
    input.value = "";
    loadFilePreview();
  });
  previewBodyEl.append(form);
  input.focus();
}

function renderPreviewResult(result) {
  previewBodyEl.innerHTML = "";
  previewBodyEl.className = `preview-body preview-${result.preview_type || "unsupported"}`;
  previewFootEl.innerHTML = "";
  previewFootEl.hidden = true;
  previewPageCount = 0;

  if (result.preview_type === "pdf" || result.preview_type === "image") {
    renderPreviewImage(result);
  } else if (result.preview_type === "text") {
    renderPreviewText(result);
  } else if (result.preview_type === "table") {
    renderPreviewTable(result);
  } else if (result.preview_type === "archive") {
    renderPreviewArchive(result);
  } else {
    renderPreviewUnsupported(result);
  }
}

function applyPreviewFit() {
  const canvas = previewBodyEl.querySelector(".preview-canvas");
  if (!canvas) return;
  canvas.classList.toggle("actual", !previewFit);
}

function renderPreviewImage(result) {
  const image = result.image || {};
  const canvas = previewElement("div", "preview-canvas");
  const img = document.createElement("img");
  img.src = image.data_url;
  img.alt = `${result.name} page ${result.page || 1}`;
  img.draggable = false;
  canvas.append(img);
  previewBodyEl.append(canvas);
  applyPreviewFit();

  if (result.preview_type === "pdf") {
    previewPageCount = Number(result.page_count) || 0;
    const pager = previewElement("div", "preview-pager");
    const prev = previewButton("Previous", () => {
      if (previewPage <= 1) return;
      previewPage -= 1;
      loadFilePreview();
    });
    prev.disabled = result.page <= 1;
    const next = previewButton("Next", () => {
      if (previewPage >= result.page_count) return;
      previewPage += 1;
      loadFilePreview();
    });
    next.disabled = result.page >= result.page_count;

    const zoom = previewButton(previewFit ? "Actual size" : "Fit width", () => {
      previewFit = !previewFit;
      applyPreviewFit();
      zoom.textContent = previewFit ? "Actual size" : "Fit width";
    });

    pager.append(
      prev,
      previewElement("span", "page-label", `Page ${result.page} of ${result.page_count}`),
      next,
      previewElement("span", "spacer"),
      zoom
    );
    previewFootEl.append(pager);
    previewFootEl.hidden = false;
  }
}

function renderPreviewText(result) {
  const pre = previewElement("pre", "preview-text", result.text || "");
  previewBodyEl.append(pre);

  if (result.is_json) {
    previewFootEl.append(
      previewButton(result.formatted ? "Show raw file" : "Show formatted", () => {
        previewFormatted = !previewFormatted;
        loadFilePreview();
      })
    );
  }
  previewFootEl.append(
    previewButton(pre && pre.classList.contains("no-wrap") ? "Wrap lines" : "No wrap", (event) => {
      const wrap = pre.classList.toggle("no-wrap");
      event.currentTarget.textContent = wrap ? "Wrap lines" : "No wrap";
    })
  );

  if (result.note) previewFootEl.append(previewElement("p", "preview-note", result.note));
  previewFootEl.hidden = false;
}

function renderPreviewTable(result) {
  const table = result.table || {};
  const rows = table.rows || [];
  if (!rows.length) {
    previewBodyEl.append(previewElement("p", "preview-message", "This file has no rows to show."));
    return;
  }

  const wrap = previewElement("div", "preview-grid-wrap");
  const node = previewElement("table", "preview-grid");
  const width = rows.reduce((max, row) => Math.max(max, row.length), 0);
  const head = document.createElement("thead");
  const headerRow = document.createElement("tr");
  for (let index = 0; index < width; index += 1) {
    headerRow.append(previewElement("th", null, rows[0][index] == null ? "" : rows[0][index]));
  }
  head.append(headerRow);
  const body = document.createElement("tbody");
  for (const row of rows.slice(1)) {
    const tr = document.createElement("tr");
    for (let index = 0; index < width; index += 1) {
      tr.append(previewElement("td", null, row[index] == null ? "" : row[index]));
    }
    body.append(tr);
  }
  node.append(head, body);
  wrap.append(node);
  previewBodyEl.append(wrap);

  const sheets = table.sheets || [];
  if (sheets.length > 1) {
    const tabs = previewElement("div", "preview-pager");
    for (const name of sheets) {
      const tab = previewButton(name, () => {
        previewSheet = name;
        loadFilePreview();
      }, "ghost");
      if (name === table.sheet) tab.setAttribute("aria-pressed", "true");
      tabs.append(tab);
    }
    previewFootEl.append(tabs);
  }

  const note = result.note || "";
  if (note) previewFootEl.append(previewElement("p", "preview-note", note));
  previewFootEl.hidden = !previewFootEl.childElementCount;
}

function renderPreviewArchive(result) {
  const archive = result.archive || {};
  const entries = archive.entries || [];
  if (!entries.length) {
    previewBodyEl.append(previewElement("p", "preview-message", "This archive is empty."));
    return;
  }
  const list = previewElement("ul", "preview-archive");
  for (const entry of entries) {
    const item = document.createElement("li");
    item.append(previewElement("span", "entry-name", entry.name));
    item.append(previewElement("span", "entry-size", window.CAFormat.formatFileSize(entry.size) || "0 B"));
    list.append(item);
  }
  previewBodyEl.append(list);
  if (result.note) {
    previewFootEl.append(previewElement("p", "preview-note", result.note));
    previewFootEl.hidden = false;
  }
}

function renderPreviewUnsupported(result) {
  const note = previewElement("p", "preview-message");
  note.append(previewElement("strong", null, "No preview for this file type."));
  note.append(document.createTextNode(result.note || (previewFile?.evidenceSource
    ? "This source cannot be shown in the preview pane."
    : "Open it in its own program to read it.")));
  previewBodyEl.append(note);
}

async function openSourceFile(file) {
  const api = desktopApi();
  if (!api || !api.open_source_file || !file || file.evidenceSource) return;
  const fileId = file.id || file.file_id;
  let result;
  try {
    result = await api.open_source_file(fileId);
  } catch {
    result = { ok: false, error: "Could not open that file." };
  }
  if (!result || !result.ok) {
    showError(dumpErrorEl, (result && result.error) || "Could not open that file.");
  }
}

function closeUnlockModal() {
  if (!unlockModal) return;
  unlockModal.classList.add("hidden");
  unlockFile = null;
  if (unlockPasswordEl) unlockPasswordEl.value = "";
  if (unlockErrorEl) showError(unlockErrorEl, "");
}

function openUnlockModal(file) {
  unlockFile = file;
  if (unlockFilenameEl) unlockFilenameEl.textContent = file.original_name || "Unlock PDF";
  if (unlockPasswordEl) unlockPasswordEl.value = "";
  if (unlockErrorEl) showError(unlockErrorEl, "");
  unlockModal.classList.remove("hidden");
  if (unlockPasswordEl) unlockPasswordEl.focus();
}

async function submitUnlock(event) {
  if (event) event.preventDefault();
  if (!unlockFile) return;
  const api = desktopApi();
  if (!api || !api.set_file_password) {
    showError(unlockErrorEl, "Update the app to unlock PDFs.");
    if (unlockPasswordEl) unlockPasswordEl.value = "";
    return;
  }
  const secret = unlockPasswordEl ? unlockPasswordEl.value : "";
  if (unlockPasswordEl) unlockPasswordEl.value = "";
  let result;
  try {
    result = await api.set_file_password(unlockFile.id, secret);
  } catch {
    showError(unlockErrorEl, "Could not unlock that file.");
    return;
  }
  if (!result || !result.ok) {
    showError(unlockErrorEl, (result && result.error) || "Could not unlock that file.");
    return;
  }
  const periodId = currentPeriod && currentPeriod.id;
  closeUnlockModal();
  if (!periodId) return;
  if (api.reparse_period) {
    let job;
    try {
      job = await guardExportWrite(() => api.reparse_period(periodId));
    } catch {
      showError(dumpErrorEl, "Could not re-read the period.");
      return;
    }
    if (job && job.cancelled) return;
    if (job && job.ok && job.job_id) {
      pollJob(job.job_id, periodId);
    } else if (job && !job.ok) {
      showError(dumpErrorEl, job.error || "Could not re-read the period.");
    } else {
      await openPeriod(periodId);
    }
  } else {
    await openPeriod(periodId);
  }
}

function updateScanNote() {
  if (!scanNoteEl) return;
  if (tesseractFound) {
    scanNoteEl.classList.add("hidden");
    return;
  }
  const emptyScannedBank = lastFiles.some((file) => {
    if (file.kind !== "bank") return false;
    const reason = (file.classify_reason || "").toLowerCase();
    if (!/scan|ocr|tesseract|image|raster|photo/.test(reason)) return false;
    const preview = lastPreviewFiles.find((item) => item.file_id === file.id);
    return !preview || !preview.row_count;
  });
  scanNoteEl.classList.toggle("hidden", !emptyScannedBank);
}

async function refreshTesseractNote() {
  const api = desktopApi();
  if (!tesseractChecked && api && api.tesseract_status) {
    tesseractChecked = true;
    try {
      const status = await api.tesseract_status();
      tesseractFound = Boolean(status && status.found);
    } catch {
      tesseractFound = true;
    }
  }
  updateScanNote();
}

async function pathsFromDropEvent(event) {
  const paths = [];
  const seen = new Set();
  const add = (path) => {
    if (!path) return;
    const key = String(path).toLowerCase();
    if (seen.has(key)) return;
    seen.add(key);
    paths.push(path);
  };
  const files = (event.dataTransfer && event.dataTransfer.files) || [];
  for (const file of files) {
    add(file.pywebviewFullPath || file.path);
  }
  const api = window.pywebview && window.pywebview.api;
  if (api && api.take_drop_paths) {
    try {
      const extra = await api.take_drop_paths();
      if (extra && extra.ok) {
        for (const path of extra.paths || []) add(path);
      }
    } catch {
      /* native drop list is optional */
    }
  }
  return paths;
}

let zipImportChoosing = false;

async function chooseZipImport(paths, api, periodId) {
  const ordinary = paths.filter(path => !String(path).toLowerCase().endsWith(".zip"));
  const zips = paths.filter(path => String(path).toLowerCase().endsWith(".zip"));
  if (!zips.length) return { paths, choices: [] };
  if (!api?.list_zip_import_members) throw new Error("ZIP selection needs the desktop app. Update the app and try again.");
  const dialog = document.createElement("dialog");
  dialog.className = "modal-card settings-dialog";
  dialog.setAttribute("aria-labelledby", "zip-import-title");
  dialog.innerHTML = '<h2 id="zip-import-title">Choose files from ZIP</h2>'
    + '<p>Tick only the files you want to import. Unticked files are not processed.</p>'
    + '<p role="status">Reading the ZIP file list…</p>'
    + '<label>Filter ZIP filenames <input type="search" class="zip-import-search" disabled></label>'
    + '<div class="zip-import-options" style="max-height: min(55vh, 28rem); overflow: auto"></div>'
    + '<div class="drop-actions"><button type="button" class="ghost" autofocus>Cancel</button>'
    + '<button type="button" disabled>Import selected files</button></div>';
  document.body.append(dialog);
  const [cancel, submit] = dialog.querySelectorAll("button");
  const status = dialog.querySelector('[role="status"]');
  const options = dialog.querySelector(".zip-import-options");
  const search = dialog.querySelector(".zip-import-search");
  const groups = [];
  let rowsRendered = 0;
  let accepted = false, filesListed = false;
  const confirmed = new Promise(resolve => dialog.addEventListener("close", () => {
    resolve(accepted);
  }, { once: true }));
  const closed = confirmed.then(() => null);
  const selected = group => group.boxes.filter(box => box.checked).map(box => box.memberIndex);
  const refresh = () => {
    const count = groups.reduce((n, group) => n + selected(group).length, 0);
    const tooMany = groups.some(group => selected(group).length > group.result.max_selected);
    submit.disabled = !filesListed || tooMany || (count + ordinary.length) === 0;
    if (!filesListed) return;
    const query = search.value.trim().toLowerCase();
    let matches = 0;
    for (const group of groups) {
      let groupMatches = 0;
      for (const { line, name } of group.rows) {
        const visible = !query || name.includes(query);
        line.style.display = visible ? "block" : "none";
        if (visible) groupMatches++;
      }
      group.field.hidden = !!query && groupMatches === 0;
      matches += groupMatches;
    }
    status.textContent = tooMany
      ? "Too many files selected in one ZIP. Untick some files before importing."
      : count + " ZIP files selected" + (ordinary.length ? " · " + ordinary.length + " other items included" : "")
        + (query ? (matches ? " · " + matches + " matching files" : " · No filenames match") : "");
  };
  search.addEventListener("input", refresh);
  cancel.addEventListener("click", () => dialog.close());
  submit.addEventListener("click", () => { accepted = true; dialog.close(); });
  dialog.showModal();
  try {
    for (const path of zips) {
      // Cancel releases the chooser even if the native ZIP scan is still
      // finishing. Race also consumes any later rejection from the bridge.
      let result;
      try {
        result = await Promise.race([api.list_zip_import_members(path), closed]);
      } catch (error) {
        if (!dialog.open || !viewingPeriod(periodId)) return null;
        throw error;
      }
      if (!dialog.open || !viewingPeriod(periodId)) return null;
      if (!result?.ok) throw new Error(result?.error || "Could not list ZIP files.");
      const field = document.createElement("fieldset");
      const legend = document.createElement("legend");
      legend.textContent = String(path).split(/[\\/]/).pop();
      field.append(legend);
      const resultRows = Array.isArray(result.members) ? result.members : [];
      rowsRendered += resultRows.length;
      if (rowsRendered > 2000) throw new Error("This selection has too many ZIP entries to review at once. Choose fewer archives.");
      if (!resultRows.length) field.append("No selectable files in this ZIP.");
      const rows = [];
      const boxes = resultRows.map(member => {
        const line = document.createElement("label");
        line.style.display = "block";
        const box = document.createElement("input");
        box.type = "checkbox";
        box.memberIndex = member.index;
        box.addEventListener("change", refresh);
        line.append(box, " " + member.name);
        field.append(line);
        rows.push({ line, name: String(member.name).toLowerCase() });
        return box;
      });
      groups.push({ path, result, boxes, rows, field });
      options.append(field);
    }
    filesListed = true;
    search.disabled = rowsRendered === 0;
    refresh();
    if (!(await confirmed) || !viewingPeriod(periodId)) return null;
    const choices = groups.map(group => ({
      path: group.path, snapshot: group.result.snapshot, members: selected(group),
    })).filter(choice => choice.members.length);
    return { paths: ordinary.concat(choices.map(choice => choice.path)), choices };
  } finally {
    if (dialog.open) dialog.close();
    dialog.remove();
  }
}

async function startDump(paths, periodId = currentPeriod?.id) {
  if (!viewingPeriod(periodId) || periodBusy(periodId)) return;
  if (!devMode && authState && !authState.signed_in) {
    showError(dumpErrorEl, "Sign in to process files.");
    return;
  }
  if (!paths || !paths.length) {
    showError(dumpErrorEl, "No files or folders were chosen.");
    return;
  }
  if (zipImportChoosing) return;
  let choices = [];
  if (paths.some(path => String(path).toLowerCase().endsWith(".zip"))) {
    zipImportChoosing = true;
    try {
      const picked = await chooseZipImport(paths, window.pywebview.api, periodId);
      if (!picked || !viewingPeriod(periodId) || periodBusy(periodId)) return;
      paths = picked.paths;
      choices = picked.choices;
    } catch (error) {
      if (viewingPeriod(periodId)) showError(dumpErrorEl, error?.message || "Could not list ZIP files.");
      return;
    } finally {
      zipImportChoosing = false;
    }
  }
  showError(dumpErrorEl, "");
  setDumpStatus({ tone: "progress", text: "Sorting…" });
  pendingImports.add(periodId);
  setDumpBusy();
  let result;
  try {
    result = await guardExportWrite(() => choices.length
      ? window.pywebview.api.start_dump(periodId, paths, choices)
      : window.pywebview.api.start_dump(periodId, paths));
  } catch {
    result = { ok: false, error: "Could not start this import. Try again with a smaller selection." };
  } finally {
    pendingImports.delete(periodId);
    setDumpBusy();
  }
  if (result && result.cancelled) {
    if (viewingPeriod(periodId)) setDumpStatus(window.CAStatusSummary.summarizeFiles(lastFiles));
    return;
  }
  if (!result || !result.ok) {
    if (viewingPeriod(periodId)) {
      showError(dumpErrorEl, (result && result.error) || "Could not start this import.");
      setDumpStatus(window.CAStatusSummary.summarizeFiles(lastFiles));
    }
    return;
  }
  pollJob(result.job_id, periodId, { intake: true });
}

function pollJob(jobId, periodId, { intake = false } = {}) {
  const previous = importJobs.get(periodId);
  if (previous) clearInterval(previous.timer);
  const entry = { id: jobId, fetching: false, timer: null, intake, snapshot: null };
  importJobs.set(periodId, entry);
  setDumpBusy();
  entry.timer = setInterval(async () => {
    if (importJobs.get(periodId) !== entry || entry.fetching) return;
    let result;
    entry.fetching = true;
    try {
      result = await window.pywebview.api.get_job(jobId);
    } catch {
      return;
    } finally {
      entry.fetching = false;
    }
    if (importJobs.get(periodId) !== entry) return;
    const stop = () => {
      clearInterval(entry.timer);
      importJobs.delete(periodId);
      setDumpBusy();
    };
    const job = result?.job;
    if (!result?.ok || !job || job.period_id !== periodId) {
      stop();
      if (viewingPeriod(periodId)) {
        showError(dumpErrorEl, result?.error || "This job could not be read. Reload the period.");
      }
      return;
    }
    if (["routing", "queued", "parsing", "cancel_requested"].includes(job.status)) {
      entry.snapshot = {
        status: job.status, intake: entry.intake,
        intake_discovered_count: job.intake_discovered_count,
        progress_files_checked: job.progress_files_checked,
        progress_files_total: job.progress_files_total,
      };
      if (viewingPeriod(periodId)) {
        renderFiles(job.files || []);
        setDumpStatus({ tone: "progress", text: window.CAStatusSummary?.describeImportProgress?.(entry.snapshot)?.label || "Processing files…" });
        setDumpBusy();
      }
      return;
    }
    stop();
    const failed = job.status === "failed";
    if (viewingPeriod(periodId)) {
      await openPeriod(periodId, { onlyIfViewing: true });
      if (viewingPeriod(periodId) && !periodBusy(periodId)) {
        setSkippedNotice(job.skipped_duplicates, job.intake_duplicate_count);
        const accepted = Number(job.intake_accepted_count);
        const skipped = duplicateIntakeCount(job.skipped_duplicates, job.intake_duplicate_count);
        // A re-dropped folder adds nothing. Saying "completed: 17 processed"
        // there reads like 17 new files landed, so name the real outcome.
        const nothingNew = ["done", "done_with_warnings"].includes(job.status) &&
          !job.blocked && accepted === 0 && skipped.count > 0;
        setDumpStatus(job.blocked ? {
          tone: "failure",
          text: job.error_message || "Pre-flight stopped this pack. Nothing was written.",
        } : nothingNew ? {
          tone: "neutral",
          text: `Nothing new: ${skipped.label} ${skipped.count === 1 ? "file matched a copy already counted" : "files matched a copy already counted"} in this period.`,
        } : job.status === "cancelled" && lastFiles.some(window.CAStatusSummary.isUnreadFile) ? {
          tone: "warning", text: "Import cancelled. " + window.CAStatusSummary.summarizeFiles(lastFiles).text,
        } : window.CAStatusSummary.summarizeJobStatus(job));
        if (failed) {
          showError(dumpErrorEl, job.error_message || "Could not sort those files.");
          if (/password/i.test(job.error_message || "")) {
            const locked = lastFiles.find(fileNeedsPassword);
            if (locked) openUnlockModal(locked);
          }
        } else if (job.warnings?.length) {
          const remaining = job.warnings.length - 5;
          showError(dumpErrorEl, job.warnings.slice(0, 5).join(" · ") +
            (remaining > 0 ? ` · ${remaining} more. See the file list.` : ""));
        }
      }
    }
    refreshCabinetCounts();
    syncGuide();
  }, 350);
}

async function chooseOutputFolder() {
  showError(setupErrorEl, "");
  const picked = await window.pywebview.api.pick_output_folder();
  if (!picked.ok) {
    showError(setupErrorEl, picked.error);
    return "";
  }
  setOutputLabel(picked.output_path);
  setPathWarnings(picked.path_warnings || []);
  syncGuide();
  return picked.output_path;
}

function clearGuideHighlight() {
  if (lastGuideHighlight) {
    lastGuideHighlight.classList.remove("guide-target");
    lastGuideHighlight = null;
  }
}

function highlightGuide(selector) {
  clearGuideHighlight();
  if (!selector) return;
  const el = document.querySelector(selector);
  if (!el) return;
  el.classList.add("guide-target");
  lastGuideHighlight = el;
}

function guideOnSetup() {
  return !setupEl.classList.contains("hidden");
}

function currentGuideCard() {
  const onSetup = guideOnSetup();
  const onClients = !paneClients.classList.contains("hidden");
  const onPeriods = !panePeriods.classList.contains("hidden");
  const onDump = !paneDump.classList.contains("hidden");
  const clientCount = clientListEl.children.length;
  const periodCount = periodListEl.children.length;
  const hasFiles = lastFileCount > 0;
  const hasPack = packVisible;
  const folderChosen = Boolean(document.getElementById("output-path") && document.getElementById("output-path").value);

  if (onSetup) {
    if (!folderChosen) {
      return {
        kicker: "Step 1 of 5",
        title: "Name the firm, then pick a folder",
        copy: "Type the firm name. Then click Choose folder — that is where cleaned Excels will be saved.",
        items: ["Type the firm name.", "Click Choose folder.", "After the path appears, click Open the desk."],
        highlight: "#pick-output",
      };
    }
    return {
      kicker: "Step 1 of 5",
      title: "Open the desk",
      copy: "Folder is set. Click Open the desk to continue.",
      items: ["Click Open the desk."],
      highlight: "#save-firm",
    };
  }
  if (onClients && clientCount === 0) {
    return {
      kicker: "Step 2 of 5",
      title: "Add the first client",
      copy: "Type the legal name as you file it, pick the profession if you know it, then click Add client. GSTIN and profile are optional.",
      items: ["Type the client name.", "Pick a profession, or leave it not set.", "Click Add client."],
      highlight: "#add-form",
    };
  }
  if (onClients && clientCount > 0) {
    return {
      kicker: "Step 3 of 5",
      title: "Open that client",
      copy: "Click the client row you just added. Periods live under the client.",
      items: ["Click the client name in the list."],
      highlight: "#client-list .client-row",
    };
  }
  if (onPeriods && periodCount === 0) {
    return {
      kicker: "Step 3 of 5",
      title: "Add this month’s period",
      copy: "Type the month you are working on, for example Aug 2026, then click Add period.",
      items: ["Check the period box.", "Click Add period."],
      highlight: "#period-form",
    };
  }
  if (onPeriods && periodCount > 0) {
    return {
      kicker: "Step 4 of 5",
      title: "Open the period",
      copy: "Click the period row. That is the Document Workspace for this month.",
      items: ["Click the period in the list."],
      highlight: "#period-list .period-row",
    };
  }
  if (onDump && !hasFiles) {
    return {
      kicker: "Step 4 of 5",
      title: "Dump this month’s files",
      copy: "Click Add folder and pick the mixed folder, or drop that folder onto the dashed box. Nested files are included. Bank PDFs, invoices, GSTR JSON and Tally/Zoho can go in together.",
      items: ["Click Add folder, or drop a folder on the dashed box."],
      highlight: "#add-folder",
    };
  }
  if (onDump && hasFiles && !hasPack) {
    return {
      kicker: "Step 4 of 5",
      title: "Wait for the pack",
      copy: "The app is sorting files on this PC. Unknown or unreadable files stay in Needs review until they convert.",
      items: ["Wait until an Excel pack appears below.", "If a file is Unknown, set its type."],
      highlight: "#drop-zone",
    };
  }
  if (onDump && hasPack) {
    return {
      kicker: "Step 5 of 5",
      title: "Open the Excel pack",
      copy: "Click Open in Excel. Click an amount in Spot-check if you want to see it on the original page.",
      items: ["Click Open in Excel.", "Optional: click an amount to see the source crop."],
      highlight: "#open-pack",
    };
  }
  return null;
}

function renderGuideList(items) {
  const list = document.getElementById("guide-list");
  if (!list) return;
  list.innerHTML = "";
  for (const item of items || []) {
    const li = document.createElement("li");
    li.textContent = item;
    list.append(li);
  }
}

function deskIsVisible() {
  return deskEl && !deskEl.classList.contains("hidden");
}

function syncGuide() {
  const card = document.getElementById("guide");
  if (!card) return;
  const onSetup = guideOnSetup();
  if (onSetup || guideDismissed || !deskIsVisible()) {
    card.classList.add("hidden");
    clearGuideHighlight();
    if (onSetup) {
      const folderChosen = Boolean(document.getElementById("output-path") && document.getElementById("output-path").value);
      highlightGuide(folderChosen ? "#save-firm" : "#pick-output");
    }
    return;
  }
  const step = currentGuideCard();
  if (!step) {
    card.classList.add("hidden");
    clearGuideHighlight();
    return;
  }
  document.getElementById("guide-kicker").textContent = step.kicker;
  document.getElementById("guide-title").textContent = step.title;
  document.getElementById("guide-copy").textContent = step.copy;
  renderGuideList(step.items);
  card.classList.remove("hidden");
  highlightGuide(step.highlight);
}

async function dismissGuide() {
  guideDismissed = true;
  const api = desktopApi();
  if (api && api.set_guide_dismissed) {
    await api.set_guide_dismissed(true);
  }
  syncGuide();
}

async function reopenGuide() {
  guideDismissed = false;
  const api = desktopApi();
  if (api && api.set_guide_dismissed) {
    await api.set_guide_dismissed(false);
  }
  syncGuide();
}

// The inline step card only fits the three Documents panes. Everywhere else the
// Help link used to do nothing at all, so it now opens a plain checklist that
// works on any screen.
const GUIDE_STEPS = [
  {
    text: "Add the client",
    detail: "Documents → type the legal name → Add client. GSTIN and profession are optional.",
  },
  {
    text: "Open the client and create the month",
    detail: "Click the client row, name the period (for example Oct 2026), then Add period.",
  },
  {
    text: "Put this month's documents in",
    detail:
      "Add folder (or drag it in). Bank PDFs, bills, GSTR JSON and Tally exports can go in together. A file already in this period is skipped, never counted twice.",
  },
  {
    text: "Read what the app says about each file",
    detail:
      "Each file shows processed, needs review, failed or unclassified with the reason. Change the type from the dropdown if it was read wrongly.",
  },
  {
    text: "Reconcile and hand over",
    detail:
      "Reconciliation compares portal against books. Reports → Open folder gives the Excel pack to work from or send on.",
  },
];

function openGuideModal() {
  const modal = document.getElementById("guide-modal");
  const list = document.getElementById("guide-modal-steps");
  if (!modal || !list) return;
  list.innerHTML = "";
  for (const step of GUIDE_STEPS) {
    const li = document.createElement("li");
    const strong = document.createElement("strong");
    strong.textContent = step.text;
    const p = document.createElement("span");
    p.textContent = step.detail;
    li.append(strong, p);
    list.append(li);
  }
  modal.classList.remove("hidden");
  // The inline step card says the same thing; hide it while the checklist is open.
  const inlineCard = document.getElementById("guide");
  if (inlineCard) inlineCard.classList.add("hidden");
  const close = document.getElementById("guide-modal-close");
  if (close) close.focus();
}

function openRemoveFileModal(file) {
  const guard = window.CARemoveFile.guardRemoveFile({
    file,
    busy: periodBusy(currentPeriod?.id),
  });
  if (guard.action !== "ready") {
    if (guard.reason) showError(dumpErrorEl, guard.reason);
    return;
  }
  removeFileTarget = file;
  removeFileCopyEl.textContent = window.CARemoveFile.confirmMessage(file);
  showError(removeFileErrorEl, "");
  removeFileModal.classList.remove("hidden");
  removeFileConfirmBtn.focus();
}

function closeRemoveFileModal() {
  removeFileTarget = null;
  removeFileModal.classList.add("hidden");
  showError(removeFileErrorEl, "");
}

async function confirmRemoveFile() {
  if (!removeFileTarget) {
    closeRemoveFileModal();
    return;
  }
  if (window.CARemoveFile.resolveRemoveChoice(true).action !== "remove") {
    closeRemoveFileModal();
    return;
  }
  const file = removeFileTarget;
  showError(removeFileErrorEl, "");
  removeFileConfirmBtn.disabled = true;
  removeFileConfirmBtn.textContent = "Removing…";
  let result;
  try {
    result = await guardExportWrite(() => window.pywebview.api.remove_period_file(file.id));
  } catch (error) {
    result = { ok: false, error: "Could not remove this file." };
  }
  removeFileConfirmBtn.disabled = false;
  removeFileConfirmBtn.textContent = "Remove file";
  if (result && result.cancelled) return;
  if (!result || !result.ok) {
    // Stay open and report the failure; never claim a removal that did not happen.
    showError(
      removeFileErrorEl,
      (result && result.error) || "Could not remove this file. Nothing was changed."
    );
    return;
  }
  closeRemoveFileModal();
  if (result.refresh && currentPeriod) {
    await openPeriod(currentPeriod.id);
    return;
  }
  if (result.files) {
    if (result.period) currentPeriod = result.period;
    renderFiles(result.files || []);
    renderPack(result.pack);
    renderPreview(lastFiles.some(window.CAStatusSummary.isUnreadFile) || result.pack?.historical ? null : result.preview);
    setDumpStatus(window.CAStatusSummary.summarizeFiles(result.files || []));
    syncGuide();
    return;
  }
  if (currentPeriod) await openPeriod(currentPeriod.id);
}

function openRemoveDuplicatesModal() {
  const modal = document.getElementById("remove-duplicates-modal");
  const errorEl = document.getElementById("remove-duplicates-error");
  const confirmBtn = document.getElementById("remove-duplicates-confirm");
  if (!modal || !confirmBtn) return;
  // An empty period has nothing to collapse, and the button is hidden then.
  if (!currentPeriod || !lastFiles.length) return;
  if (periodBusy(currentPeriod.id)) {
    showError(
      dumpErrorEl,
      "This period is still being processed. Wait for it to finish, then remove the duplicates."
    );
    return;
  }
  showError(errorEl, "");
  confirmBtn.disabled = false;
  modal.classList.remove("hidden");
  confirmBtn.focus();
}

function closeRemoveDuplicatesModal() {
  const modal = document.getElementById("remove-duplicates-modal");
  const errorEl = document.getElementById("remove-duplicates-error");
  if (modal) modal.classList.add("hidden");
  if (errorEl) showError(errorEl, "");
  // Escape used to drop focus onto the page body; put it back on the control
  // that opened the dialog so the keyboard path stays continuous.
  if (removeDuplicatesBtn) removeDuplicatesBtn.focus();
}

async function confirmRemoveDuplicates() {
  const api = desktopApi();
  const modal = document.getElementById("remove-duplicates-modal");
  const errorEl = document.getElementById("remove-duplicates-error");
  const confirmBtn = document.getElementById("remove-duplicates-confirm");
  if (!currentPeriod || !modal || !confirmBtn) return;
  if (!api || !api.remove_duplicate_files) {
    showError(errorEl, "Update the app to remove duplicate files.");
    return;
  }
  const periodId = currentPeriod.id;
  showError(errorEl, "");
  confirmBtn.disabled = true;
  confirmBtn.textContent = "Removing…";
  let result;
  try {
    result = await guardExportWrite(() => api.remove_duplicate_files(periodId));
  } catch {
    result = { ok: false, error: "Could not remove the duplicate files. Nothing was changed." };
  }
  confirmBtn.disabled = false;
  confirmBtn.textContent = "Remove extra copies";
  if (result && result.cancelled) return;
  if (!result || !result.ok) {
    // Stay open and report the failure; never claim a removal that did not happen.
    showError(
      errorEl,
      (result && result.error) || "Could not remove the duplicate files. Nothing was changed."
    );
    return;
  }
  const removed = Number(result.removed) || 0;
  closeRemoveDuplicatesModal();
  // The pack and the reconciliation both counted the extra copies, so re-read
  // the whole period rather than patching the screen by hand.
  if (currentPeriod && currentPeriod.id === periodId) await openPeriod(periodId);
  // Nothing duplicated is an answer, not a failure: say so plainly.
  setDuplicateNote(
    removed
      ? `${removed} ${removed === 1 ? "extra copy was" : "extra copies were"} removed. ` +
        "The Excels were rebuilt from the files that remain."
      : "No duplicate documents in this period. Nothing was removed."
  );
}

let pendingClientDelete = null;

function closeDeleteClientModal() {
  const modal = document.getElementById("delete-client-modal");
  if (modal) modal.classList.add("hidden");
  pendingClientDelete = null;
}

async function deleteClientRow(client) {
  // Use the app's own dialog: the embedded browser's "This page says" confirm
  // looked like a different, unfinished product.
  const modal = document.getElementById("delete-client-modal");
  const titleEl = document.getElementById("delete-client-title");
  const copyEl = document.getElementById("delete-client-copy");
  const errorEl = document.getElementById("delete-client-error");
  const confirmBtn = document.getElementById("delete-client-confirm");
  if (!modal || !titleEl || !copyEl || !confirmBtn) return;
  pendingClientDelete = client;
  titleEl.textContent = `Delete ${client.name}?`;
  copyEl.textContent =
    "This removes the client and periods from the app and attempts to remove their current files. " +
    "Backups, logs, earlier output folders, synced copies and files shared elsewhere may remain.";
  showError(errorEl, "");
  confirmBtn.disabled = false;
  modal.classList.remove("hidden");
  confirmBtn.focus();
}

async function confirmClientDelete() {
  const client = pendingClientDelete;
  if (!client) return;
  const confirmBtn = document.getElementById("delete-client-confirm");
  const errorEl = document.getElementById("delete-client-error");
  if (confirmBtn) confirmBtn.disabled = true;
  showError(errorEl, "");
  let result;
  try {
    result = await window.pywebview.api.delete_client_desk(client.id);
  } catch (err) {
    result = { ok: false, error: "Could not delete this client." };
  }
  if (confirmBtn) confirmBtn.disabled = false;
  if (!result || !result.ok) {
    showError(errorEl, (result && result.error) || "Could not delete this client.");
    return;
  }
  closeDeleteClientModal();
  if (currentClient && currentClient.id === client.id) {
    currentClient = null;
    currentPeriod = null;
    showPane("clients");
    recordNav({ pane: "clients" });
  }
  renderClients(result.clients || []);
  syncGuide();
}

function openClientIdentityModal() {
  if (!currentClient || !clientIdentityModal) return;
  if (!clientIdentityNameEl || !clientIdentityGstinEl) return;
  clientIdentityNameEl.value = currentClient.name || "";
  clientIdentityGstinEl.value = currentClient.gstin || "";
  showError(clientIdentityErrorEl, "");
  clientIdentityModal.classList.remove("hidden");
  clientIdentityNameEl.focus();
  clientIdentityNameEl.select();
}

function closeClientIdentityModal() {
  if (clientIdentityModal) clientIdentityModal.classList.add("hidden");
  showError(clientIdentityErrorEl, "");
  // Escape used to drop focus onto the page body; put it back on the control
  // that opened the dialog so the keyboard path stays continuous.
  if (editClientIdentityBtn) editClientIdentityBtn.focus();
}

async function saveClientIdentity(event) {
  event.preventDefault();
  if (!currentClient) return;
  const api = desktopApi();
  if (!api || !api.update_client_identity) {
    showError(clientIdentityErrorEl, "Update the app to change a client's details.");
    return;
  }
  // The engine runs the create screen's own checks, so a name or GSTIN refused
  // here is refused there too, with the same wording.
  showError(clientIdentityErrorEl, "");
  const submitBtn = document.getElementById("client-identity-submit");
  if (submitBtn) submitBtn.disabled = true;
  let result;
  try {
    result = await api.update_client_identity(
      currentClient.id,
      clientIdentityNameEl.value,
      clientIdentityGstinEl.value
    );
  } catch {
    result = { ok: false, error: "Could not save this client. Nothing was changed." };
  }
  if (submitBtn) submitBtn.disabled = false;
  if (!result || !result.ok) {
    showError(
      clientIdentityErrorEl,
      (result && result.error) || "Could not save this client. Nothing was changed."
    );
    return;
  }
  const previousName = currentClient.name;
  currentClient = result.client;
  closeClientIdentityModal();
  // Rename in place: the header, the breadcrumb and the rail row follow without
  // reopening the client, so the periods below keep their scroll position.
  if (periodClientNameEl) periodClientNameEl.textContent = currentClient.name;
  if (dumpEyebrowEl && dumpEyebrowEl.textContent === previousName) {
    dumpEyebrowEl.textContent = currentClient.name;
  }
  renderClients(result.clients || []);
  updateDeskContext();
}

async function boot(prefetched) {
  bootMark("boot");
  let state;
  try {
    state = prefetched || (await window.pywebview.api.get_state());
  } catch (err) {
    // Without this, one failed bridge call left the window blank forever. The
    // old #login screen had no submit handler, so showing it stranded the user
    // on a form that could not log in; the auth gate is the live sign-in now.
    setAuthLocked(true);
    showError(
      authErrorEl,
      "CA Unpacker could not read this PC's library. Close the app and open it again. " +
        ((err && err.message) || ""),
    );
    return;
  }
  lastAppState = state;
  guideDismissed = Boolean(state.guide_dismissed);
  authState = state.auth || null;
  applyDevMode(state.license);
  await refreshAuthState();
  const isSignedIn = workspaceWasAllowed;
  if (!isSignedIn) {
    // Strict in-app auth: gate is shown by refreshAuthState.
    // Do not show folder/firm setup or desk until signed in.
    if (authGateEl && authGateEl.classList.contains("hidden")) {
      // No gate and no desk means the bridge never answered the auth read (an
      // older desktop build). Land on the gate with a reason instead of leaving
      // the first-paint shell up forever.
      setAuthLocked(true);
      showError(authErrorEl, "Update the app to sign in here.");
    }
    return;
  }
  if (state.firm && state.output_path) {
    showDesk(state);
    checkExportNotice();
    // Put the user back where they were before the app closed (update, crash
    // or a plain restart) instead of dropping them on the client list.
    const last = state.ui_last_nav;
    if (last && last.pane && last.pane !== "clients" && !restoredLastLocation) {
      restoredLastLocation = true;
      const reopen = () => {
        // If the person has already moved somewhere since the desk appeared,
        // leave them there rather than jumping a frame later.
        if (navHistory.length > 1) return;
        applyNavEntry(last).catch(() => {});
      };
      // After the first paint: a restored dashboard or reconciliation fetch
      // must not push the client list out of the frame already on screen.
      if (window.CABoot) window.CABoot.whenIdle(reopen, 600);
      else setTimeout(reopen, 0);
    }
  } else {
    showSetup(state);
  }
}

saveFirmBtn.addEventListener("click", async () => {
  showError(setupErrorEl, "");
  const out = document.getElementById("output-path").value;
  if (!out) {
    showError(setupErrorEl, "Choose a folder for the cleaned Excels first.");
    return;
  }
  const savedOut = await window.pywebview.api.set_output_folder(out);
  if (!savedOut.ok) {
    showError(setupErrorEl, savedOut.error);
    return;
  }
  const result = await window.pywebview.api.save_firm(firmNameEl.value);
  if (!result.ok) {
    showError(setupErrorEl, result.error);
    return;
  }
  showDesk({
    firm: result.firm,
    clients: result.clients,
    output_path: savedOut.output_path,
    path_warnings: savedOut.path_warnings || [],
    license: result.license,
    auth: lastAppState ? lastAppState.auth : null,
    profile_options: lastAppState ? lastAppState.profile_options : null,
  });
});

const supportDialog = document.getElementById("support-summary");
const supportReport = document.getElementById("support-report");
const supportCopy = document.getElementById("support-copy");
const supportClose = document.getElementById("support-close");
const supportDialogBox = window.CADeskUI.wireDialog(supportDialog, {
  initialFocus: supportReport,
});
let supportGeneration = 0;
document.getElementById("support-open")?.addEventListener("click", async () => {
  if (!supportDialogBox || supportDialogBox.isOpen()) return;
  const generation = ++supportGeneration;
  supportCopy.disabled = true;
  supportCopy.textContent = "Copy summary";
  supportReport.value = "Preparing summary…";
  supportDialogBox.open();
  try {
    const summary = await window.pywebview.api.support_summary();
    if (!supportDialogBox.isOpen() || generation !== supportGeneration) return;
    supportReport.value = JSON.stringify(summary, null, 2);
    supportCopy.disabled = false;
  } catch {
    if (supportDialogBox.isOpen() && generation === supportGeneration) {
      supportReport.value = "The summary is unavailable. Nothing was sent.";
    }
  }
});
supportClose?.addEventListener("click", () => supportDialogBox?.close());
supportCopy?.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(supportReport.value);
    supportCopy.textContent = "Copied";
  } catch {
    supportReport.focus();
    supportReport.select();
    supportCopy.textContent = "Selected - press Ctrl+C";
  }
});

window.CADefaultProfession.bindDefaultProfession(document, desktopApi, async () => {
  try {
    await refreshCurrentView();
  } catch {
    // The preference is already saved even if the pane could not refresh.
  }
});

window.CARecovery.bindRecovery(document, desktopApi);
const exportNotice = window.CAExportNotice
  ? window.CAExportNotice.bindExportNotice(document, desktopApi)
  : null;

function checkExportNotice() {
  if (exportNotice) exportNotice.check().catch(() => {});
}

document.getElementById("pick-output").addEventListener("click", chooseOutputFolder);
document.getElementById("change-output").addEventListener("click", async () => {
  const path = await chooseOutputFolder();
  if (path) setOutputLabel(path);
});

firmNameEl.addEventListener("keydown", (event) => {
  if (event.key === "Enter") saveFirmBtn.click();
});

addForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  showError(deskErrorEl, "");
  const profile = readProfile(
    clientProfessionEl,
    clientEntityEl,
    null,
    clientProfessionCustomEl
  );
  if (clientGstinEl.value.trim()) profile.gst_registered = true;
  const result = await window.pywebview.api.create_client(
    clientNameEl.value,
    clientGstinEl.value,
    profile
  );
  if (!result.ok) {
    showAddClientError(result.error);
    return;
  }
  renderClients(result.clients);
  addForm.reset();
  syncProfileCustomFields();
  setFieldInvalid(clientNameEl, false);
  setFieldInvalid(clientGstinEl, false);
  revealNewClient(result.client || (result.clients || []).slice(-1)[0]);
  clientNameEl.focus();
  syncGuide();
});

clientProfessionEl.addEventListener("change", syncProfileCustomFields);
profileProfessionEl.addEventListener("change", syncProfileCustomFields);

if (clientSearchEl) {
  clientSearchEl.addEventListener("input", () => {
    clientQuery = clientSearchEl.value || "";
    renderClientRows();
  });
  clientSearchEl.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.stopPropagation();
      clearClientSearch();
      return;
    }
    if (event.key !== "Enter") return;
    // Enter opens the only remaining match; with several matches it does
    // nothing so the user keeps narrowing the list.
    const view = window.CAClientsView;
    const matches = view
      ? view.filterClients(clientsCache, clientQuery)
      : clientsCache;
    if (matches.length === 1) {
      event.preventDefault();
      openClient(matches[0].id);
    }
  });
}
if (clientSearchClearEl) {
  clientSearchClearEl.addEventListener("click", clearClientSearch);
}

profileForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!currentClient) return;
  showError(profileErrorEl, "");
  const profile = readProfile(
    profileProfessionEl,
    profileEntityEl,
    profileGstEl,
    profileProfessionCustomEl
  );
  const result = await window.pywebview.api.update_client_profile(currentClient.id, profile);
  if (!result || !result.ok) {
    showError(profileErrorEl, (result && result.error) || "Could not save the profile.");
    return;
  }
  // The page updates from the save itself. When the bridge hands back the
  // saved client we paint that; when it does not (an older build, or a reply
  // without a profile), we paint the profile we just submitted — the old code
  // painted an empty client and silently fell back to "No profile set" until a
  // refresh.
  const responseClient = result.client || null;
  const responseHasProfile = Boolean(
    responseClient &&
      responseClient.profile &&
      typeof responseClient.profile === "object"
  );
  const formClient = responseHasProfile
    ? responseClient
    : Object.assign({}, responseClient || currentClient || {}, {
        profile: profile,
        profile_summary: "",
      });
  if (responseClient) currentClient = responseClient;
  fillProfileForm(formClient);
  if (Array.isArray(result.clients)) {
    renderClients(result.clients);
  } else if (responseClient) {
    // No fresh list came back: patch the row we already have so the rail does
    // not keep showing the old profile summary.
    clientsCache = clientsCache.map((client) =>
      Number(client.id) === Number(responseClient.id)
        ? Object.assign({}, client, responseClient)
        : client
    );
    renderClientRows();
  }
  if (profileNoteEl) {
    profileNoteEl.textContent =
      "Saved. Open a period and re-parse it to refresh its document checks and treatment notes.";
  }
});

periodForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!currentClient) return;
  showError(periodErrorEl, "");
  const result = await window.pywebview.api.create_period(
    currentClient.id,
    periodLabelEl.value
  );
  if (!result.ok) {
    showError(periodErrorEl, result.error);
    return;
  }
  renderPeriods(result.periods);
  lastPeriodCount = (result.periods || []).length;
  syncGuide();
});

document.getElementById("back-to-clients").addEventListener("click", async () => {
  const state = await window.pywebview.api.get_state();
  currentPeriod = null;
  showDesk(state);
});

document.getElementById("back-to-periods").addEventListener("click", () => {
  if (currentClient) openClient(currentClient.id);
});

const navBackBtn = document.getElementById("nav-back");
const navForwardBtn = document.getElementById("nav-forward");
const navRefreshBtn = document.getElementById("nav-refresh");
if (navBackBtn) navBackBtn.addEventListener("click", goNavBack);
if (navForwardBtn) navForwardBtn.addEventListener("click", goNavForward);
if (navRefreshBtn) navRefreshBtn.addEventListener("click", refreshCurrentView);

const navDocumentsBtn = document.getElementById("nav-documents");
const navDashboardBtn = document.getElementById("nav-dashboard");
const navReconBtn = document.getElementById("nav-recon");
const navReportsBtn = document.getElementById("nav-reports");
if (navDocumentsBtn) navDocumentsBtn.addEventListener("click", openDocumentWorkspace);
if (navDashboardBtn) navDashboardBtn.addEventListener("click", () => showDashboard());
if (navReconBtn) navReconBtn.addEventListener("click", () => showReconciliation());
if (navReportsBtn) navReportsBtn.addEventListener("click", () => showReports());

const dashboardRefreshBtn = document.getElementById("dashboard-refresh");
if (dashboardRefreshBtn) dashboardRefreshBtn.addEventListener("click", loadDashboard);
for (const id of ["quick-workspace", "dashboard-start", "recon-go-workspace", "reports-go-workspace"]) {
  const button = document.getElementById(id);
  if (button) button.addEventListener("click", openDocumentWorkspace);
}
const quickReconBtn = document.getElementById("quick-recon");
if (quickReconBtn) quickReconBtn.addEventListener("click", () => showReconciliation());
const quickReportsBtn = document.getElementById("quick-reports");
if (quickReportsBtn) quickReportsBtn.addEventListener("click", () => showReports());

if (reconPeriodEl) {
  reconPeriodEl.addEventListener("change", () => {
    selectedReconPeriodId = Number(reconPeriodEl.value) || null;
    lastReconPageResult = null;
    reconResultsEl.classList.add("hidden");
    reconMissingEl.classList.add("hidden");
    showError(reconPageErrorEl, "");
    recordNav({ pane: "recon", reconPeriodId: selectedReconPeriodId });
    renderReconWorkspaceForSelection(activeReconWorkflowId);
    const period = currentReconPeriod();
    const active = findReconWorkflow(period, activeReconWorkflowId);
    if (active && active.available) {
      runReconPage(active.id, { periodId: selectedReconPeriodId });
    } else if (active && !active.available) {
      showReconMissing(period, active);
    }
  });
}
const reconRefreshBtn = document.getElementById("recon-refresh");
if (reconRefreshBtn) {
  reconRefreshBtn.addEventListener("click", () =>
    loadReconciliationWorkspace({ keepSelection: true })
  );
}
if (reconPageFiltersEl) {
  reconPageFiltersEl.addEventListener("click", (event) => {
    const button = event.target.closest("[data-recon-page-filter]");
    if (!button) return;
    reconPageFilter = button.getAttribute("data-recon-page-filter") || "all";
    updateReconFilterButtons();
    renderReconPageRows();
  });
}
if (reconSearchEl) {
  reconSearchEl.addEventListener("input", () => {
    reconPageSearch = reconSearchEl.value || "";
    renderReconPageRows();
  });
}
if (reconDetailModal) {
  reconDetailModal.addEventListener("click", (event) => {
    if (event.target === reconDetailModal) closeReconDetail();
  });
}
const reconDetailCloseBtn = document.getElementById("recon-detail-close");
if (reconDetailCloseBtn) reconDetailCloseBtn.addEventListener("click", closeReconDetail);
const reportsRefreshBtn = document.getElementById("reports-refresh");
if (reportsRefreshBtn) reportsRefreshBtn.addEventListener("click", loadReports);
if (reportsClientFilterEl) {
  reportsClientFilterEl.addEventListener("change", applyReportFilters);
}
if (reportsTypeFilterEl) {
  reportsTypeFilterEl.addEventListener("change", applyReportFilters);
}
if (reportsClearFiltersEl) {
  reportsClearFiltersEl.addEventListener("click", () => {
    reportsFilters = { client: "", kind: "" };
    if (reportsClientFilterEl) reportsClientFilterEl.value = "";
    if (reportsTypeFilterEl) reportsTypeFilterEl.value = "";
    applyReportFilters();
    if (reportsClientFilterEl) reportsClientFilterEl.focus();
  });
}

document.getElementById("open-pack").addEventListener("click", async () => {
  if (!currentPeriod) return;
  const key = packOpenKey || (packHasBank ? "bank" : "");
  const result = await window.pywebview.api.open_bank_pack(currentPeriod.id, key);
  if (!result.ok) showError(dumpErrorEl, result.error);
});

document.getElementById("open-folder").addEventListener("click", async () => {
  if (!currentPeriod) return;
  const result = await window.pywebview.api.open_pack_folder(currentPeriod.id);
  if (!result.ok) showError(dumpErrorEl, result.error);
});

async function pickFilesForPeriod(periodId) {
  if (periodId == null || !viewingPeriod(periodId) || periodBusy(periodId)) return;
  const request = periodRequest;
  let picked;
  try {
    picked = await window.pywebview.api.pick_files();
  } catch {
    picked = null;
  }
  // The file dialog can outlive the view that requested it, including leaving
  // the period and reopening it. Never apply that selection to a newer view.
  if (request !== periodRequest || !viewingPeriod(periodId) || periodBusy(periodId)) return;
  if (!picked?.ok) {
    showError(dumpErrorEl, picked?.error || "Could not open the file picker. Try again.");
    return;
  }
  if (!picked.paths?.length) return;
  await startDump(picked.paths, periodId);
}

addFilesBtn.addEventListener("click", () => pickFilesForPeriod(currentPeriod?.id));

addFolderBtn.addEventListener("click", async () => {
  const periodId = currentPeriod?.id;
  const picked = await window.pywebview.api.pick_folder();
  if (!picked.ok) {
    showError(dumpErrorEl, picked.error);
    return;
  }
  if (!picked.paths.length) return;
  await startDump(picked.paths, periodId);
});

const dumpCancelBtn = document.getElementById("dump-cancel");
if (dumpCancelBtn) {
  dumpCancelBtn.addEventListener("click", async () => {
    const id = importJobs.get(currentPeriod?.id)?.id;
    if (!id) return;
    dumpCancelBtn.disabled = true;
    try {
      await window.pywebview.api.cancel_job(id);
    } catch (err) {
      // Polling will surface the final state either way.
    } finally {
      dumpCancelBtn.disabled = false;
    }
  });
}

document.addEventListener("dragover", (event) => {
  event.preventDefault();
});
document.addEventListener("drop", (event) => {
  event.preventDefault();
});

dropZone.addEventListener("dragover", (event) => {
  event.preventDefault();
  event.dataTransfer.dropEffect = "copy";
  dropZone.classList.add("over");
});
dropZone.addEventListener("dragleave", (event) => {
  if (!dropZone.contains(event.relatedTarget)) dropZone.classList.remove("over");
});
async function handleDumpDrop(event) {
  event.preventDefault();
  dropZone.classList.remove("over");
  const periodId = currentPeriod?.id;
  const paths = await pathsFromDropEvent(event);
  if (!viewingPeriod(periodId)) return;
  if (!paths.length) {
    showError(dumpErrorEl, "Drop files or a folder from File Explorer.");
    return;
  }
  await startDump(paths, periodId);
}

dropZone.addEventListener("drop", (event) => {
  event.stopPropagation();
  handleDumpDrop(event);
});
paneDump.addEventListener("dragover", (event) => {
  event.preventDefault();
  event.dataTransfer.dropEffect = "copy";
});
paneDump.addEventListener("drop", handleDumpDrop);

const wipeModal = document.getElementById("wipe-modal");
const wipeErrorEl = document.getElementById("wipe-error");

if (reconFiltersEl) {
  reconFiltersEl.addEventListener("click", (event) => {
    const btn = event.target.closest("[data-recon-filter]");
    if (!btn) return;
    reconFilter = btn.getAttribute("data-recon-filter") || "all";
    renderRecon(lastPack);
  });
}

if (reconTolSaveEl) {
  reconTolSaveEl.addEventListener("click", () => saveReconTolerances());
}
if (reconExportExceptionsEl) {
  reconExportExceptionsEl.addEventListener("click", () => exportReconFile("exceptions"));
}
if (reconExportSummaryEl) {
  reconExportSummaryEl.addEventListener("click", () => exportReconFile("summary"));
}

document.getElementById("guide-skip").addEventListener("click", dismissGuide);
const guideModalEl = document.getElementById("guide-modal");
const guideModalClose = document.getElementById("guide-modal-close");
const closeGuideModal = () => {
  guideModalEl.classList.add("hidden");
  syncGuide();
};
if (guideModalClose) guideModalClose.addEventListener("click", closeGuideModal);
if (guideModalEl) {
  guideModalEl.addEventListener("click", (event) => {
    if (event.target === guideModalEl) closeGuideModal();
  });
}
document.getElementById("guide-open").addEventListener("click", async () => {
  // Re-show the inline steps where they exist, and always open the checklist so
  // the link is never a dead click on Dashboard, Reconciliation or Reports.
  await reopenGuide();
  openGuideModal();
});

const authForm = document.getElementById("auth-form");
const authEmailEl = document.getElementById("auth-email");
const authPasswordEl = document.getElementById("auth-password");
const authSubmitBtn = document.getElementById("auth-submit");
const authModeToggle = document.getElementById("auth-mode-toggle");
const authForgotBtn = document.getElementById("auth-forgot");
const authLoginStepEl = document.getElementById("auth-login-step");
const authMfaStepEl = document.getElementById("auth-mfa-step");
const authMfaFormEl = document.getElementById("auth-mfa-form");
const authMfaCodeEl = document.getElementById("auth-mfa-code");
const authMfaSubmitEl = document.getElementById("auth-mfa-submit");
const authMfaBackEl = document.getElementById("auth-mfa-back");
const authMfaLedeEl = document.getElementById("auth-mfa-lede");
const authRememberEl = document.getElementById("auth-remember");
let authBusy = false;
let authMode = "login"; // "login" | "signup"

/** Swap the password step for the authenticator-code step. */
function showAuthMfaStep(email) {
  if (authLoginStepEl) authLoginStepEl.classList.add("hidden");
  if (authMfaStepEl) authMfaStepEl.classList.remove("hidden");
  const title = document.getElementById("auth-title");
  const lede = document.getElementById("auth-lede");
  if (title) title.textContent = "Enter your code";
  if (lede) {
    lede.textContent = email
      ? `Enter the 6-digit code from the authenticator app for ${email}.`
      : "Enter the 6-digit code from your authenticator app.";
  }
  if (authMfaLedeEl) authMfaLedeEl.hidden = true;
  showError(authErrorEl, "");
  showError(authNoticeEl, "");
  if (authMfaCodeEl) {
    authMfaCodeEl.value = "";
    authMfaCodeEl.focus();
  }
}

/** Go back to the password step without signing anyone in. */
function showAuthLoginStep() {
  if (authMfaStepEl) authMfaStepEl.classList.add("hidden");
  if (authLoginStepEl) authLoginStepEl.classList.remove("hidden");
  const title = document.getElementById("auth-title");
  const lede = document.getElementById("auth-lede");
  if (title) title.textContent = "Sign in to CA Unpacker";
  if (lede) lede.textContent = "Create an account or sign in to continue. All processing stays on this PC.";
  if (authMfaCodeEl) authMfaCodeEl.value = "";
  showError(authErrorEl, "");
  renderAuthMode();
  if (authPasswordEl) authPasswordEl.focus();
}

function renderAuthMode() {
  if (!authSubmitBtn) return;
  if (authMode === "signup") {
    authSubmitBtn.textContent = "Create account";
    if (authPasswordEl) authPasswordEl.setAttribute("autocomplete", "new-password");
    if (authModeToggle) authModeToggle.textContent = "Already have an account? Log in";
    const title = document.getElementById("auth-title");
    const lede = document.getElementById("auth-lede");
    if (title) title.textContent = "Create your account";
    if (lede) lede.textContent = "Sign up with email and password. Processing stays on this PC.";
  } else {
    authSubmitBtn.textContent = "Log in";
    if (authPasswordEl) authPasswordEl.setAttribute("autocomplete", "current-password");
    if (authModeToggle) authModeToggle.textContent = "Create account instead";
    const title = document.getElementById("auth-title");
    const lede = document.getElementById("auth-lede");
    if (title) title.textContent = "Sign in to CA Unpacker";
    if (lede) lede.textContent = "Create an account or sign in to continue. All processing stays on this PC.";
  }
}

function setAuthBusy(busy, label) {
  authBusy = Boolean(busy);
  if (!authSubmitBtn) return;
  authSubmitBtn.disabled = authBusy;
  if (authModeToggle) authModeToggle.disabled = authBusy;
  if (authForgotBtn) authForgotBtn.disabled = authBusy;
  if (authBusy) authSubmitBtn.textContent = label;
  else renderAuthMode();
}

function clearAuthPassword() {
  if (authPasswordEl) authPasswordEl.value = "";
}

if (authForm) {
  renderAuthMode();
  authForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (authBusy) return;
    showError(authErrorEl, "");
    showError(authNoticeEl, "");
    const api = desktopApi();
    const email = authEmailEl ? authEmailEl.value : "";
    const password = authPasswordEl ? authPasswordEl.value : "";
    if (!api) {
      showError(authErrorEl, "Update the app to sign in here.");
      return;
    }
    const isSignup = authMode === "signup";
    const fn = isSignup ? api.signup_with_password : api.login_with_password;
    if (!fn) {
      showError(authErrorEl, "Update the app to continue.");
      return;
    }
    setAuthBusy(true, isSignup ? "Creating account…" : "Signing in…");
    let result;
    try {
      // "Keep me signed in" unticked must genuinely stop the token being
      // written to disk, so the choice travels with the sign-in call.
      result = isSignup
        ? await fn(email, password)
        : await fn(email, password, !authRememberEl || authRememberEl.checked);
    } catch {
      result = { ok: false, error: "Could not reach the service. Try again." };
    }
    clearAuthPassword();
    setAuthBusy(false);
    if (!result || !result.ok) {
      showError(authErrorEl, (result && result.error) || "Failed.");
      return;
    }
    if (result.confirmation_required) {
      showError(authNoticeEl, "Account created. Check your email to confirm, then log in.");
      // switch to login mode after signup that needs confirmation
      authMode = "login";
      renderAuthMode();
      return;
    }
    // A second factor is enrolled, so the password alone does not sign in.
    if (result.mfa_required) {
      showAuthMfaStep(result.email || email);
      return;
    }
    await ensurePostAuth();
  });
}

if (authMfaFormEl) {
  authMfaFormEl.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (authBusy) return;
    showError(authErrorEl, "");
    const api = desktopApi();
    if (!api || !api.auth_mfa_verify) {
      showError(authErrorEl, "Update the app to use an authenticator app.");
      return;
    }
    const code = authMfaCodeEl ? authMfaCodeEl.value.trim() : "";
    if (!/^\d{6}$/.test(code)) {
      showError(authErrorEl, "Enter the 6-digit code from your authenticator app.");
      if (authMfaCodeEl) authMfaCodeEl.focus();
      return;
    }
    if (authMfaSubmitEl) {
      authMfaSubmitEl.disabled = true;
      authMfaSubmitEl.textContent = "Checking code…";
    }
    setAuthBusy(true, "Checking code…");
    let result;
    try {
      result = await api.auth_mfa_verify(code);
    } catch {
      result = { ok: false, error: "Could not reach the service. Try again." };
    }
    setAuthBusy(false);
    if (authMfaSubmitEl) {
      authMfaSubmitEl.disabled = false;
      authMfaSubmitEl.textContent = "Verify and continue";
    }
    if (!result || !result.ok) {
      showError(authErrorEl, (result && result.error) || "That code was not accepted.");
      if (authMfaCodeEl) {
        authMfaCodeEl.value = "";
        authMfaCodeEl.focus();
      }
      return;
    }
    await ensurePostAuth();
  });
}

if (authMfaBackEl) {
  authMfaBackEl.addEventListener("click", () => {
    if (authBusy) return;
    showAuthLoginStep();
  });
}

if (authModeToggle) {
  authModeToggle.addEventListener("click", () => {
    if (authBusy) return;
    showError(authErrorEl, "");
    showError(authNoticeEl, "");
    authMode = (authMode === "login") ? "signup" : "login";
    renderAuthMode();
    if (authPasswordEl) authPasswordEl.focus();
  });
}

if (authForgotBtn) {
  authForgotBtn.addEventListener("click", async () => {
    if (authBusy) return;
    showError(authErrorEl, "");
    showError(authNoticeEl, "");
    const api = desktopApi();
    if (!api || !api.request_password_reset) {
      showError(authErrorEl, "Update the app to reset your password here.");
      return;
    }
    const email = authEmailEl ? authEmailEl.value.trim() : "";
    if (!email) {
      showError(authErrorEl, "Enter your email address first.");
      return;
    }
    setAuthBusy(true);
    try {
      const result = await api.request_password_reset(email);
      if (!result?.ok) {
        showError(authErrorEl, result?.error || "Could not request a reset. Try again.");
        return;
      }
      // A successful request does not disclose whether the address exists.
      showError(authNoticeEl, "If that email has an account, a reset link is on its way.");
    } catch {
      showError(authErrorEl, "Could not request a reset. Try again.");
    } finally {
      setAuthBusy(false);
    }
  });
}
function positionProfilePanel() {
  if (!profilePanelEl || !profileButtonEl) return;
  // The rail scrolls and clips horizontally, so the docket is fixed beside it.
  const anchor = profileButtonEl.getBoundingClientRect();
  const rail = profileButtonEl.closest(".rail");
  const railRight = rail ? rail.getBoundingClientRect().right : anchor.right;
  const box = window.CADeskUI.profilePanelBox({
    railRight: railRight,
    anchorBottom: anchor.bottom,
    panelWidth: profilePanelEl.offsetWidth || 260,
    viewportWidth: window.innerWidth,
    viewportHeight: window.innerHeight,
  });
  profilePanelEl.style.left = `${box.left}px`;
  profilePanelEl.style.bottom = `${box.bottom}px`;
  // Never taller than the window: the header, email and plan stay reachable and
  // the panel scrolls inside itself instead of losing its top off-screen.
  profilePanelEl.style.maxHeight = `${box.maxHeight}px`;
}

if (profileButtonEl && profilePanelEl) {
  profileButtonEl.addEventListener("click", (event) => {
    event.stopPropagation();
    const open = profilePanelEl.hidden;
    profilePanelEl.hidden = !open;
    profileButtonEl.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) {
      positionProfilePanel();
      refreshUpdateState(true);
      refreshTwoFactorStatus();
    }
  });
  document.addEventListener("click", (event) => {
    if (profilePanelEl.hidden) return;
    if (!quotaBannerEl.contains(event.target)) closeProfilePanel();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !profilePanelEl.hidden) {
      closeProfilePanel();
      profileButtonEl.focus();
    }
  });
  window.addEventListener("resize", () => {
    if (!profilePanelEl.hidden) positionProfilePanel();
  });
}

// --- two-factor authentication ------------------------------------------------
const twoFactorStatusEl = document.getElementById("twofactor-status");
const twoFactorManageEl = document.getElementById("twofactor-manage");
const twoFactorModalEl = document.getElementById("twofactor-modal");
const twoFactorBodyEl = document.getElementById("twofactor-body");
const twoFactorErrorEl = document.getElementById("twofactor-error");
const twoFactorConfirmEl = document.getElementById("twofactor-confirm");
const twoFactorCloseEl = document.getElementById("twofactor-close");
const twoFactorTitleEl = document.getElementById("twofactor-title");
let pendingFactorId = "";

function twoFactorStatusText(status) {
  if (!status || !status.ok) return "Could not check two-factor right now.";
  if (!status.enabled) {
    return "Not set up. Add an authenticator app for a second step at sign-in.";
  }
  const names = (status.factors || [])
    .filter((factor) => factor.verified)
    .map((factor) => factor.name || "Authenticator app");
  return `On — ${names.join(", ")}. A code is asked for at every sign-in.`;
}

async function refreshTwoFactorStatus() {
  const api = desktopApi();
  if (!twoFactorStatusEl || !api || !api.auth_mfa_status) return null;
  let status = null;
  try {
    status = await api.auth_mfa_status();
  } catch {
    status = null;
  }
  twoFactorStatusEl.textContent = twoFactorStatusText(status);
  if (twoFactorManageEl) {
    twoFactorManageEl.textContent =
      status && status.enabled ? "Manage authenticator app" : "Set up an authenticator app";
  }
  return status;
}

function closeTwoFactorModal() {
  if (!twoFactorModalEl) return;
  twoFactorModalEl.classList.add("hidden");
  pendingFactorId = "";
  if (twoFactorConfirmEl) twoFactorConfirmEl.classList.add("hidden");
  showError(twoFactorErrorEl, "");
}

function twoFactorLine(text, className) {
  const p = document.createElement("p");
  if (className) p.className = className;
  p.textContent = text;
  return p;
}

/** Turn an inline SVG into a data URI an <img> will actually load. */
function svgToDataUri(svg) {
  const bytes = new TextEncoder().encode(svg);
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return `data:image/svg+xml;base64,${btoa(binary)}`;
}

/**
 * The auth server hands back the QR as an *unencoded* `data:image/svg+xml;utf-8,`
 * URI, which browsers refuse to load in an <img>, so it rendered as broken alt
 * text. Normalise every shape it might arrive in.
 */
function twoFactorQrSource(raw) {
  const value = String(raw || "").trim();
  if (!value) return "";
  if (value.startsWith("data:image/svg+xml")) {
    const comma = value.indexOf(",");
    if (comma === -1) return value;
    const head = value.slice(0, comma);
    if (head.includes("base64")) return value;
    let svg = value.slice(comma + 1);
    try {
      svg = decodeURIComponent(svg);
    } catch {
      /* leave it as it came */
    }
    return svgToDataUri(svg);
  }
  if (value.startsWith("<")) return svgToDataUri(value);
  return value;
}

async function startTwoFactorEnrolment() {
  const api = desktopApi();
  if (!api || !api.auth_mfa_enroll) {
    showError(twoFactorErrorEl, "Update the app to set up an authenticator app.");
    return;
  }
  if (twoFactorTitleEl) twoFactorTitleEl.textContent = "Add an authenticator app";
  twoFactorBodyEl.innerHTML = "";
  twoFactorConfirmEl && twoFactorConfirmEl.classList.add("hidden");
  twoFactorBodyEl.append(
    twoFactorLine(
      "Scan this in Google Authenticator, Authy, Microsoft Authenticator or 1Password, then enter the 6-digit code it shows.",
      "lede"
    )
  );
  let started = null;
  try {
    started = await api.auth_mfa_enroll("Authenticator app");
  } catch {
    started = { ok: false, error: "Could not start two-factor setup. Try again." };
  }
  if (!started || !started.ok) {
    showError(twoFactorErrorEl, (started && started.error) || "Could not start two-factor setup.");
    return;
  }
  pendingFactorId = started.factor_id;
  if (started.qr_code) {
    // Straight from the auth server; normalised so an <img> can actually load it.
    const img = document.createElement("img");
    img.className = "twofactor-qr";
    img.alt = "QR code for your authenticator app";
    img.src = twoFactorQrSource(started.qr_code);
    img.addEventListener("error", () => {
      // Never leave a broken image on screen: point at the key instead.
      img.remove();
      twoFactorBodyEl.insertBefore(
        twoFactorLine("The QR picture could not be drawn here. Use the key below instead.", "mute-note"),
        twoFactorBodyEl.firstChild.nextSibling
      );
    });
    twoFactorBodyEl.append(img);
  }
  if (started.secret) {
    twoFactorBodyEl.append(twoFactorLine("Or type this key by hand:", "mute-note"));
    twoFactorBodyEl.append(twoFactorLine(started.secret, "twofactor-secret"));
  }
  const label = document.createElement("label");
  label.setAttribute("for", "twofactor-code");
  label.textContent = "Code from the app";
  const input = document.createElement("input");
  input.id = "twofactor-code";
  input.type = "text";
  input.inputMode = "numeric";
  input.maxLength = 6;
  input.autocomplete = "one-time-code";
  input.placeholder = "123456";
  input.className = "ui-input";
  twoFactorBodyEl.append(label, input);
  if (twoFactorConfirmEl) twoFactorConfirmEl.classList.remove("hidden");
  input.focus();
}

async function openTwoFactorModal() {
  if (!twoFactorModalEl) return;
  showError(twoFactorErrorEl, "");
  twoFactorBodyEl.innerHTML = "";
  if (twoFactorConfirmEl) twoFactorConfirmEl.classList.add("hidden");
  twoFactorModalEl.classList.remove("hidden");
  const status = await refreshTwoFactorStatus();
  const factors = (status && status.factors) || [];
  if (!factors.length) {
    await startTwoFactorEnrolment();
    return;
  }
  if (twoFactorTitleEl) twoFactorTitleEl.textContent = "Your authenticator app";
  for (const factor of factors) {
    const row = document.createElement("div");
    row.className = "drop-actions";
    // An enrolment that was started and never confirmed is listed too, so it
    // can be cleared instead of silently piling up another factor each attempt.
    row.append(
      twoFactorLine(
        factor.verified
          ? factor.name || "Authenticator app"
          : `${factor.name || "Authenticator app"} — started but never confirmed`,
        "lede"
      )
    );
    const off = document.createElement("button");
    off.type = "button";
    off.className = "danger";
    off.textContent = "Turn off";
    off.addEventListener("click", () => disableTwoFactor(factor.id));
    row.append(off);
    twoFactorBodyEl.append(row);
  }
  if (!status || !status.enabled) {
    const again = document.createElement("button");
    again.type = "button";
    again.className = "ui-btn ui-btn-primary";
    again.textContent = "Set up an authenticator app";
    again.addEventListener("click", () => startTwoFactorEnrolment());
    twoFactorBodyEl.append(again);
  }
  if (status && status.recovery_note) {
    twoFactorBodyEl.append(twoFactorLine(status.recovery_note, "mute-note"));
  }
}

async function confirmTwoFactor() {
  const api = desktopApi();
  const input = document.getElementById("twofactor-code");
  const code = input ? input.value.trim() : "";
  if (!/^\d{6}$/.test(code)) {
    showError(twoFactorErrorEl, "Enter the 6-digit code the app shows.");
    if (input) input.focus();
    return;
  }
  if (!api || !api.auth_mfa_enroll_confirm) return;
  if (twoFactorConfirmEl) twoFactorConfirmEl.disabled = true;
  let result = null;
  try {
    result = await api.auth_mfa_enroll_confirm(pendingFactorId, code);
  } catch {
    result = { ok: false, error: "Could not confirm the code. Try again." };
  }
  if (twoFactorConfirmEl) twoFactorConfirmEl.disabled = false;
  if (!result || !result.ok) {
    showError(twoFactorErrorEl, (result && result.error) || "That code was not accepted.");
    if (input) {
      input.value = "";
      input.focus();
    }
    return;
  }
  closeTwoFactorModal();
  await refreshTwoFactorStatus();
}

async function disableTwoFactor(factorId) {
  const api = desktopApi();
  if (!api || !api.auth_mfa_disable) return;
  let result = null;
  try {
    result = await api.auth_mfa_disable(factorId);
  } catch {
    result = { ok: false, error: "Could not turn off two-factor. Try again." };
  }
  if (!result || !result.ok) {
    showError(twoFactorErrorEl, (result && result.error) || "Could not turn off two-factor.");
    return;
  }
  closeTwoFactorModal();
  await refreshTwoFactorStatus();
}

if (twoFactorManageEl) {
  twoFactorManageEl.addEventListener("click", (event) => {
    event.stopPropagation();
    openTwoFactorModal();
  });
}
if (twoFactorConfirmEl) twoFactorConfirmEl.addEventListener("click", confirmTwoFactor);
if (twoFactorCloseEl) twoFactorCloseEl.addEventListener("click", closeTwoFactorModal);

const authLogoutBtn = document.getElementById("auth-logout");
const authAccountBtn = document.getElementById("auth-account");if (authAccountBtn) {
  authAccountBtn.addEventListener("click", async () => {
    const api = desktopApi();
    if (!api || !api.open_account) return;
    await api.open_account();
  });
}
if (authLogoutBtn) {
  authLogoutBtn.addEventListener("click", async () => {
    const api = desktopApi();
    if (!api || !api.logout) return;
    clearUpdateTimers();
    updateState = null;
    updateLaterDismissed = false;
    renderUpdateCard(null);
    closeProfilePanel();
    await api.logout();
    await ensurePostAuth();
  });
}

if (updateCheckBtn) {
  updateCheckBtn.addEventListener("click", () => {
    refreshUpdateState(true);
  });
}
if (updateRetryBtn) {
  updateRetryBtn.addEventListener("click", () => {
    refreshUpdateState(true);
  });
}
if (updateDownloadBtn) {
  updateDownloadBtn.addEventListener("click", () => {
    runUpdateAction("download_update");
  });
}
if (updateCancelBtn) {
  updateCancelBtn.addEventListener("click", () => {
    runUpdateAction("cancel_update_download");
  });
}
if (updateInstallBtn) {
  updateInstallBtn.addEventListener("click", () => {
    installUpdate();
  });
}
if (updateLaterBtn) {
  updateLaterBtn.addEventListener("click", dismissUpdateCard);
}
if (updatePopupInstallBtn) {
  updatePopupInstallBtn.addEventListener("click", () => {
    if (!updateState || updateState.status !== "ready") {
      updateAutoInstallVersion = updateState?.version || "";
      runUpdateAction("download_update");
      return;
    }
    installUpdateWithConfirm(false);
  });
}
if (updatePopupLaterBtn) {
  updatePopupLaterBtn.addEventListener("click", () => {
    updateLaterDismissed = true;
    updatePopupDismissedVersion =
      (updateState && updateState.version) || "";
    renderUpdateCard(updateState);
  });
}

document.getElementById("license-open").addEventListener("click", () => {
  showError(document.getElementById("license-error"), "");
  document.getElementById("license-modal").classList.remove("hidden");
});
document.getElementById("license-cancel").addEventListener("click", () => {
  document.getElementById("license-modal").classList.add("hidden");
});
document.getElementById("license-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const errorEl = document.getElementById("license-error");
  showError(errorEl, "");
  const result = await window.pywebview.api.activate_license(
    document.getElementById("license-key").value
  );
  if (!result.ok) {
    showError(errorEl, result.error);
    return;
  }
  renderLicense(result.license);
  document.getElementById("license-modal").classList.add("hidden");
});

document.getElementById("wipe-open").addEventListener("click", () => {
  showError(wipeErrorEl, "");
  wipeModal.classList.remove("hidden");
});

document.getElementById("wipe-cancel").addEventListener("click", () => {
  wipeModal.classList.add("hidden");
});

function resetWorkspaceState() {
  for (const { timer } of importJobs.values()) clearInterval(timer);
  importJobs.clear();
  pendingImports.clear();
  periodRequest += 1;
  currentClient = null;
  currentPeriod = null;
  renderInterruptedImport(null, false);
  kindOptions = [];
  lastFiles = [];
  lastPreviewFiles = [];
  lastPack = null;
  packVisible = false;
  packHasBank = false;
  packOpenKey = "";
  reconFilter = "all";
  unlockFile = null;
  cropSource = null;
  lastPeriodCount = 0;
  lastGuideHighlight = null;
  previewFile = null;
  previewPage = 1;
  previewPassword = "";
  previewSheet = "";
  navHistory = [];
  navIndex = -1;
  clientQuery = "";
  clientsCache = [];
  reportsFilters = { client: "", kind: "" };
  if (clientSearchEl) clientSearchEl.value = "";
  closeCropModal();
  closeFilePreview();
  closeUnlockModal();
  closeProfilePanel();
  addForm.reset();
  syncProfileCustomFields();
  periodForm.reset();
  profileForm.reset();
}

const wipeConfirm = document.getElementById("wipe-confirm");
wipeConfirm.addEventListener("click", async () => {
  showError(wipeErrorEl, "");
  wipeConfirm.disabled = true;
  try {
    const result = await window.pywebview.api.wipe_and_reset();
    if (!result.ok) {
      showError(wipeErrorEl, result.error);
      return;
    }
    wipeModal.classList.add("hidden");
    resetWorkspaceState();
    await boot(result);
  } catch {
    showError(wipeErrorEl, "Could not confirm the reset. Reopen the app to check what remains.");
  } finally {
    wipeConfirm.disabled = false;
  }
});

if (removeFileModal) {
  removeFileModal.addEventListener("click", (event) => {
    if (event.target === removeFileModal) closeRemoveFileModal();
  });
}
document.getElementById("remove-file-cancel").addEventListener("click", closeRemoveFileModal);
removeFileConfirmBtn.addEventListener("click", confirmRemoveFile);

const removeDuplicatesModal = document.getElementById("remove-duplicates-modal");
const removeDuplicatesConfirmBtn = document.getElementById("remove-duplicates-confirm");
const removeDuplicatesCancelBtn = document.getElementById("remove-duplicates-cancel");
if (removeDuplicatesBtn) removeDuplicatesBtn.addEventListener("click", openRemoveDuplicatesModal);
if (removeDuplicatesModal) {
  removeDuplicatesModal.addEventListener("click", (event) => {
    if (event.target === removeDuplicatesModal) closeRemoveDuplicatesModal();
  });
}
if (removeDuplicatesConfirmBtn) {
  removeDuplicatesConfirmBtn.addEventListener("click", confirmRemoveDuplicates);
}
if (removeDuplicatesCancelBtn) {
  removeDuplicatesCancelBtn.addEventListener("click", closeRemoveDuplicatesModal);
}

if (editClientIdentityBtn) {
  editClientIdentityBtn.addEventListener("click", openClientIdentityModal);
}
if (clientIdentityForm) {
  clientIdentityForm.addEventListener("submit", saveClientIdentity);
}
const clientIdentityCancelBtn = document.getElementById("client-identity-cancel");
if (clientIdentityCancelBtn) {
  clientIdentityCancelBtn.addEventListener("click", closeClientIdentityModal);
}
if (clientIdentityModal) {
  clientIdentityModal.addEventListener("click", (event) => {
    if (event.target === clientIdentityModal) closeClientIdentityModal();
  });
}

const deleteClientConfirmBtn = document.getElementById("delete-client-confirm");
const deleteClientCancelBtn = document.getElementById("delete-client-cancel");
if (deleteClientConfirmBtn) deleteClientConfirmBtn.addEventListener("click", confirmClientDelete);
if (deleteClientCancelBtn) deleteClientCancelBtn.addEventListener("click", closeDeleteClientModal);

const deletePeriodConfirmBtn = document.getElementById("delete-period-confirm");
const deletePeriodCancelBtn = document.getElementById("delete-period-cancel");
if (deletePeriodConfirmBtn) deletePeriodConfirmBtn.addEventListener("click", confirmPeriodDelete);
if (deletePeriodCancelBtn) deletePeriodCancelBtn.addEventListener("click", closePeriodDeleteModal);

if (cropModal) {
  cropModal.addEventListener("click", (event) => {
    if (event.target === cropModal) closeCropModal();
  });
}
const cropCloseBtn = document.getElementById("crop-close");
if (cropCloseBtn) cropCloseBtn.addEventListener("click", closeCropModal);

const cropCopyBtn = document.getElementById("crop-copy");
if (cropCopyBtn) {
  cropCopyBtn.addEventListener("click", async () => {
    if (!cropSource) return;
    const { file, page, bbox } = cropSource;
    const citation = `${file.filename || "source"}#p${page}${bbox ? `@${bbox}` : ""}`;
    await copyCitationText(citation, cropCopyBtn);
  });
}

const cropOpenPageBtn = document.getElementById("crop-open-page");
if (cropOpenPageBtn) {
  cropOpenPageBtn.addEventListener("click", () => {
    if (!cropSource) return;
    const { file, page } = cropSource;
    closeCropModal();
    openFilePreview(file, page);
  });
}

const previewCloseBtn = document.getElementById("preview-close");
if (previewCloseBtn) previewCloseBtn.addEventListener("click", closeFilePreview);

const previewExternalBtn = document.getElementById("preview-external");
if (previewExternalBtn) {
  previewExternalBtn.addEventListener("click", () => openSourceFile(previewFile));
}

if (unlockModal) {
  unlockModal.addEventListener("click", (event) => {
    if (event.target === unlockModal) closeUnlockModal();
  });
}
const unlockForm = document.getElementById("unlock-form");
if (unlockForm) unlockForm.addEventListener("submit", submitUnlock);
const unlockCancelBtn = document.getElementById("unlock-cancel");
if (unlockCancelBtn) unlockCancelBtn.addEventListener("click", closeUnlockModal);

if (reviewListEl) reviewListEl.addEventListener("keydown", onReviewListKeydown);

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    if (removeFileModal && !removeFileModal.classList.contains("hidden")) {
      closeRemoveFileModal();
      return;
    }
    if (removeDuplicatesModal && !removeDuplicatesModal.classList.contains("hidden")) {
      closeRemoveDuplicatesModal();
      return;
    }
    if (clientIdentityModal && !clientIdentityModal.classList.contains("hidden")) {
      closeClientIdentityModal();
      return;
    }
    if (cropModal && !cropModal.classList.contains("hidden")) {
      closeCropModal();
      return;
    }
    if (unlockModal && !unlockModal.classList.contains("hidden")) {
      closeUnlockModal();
      return;
    }
    if (reconDetailModal && !reconDetailModal.classList.contains("hidden")) {
      closeReconDetail();
      return;
    }
    if (previewPaneEl && !previewPaneEl.classList.contains("hidden")) {
      if (previewReviewFileId !== null && reviewKeyBlocked(event)) return;
      closeFilePreview();
    }
    return;
  }
  if (event.defaultPrevented || event.isComposing || document.querySelector("dialog[open], .modal:not(.hidden):not([hidden])") || isTypingTarget(event.target)) return;
  if (
    previewPaneEl &&
    !previewPaneEl.classList.contains("hidden") &&
    !event.altKey &&
    previewPageCount > 1 &&
    (event.key === "ArrowLeft" || event.key === "ArrowRight")
  ) {
    event.preventDefault();
    if (event.key === "ArrowLeft" && previewPage > 1) {
      previewPage -= 1;
      loadFilePreview();
    } else if (event.key === "ArrowRight" && previewPage < previewPageCount) {
      previewPage += 1;
      loadFilePreview();
    }
    return;
  }
  if (!deskIsVisible()) return;
  if (event.altKey && event.key === "ArrowLeft") {
    event.preventDefault();
    goNavBack();
    return;
  }
  if (event.altKey && event.key === "ArrowRight") {
    event.preventDefault();
    goNavForward();
    return;
  }
  if (event.key === "F5" || ((event.ctrlKey || event.metaKey) && (event.key === "r" || event.key === "R"))) {
    event.preventDefault();
    refreshCurrentView();
  }
});

// Background threads never touch this page directly: calling into the window
// from a worker thread raised a Windows COM fault (0x8001010d) and killed the
// app. They queue work in Python instead, and this pump runs it here.
let uiEventPumpStarted = false;

async function applyUiEvent(event) {
  if (!event || !event.type) return;
  if (event.type === "auth_refresh") {
    try {
      if (typeof ensurePostAuth === "function") {
        await ensurePostAuth();
      } else if (typeof refreshAuthState === "function") {
        await refreshAuthState();
      }
    } catch (err) {
      // The sign-in screen still works; a failed refresh must not break boot.
    }
    return;
  }
  if (event.type === "auth_error") {
    const el = document.getElementById("auth-error");
    if (el && typeof showError === "function") {
      showError(el, String(event.message || ""));
    }
  }
}

function startUiEventPump() {
  if (uiEventPumpStarted) return;
  const api = window.pywebview && window.pywebview.api;
  if (!api || typeof api.drain_ui_events !== "function") return;
  uiEventPumpStarted = true;
  setInterval(async () => {
    try {
      const events = await api.drain_ui_events();
      for (const event of events || []) await applyUiEvent(event);
    } catch (err) {
      // Never let the pump itself surface an error to the user.
    }
  }, 800);
}

window.addEventListener("pywebviewready", () => {
  // Boot used to receive the event object as its "prefetched" state, so it fell
  // through to the setup screen and raced the auth refresh for the desk.
  boot().catch((err) => {
    // A throw before any screen was chosen would leave the first-paint shell up
    // forever. Land on the sign-in gate with the reason instead.
    setAuthLocked(true);
    showError(
      authErrorEl,
      "CA Unpacker could not open the desk. Close the app and open it again. " +
        ((err && err.message) || ""),
    );
  });
  startUiEventPump();
});
