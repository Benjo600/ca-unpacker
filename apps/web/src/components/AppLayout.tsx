import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { LifeBuoy, LayoutDashboard, LogOut, Shield } from "lucide-react";
import { probeIsAdmin } from "../lib/admin";
import { SUPPORT_READ_EVENT, listTickets } from "../lib/support";
import { supabase } from "../lib/supabase";

export default function AppLayout() {
  const navigate = useNavigate();
  const [isAdmin, setIsAdmin] = useState(false);
  const [unread, setUnread] = useState(0);

  useEffect(() => {
    probeIsAdmin().then(setIsAdmin).catch(() => setIsAdmin(false));
  }, []);

  useEffect(() => {
    let active = true;
    async function loadUnread() {
      try {
        const data = await listTickets({ scope: "org", limit: 1 });
        if (active) setUnread(data.counts.unread);
      } catch {
        // the badge is a convenience; a failed count must not break the shell
      }
    }
    void loadUnread();
    const timer = window.setInterval(() => void loadUnread(), 60_000);
    // Opening a thread marks it read on the server; drop the badge at once
    // instead of waiting up to a minute for the next poll.
    const onRead = () => {
      setUnread(0);
      void loadUnread();
    };
    const onFocus = () => void loadUnread();
    window.addEventListener(SUPPORT_READ_EVENT, onRead);
    window.addEventListener("focus", onFocus);
    return () => {
      active = false;
      window.clearInterval(timer);
      window.removeEventListener(SUPPORT_READ_EVENT, onRead);
      window.removeEventListener("focus", onFocus);
    };
  }, []);

  async function handleLogout() {
    await supabase.auth.signOut();
    navigate("/login", { replace: true });
  }

  return (
    <div className="flex min-h-dvh bg-paper-bright">
      <aside className="flex w-64 shrink-0 flex-col border-r border-rule/80 bg-desk text-desk-ink">
        <div className="border-b border-white/8 px-6 py-6">
          <Link to="/app" className="font-display text-xl tracking-tight text-paper no-underline">
            CA Unpacker
          </Link>
          <p className="mt-1 text-[10px] font-bold uppercase tracking-[0.18em] text-desk-ink/70">
            Firm account
          </p>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          <NavLink
            to="/app"
            end
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-semibold no-underline transition ${
                isActive
                  ? "bg-accent/20 text-paper"
                  : "text-desk-ink hover:bg-white/6 hover:text-paper"
              }`
            }
          >
            <LayoutDashboard className="h-4 w-4 shrink-0 opacity-80" strokeWidth={2} />
            Usage
          </NavLink>
          <NavLink
            to="/app/support"
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-semibold no-underline transition ${
                isActive
                  ? "bg-accent/20 text-paper"
                  : "text-desk-ink hover:bg-white/6 hover:text-paper"
              }`
            }
          >
            <LifeBuoy className="h-4 w-4 shrink-0 opacity-80" strokeWidth={2} />
            Support
            {unread > 0 ? (
              <>
                <span
                  aria-hidden
                  className="ml-auto rounded-full bg-accent px-2 py-0.5 text-[10px] font-bold text-paper"
                >
                  {unread}
                </span>
                <span className="sr-only">{unread} unread</span>
              </>
            ) : null}
          </NavLink>
          {isAdmin ? (
            <Link
              to="/admin"
              className="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-semibold text-desk-ink no-underline transition hover:bg-white/6 hover:text-paper"
            >
              <Shield className="h-4 w-4 shrink-0 opacity-80" strokeWidth={2} />
              Operator console
            </Link>
          ) : null}
        </nav>

        <div className="border-t border-white/8 p-3">
          <button
            type="button"
            onClick={handleLogout}
            className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-semibold text-desk-ink transition hover:bg-white/6 hover:text-paper"
          >
            <LogOut className="h-4 w-4" strokeWidth={2} />
            Log out
          </button>
        </div>
      </aside>

      <div className="min-w-0 flex-1 overflow-auto">
        <div className="mx-auto max-w-5xl px-6 py-10 sm:px-10">
          <Outlet />
        </div>
      </div>
    </div>
  );
}
