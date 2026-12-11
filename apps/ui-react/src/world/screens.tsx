import { useState } from "react";
import {
  Badge,
  Box,
  Button,
  Dialog,
  Flex,
  Grid,
  HStack,
  Table,
  Text,
  VStack,
} from "@chakra-ui/react";
import {
  Bar,
  BRASS,
  INK,
  INK2,
  INK3,
  Kpi,
  Label,
  OK,
  Panel,
  PageHead,
  RULE,
  SEAL,
  Seal,
  SHEET,
  StateText,
  WARN,
  mono,
  type Tone,
} from "./chrome";

/* ------------------------------------------------------------------ */
/* 1 · the client file                                                 */
/* ------------------------------------------------------------------ */

const DOCS: Array<[string, string, string, string, Tone]> = [
  ["HDFC_Statement_Jul2026.pdf", "Bank", "149", "Matched", "ok"],
  ["Tax_Invoice_Acme.pdf", "Bills", "10", "Review", "warn"],
  ["GSTR-2B_July.json", "GSTR-2B", "1", "Mismatch", "bad"],
  ["DAYBOOK.xml", "Daybook", "11", "Read", "ok"],
  ["invoice_photo.png", "Scan", "0", "Low quality", "warn"],
  ["meeting_notes.docx", "Unclassified", "0", "Not a doc", "mute"],
];

export function ClientFile() {
  return (
    <VStack align="stretch" gap="16px">
      <PageHead
        eyebrow="Client file · Jul 2026"
        title="Sharma Textiles Pvt Ltd"
        meta="Wholesale trader · Private limited company · GST 29AABCS1429B1ZQ"
        seal={<Seal />}
      />
      <Bar>Client file</Bar>

      <Grid templateColumns="repeat(4, 1fr)" border={`1px solid ${RULE}`}>
        <Kpi label="Extracted rows" value="190" />
        <Kpi label="Documents" value="27" />
        <Kpi label="Preflight warnings" value="6" />
        <Kpi label="Bank match" value="149" />
      </Grid>

      <Grid templateColumns="minmax(0,1fr) 320px" gap="16px" alignItems="start">
        <Panel title="Documents this month" note="17 processed · 7 need review · 1 failed" flush>
          <Table.Root size="sm" tableLayout="fixed" color={INK}>
            <Table.Header>
              <Table.Row>
                <Table.ColumnHeader px="14px" w="42%">
                  <Label>File</Label>
                </Table.ColumnHeader>
                <Table.ColumnHeader w="20%">
                  <Label>Type</Label>
                </Table.ColumnHeader>
                <Table.ColumnHeader textAlign="end" w="12%" whiteSpace="nowrap">
                  <Label>Rows</Label>
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  <Label>State</Label>
                </Table.ColumnHeader>
              </Table.Row>
            </Table.Header>
            <Table.Body>
              {DOCS.map(([file, kind, rows, state, t]) => (
                <Table.Row key={file} borderBottom={`1px solid ${RULE}`} _last={{ borderBottom: 0 }}>
                  <Table.Cell px="14px" py="0" h="40px" fontSize="12.5px" whiteSpace="nowrap" overflow="hidden" textOverflow="ellipsis">
                    {file}
                  </Table.Cell>
                  <Table.Cell py="0" fontSize="12px" color={INK2} whiteSpace="nowrap" overflow="hidden" textOverflow="ellipsis">
                    {kind}
                  </Table.Cell>
                  <Table.Cell py="0" textAlign="end" fontFamily={mono} fontSize="12.5px">
                    {rows}
                  </Table.Cell>
                  <Table.Cell py="0" overflow="hidden">
                    <StateText t={t}>{state}</StateText>
                  </Table.Cell>
                </Table.Row>
              ))}
            </Table.Body>
          </Table.Root>
        </Panel>

        <Panel title="Needs attention" note="3 of 45" flush>
          {[
            ["GSTR-2B_July.json", "Return is for 29AABCR9603R1ZM, this client is 29AABCS1429B1ZQ"],
            ["Tax_Invoice_header_only.pdf", "Looks like a bill, no line items could be read"],
            ["invoice_photo.png", "Low-quality image: amounts could not be read reliably"],
          ].map(([name, why], i, all) => (
            <Box key={name} px="14px" py="11px" borderBottom={i < all.length - 1 ? `1px solid ${RULE}` : "none"}>
              <Text fontSize="12px" fontWeight={600}>
                {name}
              </Text>
              <Text fontSize="11px" color={INK2}>
                {why}
              </Text>
            </Box>
          ))}
        </Panel>
      </Grid>

      <Panel title="Periods" note="1 month">
        <Flex align="center" gap="12px">
          <Text fontSize="12.5px" flex="1">
            Jul 2026
          </Text>
          <StateText t="ok">Pack built · 190 rows</StateText>
          <Button size="xs" variant="outline" borderColor={RULE} color={INK} borderRadius="2px">
            Open workspace
          </Button>
        </Flex>
      </Panel>
    </VStack>
  );
}

