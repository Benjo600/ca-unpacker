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
import Dashboard from "./pages/Dashboard";
import SupportList from "./pages/SupportList";
import SupportThread from "./pages/SupportThread";
import OpsQueue from "./pages/support/OpsQueue";
import OpsShell from "./pages/support/OpsShell";
import OpsThread from "./pages/support/OpsThread";
import Features from "./pages/admin/Features";
import Overview from "./pages/admin/Overview";
import ReleaseEditor from "./pages/admin/ReleaseEditor";
import Releases from "./pages/admin/Releases";
import UserDetail from "./pages/admin/UserDetail";
import Users from "./pages/admin/Users";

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
        <Route index element={<Dashboard />} />
        <Route path="support" element={<SupportList />} />
        <Route path="support/:id" element={<SupportThread />} />
      </Route>
      <Route
        path="/ops"
        element={
          <AdminGuard>
            <OpsShell />
          </AdminGuard>
        }
      >
        <Route index element={<OpsQueue />} />
        <Route path=":id" element={<OpsThread />} />
      </Route>
      <Route
        path="/admin"
        element={
          <AdminGuard>
            <AdminLayout />
          </AdminGuard>
        }
      >
        <Route index element={<Overview />} />
        <Route path="features" element={<Features />} />
        <Route path="users" element={<Users />} />
        <Route path="users/:id" element={<UserDetail />} />
        <Route path="releases" element={<Releases />} />
        <Route path="releases/new" element={<ReleaseEditor />} />
        <Route path="releases/:id" element={<ReleaseEditor />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
