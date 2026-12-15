# Independent noisy / mixed-page validation set

This is a small, deliberately separate validation set for field-level accuracy.
It was authored by `tools/independent_validation.py`, not by `build_corpus.py`
or `tools/docfactory`. Names, account numbers, IFSC codes and amounts are
fictional; no real client document was used, copied or anonymised into this
folder.

- `noisy_scan_hdfc_aug2026.png` — one noisy, slightly rotated scanned statement.
- `mixed_pages_hdfc_aug2026.pdf` — a text page plus a scanned continuation page.
- `manifest.json` — ground truth, hashes, size and `truth_origin:
  independent_anonymized`.

They are graded through the real engine by
`test_independent_validation_set.py`, which reports them separately from the
synthetic factory score.