/* ------------------------------------------------------------------ */
/* 2 · the document workspace                                          */
/* ------------------------------------------------------------------ */

const EVIDENCE = [
  ["Tax_Invoice_header_only.pdf", "The file was recognized, but no rows could be extracted.", "Ask the client for a readable copy", "warn"],
  ["GSTR-2B_July.json", "The return is for 29AABCR9603R1ZM, this client is 29AABCS1429B1ZQ.", "Confirm the file belongs to this client", "bad"],
  ["meeting_notes.docx", "The file type was not recognized.", "Label it, or remove it from the period", "mute"],
  ["random_scan.jpg", "This image file could not be opened.", "Export a new copy and try again", "warn"],
] as const;

export function Workspace() {
  return (
    <VStack align="stretch" gap="16px">
      <PageHead
        eyebrow="Document workspace · Jul 2026"
        title="Sharma Textiles Pvt Ltd"
        meta="27 files · 17 processed · 7 need review · 1 failed · 2 unclassified"
        seal={<Seal note="7 to review" />}
      />
      <Bar>Review state</Bar>

      <Panel title="File review" note="Wholesale trader · Private limited company · GST registered" flush>
        <Flex px="14px" py="12px" gap="18px" borderBottom={`1px solid ${RULE}`} wrap="wrap">
          {[
            ["4", "documents missing", WARN],
            ["3", "attached, not read", WARN],
            ["2", "to review", SEAL],
            ["2", "to check", INK2],
          ].map(([n, label, colour]) => (
            <HStack key={label as string} gap="8px">
              <Text fontFamily={mono} fontSize="18px" fontWeight={600} color={colour as string}>
                {n}
              </Text>
              <Label>{label}</Label>
            </HStack>
          ))}
          <Box ml="auto">
            <Button size="xs" variant="outline" borderColor={RULE} color={INK} borderRadius="2px">
              Re-parse period
            </Button>
          </Box>
        </Flex>
        {[
          ["Essential", "Bank statement", "Read · 149 rows", "ok"],
          ["Essential", "Purchase bills", "Read · 10 rows", "ok"],
          ["Essential", "Sales record", "Read · 5 rows", "ok"],
          ["Nice to have", "Stock statement", "No file of this type was added", "warn"],
          ["Nice to have", "TDS certificates", "No file of this type was added", "warn"],
        ].map(([grade, name, state, t], i, all) => (
          <Flex
            key={name as string}
            px="14px"
            py="10px"
            gap="14px"
            align="center"
            borderBottom={i < all.length - 1 ? `1px solid ${RULE}` : "none"}
          >
            <Box w="128px" flex="0 0 auto">
              <Label>{grade as string}</Label>
            </Box>
            <Text fontSize="12.5px" flex="1">
              {name as string}
            </Text>
            <StateText t={t as Tone}>{state as string}</StateText>
          </Flex>
        ))}
      </Panel>

      <Grid templateColumns="minmax(0,1fr) 340px" gap="16px" alignItems="start">
        <Panel title="Cross-document findings" note="0 to review · 4 need evidence" flush>
          {EVIDENCE.map(([file, why, action, t], i, all) => (
            <Box
              key={file}
              px="14px"
              py="11px"
              borderBottom={i < all.length - 1 ? `1px solid ${RULE}` : "none"}
            >
              <HStack gap="8px">
                <Box w="6px" h="6px" borderRadius="full" bg={t === "bad" ? SEAL : t === "warn" ? WARN : INK3} />
                <Text fontSize="12.5px" fontWeight={600}>
                  {file}
                </Text>
              </HStack>
              <Text fontSize="11.5px" color={INK2} mt="2px" ml="14px">
                {why}
              </Text>
              <Text fontSize="11px" color={INK3} mt="2px" ml="14px" fontStyle="italic">
                {action}
              </Text>
            </Box>
          ))}
        </Panel>

        <Panel title="Data pack" note="190 rows · 6 warnings" flush>
          <VStack align="stretch" gap="0">
            {[
              ["Bank_Statement_Cleaned.xlsx", "149 rows", "ok"],
              ["Purchase_Register_Extracted.xlsx", "10 rows", "ok"],
              ["Sales_Register_Extracted.xlsx", "5 rows", "ok"],
              ["Preflight_Report.xlsx", "6 warnings", "warn"],
              ["File_Review.xlsx", "4 checks", "ok"],
            ].map(([name, meta, t], i, all) => (
              <Flex
                key={name as string}
                px="14px"
                py="9px"
                align="center"
                gap="10px"
                borderBottom={i < all.length - 1 ? `1px solid ${RULE}` : "none"}
              >
                <Text fontSize="12px" flex="1" whiteSpace="nowrap" overflow="hidden" textOverflow="ellipsis">
                  {name as string}
                </Text>
                <Text fontSize="11px" color={(t as string) === "warn" ? WARN : INK2} fontFamily={mono}>
                  {meta as string}
                </Text>
              </Flex>
            ))}
          </VStack>
          <Flex px="14px" py="11px" borderTop={`1px solid ${RULE}`} gap="10px">
            <Button size="xs" bg={BRASS} color="#f7f5ee" borderRadius="2px" flex="1">
              Open pack folder
            </Button>
            <Button size="xs" variant="outline" borderColor={RULE} color={INK} borderRadius="2px">
              Rebuild
            </Button>
          </Flex>
        </Panel>
      </Grid>
    </VStack>
  );
}

