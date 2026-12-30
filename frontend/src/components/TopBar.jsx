import React from "react";
import { useAuth } from "../context/AuthContext";
import { IconMenu } from "./Icons";

export default function TopBar({ unreadCount, onOpenAlerts, showMenuBtn = false, onToggleMenu }) {
  const { user, theme, big, t, toggleLang, toggleBig, toggleTheme, signOut } = useAuth();

  return (
    <header className="topbar">
      <div className="brand">
        {showMenuBtn && (
          <button
            type="button"
            className="menu-btn"
            aria-label="Toggle navigation menu"
            onClick={onToggleMenu}
          >
            <IconMenu size={20} />
          </button>
        )}
        <div className="brand-mark" aria-hidden="true">ത</div>
        <div>
          <div>തണൽ Thanal</div>
          <small>{t("brandSub")}</small>
        </div>
      </div>
      <div className="topbar-actions">
        <button onClick={toggleLang}>{t("langBtn")}</button>
        <button aria-pressed={big} onClick={toggleBig}>{t("bigBtn")}</button>
        <button onClick={toggleTheme}>{theme === "dark" ? "☀ Light" : "☾ Dark"}</button>
        {user && (
          <>
            <button onClick={onOpenAlerts}>
              {t("notifBtn")}
              {unreadCount > 0 && <span className="notif-badge">{unreadCount}</span>}
            </button>
            <button onClick={signOut}>{t("signOut")}</button>
          </>
        )}
      </div>
    </header>
  );
}
