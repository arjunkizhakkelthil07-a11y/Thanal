import React, { useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";

export default function CoordinatorDashboard() {
  const { user, token, showToast } = useAuth();
  const [visits, setVisits] = useState([]);

  const load = () => apiRequest("/api/visits", { token }).then((r) => setVisits(r.visits || [])).catch(() => {});
  useEffect(() => { load(); }, []);

  const act = async (id, body) => {
    try {
      await apiRequest(`/api/visits/${id}/action`, { method: "POST", token, body });
      showToast("Visit updated.");
      load();
    } catch (err) { showToast(err.message, true); }
  };

  return (
    <div className="card">
      <h2>Visit Requests <span className="badge info">{user.verified_status}</span></h2>
      {visits.length === 0 ? <p className="mut">No requests yet.</p> : visits.map((v) => (
        <div key={v.id} className="list-item">
          <div className="list-item-main">
            <strong>{v.task_type}</strong> <span className="badge info">{v.status}</span> <span className="badge gold">₹{v.amount}</span>
            <div className="mut">{v.scheduled_date} · {v.senior_name} ({v.senior_district})</div>
          </div>
          <div className="row">
            {v.status === "requested" && <button className="primary sm" onClick={() => act(v.id, { action: "accept" })}>Accept</button>}
            {v.status === "accepted" && <button className="primary sm" onClick={() => act(v.id, { action: "start" })}>Start</button>}
            {["accepted", "in_progress"].includes(v.status) && (
              <button className="gold sm" onClick={() => act(v.id, { action: "complete", note: prompt("Visit summary note:") || "Completed" })}>Complete</button>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}
