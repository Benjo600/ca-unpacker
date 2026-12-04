/**
 * Product facts for the support helper. This is the server-side source of
 * truth, kept in step with the desktop knowledge base
 * (apps/engine/support/knowledge.json). Every claim was checked against the
 * repository on 4 Dec 2026:
 *
 * - formats and limits: docs/COVERAGE-MATRIX.md, apps/engine/dump.py
 * - plans: apps/engine/license.py, supabase/functions/_shared/plans.ts
 * - privacy: docs/PRIVACY-INCIDENT-2026-11-23.md, apps/engine/auth.py
 *
 * The model is instructed to answer from this list only. When the list does
 * not cover a question, it must say so instead of inventing an answer.
 */

export interface SupportFact {
  /** Words the fact answers about. */
  keys: string[];
  title: string;
  text: string;
}

export const SUPPORT_FACTS: SupportFact[] = [
  {
    keys: ["what", "product", "app", "does", "purpose"],
    title: "What CA Unpacker does",
    text: "CA Unpacker turns a CA client's monthly document dump into GST-ready Excel packs. All reading, OCR and checking happens on the customer's own PC; the internet is used only for sign-in, plan checks, updates and support chat.",
  },
  {
    keys: ["upload", "import", "files", "folder", "limit", "400", "100", "size", "how"],
    title: "Importing and limits",
    text: "Documents are imported per client and per month by choosing files or a folder, or by dragging a folder onto the window. A folder import reads up to 400 documents at a time and a single document can be up to 100 MB. ZIP, TAR, TAR.GZ and GZIP archives are expanded at import; archives inside archives are refused.",
  },
  {
    keys: ["format", "formats", "supported", "pdf", "excel", "csv", "xml", "word", "powerpoint", "image", "heic", "types"],
    title: "Supported formats",
    text: "PDF (text and scanned), JPG, PNG, TIFF, TIF, BMP, WEBP images, XLSX, XLS, XLSM, XLSB, ODS spreadsheets, CSV and TSV, Tally daybook and voucher XML, DOCX, DOC, DOCM, RTF, ODT, PPT, PPTX, PPTM, PPS, ODP, and ZIP/TAR/GZIP archives. HEIC photos and RAR archives are not supported.",
  },
  {
    keys: ["scan", "scanned", "ocr", "photo", "image", "offline", "upload documents"],
    title: "Scans and OCR",
    text: "Scanned PDFs and photos are read with a local OCR engine; images are never uploaded. Handwriting, stamps and signatures are not read and are reported as low confidence rather than guessed.",
  },
  {
    keys: ["password", "protected", "locked", "encrypted", "pdf"],
    title: "Password-protected PDFs",
    text: "The customer types the password when prompted; it is kept in memory for that document only. The app never cracks or guesses passwords.",
  },
  {
    keys: ["bank", "statement", "hdfc", "icici", "sbi", "credit card", "loan", "fd", "demat"],
    title: "Bank statements",
    text: "Bank statements are read into a transaction register with a balance check on every row; HDFC, ICICI and SBI layouts are tested and statements printed newest-first are reordered. Credit card, loan, FD, demat and mutual fund statements are not read yet and land as unclassified.",
  },
  {
    keys: ["invoice", "bill", "gst", "gstr", "2b", "3b", "2a", "gstr-1", "purchase", "sales"],
    title: "Invoices and GST returns",
    text: "Sales, purchase and tax invoices are read with GSTIN and invoice-math checks. GSTR-2B, GSTR-1 and GSTR-3B are read; GSTR-2A is read into its own provisional workbook and never substituted for a settled 2B. Credit and debit notes are recognised but deliberately not posted as purchases. GSTR-9 and 9C are not read.",
  },
  {
    keys: ["tally", "sap", "zoho", "export", "write back", "accounting"],
    title: "Tally, SAP, Zoho",
    text: "Tally daybook/voucher XML, SAP reports (including trial balance) and Zoho Books CSV registers are read. There is no write-back: results come out as Excel workbooks. The app says this plainly rather than pretending an export exists.",
  },
  {
    keys: ["reconciliation", "reconcile", "match", "tolerance", "exception"],
    title: "Reconciliation",
    text: "Reconciliation compares a bank statement with a ledger, or the GST portal (2B) with the purchase register, within a day and amount tolerance set per client or per month. Leftover rows become exceptions with a plain reason and each can be accepted, rejected or noted; decisions are remembered.",
  },
  {
    keys: ["export", "excel", "download", "output", "where", "results", "pdf", "report"],
    title: "Results and exports",
    text: "Finished workbooks are written to the output folder chosen in setup, and each month keeps a pack history. Reconciliation exports are Excel workbooks plus a PDF report. There is no CSV export.",
  },
  {
    keys: ["error", "failed", "unclassified", "review", "status", "warning", "why"],
    title: "Statuses and errors",
    text: "Every file ends with an outcome and a plain reason: processed, needs review (rows came out but something did not add up), unclassified (the app could not tell what it was) or failed (could not be read, with the reason). Warnings never stop the rest of the month.",
  },
  {
    keys: ["plan", "starter", "pro", "limit", "files", "price", "quota", "upgrade", "billing", "pay"],
    title: "Plans",
    text: "Starter covers 100 imported files in a calendar month at Rs 999. Pro has no monthly file limit. The plan and this month's count are shown in the Profile panel. Plan changes are handled by the support team through the in-chat Contact support option.",
  },
  {
    keys: ["privacy", "safe", "data", "upload", "cloud", "confidential", "stored", "offline"],
    title: "Privacy",
    text: "Client documents never leave the PC. Reading, OCR, checking and Excel writing are local, and the library lives in the user's own Windows folder. The assistant cannot open, read or search customer files. Customers should not paste client names, bank details or document contents into chat.",
  },
  {
    keys: ["sign", "login", "password", "account", "email", "offline"],
    title: "Sign-in",
    text: "Sign-in uses email and password with a reset link for forgotten passwords. A signed-in customer may stay offline for up to 7 days before the app asks to reconnect. Signing out does not affect local client data.",
  },
  {
    keys: ["update", "version", "install"],
    title: "Updates",
    text: "Updates arrive inside the app from the Profile panel; the installer is not downloaded from a website.",
  },
];

export function pickFacts(question: string, limit: number): SupportFact[] {
  const words = String(question || "")
    .toLowerCase()
    .replace(/[^a-z0-9 ]+/g, " ")
    .split(/\s+/)
    .filter((w) => w.length > 1);
  if (!words.length) return [];
  const scored = SUPPORT_FACTS.map((fact) => {
    let score = 0;
    for (const key of fact.keys) {
      if (words.includes(key)) score += 2;
      else if (words.some((w) => w.startsWith(key) || key.startsWith(w))) score += 1;
    }
    return { fact, score };
  })
    .filter((item) => item.score > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, Math.max(1, limit));
  return scored.map((item) => item.fact);
}
