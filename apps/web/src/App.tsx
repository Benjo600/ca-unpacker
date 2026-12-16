import { Component, lazy, Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import AdminMfa from "./pages/AdminMfa";
import AdminGuard from "./components/AdminGuard";
import AdminLayout from "./components/AdminLayout";
import AppLayout from "./components/AppLayout";
import AuthGuard from "./components/AuthGuard";
import Login from "./pages/Login";
import ResetPassword from "./pages/ResetPassword";
import Signup from "./pages/Signup";
import HomeRedirect from "./pages/HomeRedirect";
import OpsShell from "./pages/support/OpsShell";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const SupportList = lazy(() => import("./pages/SupportList"));
const SupportThread = lazy(() => import("./pages/SupportThread"));
const OpsQueue = lazy(() => import("./pages/support/OpsQueue"));
const OpsThread = lazy(() => import("./pages/support/OpsThread"));
const Features = lazy(() => import("./pages/admin/Features"));
const Overview = lazy(() => import("./pages/admin/Overview"));
const ReleaseEditor = lazy(() => import("./pages/admin/ReleaseEditor"));
const Releases = lazy(() => import("./pages/admin/Releases"));
const UserDetail = lazy(() => import("./pages/admin/UserDetail"));
const Users = lazy(() => import("./pages/admin/Users"));

// Keep the surrounding signed-in layout usable when one page is loading.
class DeferredPage extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (this.state.failed) {
      return (
        <section className="docket" role="alert">
          <h2>This page couldn’t load</h2>
          <p className="muted">Reload to try again, or use the navigation to open another page.</p>
          <button type="button" className="btn btn-ink" onClick={() => window.location.reload()}>
            Reload page
          </button>
        </section>
      );
    }
    return (
      <Suspense fallback={<p className="muted" role="status">Loading page…</p>}>
        {this.props.children}
      </Suspense>
    );
  }
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<HomeRedirect />} />
      <Route path="/signup" element={<Signup />} />
      <Route path="/admin-mfa" element={<AuthGuard><AdminMfa /></AuthGuard>} />
      <Route path="/login" element={<Login />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route
        path="/app"
        element={
          <AuthGuard>
            <AppLayout />
          </AuthGuard>
        }
      >
        <Route index element={<DeferredPage key="Dashboard"><Dashboard /></DeferredPage>} />
        <Route path="support" element={<DeferredPage key="SupportList"><SupportList /></DeferredPage>} />
        <Route path="support/:id" element={<DeferredPage key="SupportThread"><SupportThread /></DeferredPage>} />
      </Route>
      <Route
        path="/ops"
        element={
          <AdminGuard>
            <OpsShell />
          </AdminGuard>
        }
      >
        <Route index element={<DeferredPage key="OpsQueue"><OpsQueue /></DeferredPage>} />
        <Route path=":id" element={<DeferredPage key="OpsThread"><OpsThread /></DeferredPage>} />
      </Route>
      <Route
        path="/admin"
        element={
          <AdminGuard>
            <AdminLayout />
          </AdminGuard>
        }
      >
        <Route index element={<DeferredPage key="Overview"><Overview /></DeferredPage>} />
        <Route path="features" element={<DeferredPage key="Features"><Features /></DeferredPage>} />
        <Route path="users" element={<DeferredPage key="Users"><Users /></DeferredPage>} />
        <Route path="users/:id" element={<DeferredPage key="UserDetail"><UserDetail /></DeferredPage>} />
        <Route path="releases" element={<DeferredPage key="Releases"><Releases /></DeferredPage>} />
        <Route path="releases/new" element={<DeferredPage key="ReleaseEditor"><ReleaseEditor /></DeferredPage>} />
        <Route path="releases/:id" element={<DeferredPage key="ReleaseEditor"><ReleaseEditor /></DeferredPage>} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
