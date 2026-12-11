import type { ReactNode } from "react";
import {
  Box,
  chakra,
  Button,
  Flex,
  HStack,
  Heading,
  Text,
  VStack,
} from "@chakra-ui/react";
import {
  ChevronDown,
  FileText,
  GitCompareArrows,
  LayoutDashboard,
  TableProperties,
} from "lucide-react";

/** The Engraved Register palette, in one place. */
export const INK = "#121a1c";
export const INK2 = "#5b6a6c";
export const INK3 = "#7d8a8b";
export const BRASS = "#93743a";
export const RULE = "#d7d3c6";
export const SHEET = "#f3f3ee";
export const SHELL = "#0e1517";
export const RAIL = "#0b1214";
export const RAIL_INK = "#e6e2d5";
export const SEAL = "#962c22";
export const OK = "#2c6a58";
export const WARN = "#9a6a15";

export const tone = { ok: OK, warn: WARN, bad: SEAL, mute: INK3 } as const;
export type Tone = keyof typeof tone;

export const mono = "ui-monospace, Consolas, monospace";

export function Label({ children, color = INK2 }: { children: ReactNode; color?: string }) {
  return (
    <Text
      as="span"
      fontSize="10px"
      fontWeight={600}
      letterSpacing="0.16em"
      whiteSpace="nowrap"
      textTransform="uppercase"
      color={color}
    >
      {children}
    </Text>
  );
}

/** The wax-seal that carries a period's state. */
export function Seal({ children = "pack", note = "built 10 dec" }: { children?: string; note?: string }) {
  return (
    <Box
      w="76px"
      h="76px"
      flex="0 0 auto"
      borderRadius="full"
      transform="rotate(-7deg)"
      display="grid"
      placeItems="center"
      textAlign="center"
      color={SEAL}
      border={`2px solid ${SEAL}`}
      boxShadow={`inset 0 0 0 3px ${SHEET}, inset 0 0 0 4px ${SEAL}`}
      fontSize="8.5px"
      fontWeight={700}
      letterSpacing="0.12em"
      textTransform="uppercase"
      lineHeight={1.25}
      opacity={0.9}
    >
      <span>
        <b style={{ display: "block", fontSize: "11px", letterSpacing: "0.06em" }}>{children}</b>
        {note}
      </span>
    </Box>
  );
}

/** A figure with its engraved caption. */
export function Kpi({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <Box px="14px" py="12px" borderRight={`1px solid ${RULE}`} _last={{ borderRight: 0 }}>
      <Label>{label}</Label>
      <Text mt="4px" fontSize="22px" fontFamily={mono} fontWeight={600} lineHeight={1.1}>
        {value}
      </Text>
      {sub ? (
        <Text mt="2px" fontSize="10.5px" color={INK3}>
          {sub}
        </Text>
      ) : null}
    </Box>
  );
}

/** A ruled section: hairline frame, engraved header, optional right note. */
export function Panel({
  title,
  note,
  children,
  flush,
}: {
  title: string;
  note?: ReactNode;
  children: ReactNode;
  flush?: boolean;
}) {
  return (
    <Box border={`1px solid ${RULE}`} borderRadius="2px" bg={SHEET} overflow="hidden">
      <Flex px="14px" py="11px" borderBottom={`1px solid ${RULE}`} align="center" gap="10px">
        <Text fontSize="12.5px" fontWeight={600}>
          {title}
        </Text>
        {note ? (
          <Text ml="auto" fontSize="11px" color={INK2}>
            {note}
          </Text>
        ) : null}
      </Flex>
      <Box p={flush ? 0 : "14px"}>{children}</Box>
    </Box>
  );
}

export function Bar({ children }: { children: ReactNode }) {
  return (
    <Flex align="center" gap="12px" my="2px">
      <Box h="1px" flex="1" bg={RULE} />
      <Label>{children}</Label>
      <Box h="1px" flex="1" bg={RULE} />
    </Flex>
  );
}

