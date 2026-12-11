import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Provider } from "@/components/setup/provider/provider";
import { WorldApp } from "./WorldApp";

const root = document.getElementById("root");
if (!root) throw new Error("no #root");

createRoot(root).render(
  <StrictMode>
    <Provider forcedTheme="light">
      <WorldApp />
    </Provider>
  </StrictMode>,
);
