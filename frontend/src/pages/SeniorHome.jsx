import React, { useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import VitalsChart from "../components/VitalsChart";

export default function SeniorHome() {
  const { user, token, showToast } = useAuth();
  const [visits, setVisits] = useState([]);
  const [vitals, setVitals] = useState([]);
  const p = user.profile || {};

  useEffect(() => {
    apiRequest("/api/visits", { token }).then((r) => setVisits(r.visits || [])).catch(() => {});
    apiRequest(`/api/vitals?senior_id=${user.id}`, { token }).then((r) => setVitals(r.vitals || [])).catch(() => {});
  }, [user.id]);

  const sendSos = async () => {
    try {
      const res = await apiRequest("/api/senior/sos", { method: "POST", token, body: { message: "Urgent SOS pressed." } });
      showToast(`SOS sent to ${res.notified_count} contact(s)!`);
    } catch (err) { showToast(err.message, true); }
  };

  return (
    <div className="stack">
      <div className="card"><h2>Hello, {p.elder_name || user.name} 🙏</h2><p className="mut">{p.address}</p></div>
      <div className="card sos-card">
        <button className="danger sos-btn" onClick={sendSos}>SOS — Alert Family &amp; Coordinator</button>
      </div>
      <div className="grid-2">
        <div className="card">
          <h3>💊 Current Medicines</h3>
          <p>{p.medicines || "No medicines listed."}</p>
          <h3>🏥 Doctor &amp; Hospital</h3>
          <p>{p.doctor_name} {p.hospital}</p>
        </div>
        <div className="card">
          <h3>📅 Upcoming Visits</h3>
          {visits.map((v) => (
            <div key={v.id} className="list-item"><strong>{v.task_type}</strong> <span className="badge info">{v.status}</span><div>{v.scheduled_date}</div></div>
          ))}
        </div>
      </div>
      <div className="card"><h3>Vitals</h3><VitalsChart vitals={vitals} /></div>
    </div>
  );
}
