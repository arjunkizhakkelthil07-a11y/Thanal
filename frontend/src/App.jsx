import React, { useEffect, useState } from "react";
import { apiRequest } from "./api/client";
import { useAuth } from "./context/AuthContext";
import TopBar from "./components/TopBar";
import NotificationsDrawer from "./components/NotificationsDrawer";
import AuthPage from "./pages/AuthPage";
import FamilyDashboard from "./pages/FamilyDashboard";
import SeniorHome from "./pages/SeniorHome";
import CoordinatorDashboard from "./pages/CoordinatorDashboard";
import StudentDashboard from "./pages/StudentDashboard";
import EmployerDashboard from "./pages/EmployerDashboard";
import AdminDashboard from "./pages/AdminDashboard";

export default function App() {
  const { user, token, toastState } = useAuth();
  const [alertsOpen, setAlertsOpen] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);

  const loadNotifications = () => {
    if (!token) return;
    apiRequest("/api/notifications", { token })
      .then((res) => {
        setNotifications(res.notifications || []);
        setUnreadCount(res.unread_count || 0);
      })
      .catch(() => {});
  };

  useEffect(() => {
    loadNotifications();
  }, [token, user]);

  const renderRoleView = () => {
    if (!user) return <AuthPage />;
    switch (user.role) {
      case "family": return <FamilyDashboard />;
      case "senior": return <SeniorHome />;
      case "coordinator": return <CoordinatorDashboard />;
      case "student":
        return (
          <StudentDashboard
            notifications={notifications}
            unreadCount={unreadCount}
            onRefreshNotifications={loadNotifications}
            mobileMenuOpen={mobileMenuOpen}
            onCloseMobileMenu={() => setMobileMenuOpen(false)}
          />
        );
      case "employer": return <EmployerDashboard />;
      case "admin": return <AdminDashboard />;
      default: return <AuthPage />;
    }
  };

  const isStudent = user && user.role === "student";

  return (
    <>
      <TopBar
        unreadCount={unreadCount}
        onOpenAlerts={() => { loadNotifications(); setAlertsOpen(true); }}
        showMenuBtn={Boolean(isStudent)}
        onToggleMenu={() => setMobileMenuOpen((v) => !v)}
      />
      <main className={isStudent ? "wide-student" : ""}>
        {user && !isStudent && user.role !== "admin" && user.role !== "family" && user.verified_status === "pending" && (
          <div className="banner warn">Verification pending: Admin review is required for your Verified badge.</div>
        )}
        {user && !isStudent && user.role !== "admin" && user.role !== "family" && user.verified_status === "rejected" && (
          <div className="banner bad">
            Verification rejected{user.verification_note ? `: ${user.verification_note}` : ". Please update your profile documents for re-review."}
          </div>
        )}
        {renderRoleView()}
      </main>
      <NotificationsDrawer
        open={alertsOpen}
        notifications={notifications}
        onClose={() => setAlertsOpen(false)}
        onRefresh={loadNotifications}
      />
      {toastState.msg && (
        <div className={`toast ${toastState.isError ? "error" : ""}`} role="status">
          {toastState.msg}
        </div>
      )}
    </>
  );
}
