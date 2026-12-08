/**
 * Synthetic demo data.
 *
 * Every name, GSTIN and figure below is invented for the demo. Nothing here is
 * derived from a client document — docs/PRIVACY-INCIDENT-2026-11-23.md is the
 * reason the demo is labelled "Synthetic sample data" on screen.
 */

export type ReconStatus = "matched" | "variance" | "missing" | "held";

export interface ReconRow {
  id: string;
  supplier: string;
  invoice: string;
  gstin: string;
  period: string;
  /** Value as reported in GSTR-2B. */
  value2b: number;
  /** Value as booked in the client's purchase register. */
  books: number;
  status: ReconStatus;
}

export const RECON_ROWS: readonly ReconRow[] = [
  {
    id: "r-1041",
    supplier: "Ganesh Packaging",
    invoice: "GP/26-27/0412",
    gstin: "29AABCG1234K1Z5",
    period: "Aug 2026",
    value2b: 148250,
    books: 148250,
    status: "matched",
  },
  {
    id: "r-1042",
    supplier: "Sunrise Chemicals",
    invoice: "SC-88420",
    gstin: "29AACCS7788M1Z2",
    period: "Aug 2026",
    value2b: 92140.5,
    books: 91240.5,
    status: "variance",
  },
  {
    id: "r-1043",
    supplier: "Kaveri Logistics",
    invoice: "KL/2026/1188",
    gstin: "29AAFCK4411P1ZQ",
    period: "Aug 2026",
    value2b: 0,
    books: 68400,
    status: "missing",
  },
  {
    id: "r-1044",
    supplier: "Nandi Steel Traders",
    invoice: "NST-77341",
    gstin: "29AADCN9922R1ZV",
    period: "Aug 2026",
    value2b: 314900,
    books: 314900,
    status: "matched",
  },
  {
    id: "r-1045",
    supplier: "Priya Print Works",
    invoice: "PPW/26/0091",
    gstin: "29AAECP3311L1Z8",
    period: "Aug 2026",
    value2b: 47200,
    books: 0,
    status: "missing",
  },
  {
    id: "r-1046",
    supplier: "Deccan Tooling Co",
    invoice: "DTC-2026-0457",
    gstin: "36AABCD5566N1ZK",
    period: "Aug 2026",
    value2b: 221750,
    books: 219150,
    status: "variance",
  },
  {
    id: "r-1047",
    supplier: "Anand Electricals",
    invoice: "AE/118/26",
    gstin: "29AAGCA2211H1ZP",
    period: "Aug 2026",
    value2b: 38610,
    books: 38610,
    status: "matched",
  },
  {
    id: "r-1048",
    supplier: "Mysore Paper Mills",
    invoice: "MPM-AC-6621",
    gstin: "29AABCM1100J1ZR",
    period: "Aug 2026",
    value2b: 158400,
    books: 158400,
    status: "held",
  },
  {
    id: "r-1049",
    supplier: "Trident Fabricators",
    invoice: "TF/26-27/221",
    gstin: "29AAHCT8899Q1ZM",
    period: "Aug 2026",
    value2b: 76150,
    books: 71400,
    status: "variance",
  },
  {
    id: "r-1050",
    supplier: "Sahyadri Hardware",
    invoice: "SH-33012",
    gstin: "29AAJCS4433T1ZY",
    period: "Aug 2026",
    value2b: 0,
    books: 24500,
    status: "missing",
  },
  {
    id: "r-1051",
    supplier: "Vikas Freight Services",
    invoice: "VFS/26/0845",
    gstin: "29AAKCV6677B1ZF",
    period: "Aug 2026",
    value2b: 42900,
    books: 42900,
    status: "matched",
  },
  {
    id: "r-1052",
    supplier: "Lalbagh Agro Supplies",
    invoice: "LAS-0092",
    gstin: "29AALCL9988G1Z9",
    period: "Aug 2026",
    value2b: 18730,
    books: 18730,
    status: "held",
  },
];

export interface StatSeed {
  label: string;
  value: string;
  meta: string;
  delta?: string;
  tone: "neutral" | "ok" | "warn" | "bad" | "accent";
  unit?: "currency" | "count";
}

/** Rendered by the demo only; a real screen computes these from a run. */
export const STAT_SEEDS: readonly StatSeed[] = [
  {
    label: "Matched lines",
    value: "6,918",
    meta: "of 7,412 GSTR-2B rows",
    delta: "93.3%",
    tone: "ok",
    unit: "count",
  },
  {
    label: "Open exceptions",
    value: "37",
    meta: "5 held for a human",
    delta: "+12",
    tone: "warn",
    unit: "count",
  },
  {
    label: "ITC at risk",
    value: "₹2,84,190.00",
    meta: "tax on unmatched invoices",
    delta: "2.4%",
    tone: "bad",
    unit: "currency",
  },
  {
    label: "Books vs 2B",
    value: "₹1,47,22,850.00",
    meta: "difference on 457 rows",
    delta: "\u2212₹18,240.00",
    tone: "neutral",
    unit: "currency",
  },
];
