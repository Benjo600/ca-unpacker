import {
  DownloadIcon,
  FileCheckIcon,
  FileSpreadsheetIcon,
  type LucideIcon,
} from "lucide-react"

import { cn } from "@/lib/utils"

import { Button } from "@/components/ui/button"
import { ButtonWithIcon } from "@/components/ui/button-with-icon"
import {
  NavigationMenu,
  NavigationMenuContent,
  NavigationMenuItem,
  NavigationMenuLink,
  NavigationMenuList,
  NavigationMenuTrigger,
} from "@/components/ui/navigation-menu"
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover"

type NavItem = {
  href: string
  label: string
  description?: string
  icon?: LucideIcon
}

type PlainLink = {
  href: string
  label: string
  submenu: false
}

type SubmenuLink = {
  label: string
  submenu: true
  type: "description" | "simple" | "icon"
  items: NavItem[]
}

type NavLink = PlainLink | SubmenuLink

// Navigation links array to be used in both desktop and mobile menus
const navigationLinks: NavLink[] = [
  { href: "#", label: "Clients", submenu: false },
  {
    label: "Work",
    submenu: true,
    type: "description",
    items: [
      {
        href: "#",
        label: "Documents",
        description:
          "Every file in the month, what was read, and what needs a person.",
      },
      {
        href: "#",
        label: "Import folder",
        description:
          "Duplicates and unreadable scans are named before anything is stored.",
      },
      {
        href: "#",
        label: "Review queue",
        description:
          "Rows that need a decision, with the source page beside them.",
      },
    ],
  },
  {
    label: "Reconciliation",
    submenu: true,
    type: "simple",
    items: [
      { href: "#", label: "Control centre" },
      { href: "#", label: "Exception centre" },
      { href: "#", label: "Run history" },
      { href: "#", label: "Rules & configuration" },
    ],
  },
  {
    label: "Reports",
    submenu: true,
    type: "icon",
    items: [
      { href: "#", label: "Generated packs", icon: FileSpreadsheetIcon },
      { href: "#", label: "Export workbook", icon: DownloadIcon },
      { href: "#", label: "File review", icon: FileCheckIcon },
    ],
  },
]

