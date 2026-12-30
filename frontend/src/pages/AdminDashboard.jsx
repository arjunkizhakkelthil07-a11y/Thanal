import React, { useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";

const API_BASE = import.meta.env.VITE_API_BASE || "";

export default function AdminDashboard() {
  const { token, showToast } = useAuth();
  const [tab, setTab] = useState("verification"); // verification | jobs | disputes | transactions | audit
  const [overview, setOverview] = useState({});
  const [queue, setQueue] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [visits, setVisits] = useState([]);
  const [transactions, setTransactions] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);

  // Verification filters
  const [statusFilter, setStatusFilter] = useState("all");
  const [roleFilter, setRoleFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [rejectModal, setRejectModal] = useState(null);
  const [rejectNote, setRejectNote] = useState("");

  const loadAll = async () => {
    const [o, q, j, v, tx, al] = await Promise.all([
      apiRequest("/api/admin/overview", { token }),
      apiRequest("/api/admin/verification-queue", { token }),
      apiRequest("/api/jobs", { token }),
      apiRequest("/api/visits", { token }),
      apiRequest("/api/transactions", { token }),
      apiRequest("/api/admin/audit-logs", { token }),
    ]);
    setOverview(o);
    setQueue(q.users || []);
    setJobs(j.jobs || []);
    setVisits(v.visits || []);
    setTransactions(tx.transactions || []);
    setAuditLogs(al.logs || []);
  };

  useEffect(() => {
    loadAll().catch((err) => showToast(err.message, true));
  }, []);

  const verifyUser = async (uid, decision, note = "") => {
    try {
      await apiRequest(`/api/admin/users/${uid}/verify`, {
        method: "POST",
        token,
        body: { decision, note },
      });
      showToast(`User marked as ${decision}.`);
      setRejectModal(null);
      setRejectNote("");
      loadAll();
    } catch (err) {
      showToast(err.message, true);
    }
  };

  const downloadDoc = async (docId, filename) => {
    try {
      const res = await fetch(`${API_BASE}/api/documents/${docId}/download`, {
        headers: { Authorization: `Bearer ${token}` },
        credentials: "include",
      });
      if (!res.ok) throw new Error("Failed to download document.");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      showToast(err.message, true);
    }
  };

  const moderateJob = async (jobId, action) => {
    try {
      await apiRequest(`/api/admin/jobs/${jobId}/moderate`, { method: "POST", token, body: { action } });
      showToast(`Job ${action}d.`);
      loadAll();
    } catch (err) {
      showToast(err.message, true);
    }
  };

  const resolveDispute = async (visitId, resolution) => {
    try {
      await apiRequest(`/api/admin/visits/${visitId}/resolve-dispute`, {
        method: "POST",
        token,
        body: { resolution },
      });
      showToast(`Dispute resolved (${resolution}).`);
      loadAll();
    } catch (err) {
      showToast(err.message, true);
    }
  };

  const filteredQueue = queue.filter((u) => {
    if (statusFilter !== "all" && u.verified_status !== statusFilter) return false;
    if (roleFilter !== "all" && u.role !== roleFilter) return false;
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      const hay = `${u.name} ${u.email || ""} ${u.mobile || ""} ${u.role}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  const disputedVisits = visits.filter((v) => v.status === "disputed");

  const statusBadgeClass = (st) => {
    if (st === "verified" || st === "approved" || st === "open" || st === "released" || st === "paid") return "ok";
    if (st === "rejected" || st === "disputed" || st === "cancelled") return "bad";
    return "warn";
  };

  return (
    <div className="stack">
      {/* KPIs */}
      <div className="grid-3">
        <div className="kpi">
          <div className="val">{overview.pending_verifications || 0}</div>
          <div className="lbl">Pending verifications</div>
        </div>
        <div className="kpi">
          <div className="val">₹{overview.escrow_held || 0}</div>
          <div className="lbl">Escrow held (Released: ₹{overview.escrow_released || 0})</div>
        </div>
        <div className="kpi">
          <div className="val">{overview.open_jobs || 0}</div>
          <div className="lbl">Open jobs ({overview.pending_jobs || 0} pending)</div>
        </div>
      </div>

      {/* Admin Sub-Navigation */}
      <nav className="tabs" style={{ borderRadius: 10, border: "1px solid var(--line)" }}>
        <button aria-current={tab === "verification"} onClick={() => setTab("verification")}>
          Verification Queue ({overview.pending_verifications || 0})
        </button>
        <button aria-current={tab === "jobs"} onClick={() => setTab("jobs")}>
          Job Moderation ({overview.pending_jobs || 0})
        </button>
        <button aria-current={tab === "disputes"} onClick={() => setTab("disputes")}>
          Disputes ({overview.disputed_visits || 0})
        </button>
        <button aria-current={tab === "transactions"} onClick={() => setTab("transactions")}>
          Transactions ({transactions.length})
        </button>
        <button aria-current={tab === "audit"} onClick={() => setTab("audit")}>
          Audit Log
        </button>
      </nav>

      {/* VERIFICATION QUEUE */}
      {tab === "verification" && (
        <div className="card">
          <h2>
            <span>Identity &amp; Security Verification Queue</span>
            <button className="sm" onClick={loadAll}>↻ Refresh</button>
          </h2>

          <div className="form-grid" style={{ marginBottom: 14 }}>
            <label className="field">
              Search user
              <input
                placeholder="Name, email, or mobile…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </label>
            <label className="field">
              Verification status
              <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                <option value="all">All statuses</option>
                <option value="pending">Pending only</option>
                <option value="verified">Verified only</option>
                <option value="rejected">Rejected only</option>
              </select>
            </label>
            <label className="field">
              Role
              <select value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)}>
                <option value="all">All roles</option>
                <option value="coordinator">Care Coordinator</option>
                <option value="student">Student</option>
                <option value="employer">Employer</option>
                <option value="senior">Senior Citizen</option>
                <option value="family">NRI Family</option>
              </select>
            </label>
          </div>

          {filteredQueue.length === 0 ? (
            <p className="mut">No users match the selected filters.</p>
          ) : (
            filteredQueue.map((u) => (
              <div key={u.id} className="list-item">
                <div className="list-item-main">
                  <div className="row">
                    <strong>{u.name}</strong>
                    <span className="badge neutral">{u.role}</span>
                    <span className={`badge ${statusBadgeClass(u.verified_status)}`}>
                      {u.verified_status === "verified" ? "✓ Verified" : u.verified_status}
                    </span>
                    {u.email_verified ? (
                      <span className="badge ok">OTP ✓</span>
                    ) : (
                      <span className="badge warn">OTP unverified</span>
                    )}
                  </div>
                  <div className="mut">
                    {u.email || "No email"} · {u.mobile || "No mobile"}
                  </div>
                  {u.profile?.is_minor && (
                    <div className="badge warn" style={{ marginTop: 4 }}>
                      Minor (Age {u.profile.age}) — Guardian: {u.profile.guardian_name || "N/A"} ({u.profile.guardian_phone || "N/A"})
                    </div>
                  )}
                  {u.role === "employer" && u.profile && (
                    <div className="mut">
                      Business: <strong>{u.profile.business_name}</strong> · Reg: {u.profile.registration_no || "N/A"} · {u.profile.location}
                    </div>
                  )}
                  {u.role === "coordinator" && u.profile && (
                    <div className="mut">
                      {u.profile.category} · {u.profile.qualification || "N/A"} · {u.profile.service_area}
                    </div>
                  )}
                  {u.verification_note && <div className="mut">Note: {u.verification_note}</div>}

                  <div className="row" style={{ marginTop: 8 }}>
                    {(u.verification_docs || []).length > 0 ? (
                      u.verification_docs.map((d) => (
                        <button
                          key={d.id}
                          type="button"
                          className="sm"
                          onClick={() => downloadDoc(d.id, d.orig_filename)}
                        >
                          📎 {d.title} ({d.category})
                        </button>
                      ))
                    ) : (
                      <span className="mut">No verification documents uploaded yet.</span>
                    )}
                  </div>
                </div>

                <div className="row">
                  {u.verified_status !== "verified" && (
                    <button
                      className="primary sm"
                      onClick={() => verifyUser(u.id, "verified", "Verified by Thanal Admin.")}
                    >
                      Approve ✓
                    </button>
                  )}
                  {u.verified_status !== "rejected" && (
                    <button
                      className="danger sm"
                      onClick={() => {
                        setRejectModal(u);
                        setRejectNote("");
                      }}
                    >
                      Reject
                    </button>
                  )}
                  {u.verified_status !== "pending" && (
                    <button
                      className="sm"
                      onClick={() => verifyUser(u.id, "pending", "Re-opened for review.")}
                    >
                      Set Pending
                    </button>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* JOB MODERATION */}
      {tab === "jobs" && (
        <div className="card">
          <h2>Job Moderation</h2>
          {jobs.length === 0 ? (
            <p className="mut">No jobs posted yet.</p>
          ) : (
            jobs.map((j) => (
              <div key={j.id} className="list-item">
                <div className="list-item-main">
                  <div className="row">
                    <strong>{j.title}</strong>
                    <span className={`badge ${statusBadgeClass(j.status)}`}>{j.status}</span>
                    <span className="badge gold">₹{j.pay}</span>
                  </div>
                  <div className="mut">
                    {j.employer?.business_name} · {j.job_date} · {j.location}
                  </div>
                </div>
                <div className="row">
                  {j.status === "pending_verification" && (
                    <button className="primary sm" onClick={() => moderateJob(j.id, "approve")}>
                      Approve &amp; Publish
                    </button>
                  )}
                  {j.status !== "cancelled" && (
                    <button className="danger sm" onClick={() => moderateJob(j.id, "cancel")}>
                      Remove
                    </button>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* DISPUTES */}
      {tab === "disputes" && (
        <div className="card">
          <h2>Visit Escrow Disputes</h2>
          {disputedVisits.length === 0 ? (
            <p className="mut">No active disputes.</p>
          ) : (
            disputedVisits.map((v) => (
              <div key={v.id} className="list-item">
                <div className="list-item-main">
                  <strong>Visit #{v.id}: {v.task_type}</strong>{" "}
                  <span className="badge gold">₹{v.amount}</span>
                  <div><strong>Reason:</strong> {v.dispute_reason}</div>
                  <div className="mut">
                    Senior: {v.senior_name} · Coordinator: {v.coordinator ? v.coordinator.name : "None"}
                  </div>
                </div>
                <div className="row">
                  <button className="primary sm" onClick={() => resolveDispute(v.id, "release")}>
                    Release to Coordinator
                  </button>
                  <button className="danger sm" onClick={() => resolveDispute(v.id, "refund")}>
                    Refund to Family
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* TRANSACTIONS */}
      {tab === "transactions" && (
        <div className="card">
          <h2>Platform Escrow &amp; Payout Ledger</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Order / Ref</th>
                  <th>Description</th>
                  <th>From → To</th>
                  <th>Amount</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {transactions.map((tx) => (
                  <tr key={tx.id}>
                    <td>{String(tx.created_at).slice(0, 16).replace("T", " ")}</td>
                    <td><code>{tx.gateway_order_id}</code></td>
                    <td>{tx.description}</td>
                    <td>{tx.payer_name} → {tx.payee_name}</td>
                    <td><strong>₹{tx.amount}</strong></td>
                    <td><span className={`badge ${statusBadgeClass(tx.status)}`}>{tx.status}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* AUDIT LOG */}
      {tab === "audit" && (
        <div className="card">
          <h2>Security &amp; Verification Audit Log</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Actor</th>
                  <th>Action</th>
                  <th>Target</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody>
                {auditLogs.map((l) => (
                  <tr key={l.id}>
                    <td>{String(l.created_at).slice(0, 16).replace("T", " ")}</td>
                    <td>{l.actor_name} ({l.actor_role})</td>
                    <td><code>{l.action}</code></td>
                    <td>{l.target_type} #{l.target_id}</td>
                    <td>{l.details}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* REJECT MODAL */}
      {rejectModal && (
        <div className="backdrop" onClick={(e) => e.target === e.currentTarget && setRejectModal(null)}>
          <div className="modal" role="dialog" aria-modal="true">
            <h2>Reject Verification: {rejectModal.name}</h2>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                verifyUser(rejectModal.id, "rejected", rejectNote);
              }}
              className="stack"
            >
              <label className="field">
                Reason / re-upload instructions
                <textarea
                  required
                  placeholder="e.g., Please upload a clearer Aadhaar / College ID image."
                  value={rejectNote}
                  onChange={(e) => setRejectNote(e.target.value)}
                />
              </label>
              <div className="row">
                <button type="submit" className="danger">Confirm Reject</button>
                <button type="button" onClick={() => setRejectModal(null)}>Cancel</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
