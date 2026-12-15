## Summary

<!-- What changed and why, in plain words. Link the task or issue. -->

- **Task / issue:**
- **What changed:**
- **What did not change (scope limits):**

## Review branch and commit

<!-- Pin the exact revision to review, not a moving branch name. -->

- **Branch:**
- **Commit (full SHA or permalink):**
- **Base commit (`main`):**
- **Stacked on / depends on (if any):**
- **Public or review-branch artifact tested (link or "none"):**

## Tests and evidence

<!-- Report numbers, not adjectives. Check each box only when true. -->

- **Command(s) run:**
- **Outcome (passed / failed / skipped, including subtests):**
- **Environment (OS, Python/Node version, local vs CI):**
- **Regression test (fails without this change):**
- **Evidence links (sanitized logs, generated workbook, screenshots):**

Confirm before requesting review:

- [ ] No client documents, credentials, tokens, or private paths are included.
- [ ] Fixtures are generated or anonymised.
- [ ] Any UI or Windows claim is marked verified only where it was actually seen;
      otherwise it is listed as unverified below.
- [ ] Release, signed-installer, hosted-staging, or portal-acceptance claims are
      backed by their own records and are not implied by focused tests.

**Still unverified / not covered:**

## Reviewer and decision

<!--
Record who reviewed this exact commit and what they decided. Keep the decision
as Hold until the reviewer changes it. A typed sign-off here is a record of a
human decision in this repository; it is not a cryptographic signature, an
automatic GitHub approval, or release approval. Release approval is a separate
record (see docs/WINDOWS-CANDIDATE-ACCEPTANCE.md). The reviewer decides whether
anything a CA sees or signs off on needs the product owner's prior nod (see
docs/WORKING-AGREEMENT.md).
-->

- **Reviewer (name):**
- **Decision:** Hold
  <!-- Change to one of: Hold / Approve for merge. -->
- **Decision applies to commit:**
- **Conditions or follow-ups (if any):**

### Sign-off

- **Signed off by (typed name):**
- **Role (product owner / developer / collaborator):**
- **Date (UTC, YYYY-MM-DD):**

<!--
Reviewer notes:
- Hold means the change is not approved to merge; say what would change that.
- Approve covers only the pinned commit above. A later push needs a new entry.
- Product-owner sign-off is still required before anything a CA sees changes in
  a number, status, Excel column, pricing or licence screen, or for a release.
-->