export function Dot({ t }: { t: Tone }) {
  return <Box w="6px" h="6px" borderRadius="full" bg={tone[t]} flex="0 0 auto" />;
}

export function StateText({ t, children }: { t: Tone; children: ReactNode }) {
  return (
    <HStack gap="6px">
      <Dot t={t} />
      <Text fontSize="11.5px" color={tone[t]} whiteSpace="nowrap">
        {children}
      </Text>
    </HStack>
  );
}

const NAV = [
  { name: "Documents", icon: FileText },
  { name: "Dashboard", icon: LayoutDashboard },
  { name: "Reconciliation", icon: GitCompareArrows },
  { name: "Reports", icon: TableProperties },
] as const;
export type ScreenName = (typeof NAV)[number]["name"];

/**
 * The left pane.
 *
 * Adapted from the "Sidebar" pattern on 21st.dev (Manu Arora): a quiet strip
 * of icons that widens on hover to show its labels, so the rail costs 68px of
 * the working screen until a person reaches for it. Rebuilt for this product:
 * the world's brass rule marks the current screen, the plan sits at the foot,
 * and every row is a real focusable button, so keyboard users get the wide
 * state by tabbing into it.
 */
export function Rail({
  screen,
  onNavigate,
}: {
  screen: ScreenName;
  onNavigate: (s: ScreenName) => void;
}) {
  return (
    <Box
      as="nav"
      aria-label="Practice"
      position="fixed"
      left="0"
      top="0"
      h="100vh"
      w="68px"
      bg={RAIL}
      color={RAIL_INK}
      borderRight="1px solid rgba(230,226,213,0.10)"
      overflow="hidden"
      zIndex={30}
      transition="width 180ms cubic-bezier(0.2,0,0,1)"
      _hover={{ width: "248px" }}
      _focusWithin={{ width: "248px" }}
      css={{ "&:hover .rail-label": { opacity: 1 }, "&:focus-within .rail-label": { opacity: 1 } }}
    >
      <Flex direction="column" h="100%" py="18px" gap="18px">
        <HStack gap="10px" px="18px" mb="6px">
          <Box
            w="32px"
            h="32px"
            flex="0 0 auto"
            border="1.5px solid currentColor"
            borderRadius="2px"
            display="grid"
            placeItems="center"
            fontSize="12px"
            fontWeight={700}
            letterSpacing="0.02em"
          >
            CA
          </Box>
          <Box className="rail-label" opacity={0} transition="opacity 120ms 40ms linear" whiteSpace="nowrap">
            <Text fontSize="12.5px" fontWeight={700} letterSpacing="0.14em">
              UNPACKER
            </Text>
            <Text fontSize="10px" color="#6f7c7d" letterSpacing="0.1em">
              Test firm
            </Text>
          </Box>
        </HStack>

        <VStack align="stretch" gap="2px">
          <Box px="20px" mb="4px" className="rail-label" opacity={0} transition="opacity 120ms linear">
            <Label color="#6f7c7d">Practice</Label>
          </Box>
          {NAV.map(({ name, icon: Icon }) => {
            const active = screen === name;
            return (
              <chakra.button
                key={name}
                type="button"
                onClick={() => onNavigate(name)}
                aria-current={active ? "page" : undefined}
                title={name}
                display="flex"
                alignItems="center"
                gap="12px"
                h="38px"
                px="18px"
                bg={active ? "rgba(147,116,58,0.14)" : "transparent"}
                borderLeft={active ? `2px solid ${BRASS}` : "2px solid transparent"}
                opacity={active ? 1 : 0.7}
                cursor="pointer"
                _hover={{ opacity: 1, bg: "rgba(230,226,213,0.05)" }}
                _focusVisible={{ outline: `2px solid ${BRASS}`, outlineOffset: "-2px" }}
              >
                <Box flex="0 0 auto" display="grid" placeItems="center" w="17px" h="17px">
                  <Icon size={17} strokeWidth={1.6} color={active ? BRASS : "#cfcabb"} />
                </Box>
                <Text
                  className="rail-label"
                  opacity={0}
                  transition="opacity 120ms 40ms linear"
                  whiteSpace="nowrap"
                  flex="1"
                  minW="0"
                  overflow="hidden"
                  fontSize="12.5px"
                  color={active ? RAIL_INK : "#cfcabb"}
                >
                  {name}
                </Text>
              </chakra.button>
            );
          })}
        </VStack>

        <Box
          mt="auto"
          mx="14px"
          pt="14px"
          borderTop="1px solid rgba(230,226,213,0.12)"
          className="rail-label"
          opacity={0}
          transition="opacity 120ms linear"
          whiteSpace="nowrap"
        >
          <Text fontSize="12px" fontWeight={600}>
            Starter
          </Text>
          <Text fontSize="11px" color="#6f7c7d" mt="2px">
            35 of 100 files this month
          </Text>
          <Box mt="8px" h="3px" bg="rgba(230,226,213,0.16)">
            <Box h="3px" w="35%" bg={BRASS} />
          </Box>
        </Box>

        <chakra.button
          type="button"
          display="flex"
          alignItems="center"
          gap="10px"
          mx="12px"
          px="6px"
          py="6px"
          textAlign="left"
          cursor="pointer"
          _hover={{ bg: "rgba(230,226,213,0.05)" }}
          _focusVisible={{ outline: `2px solid ${BRASS}`, outlineOffset: "0" }}
          title="Account"
        >
          <Box
            w="26px"
            h="26px"
            flex="0 0 auto"
            borderRadius="full"
            bg="rgba(230,226,213,0.14)"
            display="grid"
            placeItems="center"
            fontSize="11px"
            fontWeight={700}
          >
            B
          </Box>
          <Box className="rail-label" opacity={0} transition="opacity 120ms 40ms linear" whiteSpace="nowrap" flex="1">
            <Text fontSize="11.5px">bennynoel333@gmail.com</Text>
            <Text fontSize="10px" color="#6f7c7d">
              Account
            </Text>
          </Box>
          <ChevronDown size={14} className="rail-label" opacity={0} />
        </chakra.button>
      </Flex>
    </Box>
  );
}