/* ------------------------------------------------------------------ */
/* 3 · dashboard                                                       */
/* ------------------------------------------------------------------ */

export function Dashboard() {
  return (
    <VStack align="stretch" gap="16px">
      <PageHead
        eyebrow="Practice overview"
        title="Dashboard"
        meta="Live counts from this PC's document library · updated 10 Dec, 09:06 pm"
      />
      <Bar>Practice</Bar>

      <Grid templateColumns="repeat(5, 1fr)" border={`1px solid ${RULE}`}>
        <Kpi label="Documents" value="148" sub="1,582 rows extracted" />
        <Kpi label="Processed" value="103" sub="Parsed successfully" />
        <Kpi label="Attention" value="45" sub="20 review · 8 failed · 17 unclassified" />
        <Kpi label="Periods" value="8" sub="7 with a comparison" />
        <Kpi label="Clients" value="8" sub="On this PC" />
      </Grid>

      <Grid templateColumns="minmax(0,1fr) minmax(0,1fr)" gap="16px" alignItems="start">
        <Panel title="Recent processing" note="newest first" flush>
          {[
            ["Sharma Textiles Pvt Ltd · Jul 2026", "17 / 27", "Completed with warnings · 10 need attention", "warn"],
            ["ZZ Stress Test Co · Dec 2026", "17 / 27", "Completed with warnings · 10 need attention", "warn"],
            ["Acme Traders · Oct 2026", "4 / 7", "Completed with warnings · 3 need attention", "warn"],
            ["Stress Test 2026-11-08 · Nov 2026", "7 / 9", "Completed with warnings · 2 need attention", "warn"],
          ].map(([name, ratio, why, t], i, all) => (
            <Flex
              key={name as string}
              px="14px"
              py="11px"
              gap="12px"
              align="center"
              borderBottom={i < all.length - 1 ? `1px solid ${RULE}` : "none"}
            >
              <Box flex="1" minW="0">
                <Text fontSize="12.5px">{name as string}</Text>
                <Text fontSize="11px" color={INK2}>
                  {why as string}
                </Text>
              </Box>
              <Text fontFamily={mono} fontSize="12.5px" color={toneFor(t as string)}>
                {ratio as string}
              </Text>
            </Flex>
          ))}
        </Panel>

        <Panel title="Needs attention" note="20 review · 8 failed · 17 unclassified" flush>
          {[
            ["random_scan.jpg", "Sharma Textiles · Jul 2026", "This image file could not be opened.", "Review"],
            ["GSTR1_July.json", "Sharma Textiles · Jul 2026", "Return is for another GSTIN.", "Review"],
            ["meeting_notes.docx", "Sharma Textiles · Jul 2026", "The file type was not recognized.", "Unclassified"],
            ["invoice_photo.png", "Sharma Textiles · Jul 2026", "Low-quality image: amounts unreadable.", "Review"],
          ].map(([file, where, why, chip], i, all) => (
            <Box key={file} px="14px" py="10px" borderBottom={i < all.length - 1 ? `1px solid ${RULE}` : "none"}>
              <Flex align="center" gap="8px">
                <Text fontSize="12.5px" flex="1">
                  {file}
                </Text>
                <Badge variant="outline" borderColor={RULE} color={INK2} borderRadius="2px" fontSize="9px" letterSpacing="0.1em">
                  {chip}
                </Badge>
              </Flex>
              <Text fontSize="11px" color={INK2}>
                {where} · {why}
              </Text>
            </Box>
          ))}
        </Panel>
      </Grid>
    </VStack>
  );
}

