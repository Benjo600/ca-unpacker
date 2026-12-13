import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { Inbox, LayoutDashboard, LogOut } from "lucide-react";
import { supabase } from "../../lib/supabase";

/**
 * The support desk has its own URL (/ops) and its own shell rather than living
 * inside the operator console. It answers the same operator account, but the
 * queue is a full-screen workspace: it can later be pointed at its own host
 * without moving any page.
 */
export default function OpsShell() {
  const navigate = useNavigate();

  async function handleLogout() {
    try {
      await supabase.auth.signOut();
    } finally {
      // Even if the sign-out call fails, the operator must not be stuck here.
      navigate("/login", { replace: true });
    }
  }

  return (
    <div className="min-h-dvh bg-paper-bright">
      <header className="border-b border-white/8 bg-desk text-desk-ink">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-4 px-6 py-4">
          <Link to="/ops" className="font-display text-xl tracking-tight text-paper no-underline">
            CA Unpacker
          </Link>
          <span className="rounded-full bg-accent/20 px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.16em] text-paper">
            Support desk
          </span>

          <nav className="ml-auto flex flex-wrap items-center gap-1">
            <NavLink
              to="/ops"
              end
              className={({ isActive }) =>
                `flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-semibold no-underline transition ${
                  isActive ? "bg-white/10 text-paper" : "text-desk-ink hover:bg-white/6 hover:text-paper"
                }`
              }
            >
              <Inbox className="h-4 w-4" strokeWidth={2} /> Queue
            </NavLink>
            <Link
              to="/admin"
              className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-semibold text-desk-ink no-underline transition hover:bg-white/6 hover:text-paper"
            >
              <LayoutDashboard className="h-4 w-4" strokeWidth={2} /> Operator console
            </Link>
            <button
              type="button"
              onClick={handleLogout}
              className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-semibold text-desk-ink transition hover:bg-white/6 hover:text-paper"
            >
              <LogOut className="h-4 w-4" strokeWidth={2} /> Log out
            </button>
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-6 py-8">
        <Outlet />
      </main>
    </div>
  );
}