/** The shell: fixed left pane, breadcrumb bar, chalk work area. */
export function Shell({
  screen,
  onNavigate,
  breadcrumb,
  action,
  children,
}: {
  screen: ScreenName;
  onNavigate: (s: ScreenName) => void;
  breadcrumb: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <Flex minH="100vh" bg={SHELL} fontFamily="'Segoe UI', system-ui, sans-serif">
      <Rail screen={screen} onNavigate={onNavigate} />

      <Box flex="1" minW="0" ml="68px">
        <Flex
          h="56px"
          align="center"
          px="24px"
          gap="14px"
          borderBottom={`1px solid ${RULE}`}
          bg={SHEET}
        >
          <Text fontSize="12px" color={INK2} flex="1">
            {breadcrumb}
          </Text>
          {action}
          <Button size="sm" variant="outline" borderColor={RULE} color={INK} borderRadius="2px">
            Help &amp; answers
          </Button>
        </Flex>
        <Box bg={SHEET} color={INK} p="24px" minH="844px">
          {children}
        </Box>
      </Box>
    </Flex>
  );
}

export function PageHead({
  eyebrow,
  title,
  meta,
  seal,
}: {
  eyebrow: string;
  title: string;
  meta: string;
  seal?: ReactNode;
}) {
  return (
    <Flex align="flex-start" gap="18px">
      <Box flex="1" minW="0">
        <Label>{eyebrow}</Label>
        <Heading size="3xl" fontSize="26px" fontWeight={600} letterSpacing="-0.01em" mt="4px">
          {title}
        </Heading>
        <Text fontSize="12px" color={INK2} mt="2px">
          {meta}
        </Text>
      </Box>
      {seal}
    </Flex>
  );
}



