import { useState } from "react";
import { Button } from "@chakra-ui/react";
import { BRASS, Shell, type ScreenName } from "./chrome";
import { ClientFile, Dashboard, Reconciliation, Reports, Workspace } from "./screens";

const TITLES: Record<ScreenName, string> = {
  Documents: "Clients / Sharma Textiles Pvt Ltd / Jul 2026",
  Dashboard: "Practice / Dashboard",
  Reconciliation: "Practice / Reconciliation",
  Reports: "Practice / Reports",
};

/**
 * Five screens in one world. The rail switches between them so the language
 * can be judged on navigation, density and state rather than on one lucky
 * screen.
 */
export function WorldApp() {
  const [screen, setScreen] = useState<ScreenName>("Documents");
  const [view, setView] = useState<"file" | "workspace">("file");

  return (
    <Shell
      screen={screen}
      onNavigate={(next) => {
        setScreen(next);
        if (next === "Documents") setView("file");
      }}
      breadcrumb={screen === "Documents" ? (view === "file" ? TITLES.Documents : "Clients / Sharma Textiles Pvt Ltd / Jul 2026 / Workspace") : TITLES[screen]}
      action={
        screen === "Documents" ? (
          <Button
            size="sm"
            variant="outline"
            borderColor="rgba(147,116,58,0.5)"
            color="#121a1c"
            borderRadius="2px"
            onClick={() => setView(view === "file" ? "workspace" : "file")}
          >
            {view === "file" ? "Open workspace" : "Back to client"}
          </Button>
        ) : null
      }
    >
      {screen === "Documents" ? (
        view === "file" ? (
          <ClientFile />
        ) : (
          <Workspace />
        )
      ) : screen === "Dashboard" ? (
        <Dashboard />
      ) : screen === "Reconciliation" ? (
        <Reconciliation />
      ) : (
        <Reports />
      )}
    </Shell>
  );
}

export const ACCENT = BRASS;