function toneFor(t: string): string {
  return t === "warn" ? WARN : t === "bad" ? SEAL : OK;
}

/* ------------------------------------------------------------------ */
/* 4 · reconciliation control centre                                   */
/* ------------------------------------------------------------------ */

export function Reconciliation() {
  return (
    <VStack align="stretch" gap="16px">
      <PageHead
        eyebrow="Practice / Reconciliation control"
        title="Reconciliation Control Centre"
        meta="Persisted runs, explainable matches, exception queues and audit history. Source records are never modified."
        seal={<Seal note="1 run" />}
      />

      <Flex align="center" gap="16px" borderLeft={`3px solid ${BRASS}`} pl="14px" py="8px" bg="#f7f6f0">
        <Label>Showing</Label>
        <Text fontSize="12px">
          <b>Client</b> Sharma Textiles Pvt Ltd
        </Text>
        <Text fontSize="12px">
          <b>Period</b> All periods
        </Text>
        <Text fontSize="12px">
          <b>Type</b> All reconciliation types
        </Text>
      </Flex>

      <Grid templateColumns="repeat(4, 1fr)" border={`1px solid ${RULE}`}>
        <Kpi label="Runs" value="0" sub="Persisted runs matching the filters" />
        <Kpi label="Processed" value="0" sub="Latest run per period" />
        <Kpi label="Matched" value="0" sub="Exact, strong and reviewed" />
        <Kpi label="Unmatched" value="0" sub="Still visible, never discarded" />
        <Kpi label="Investigate" value="0" sub="Open exception positions" />
        <Kpi label="Duplicates" value="0" sub="Identical copies" />
        <Kpi label="Differences" value="0" sub="Partial settlements" />
        <Kpi label="Match rate" value="0.0%" sub="Matched ÷ processed" />
      </Grid>

      <Panel title="Runs" note="no runs yet for this client" flush>
        <Box p="28px" textAlign="center">
          <Text fontSize="12.5px" fontWeight={600}>
            Nothing to reconcile yet
          </Text>
          <Text fontSize="11.5px" color={INK2} mt="4px" maxW="52ch" mx="auto">
            A run compares this client's books against their bank and GST returns. Build the pack first, then
            run the comparison.
          </Text>
          <Button size="sm" mt="12px" bg={BRASS} color="#f7f5ee" borderRadius="2px">
            Run reconciliation
          </Button>
        </Box>
      </Panel>
    </VStack>
  );
}

/* ------------------------------------------------------------------ */
/* 5 · reports                                                         */
/* ------------------------------------------------------------------ */

