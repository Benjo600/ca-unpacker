/* Offline, read-only terminology. No engine bridge or network calls. */
(function () {
  "use strict";

  const TERMS = [
    ["Import & review", "Import", "Bring files into a workspace for review.", "intake add files"],
    ["Import & review", "OCR", "Optical character recognition reads text in a scan or photo. Check unclear figures against the original.", "scanned PDF image"],
    ["Import & review", "Extracted value", "A date, amount, or other detail read from a file.", "field parsed"],
    ["Import & review", "Source preview", "The original file shown alongside what the app extracted.", "evidence document preview"],
    ["Import & review", "Needs review", "A result to double-check against the records before you rely on it.", "flag uncertain warning"],
    ["Import & review", "Unreadable", "The file couldn’t be read reliably. Check the original or get a clearer copy.", "low confidence scan"],
    ["Match & export", "Reconciliation", "Compare two sets of records to see what agrees and what needs a closer look.", "reconcile matching"],
    ["Match & export", "Bank reconciliation", "Compare bank statement entries with the records in your books.", "table matching bank statement ledger"],
    ["Match & export", "GSTIN", "The identification number assigned to a registered taxpayer under GST.", "taxpayer goods and services tax number"],
    ["Match & export", "GSTR-2B", "A statement from the GST portal. Compare its reported input tax credit details with your purchase records.", "2B ITC input tax credit"],
    ["Match & export", "Unmatched entry", "A record with no matching entry found in the other set. That alone doesn’t mean it’s missing or wrong.", "no match reconciliation"],
    ["Match & export", "Export", "Save reviewed results to a file, such as an Excel workbook.", "output workbook spreadsheet"],
    ["Plan usage", "Monthly allowance", "The number of files included in your plan for the billing period.", "quota billing limit"],
    ["Plan usage", "Counted files", "Files recorded against your plan. That can differ from the number of files this PC has processed.", "meter usage"],
    ["Plan usage", "Awaiting sync", "Usage from this PC that hasn’t been confirmed in your account total yet.", "offline pending"],
    ["Plan usage", "Local processing", "Reading files on this PC rather than sending the documents elsewhere for extraction. Account sync is separate.", "on device privacy"],
  ].map(([group, term, definition, aliases]) => Object.freeze({ group, term, definition, aliases }));
  Object.freeze(TERMS);
  const normalize = value => String(value ?? "").toLowerCase().normalize("NFKD")
    .replace(/\p{M}/gu, "").replace(/[^a-z0-9]/g, "");
  const index = TERMS.map(term => ({
    term, haystack: [term.group, term.term, term.definition, term.aliases].map(normalize).join(" "),
  }));

  function searchTerms(query) {
    const tokens = String(query ?? "").trim().split(/\s+/).map(normalize).filter(Boolean);
    return index.filter(({haystack}) => tokens.every(token => haystack.includes(token))).map(({term}) => term);
  }

  if (typeof module === "object" && module.exports) {
    module.exports = { TERMS, searchTerms };
  }
  if (typeof document === "undefined") return;

  const dialog = document.getElementById("glossary-dialog");
  const launcher = document.getElementById("glossary-launcher");
  const search = document.getElementById("glossary-search");
  const clear = document.getElementById("glossary-clear");
  const close = document.getElementById("glossary-close");
  const result = document.getElementById("glossary-results");
  const count = document.getElementById("glossary-count");
  if (!(dialog && launcher && search && clear && close && result && count)) return;

  function el(tag, text) {
    const element = document.createElement(tag);
    if (text !== undefined) element.textContent = text;
    return element;
  }

  function render() {
    const terms = searchTerms(search.value);
    const byGroup = new Map();
    const content = document.createDocumentFragment();
    for (const {group, term, definition} of terms) {
      if (!byGroup.has(group)) {
        const section = el("section");
        section.append(el("h2", group));
        const list = el("dl");
        section.append(list);
        byGroup.set(group, list);
        content.append(section);
      }
      const line = el("div");
      line.append(el("dt", term), el("dd", definition));
      byGroup.get(group).append(line);
    }
    if (!terms.length) content.append(el("p", "No matching terms. Try a shorter search or clear the filter."));
    result.replaceChildren(content);
    count.textContent = terms.length === 1 ? "1 term" : `${terms.length} terms`;
    clear.hidden = search.value.length === 0;
  }

  launcher.addEventListener("click", () => {
    if (dialog.open) return;
    search.value = "";
    render();
    dialog.showModal();
    search.focus();
  });
  close.addEventListener("click", () => dialog.close());
  // Keep the desk's preview and navigation shortcuts from acting behind help.
  dialog.addEventListener("keydown", event => {
    event.stopPropagation();
    if (event.key === "Escape" && !event.isComposing) {
      event.preventDefault();
      dialog.close();
    }
  });
  dialog.addEventListener("close", () => {
    if (launcher.isConnected && launcher.getClientRects().length) launcher.focus();
  });
  search.addEventListener("input", render);
  clear.addEventListener("click", () => {
    search.value = "";
    render();
    search.focus();
  });
})();
