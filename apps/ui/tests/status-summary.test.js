"use strict";

const assert = require("node:assert/strict");
const {
  summarizeJobStatus,
  isReviewOutcome,
  outcomeLabel,
} = require("../status-summary.js");

assert.equal(outcomeLabel("needs_review", "pdf_unreadable"), "Unreadable PDF");
assert.equal(outcomeLabel("needs_review", "pdf_no_readable_text"), "Unreadable PDF");
assert.equal(outcomeLabel("needs_review", "password_required"), "Needs review");
assert.equal(outcomeLabel("unclassified", "unknown_type"), "Unclassified");

const warnings = summarizeJobStatus({
  status: "done_with_warnings",
  outcome_counts: { processed: 2, needs_review: 1, failed: 0, unclassified: 1 },
});
assert.deepEqual(warnings, {
  tone: "warning",
  label: "Completed with warnings",
  text: "Completed with warnings: 2 processed, 1 needs review, 1 unclassified.",
});

const clean = summarizeJobStatus({
  status: "done",
  outcome_counts: { processed: 2, needs_review: 0, failed: 0, unclassified: 0 },
});
assert.equal(clean.tone, "success");
assert.equal(clean.label, "Completed");

const failed = summarizeJobStatus({
  status: "failed",
  outcome_counts: { processed: 1, needs_review: 0, failed: 1, unclassified: 0 },
  run_outcome_counts: { processed: 1, needs_review: 0, failed: 1, unclassified: 0 },
});
assert.equal(failed.tone, "failure");
assert.equal(failed.text, "Processing failed: 1 processed, 1 failed.");

// A refused import (plan limit, bad selection) fails before reading a file.
// The period still shows its earlier files in outcome_counts, so the banner
// must not repeat them as if this run had processed them.
const refused = summarizeJobStatus({
  status: "failed",
  outcome_counts: { processed: 17, needs_review: 7, failed: 1, unclassified: 2 },
  run_outcome_counts: { processed: 0, needs_review: 0, failed: 0, unclassified: 0 },
});
assert.equal(refused.tone, "failure");
assert.equal(refused.label, "Import failed");
assert.ok(!/17 processed/.test(refused.text));
assert.ok(/Nothing was added/.test(refused.text));

// The run's own counts win over the period's when both are present.
const secondRun = summarizeJobStatus({
  status: "done_with_warnings",
  outcome_counts: { processed: 18, needs_review: 7, failed: 1, unclassified: 2 },
  run_outcome_counts: { processed: 1, needs_review: 0, failed: 0, unclassified: 0 },
});
assert.equal(secondRun.text, "Completed with warnings: 1 processed.");

const cancelled = summarizeJobStatus({
  status: "cancelled",
  outcome_counts: { processed: 2, needs_review: 0, failed: 0, unclassified: 0 },
});
assert.equal(cancelled.tone, "warning");
assert.equal(cancelled.label, "Cancelled");
assert.ok(cancelled.text.includes("Import cancelled"));
assert.ok(cancelled.text.includes("2 processed"));

assert.equal(isReviewOutcome("needs_review"), true);
assert.equal(isReviewOutcome("failed"), true);
assert.equal(isReviewOutcome("unclassified"), true);
assert.equal(isReviewOutcome("processed"), false);

console.log("status-summary behavior tests passed");

const cancelledBeforeReading = summarizeJobStatus({
  status: "cancelled",
  outcome_counts: { processed: 18, unclassified: 1 },
  run_outcome_counts: { unclassified: 1 },
});
assert.equal(cancelledBeforeReading.text,
  "Import cancelled: 1 unclassified. Files already added were kept, including any not yet read.");

// Persisted pending outcomes must stay visibly distinct on reopen. Older
// bridge payloads that omit processed_at remain compatible.
const statusModule = require("../status-summary.js");
const retainedUnread = { storage_key: "1/2/saved", processed_at: null,
  parse_outcome: "unclassified", parse_reason_code: null };
assert.equal(statusModule.isUnreadFile(retainedUnread), true);
assert.equal(statusModule.isUnreadFile({ ...retainedUnread, storage_key: "" }), false);
assert.equal(statusModule.isUnreadFile({ ...retainedUnread, processed_at: undefined }), false);
assert.equal(statusModule.isUnreadFile({ ...retainedUnread, processed_at: "2026-12-18T00:00:00" }), false);
assert.equal(statusModule.isUnreadFile({ ...retainedUnread, parse_reason_code: "unsupported_format" }), false);
assert.equal(statusModule.outcomeLabel("unread"), "Not yet read");
assert.match(statusModule.summarizeFiles([retainedUnread, retainedUnread]).text,
  /2 saved files have not been read. Resume reading to update Excel/);
