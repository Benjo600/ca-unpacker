import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { FolderOpenIcon, RotateCcwIcon } from "lucide-react"

import Navbar from "@/components/navbar/navigation-menu-4"
import { ButtonWithIcon } from "@/components/ui/button-with-icon"

import "../index.css"

const figures = [
  { label: "Extracted rows", value: "190" },
  { label: "Documents", value: "27" },
  { label: "Preflight warnings", value: "6" },
  { label: "Bank match", value: "149" },
]

function NavbarPage() {
  return (
    <div className="bg-background text-foreground min-h-screen overflow-x-hidden">
      <Navbar />

      <main className="mx-auto max-w-5xl px-4 py-8 md:px-6">
        <section className="bg-card rounded-lg border p-5 md:p-6">
          <p className="text-muted-foreground text-[10px] font-semibold tracking-[0.16em] uppercase">
            Jul 2026
          </p>
          <h1 className="mt-1 text-xl font-semibold tracking-[-0.01em] md:text-2xl">
            Sharma Textiles Pvt Ltd
          </h1>
          <p className="text-muted-foreground mt-1 text-xs">
            29AABCS1429B1ZQ &middot; 27 files read, 10 need a decision
          </p>

          <div className="mt-5 grid grid-cols-2 divide-x divide-y overflow-hidden rounded-md border md:grid-cols-4 md:divide-y-0">
            {figures.map((figure) => (
              <div key={figure.label} className="p-3.5">
                <p className="text-muted-foreground text-[10px] font-semibold tracking-[0.16em] uppercase">
                  {figure.label}
                </p>
                <p className="mt-1 font-mono text-2xl leading-none font-semibold">
                  {figure.value}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* Button with icon, both tones on their own ground */}
        <div className="mt-6 flex flex-wrap items-center gap-4">
          <ButtonWithIcon icon={FolderOpenIcon}>Open pack folder</ButtonWithIcon>
          <div className="bg-[#0e1517] rounded-xl p-2">
            <ButtonWithIcon tone="light" icon={RotateCcwIcon}>
              Rebuild
            </ButtonWithIcon>
          </div>
        </div>
      </main>
    </div>
  )
}

const root = document.getElementById("root")

if (!root) {
  throw new Error("Missing #root element")
}

createRoot(root).render(
  <StrictMode>
    <NavbarPage />
  </StrictMode>
)