const PACKS = [
  {
    client: "Sharma Textiles Pvt Ltd",
    period: "Jul 2026",
    meta: "190 rows · 10 Dec, 08:12 pm",
    files: [
      ["Bank_Statement_Cleaned.xlsx", "149 rows · Match"],
      ["Purchase_Register_Extracted.xlsx", "10 rows"],
      ["Needs_Review.xlsx", "10 rows"],
      ["Sales_Register_Extracted.xlsx", "5 rows"],
      ["Preflight_Report.xlsx", "6 rows"],
    ],
  },
  {
    client: "Acme Traders",
    period: "Oct 2026",
    meta: "74 rows · 22 Nov, 10:00 am",
    files: [
      ["Bank_Statement_Cleaned.xlsx", "7 rows · Mismatch"],
      ["Purchase_Register_Extracted.xlsx", "4 rows"],
    ],
  },
];

export function Reports() {
  const [open, setOpen] = useState(false);
  return (
    <VStack align="stretch" gap="16px">
      <PageHead
        eyebrow="Practice"
        title="Reports"
        meta="Generated Excel packs from this PC. Open a pack or its folder; no data is rewritten."
      />
      <Bar>Packs on this PC</Bar>

      {PACKS.map((pack) => (
        <Panel key={pack.client} title={`${pack.client} · ${pack.period}`} note={pack.meta} flush>
          {pack.files.map(([file, meta], i) => (
            <Flex
              key={file}
              px="14px"
              py="10px"
              gap="12px"
              align="center"
              borderBottom={i < pack.files.length - 1 ? `1px solid ${RULE}` : "none"}
            >
              <Text fontSize="12.5px" flex="1">
                {file}
              </Text>
              <Text fontSize="11px" color={INK2} fontFamily={mono}>
                {meta}
              </Text>
              <Button size="xs" variant="outline" borderColor={RULE} color={INK} borderRadius="2px">
                Open
              </Button>
            </Flex>
          ))}
          <Flex px="14px" py="10px" gap="10px" borderTop={`1px solid ${RULE}`}>
            <Button size="xs" bg={BRASS} color="#f7f5ee" borderRadius="2px">
              Open folder
            </Button>
            <Button
              size="xs"
              variant="outline"
              borderColor={RULE}
              color={INK}
              borderRadius="2px"
              onClick={() => setOpen(true)}
            >
              Support summary
            </Button>
          </Flex>
        </Panel>
      ))}

      <Dialog.Root open={open} onOpenChange={(e) => setOpen(e.open)}>
        <Dialog.Backdrop />
        <Dialog.Positioner>
          <Dialog.Content
            bg={SHEET}
            color={INK}
            border={`1px solid ${RULE}`}
            borderRadius="2px"
            maxW="560px"
            boxShadow="0 24px 60px rgba(6,12,12,0.45)"
          >
            <Dialog.Header px="20px" pt="18px" pb="6px">
              <Dialog.Title fontSize="16px" fontWeight={600}>
                Support summary
              </Dialog.Title>
            </Dialog.Header>
            <Dialog.Body px="20px">
              <Text fontSize="12px" color={INK2}>
                Review and copy this if you choose to share it with support. It includes the app version and
                update status, not financial files, file paths, names, or logs.
              </Text>
              <Box mt="12px" p="12px" border={`1px solid ${RULE}`} bg="#fbfaf5">
                <Text fontFamily={mono} fontSize="11px" whiteSpace="pre-wrap">{`{
  "schema": 1,
  "app_version": "0.11.0",
  "platform": "Windows",
  "build": "development",
  "update_state": "idle"
}`}</Text>
              </Box>
            </Dialog.Body>
            <Dialog.Footer px="20px" pb="18px" gap="8px">
              <Dialog.CloseTrigger asChild>
                <Button size="sm" variant="outline" borderColor={RULE} color={INK} borderRadius="2px">
                  Copy summary
                </Button>
              </Dialog.CloseTrigger>
              <Dialog.CloseTrigger asChild>
                <Button size="sm" bg={BRASS} color="#f7f5ee" borderRadius="2px">
                  Close
                </Button>
              </Dialog.CloseTrigger>
            </Dialog.Footer>
          </Dialog.Content>
        </Dialog.Positioner>
      </Dialog.Root>
    </VStack>
  );
}



