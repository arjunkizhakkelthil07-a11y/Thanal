import React, { useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import VitalsChart from "../components/VitalsChart";

const DEFAULT_TASK_FEES = {
  "Hospital escort": 800,
  "Pharmacy refill": 300,
  "Bill payment": 250,
  "Post-discharge checkup": 600,
};

export default function FamilyDashboard() {
  const { user, setUser, token, meta, showToast } = useAuth();
  const taskFees = meta?.task_fees && Object.keys(meta.task_fees).length > 0 ? meta.task_fees : DEFAULT_TASK_FEES;
  const [visits, setVisits] = useState([]);
  const [vitals, setVitals] = useState([]);
  const [docs, setDocs] = useState([]);
  const [coords, setCoords] = useState([]);
  const [taskType, setTaskType] = useState("Hospital escort");
  const [corId, setCorId] = useState("");
  const [schedDate, setSchedDate] = useState(() => new Date(Date.now() + 86400000).toISOString().slice(0, 10));
  const [upiId, setUpiId] = useState("");
  const [instructions, setInstructions] = useState("");
  const [sys, setSys] = useState("");
  const [dia, setDia] = useState("");
  const [sug, setSug] = useState("");
  const [linkIdent, setLinkIdent] = useState("");

  const seniorId = user.linked_seniors?.[0]?.user_id;

  const load = async () => {
    const [vRes, cRes] = await Promise.all([
      apiRequest("/api/visits", { token }),
      apiRequest("/api/coordinators?verified=1", { token }),
    ]);
    setVisits(vRes.visits || []);
    setCoords(cRes.coordinators || []);
    if (seniorId) {
      const [vtRes, dRes] = await Promise.all([
        apiRequest(`/api/vitals?senior_id=${seniorId}`, { token }),
        apiRequest(`/api/documents?senior_id=${seniorId}`, { token }),
      ]);
      setVitals(vtRes.vitals || []);
      setDocs(dRes.documents || []);
    }
  };

  useEffect(() => { load().catch(() => {}); }, [seniorId]);

  const requestVisit = async (e) => {
    e.preventDefault();
    try {
      const res = await apiRequest("/api/visits", {
        method: "POST", token,
        body: { senior_id: seniorId, coordinator_id: corId ? Number(corId) : null, task_type: taskType, scheduled_date: schedDate, upi_id: upiId, instructions },
      });
      showToast("Visit requested. Complete payment to hold funds in escrow.");
      load();
      await startRazorpayVisitPayment(res.visit.id);
    } catch (err) { showToast(err.message, true); }
  };

  const startRazorpayVisitPayment = async (visitId) => {
    try {
      const order = await apiRequest(`/api/visits/${visitId}/payment/order`, { method: "POST", token });
      if (!window.Razorpay) {
        await new Promise((resolve, reject) => {
          const script = document.createElement("script");
          script.src = "https://checkout.razorpay.com/v1/checkout.js";
          script.onload = resolve;
          script.onerror = () => reject(new Error("Unable to load Razorpay Checkout."));
          document.body.appendChild(script);
        });
      }
      const checkout = new window.Razorpay({
        key: order.key_id,
        amount: order.amount,
        currency: order.currency,
        name: "Thanal",
        description: "Care visit escrow payment",
        order_id: order.order_id,
        handler: async (payment) => {
          try {
            await apiRequest(`/api/visits/${visitId}/payment/verify`, {
              method: "POST",
              token,
              body: {
                razorpay_order_id: payment.razorpay_order_id,
                razorpay_payment_id: payment.razorpay_payment_id,
                razorpay_signature: payment.razorpay_signature,
              },
            });
            showToast("Payment verified. Funds are held in escrow.");
            load();
          } catch (err) {
            showToast(err.message, true);
          }
        },
        prefill: { name: user.name, email: user.email || "", contact: user.mobile || "" },
        theme: { color: "#0f4c45" },
      });
      checkout.open();
    } catch (err) {
      showToast(err.message, true);
    }
  };

  const visitAction = async (id, body) => {
    try {
      await apiRequest(`/api/visits/${id}/action`, { method: "POST", token, body });
      showToast("Visit updated.");
      load();
    } catch (err) { showToast(err.message, true); }
  };

  const addVital = async (e) => {
    e.preventDefault();
    try {
      await apiRequest("/api/vitals", { method: "POST", token, body: { senior_id: seniorId, systolic: Number(sys), diastolic: Number(dia), sugar: Number(sug) } });
      setSys(""); setDia(""); setSug("");
      showToast("Vitals saved.");
      load();
    } catch (err) { showToast(err.message, true); }
  };

  const linkSenior = async (e) => {
    e.preventDefault();
    try {
      const res = await apiRequest("/api/family/link-senior", { method: "POST", token, body: { identifier: linkIdent } });
      setUser(res.user);
      setLinkIdent("");
      showToast(res.message);
    } catch (err) { showToast(err.message, true); }
  };

  return (
    <div className="stack">
      {!seniorId && (
        <div className="card">
          <h2>Link Senior Citizen Account</h2>
          <form onSubmit={linkSenior} className="row">
            <input placeholder="Senior email or mobile" value={linkIdent} onChange={(e) => setLinkIdent(e.target.value)} required style={{ maxWidth: 280 }} />
            <button type="submit" className="primary">Link account</button>
          </form>
        </div>
      )}
      <div className="grid-2">
        <div className="card">
          <h2>Request a Visit (UPI Escrow)</h2>
          <form onSubmit={requestVisit} className="stack">
            <label className="field">Service
              <select value={taskType} onChange={(e) => setTaskType(e.target.value)}>
                {Object.entries(taskFees).map(([k, v]) => <option key={k} value={k}>{k} (₹{v})</option>)}
              </select>
            </label>
            <label className="field">Coordinator
              <select value={corId} onChange={(e) => setCorId(e.target.value)}>
                <option value="">Any verified coordinator</option>
                {coords.map((c) => <option key={c.id} value={c.id}>{c.name} — {c.service_area}</option>)}
              </select>
            </label>
            <label className="field">Date<input type="date" value={schedDate} onChange={(e) => setSchedDate(e.target.value)} required /></label>
            <label className="field">UPI ID<input placeholder="yourname@upi" value={upiId} onChange={(e) => setUpiId(e.target.value)} required /></label>
            <label className="field">Instructions<textarea value={instructions} onChange={(e) => setInstructions(e.target.value)} /></label>
            <button type="submit" className="primary">Confirm &amp; Pay Securely</button>
          </form>
        </div>
        <div className="card">
          <h2>Vitals Tracking</h2>
          <VitalsChart vitals={vitals} />
          {seniorId && (
            <form onSubmit={addVital} className="row" style={{ marginTop: 12 }}>
              <input type="number" placeholder="Sys" value={sys} onChange={(e) => setSys(e.target.value)} style={{ width: 80 }} required />
              <input type="number" placeholder="Dia" value={dia} onChange={(e) => setDia(e.target.value)} style={{ width: 80 }} required />
              <input type="number" placeholder="Sugar" value={sug} onChange={(e) => setSug(e.target.value)} style={{ width: 90 }} required />
              <button type="submit">Add</button>
            </form>
          )}
        </div>
      </div>
      <div className="card">
        <h2>Live Visit Log ({visits.length})</h2>
        {visits.map((v) => (
          <div key={v.id} className="list-item">
            <div className="list-item-main">
              <div className="row"><strong>{v.task_type}</strong> <span className="badge info">{v.status}</span> <span className="badge gold">₹{v.amount}</span></div>
              <div className="mut">{v.scheduled_date} · {v.coordinator ? v.coordinator.name : "Open request"}</div>
              {v.visit_note && <div className="banner ok" style={{ marginTop: 6 }}>{v.visit_note}</div>}
            </div>
            <div className="row">
              {v.status === "completed" && <button className="primary sm" onClick={() => visitAction(v.id, { action: "confirm" })}>Confirm &amp; Release</button>}
              {["completed", "in_progress"].includes(v.status) && <button className="danger sm" onClick={() => visitAction(v.id, { action: "dispute", reason: prompt("Dispute reason:") || "Issue" })}>Dispute</button>}
            </div>
          </div>
        ))}
        {docs.length > 0 && <p className="mut">Encrypted documents on file: {docs.length}</p>}
      </div>
    </div>
  );
}
