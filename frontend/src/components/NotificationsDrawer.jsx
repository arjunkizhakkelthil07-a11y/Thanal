import React from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";

export default function NotificationsDrawer({ open, notifications, onClose, onRefresh }) {
  const { token, t } = useAuth();
  if (!open) return null;

  const markRead = async () => {
    await apiRequest("/api/notifications/read-all", { method: "POST", token });
    onRefresh();
  };

  return (
    <aside className="drawer" aria-label="Notifications">
      <div className="drawer-head">
        <strong>Alerts &amp; Updates</strong>
        <div className="row">
          <button className="sm" onClick={markRead}>Mark read</button>
          <button className="sm" onClick={onClose}>✕</button>
        </div>
      </div>
      <div className="drawer-body">
        {notifications.length === 0 ? (
          <p className="mut">{t("noData")}</p>
        ) : (
          notifications.map((n) => (
            <div key={n.id} className="list-item">
              <div className="list-item-main">
                <div className="row between">
                  <strong>{n.title}</strong>
                  <span className="badge info">{(n.channel || "app").toUpperCase()}</span>
                </div>
                <div>{n.body}</div>
                <div className="mut">{String(n.created_at).slice(0, 16).replace("T", " ")}</div>
              </div>
            </div>
          ))
        )}
      </div>
    </aside>
  );
}
