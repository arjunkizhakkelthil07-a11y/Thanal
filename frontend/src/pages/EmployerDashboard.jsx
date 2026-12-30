import React, { useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";

export default function EmployerDashboard() {
  const { user, token, showToast } = useAuth();
  const [jobs, setJobs] = useState([]);
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("Catering & serving");
  const [location, setLocation] = useState(user.profile?.location || "Thrissur");
  const [jobDate, setJobDate] = useState(() => new Date(Date.now() + 172800000).toISOString().slice(0, 10));
  const [pay, setPay] = useState(800);

  const load = () => apiRequest("/api/jobs?mine=1", { token }).then((r) => setJobs(r.jobs || [])).catch(() => {});
  useEffect(() => { load(); }, []);

  const postJob = async (e) => {
    e.preventDefault();
    try {
      const res = await apiRequest("/api/jobs", {
        method: "POST", token,
        body: { title, category, location, job_date: jobDate, pay: Number(pay), workers_needed: 2 },
      });
      setTitle("");
      showToast(res.message);
      load();
    } catch (err) { showToast(err.message, true); }
  };

  const payApp = async (appId) => {
    const upi = prompt("Enter payer UPI ID:");
    if (!upi) return;
    try {
      await apiRequest(`/api/applications/${appId}/action`, { method: "POST", token, body: { action: "pay", upi_id: upi } });
      showToast("Payment recorded.");
      load();
    } catch (err) { showToast(err.message, true); }
  };

  const editJob = async (job) => {
    const title = window.prompt("Update job title", job.title);
    if (!title) return;
    const pay = window.prompt("Update pay", String(job.pay));
    if (!pay) return;
    try {
      const res = await apiRequest("/api/jobs", {
        method: "PUT",
        token,
        body: { job_id: job.id, title: title.trim(), pay: Number(pay) },
      });
      showToast(res.message);
      load();
    } catch (err) { showToast(err.message, true); }
  };

  const deleteJob = async (job) => {
    if (!window.confirm(`Delete "${job.title}"?`)) return;
    try {
      const res = await apiRequest(`/api/jobs?job_id=${job.id}`, { method: "DELETE", token });
      showToast(res.message);
      load();
    } catch (err) { showToast(err.message, true); }
  };

  return (
    <div className="stack">
      {user.verified_status !== "verified" && (
        <div className="banner warn">Your employer profile is pending Admin verification. New jobs stay held until verified.</div>
      )}
      <div className="card">
        <h2>Post a Short-Term Job</h2>
        <form onSubmit={postJob} className="form-grid">
          <input placeholder="Job title" required value={title} onChange={(e) => setTitle(e.target.value)} />
          <select value={category} onChange={(e) => setCategory(e.target.value)}>
            <option>Catering &amp; serving</option><option>Poster distribution</option><option>Stage decoration</option><option>Lights &amp; sound</option>
          </select>
          <input placeholder="Location" required value={location} onChange={(e) => setLocation(e.target.value)} />
          <input type="date" required value={jobDate} onChange={(e) => setJobDate(e.target.value)} />
          <input type="number" required value={pay} onChange={(e) => setPay(e.target.value)} />
          <button type="submit" className="primary">Post Job</button>
        </form>
      </div>
      <div className="card">
        <h2>My Jobs</h2>
        {jobs.map((j) => (
          <div key={j.id} className="list-item" style={{ display: "block" }}>
            <strong>{j.title}</strong> <span className="badge info">{j.status}</span> · ₹{j.pay}
            {["open", "pending_verification"].includes(j.status) && (
              <span className="row" style={{ display: "inline-flex", marginLeft: 8 }}>
                <button type="button" className="sm ghost" onClick={() => editJob(j)}>Edit</button>
                <button type="button" className="sm ghost" onClick={() => deleteJob(j)}>Delete</button>
              </span>
            )}
            {(j.applications || []).map((a) => (
              <div key={a.id} className="row between" style={{ marginTop: 6 }}>
                <span>{a.student_name} ({a.status})</span>
                {a.status !== "paid" && <button className="primary sm" onClick={() => payApp(a.id)}>Pay via UPI</button>}
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}
