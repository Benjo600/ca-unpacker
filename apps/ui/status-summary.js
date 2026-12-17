(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  root.CAStatusSummary = api;
})(typeof window !== "undefined" ? window : globalThis, function () {
  const OUTCOMES = ["processed", "needs_review", "failed", "unclassified"];
  const REVIEW_OUTCOMES = new Set(["needs_review", "failed", "unclassified"]);

  function outcomeCounts(counts) {
    const normalized = {};
    for (const outcome of OUTCOMES) normalized[outcome] = Number(counts && counts[outcome]) || 0;
    return normalized;
  }

  function isUnreadFile(file) {
    return Boolean(file && file.processed_at === null && file.storage_key &&
      file.parse_outcome === "unclassified" && !file.parse_reason_code);
  }

  function outcomeLabel(outcome, reasonCode) {
    if (outcome === "unread") return "Not yet read";
    if (outcome === "needs_review" &&
        (reasonCode === "pdf_unreadable" || reasonCode === "pdf_no_readable_text")) {
      return "Unreadable PDF";
    }
    return {
      processed: "Processed",
      needs_review: "Needs review",
      failed: "Failed",
      unclassified: "Unclassified",
    }[outcome] || "Unclassified";
  }

  function isReviewOutcome(outcome) {
    return REVIEW_OUTCOMES.has(outcome);
  }

  function countsText(counts) {
    return OUTCOMES
      .filter((outcome) => counts[outcome] > 0)
      .map((outcome) => `${counts[outcome]} ${outcomeLabel(outcome).toLowerCase()}`)
      .join(", ");
  }

  function summarizeJobStatus(job) {
    // Prefer the counts for the files this run touched. outcome_counts covers
    // the whole period, so a refused or cancelled import would otherwise
    // report work it never did.
    const counts = outcomeCounts(job && (job.run_outcome_counts || job.outcome_counts));
    const countSummary = countsText(counts) || "no files";
    const touchedAny = OUTCOMES.some((outcome) => counts[outcome] > 0);
    if (job && job.status === "done") {
      return { tone: "success", label: "Completed", text: `Completed: ${countSummary}.` };
    }
    if (job && job.status === "done_with_warnings") {
      return {
        tone: "warning",
        label: "Completed with warnings",
        text: `Completed with warnings: ${countSummary}.`,
      };
    }
    if (job && job.status === "failed") {
      if (!touchedAny) {
        return {
          tone: "failure",
          label: "Import failed",
          text: "Import failed before any document was imported. Nothing was added to this month.",
        };
      }
      return {
        tone: "failure",
        label: "Processing failed",
        text: `Processing failed: ${countSummary}.`,
      };
    }
    if (job && job.status === "cancelled") {
      if (!touchedAny) {
        return {
          tone: "warning",
          label: "Cancelled",
          text: "Import cancelled before any document was read.",
        };
      }
      return {
        tone: "warning",
        label: "Cancelled",
        text: `Import cancelled: ${countSummary}. Files already added were kept, including any not yet read.`,
      };
    }
    return { tone: "progress", label: "Processing", text: "Processing files…" };
  }

  function summarizeFiles(files) {
    const counts = outcomeCounts();
    for (const file of files || []) {
      const outcome = OUTCOMES.includes(file.parse_outcome) ? file.parse_outcome : "unclassified";
      counts[outcome] += 1;
    }
    const unread = (files || []).filter(isUnreadFile).length;
    if (unread) return {
      tone: "warning", label: "Reading incomplete",
      text: `${unread} saved ${unread === 1 ? "file has" : "files have"} not been read. Resume reading to update Excel.`,
    };
    if (!(files || []).length) return { tone: "neutral", label: "No files", text: "0 files" };
    const hasWarnings = counts.needs_review || counts.unclassified || counts.failed;
    const status = !hasWarnings
      ? "done"
      : counts.failed && !counts.processed && !counts.needs_review && !counts.unclassified
        ? "failed"
        : "done_with_warnings";
    return summarizeJobStatus({ status, outcome_counts: counts });
  }

  function describeImportProgress(job) {
    if (!job) return null;
    switch (job.status) {
      case "queued":
        return { label: job.intake ? "Scanning selected files and folders…" : "Waiting to process files…",
          detail: job.intake ? "The total will appear after the scan." : "", checked: null, total: null };
      case "routing": {
        const found = Number(job.intake_discovered_count);
        return { label: "Preparing files for reading…",
          detail: Number.isInteger(found) && found > 0 ? `${found} found during the scan. Duplicates may be skipped.` : "",
          checked: null, total: null };
      }
      case "parsing": {
        const { progress_files_checked: checked, progress_files_total: total } = job;
        if (Number.isInteger(checked) && Number.isInteger(total) && total > 0 && checked >= 0 && checked <= total) {
          return { label: checked === total ? "Preparing the review and exports…" : "Reading documents…",
            detail: `${checked} of ${total} files checked in this run`,
            checked: checked === total ? null : checked, total };
        }
        return { label: "Reading documents…", detail: "", checked: null, total: null };
      }
      case "cancel_requested":
        return { label: "Cancelling after the current file…", detail: "", checked: null, total: null };
      default:
        return null;
    }
  }

  function renderImportProgress(document, job) {
    const box = document.getElementById("folder-processing");
    if (!box) return;
    const data = describeImportProgress(job);
    box.hidden = !data;
    if (!data) return;
    const label = document.getElementById("folder-processing-label");
    const detail = document.getElementById("folder-processing-detail");
    const meter = document.getElementById("folder-processing-meter");
    if (label.textContent !== data.label) label.textContent = data.label;
    if (detail.textContent !== data.detail) detail.textContent = data.detail;
    if (data.checked === null) {
      meter.removeAttribute("value");
      meter.removeAttribute("max");
    } else {
      meter.max = data.total;
      meter.value = data.checked;
    }
    box.classList.toggle("folder-processing-unmeasured", data.checked === null);
  }

  return { isUnreadFile, isReviewOutcome, outcomeCounts, outcomeLabel, summarizeFiles, summarizeJobStatus,
    describeImportProgress, renderImportProgress };
});