export default function Navbar() {
  return (
    <header className="border-b px-4 md:px-6">
      <div className="flex h-16 items-center justify-between gap-4 pr-1">
        {/* Left side */}
        <div className="flex items-center gap-2">
          {/* Mobile menu trigger */}
          <Popover>
            <PopoverTrigger asChild>
              <Button
                className="group size-8 md:hidden"
                variant="ghost"
                size="icon"
              >
                <svg
                  className="pointer-events-none"
                  width={16}
                  height={16}
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  xmlns="http://www.w3.org/2000/svg"
                >
                  <path
                    d="M4 12L20 12"
                    className="origin-center -translate-y-[7px] transition-all duration-300 ease-[cubic-bezier(.5,.85,.25,1.1)] group-aria-expanded:translate-x-0 group-aria-expanded:translate-y-0 group-aria-expanded:rotate-[315deg]"
                  />
                  <path
                    d="M4 12H20"
                    className="origin-center transition-all duration-300 ease-[cubic-bezier(.5,.85,.25,1.8)] group-aria-expanded:rotate-45"
                  />
                  <path
                    d="M4 12H20"
                    className="origin-center translate-y-[7px] transition-all duration-300 ease-[cubic-bezier(.5,.85,.25,1.1)] group-aria-expanded:translate-y-0 group-aria-expanded:rotate-[135deg]"
                  />
                </svg>
              </Button>
            </PopoverTrigger>
            <PopoverContent align="start" className="w-64 p-1 md:hidden">
              <NavigationMenu className="max-w-none *:w-full">
                <NavigationMenuList className="flex-col items-start gap-0 md:gap-2">
                  {navigationLinks.map((link, index) => {
                    const next = navigationLinks[index + 1]

                    return (
                      <NavigationMenuItem key={index} className="w-full">
                        {link.submenu ? (
                          <>
                            <div className="text-muted-foreground px-2 py-1.5 text-xs font-medium">
                              {link.label}
                            </div>
                            <ul>
                              {link.items.map((item, itemIndex) => (
                                <li key={itemIndex}>
                                  <NavigationMenuLink
                                    href={item.href}
                                    className="py-1.5"
                                  >
                                    {item.label}
                                  </NavigationMenuLink>
                                </li>
                              ))}
                            </ul>
                          </>
                        ) : (
                          <NavigationMenuLink
                            href={link.href}
                            className="py-1.5"
                          >
                            {link.label}
                          </NavigationMenuLink>
                        )}

                        {/* Add separator between different types of items */}
                        {next &&
                          // Show separator if:
                          // 1. One is submenu and one is simple link OR
                          // 2. Both are submenus but with different types
                          ((!link.submenu && next.submenu) ||
                            (link.submenu && !next.submenu) ||
                            (link.submenu &&
                              next.submenu &&
                              link.type !== next.type)) && (
                            <div
                              role="separator"
                              aria-orientation="horizontal"
                              className="bg-border -mx-1 my-1 h-px w-full"
                            />
                          )}
                      </NavigationMenuItem>
                    )
                  })}
                </NavigationMenuList>
              </NavigationMenu>
            </PopoverContent>
          </Popover>

          {/* Main nav */}
          <div className="flex items-center gap-6">
            {/* Practice brand, sized to match the world shell's rail mark */}
            <a
              href="#"
              className="text-primary hover:text-primary/90 flex items-center gap-2.5"
            >
              <span className="border-current grid size-8 shrink-0 place-items-center rounded-[2px] border-[1.5px] text-xs font-bold tracking-[0.02em]">
                CA
              </span>
              <span className="flex flex-col leading-none">
                <span className="text-[12.5px] font-bold tracking-[0.14em]">
                  UNPACKER
                </span>
                <span className="text-muted-foreground mt-[3px] text-[10px] tracking-[0.1em]">
                  Test firm
                </span>
              </span>
            </a>

            {/* Navigation menu */}
            <div className="max-md:hidden">
              <NavigationMenu>
                <NavigationMenuList>
                  {navigationLinks.map((link, index) => (
                    <NavigationMenuItem key={index}>
                      {link.submenu ? (
                        <>
                          <NavigationMenuTrigger className="text-muted-foreground hover:text-primary bg-transparent px-2 py-1.5 font-medium">
                            {link.label}
                          </NavigationMenuTrigger>
                          <NavigationMenuContent>
                            <ul
                              className={cn(
                                "grid w-[400px] gap-1 p-3 md:w-[440px]",
                                link.type === "description" && "md:grid-cols-1"
                              )}
                            >
                              {link.items.map((item, itemIndex) => (
                                <li key={itemIndex}>
                                  <NavigationMenuLink asChild>
                                    <a
                                      href={item.href}
                                      className="hover:bg-accent hover:text-accent-foreground focus:bg-accent focus:text-accent-foreground block space-y-1 rounded-md p-3 leading-none no-underline transition-colors outline-none select-none"
                                    >
                                      {/* Display icon if present */}
                                      {link.type === "icon" && item.icon && (
                                        <div className="flex items-center gap-2">
                                          <item.icon
                                            size={16}
                                            className="text-foreground opacity-60"
                                            aria-hidden="true"
                                          />
                                          <div className="text-sm leading-none font-medium">
                                            {item.label}
                                          </div>
                                        </div>
                                      )}

                                      {/* Display label with description if present */}
                                      {link.type === "description" &&
                                        item.description && (
                                          // Wrapped: this registry's link is a flex row,
                                          // so the description goes in its own column
                                          <div className="w-full space-y-1">
                                            <div className="text-sm leading-none font-medium">
                                              {item.label}
                                            </div>
                                            <p className="text-muted-foreground line-clamp-2 text-sm leading-snug">
                                              {item.description}
                                            </p>
                                          </div>
                                        )}

                                      {/* Display simple label if simple type */}
                                      {link.type === "simple" && (
                                        <div className="text-sm leading-none font-medium">
                                          {item.label}
                                        </div>
                                      )}
                                    </a>
                                  </NavigationMenuLink>
                                </li>
                              ))}
                            </ul>
                          </NavigationMenuContent>
                        </>
                      ) : (
                        <NavigationMenuLink asChild>
                          <a
                            href={link.href}
                            className="text-muted-foreground hover:text-primary px-2 py-1.5 font-medium"
                          >
                            {link.label}
                          </a>
                        </NavigationMenuLink>
                      )}
                    </NavigationMenuItem>
                  ))}
                </NavigationMenuList>
                {/* viewport comes from NavigationMenu itself in this registry version */}
              </NavigationMenu>
            </div>
          </div>
        </div>

        {/* Right side */}
        <div className="flex items-center gap-2">
          {/* Help and Account return on wide screens; the mobile sheet carries the nav */}
          <div className="hidden items-center gap-2 md:flex">
            <Button asChild variant="ghost" size="sm" className="text-sm">
              <a href="#">Help</a>
            </Button>
            <Button asChild variant="ghost" size="sm" className="text-sm">
              <a href="#">Account</a>
            </Button>
          </div>
          <ButtonWithIcon>Build pack</ButtonWithIcon>
        </div>
      </div>
    </header>
  )
}



