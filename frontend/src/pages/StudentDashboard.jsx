import React, { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import {
  IconArrowRight,
  IconBell,
  IconBriefcase,
  IconCalendar,
  IconCheckCircle,
  IconClock,
  IconCreditCard,
  IconDashboard,
  IconFileText,
  IconFilter,
  IconLock,
  IconLogOut,
  IconMapPin,
  IconRupee,
  IconSearch,
  IconSend,
  IconShield,
  IconStar,
  IconTrophy,
  IconUser,
  IconWallet,
  IconX,
  JobCategoryIcon,
} from "../components/Icons";

const DEFAULT_CATEGORIES = [
  "Catering & serving",
  "Poster distribution",
  "Stage decoration",
  "Lights & sound",
  "Event management",
  "Other",
];

const DEFAULT_SLOTS = [
  "Morning (08:00–12:00)",
  "Afternoon (12:00–16:00)",
  "Evening (16:00–20:00)",
  "Night (20:00–23:00)",
  "Weekends",
];

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function statusBadgeClass(status) {
  switch (status) {
    case "paid":
    case "completed":
    case "verified":
    case "approved":
      return "ok";
    case "accepted":
    case "in_progress":
    case "processing":
      return "info";
    case "pending":
    case "pending_verification":
      return "warn";
    case "rejected":
    case "cancelled":
    case "failed":
      return "bad";
    default:
      return "neutral";
  }
}

function formatDateTime(iso) {
  if (!iso) return "—";
  return String(iso).slice(0, 16).replace("T", " ");
}

function getReminderLabel(jobDateStr) {
  if (!jobDateStr) return null;
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const jobDate = new Date(`${jobDateStr}T00:00:00`);
  const diffDays = Math.round((jobDate - today) / 86400000);
  if (diffDays === 0) return { text: "Today", cls: "bad" };
  if (diffDays === 1) return { text: "Tomorrow", cls: "warn" };
  if (diffDays > 1 && diffDays <= 7) return { text: `In ${diffDays} days`, cls: "info" };
  return null;
}

function renderStars(count) {
  const n = Math.max(0, Math.min(5, Math.round(Number(count) || 0)));
  return "★".repeat(n) + "☆".repeat(5 - n);
}

export default function StudentDashboard({
  notifications = [],
  unreadCount = 0,
  onRefreshNotifications,
  mobileMenuOpen = false,
  onCloseMobileMenu,
}) {
  const { user, setUser, token, meta, t, showToast, signOut } = useAuth();
  const [activeTab, setActiveTab] = useState("dashboard");

  const [jobs, setJobs] = useState([]);
  const [appsData, setAppsData] = useState({
    applications: [],
    stats: {
      available_jobs: 0,
      total_applications: 0,
      accepted_jobs: 0,
      completed_jobs: 0,
      total_earnings: 0,
      pending_payments: 0,
    },
    ewyl: {
      year: new Date().getFullYear(),
      days_completed: 0,
      days_scheduled: 0,
      days_committed: 0,
      limit: 90,
      total_earned: 0,
      pending_amount: 0,
      earnings_by_job: [],
    },
    payments: [],
    payout_statuses: [],
    has_payout_method: false,
    has_verified_payout_method: false,
    payout_mode: "demo",
    ratings_received: [],
    ewyl_days_used: 0,
    ewyl_limit: 90,
    total_earned: 0,
  });

  // Payment Setup state
  const [payoutMethods, setPayoutMethods] = useState([]);
  const [payoutMode, setPayoutMode] = useState("demo");
  const [providerLabel, setProviderLabel] = useState("Demo Mode (no real money transferred)");
  const [payoutFormType, setPayoutFormType] = useState("bank");
  const [editingPayoutId, setEditingPayoutId] = useState(null);
  const [payoutForm, setPayoutForm] = useState({
    account_holder_name: "",
    account_number: "",
    ifsc_code: "",
    upi_id: "",
    is_default: true,
  });
  const [savingPayout, setSavingPayout] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState(null);

  // Job filters
  const [searchQ, setSearchQ] = useState("");
  const [locFilter, setLocFilter] = useState("");
  const [minPay, setMinPay] = useState("");
  const [catFilter, setCatFilter] = useState("");
  const [dateFilter, setDateFilter] = useState("");
  const [slotFilter, setSlotFilter] = useState("");

  // Rating modal state
  const [rateTarget, setRateTarget] = useState(null);
  const [rateStars, setRateStars] = useState(5);
  const [rateReview, setRateReview] = useState("");
  const [rateBusy, setRateBusy] = useState(false);

  // Change password state
  const [pwForm, setPwForm] = useState({ current_password: "", new_password: "", confirm_password: "" });
  const [pwBusy, setPwBusy] = useState(false);

  // Profile state
  const [profileForm, setProfileForm] = useState({
    name: "",
    mobile: "",
    avatar_data: "",
    age: 20,
    college: "",
    college_id_no: "",
    course: "",
    year_of_study: "",
    experience: "",
    preferred_locations: "",
    skills: [],
    free_slots: [],
    available_days: [],
    guardian_name: "",
    guardian_phone: "",
  });
  const [savingProfile, setSavingProfile] = useState(false);
  const [docs, setDocs] = useState([]);
  const [uploadingDoc, setUploadingDoc] = useState(false);
  const [docCategory, setDocCategory] = useState("College ID");
  const [docTitle, setDocTitle] = useState("");

  const categories = meta?.job_categories || DEFAULT_CATEGORIES;
  const districts = meta?.districts || ["Thrissur", "Kochi", "Thiruvananthapuram", "Kozhikode", "Kottayam"];
  const timeSlots = meta?.time_slots || DEFAULT_SLOTS;

  useEffect(() => {
    const p = user?.profile || {};
    setProfileForm({
      name: user?.name || "",
      mobile: user?.mobile || "",
      avatar_data: user?.avatar_data || "",
      age: p.age ?? 20,
      college: p.college || "",
      college_id_no: p.college_id_no || "",
      course: p.course || "",
      year_of_study: p.year_of_study || "",
      experience: p.experience || "",
      preferred_locations: (p.preferred_locations || []).join(", "),
      skills: p.skills || [],
      free_slots: p.free_slots || [],
      available_days: p.available_days || [],
      guardian_name: p.guardian_name || "",
      guardian_phone: p.guardian_phone || "",
    });
  }, [user]);

  const loadData = useCallback(
    async (overrides = null) => {
      const f = overrides || {
        q: searchQ,
        location: locFilter,
        min_pay: minPay,
        category: catFilter,
        date: dateFilter,
        time_slot: slotFilter,
      };
      const qs = new URLSearchParams();
      if (f.q) qs.set("q", f.q.trim());
      if (f.location) qs.set("location", f.location.trim());
      if (f.min_pay) qs.set("min_pay", f.min_pay);
      if (f.category) qs.set("category", f.category);
      if (f.date) qs.set("date", f.date);
      if (f.time_slot) qs.set("time_slot", f.time_slot);

      setLoading(true);
      setError("");
      try {
        const [jRes, aRes, dRes, pRes] = await Promise.all([
          apiRequest(`/api/jobs?${qs.toString()}`, { token }),
          apiRequest("/api/jobs/my-applications", { token }),
          apiRequest("/api/documents", { token }).catch(() => ({ documents: [] })),
          apiRequest("/api/student/payout-methods", { token }).catch(() => ({
            payout_methods: [],
            payout_mode: "demo",
            provider_label: "Demo Mode (no real money transferred)",
          })),
        ]);
        setJobs(jRes.jobs || []);
        setAppsData(aRes);
        setDocs(dRes.documents || []);
        setPayoutMethods(pRes.payout_methods || []);
        setPayoutMode(pRes.payout_mode || "demo");
        setProviderLabel(pRes.provider_label || "Demo Mode (no real money transferred)");
      } catch (err) {
        setError(err.message || "Failed to load student dashboard data.");
      } finally {
        setLoading(false);
      }
    },
    [token, searchQ, locFilter, minPay, catFilter, dateFilter, slotFilter]
  );

  useEffect(() => {
    loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  const navigate = (tab) => {
    setActiveTab(tab);
    if (tab === "notifications" && onRefreshNotifications) {
      onRefreshNotifications();
    }
    if (onCloseMobileMenu) onCloseMobileMenu();
  };

  const handleFilterSubmit = (e) => {
    e.preventDefault();
    loadData();
  };

  const handleClearFilters = () => {
    setSearchQ("");
    setLocFilter("");
    setMinPay("");
    setCatFilter("");
    setDateFilter("");
    setSlotFilter("");
    loadData({ q: "", location: "", min_pay: "", category: "", date: "", time_slot: "" });
  };

  const acceptJob = async (jobId) => {
    setBusyId(`accept-${jobId}`);
    try {
      const res = await apiRequest(`/api/jobs/${jobId}/accept`, {
        method: "POST",
        token,
        body: {},
      });
      showToast(res.message || "Application submitted!");
      await loadData();
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setBusyId(null);
    }
  };

  const withdrawApp = async (jobId) => {
    if (!window.confirm("Withdraw from this job? The slot will be reopened for other students.")) return;
    setBusyId(`withdraw-${jobId}`);
    try {
      const res = await apiRequest(`/api/jobs/${jobId}/withdraw`, {
        method: "POST",
        token,
        body: {},
      });
      showToast(res.message || "Application withdrawn.");
      await loadData();
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setBusyId(null);
    }
  };

  const submitRating = async (e) => {
    e.preventDefault();
    if (!rateTarget) return;
    setRateBusy(true);
    try {
      const res = await apiRequest(`/api/jobs/${rateTarget.job_id}/rate`, {
        method: "POST",
        token,
        body: { stars: rateStars, review: rateReview },
      });
      showToast(res.message || "Review submitted.");
      setRateTarget(null);
      setRateStars(5);
      setRateReview("");
      await loadData();
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setRateBusy(false);
    }
  };

  const toggleChip = (field, value) => {
    setProfileForm((prev) => {
      const cur = prev[field] || [];
      const next = cur.includes(value) ? cur.filter((x) => x !== value) : [...cur, value];
      return { ...prev, [field]: next };
    });
  };

  const handlePhotoChange = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
      showToast("Please select a PNG, JPEG, or WebP image.", true);
      return;
    }
    if (file.size > 280 * 1024) {
      showToast("Please pick an image smaller than 280 KB.", true);
      return;
    }
    const reader = new FileReader();
    reader.onload = () => setProfileForm((prev) => ({ ...prev, avatar_data: String(reader.result || "") }));
    reader.readAsDataURL(file);
  };

  const saveProfile = async (e) => {
    e.preventDefault();
    setSavingProfile(true);
    try {
      const payload = {
        ...profileForm,
        age: Number(profileForm.age) || 20,
        preferred_locations: profileForm.preferred_locations
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      };
      const res = await apiRequest("/api/profile", { method: "PUT", token, body: payload });
      setUser(res.user);
      showToast(res.message || "Profile updated.");
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setSavingProfile(false);
    }
  };

  const handleUploadDoc = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingDoc(true);
    try {
      const base64 = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || ""));
        reader.onerror = () => reject(new Error("Could not read file."));
        reader.readAsDataURL(file);
      });
      await apiRequest("/api/documents", {
        method: "POST",
        token,
        body: {
          filename: file.name,
          mime_type: file.type,
          content_base64: base64,
          category: docCategory,
          title: docTitle.trim() || `${docCategory} – ${file.name}`,
          is_verification_doc: true,
        },
      });
      setDocTitle("");
      showToast("Verification document uploaded for Admin review.");
      await loadData();
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setUploadingDoc(false);
      e.target.value = "";
    }
  };

  const handleChangePassword = async (e) => {
    e.preventDefault();
    if (pwForm.new_password !== pwForm.confirm_password) {
      showToast("New password and confirmation do not match.", true);
      return;
    }
    setPwBusy(true);
    try {
      const res = await apiRequest("/api/auth/password/change", {
        method: "POST",
        token,
        body: {
          current_password: pwForm.current_password,
          new_password: pwForm.new_password,
        },
      });
      setPwForm({ current_password: "", new_password: "", confirm_password: "" });
      showToast(res.message || "Password changed successfully.");
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setPwBusy(false);
    }
  };

  const markAllNotificationsRead = async () => {
    try {
      await apiRequest("/api/notifications/read-all", { method: "POST", token });
      if (onRefreshNotifications) onRefreshNotifications();
      showToast("All notifications marked as read.");
    } catch (err) {
      showToast(err.message, true);
    }
  };

  const statusLabel = (s) => {
    const map = {
      accepted: t("statusAccepted"),
      in_progress: t("statusInProgress"),
      completed: t("statusCompleted"),
      paid: t("statusPaid"),
      pending: t("statusPending"),
      processing: t("statusProcessing"),
      failed: t("statusFailed"),
      rejected: t("statusRejected"),
      withdrawn: t("statusWithdrawn"),
    };
    return map[s] || s;
  };

  const resetPayoutForm = () => {
    setEditingPayoutId(null);
    setPayoutForm({
      account_holder_name: user?.name || "",
      account_number: "",
      ifsc_code: "",
      upi_id: "",
      is_default: payoutMethods.length === 0,
    });
  };

  const savePayoutMethod = async (e) => {
    e.preventDefault();
    setSavingPayout(true);
    try {
      const payload =
        payoutFormType === "bank"
          ? {
              method_type: "bank",
              account_holder_name: payoutForm.account_holder_name.trim(),
              ...(payoutForm.account_number.trim() ? { account_number: payoutForm.account_number.trim() } : {}),
              ifsc_code: payoutForm.ifsc_code.trim().toUpperCase(),
              is_default: payoutForm.is_default,
            }
          : {
              method_type: "upi",
              account_holder_name: payoutForm.account_holder_name.trim() || user?.name || "",
              upi_id: payoutForm.upi_id.trim().toLowerCase(),
              is_default: payoutForm.is_default,
            };
      const path = editingPayoutId
        ? `/api/student/payout-methods/${editingPayoutId}`
        : "/api/student/payout-methods";
      const res = await apiRequest(path, {
        method: editingPayoutId ? "PUT" : "POST",
        token,
        body: payload,
      });
      showToast(res.message || "Payout method saved.");
      resetPayoutForm();
      await loadData();
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setSavingPayout(false);
    }
  };

  const editPayoutMethod = (pm) => {
    setEditingPayoutId(pm.id);
    setPayoutFormType(pm.method_type);
    setPayoutForm({
      account_holder_name: pm.account_holder_name || "",
      account_number: "",
      ifsc_code: pm.ifsc_code || "",
      upi_id: pm.upi_id || "",
      is_default: pm.is_default,
    });
  };

  const verifyPayoutMethod = async (pmId) => {
    setBusyId(`verify-pm-${pmId}`);
    try {
      const res = await apiRequest(`/api/student/payout-methods/${pmId}/verify`, {
        method: "POST",
        token,
        body: {},
      });
      showToast(res.message || "Verification updated.");
      await loadData();
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setBusyId(null);
    }
  };

  const setDefaultPayoutMethod = async (pmId) => {
    try {
      await apiRequest(`/api/student/payout-methods/${pmId}`, {
        method: "PUT",
        token,
        body: { is_default: true },
      });
      showToast("Default payout method updated.");
      await loadData();
    } catch (err) {
      showToast(err.message, true);
    }
  };

  const deletePayoutMethod = async (pmId) => {
    if (!window.confirm("Remove this payout method from your account?")) return;
    try {
      const res = await apiRequest(`/api/student/payout-methods/${pmId}`, {
        method: "DELETE",
        token,
      });
      showToast(res.message || "Payout method removed.");
      if (editingPayoutId === pmId) resetPayoutForm();
      await loadData();
    } catch (err) {
      showToast(err.message, true);
    }
  };

  const stats = appsData.stats || {};
  const ewyl = appsData.ewyl || {};
  const ewylCompleted = ewyl.days_completed ?? appsData.ewyl_days_used ?? 0;
  const ewylLimit = ewyl.limit ?? appsData.ewyl_limit ?? 90;
  const ewylScheduled = ewyl.days_scheduled ?? 0;
  const pct = Math.min(100, Math.round((ewylCompleted / (ewylLimit || 90)) * 100));
  const hasPayoutMethod = payoutMethods.length > 0 || appsData.has_payout_method;
  const payoutStatuses = appsData.payout_statuses || [];

  const upcomingSchedule = useMemo(
    () =>
      (appsData.applications || [])
        .filter((a) => ["accepted", "in_progress"].includes(a.status) && a.job_status !== "cancelled")
        .sort((a, b) => `${a.job_date} ${a.start_time}`.localeCompare(`${b.job_date} ${b.start_time}`)),
    [appsData.applications]
  );

  const completedSchedule = useMemo(
    () =>
      (appsData.applications || []).filter(
        (a) => ["completed", "paid"].includes(a.status) && a.job_status !== "cancelled"
      ),
    [appsData.applications]
  );

  const renderJobBoard = (compact = false) => {
    const displayedJobs = compact ? jobs.slice(0, 4) : jobs;
    return (
      <div className="card">
        <div className="sd-card-head">
          <h2>
            <IconBriefcase size={19} />
            <span>{compact ? "Available Part-Time Jobs" : "Browse All Part-Time Jobs"}</span>
          </h2>
          {compact ? (
            <button type="button" className="sd-link-btn" onClick={() => navigate("browse")}>
              View All Jobs <IconArrowRight size={14} />
            </button>
          ) : (
            <span className="badge neutral">{jobs.length} open</span>
          )}
        </div>

        <form onSubmit={handleFilterSubmit}>
          <div className="sd-search-row">
            <div className="sd-search-wrap">
              <IconSearch size={16} />
              <input
                placeholder={t("searchPlaceholder")}
                value={searchQ}
                onChange={(e) => setSearchQ(e.target.value)}
              />
            </div>
            <button type="submit" className="primary">
              <IconFilter size={15} style={{ verticalAlign: "middle", marginRight: 6 }} />
              {t("applyFilters")}
            </button>
          </div>
          <div className="sd-filters">
            <select aria-label="Category" value={catFilter} onChange={(e) => setCatFilter(e.target.value)}>
              <option value="">{t("allCategories")}</option>
              {categories.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
            <select aria-label="Location" value={locFilter} onChange={(e) => setLocFilter(e.target.value)}>
              <option value="">All Locations</option>
              {districts.map((d) => (
                <option key={d} value={d}>{d}</option>
              ))}
            </select>
            <select aria-label="Minimum Pay" value={minPay} onChange={(e) => setMinPay(e.target.value)}>
              <option value="">Min Pay</option>
              <option value="300">₹300+</option>
              <option value="500">₹500+</option>
              <option value="750">₹750+</option>
              <option value="1000">₹1,000+</option>
              <option value="1500">₹1,500+</option>
            </select>
            <input aria-label="Date" type="date" value={dateFilter} onChange={(e) => setDateFilter(e.target.value)} />
            <select aria-label="Working Hours" value={slotFilter} onChange={(e) => setSlotFilter(e.target.value)}>
              <option value="">{t("allSlots")}</option>
              <option value="Morning">Morning</option>
              <option value="Afternoon">Afternoon</option>
              <option value="Evening">Evening</option>
              <option value="Night">Night</option>
            </select>
          </div>
        </form>

        {loading ? (
          <p className="empty-state">{t("loading")}</p>
        ) : displayedJobs.length === 0 ? (
          <div className="empty-state">
            <p>{t("noJobsMatch")}</p>
            <button type="button" className="sm" onClick={handleClearFilters}>
              {t("clearFilters")}
            </button>
          </div>
        ) : (
          <div className="sd-job-list">
            {displayedJobs.map((j) => {
              const myApp = j.my_application;
              const blockedByMinor = user.profile?.is_minor && !user.profile?.guardian_consent_ok;
              const canApply =
                !myApp &&
                j.status === "open" &&
                !j.already_started &&
                !j.is_full &&
                !j.conflict_with &&
                !blockedByMinor;

              return (
                <div key={j.id} className="sd-job-card">
                  <div className="sd-job-icon">
                    <JobCategoryIcon category={j.category} size={22} />
                  </div>
                  <div className="sd-job-body">
                    <div className="sd-job-title">
                      <span>{j.title}</span>
                      {j.employer?.verified_status === "verified" && (
                        <span className="badge ok">✓ Verified</span>
                      )}
                      {j.matches_location && <span className="badge gold">Preferred</span>}
                    </div>
                    <div className="sd-job-meta">
                      <span><IconMapPin size={13} /> {j.location}</span>
                      <span><IconCalendar size={13} /> {j.job_date}</span>
                      <span><IconClock size={13} /> {j.start_time}–{j.end_time}</span>
                    </div>
                    {j.description && <p className="sd-job-desc">{j.description}</p>}
                    {j.conflict_with && !myApp && (
                      <div className="mut" style={{ color: "var(--bad)", marginTop: 4, fontSize: "0.82em" }}>
                        Schedule conflict with “{j.conflict_with}”
                      </div>
                    )}
                  </div>
                  <div className="sd-job-right">
                    <div className="sd-job-pay">
                      ₹{j.pay} <small>/ day</small>
                    </div>
                    {myApp && myApp.status !== "withdrawn" ? (
                      <span className={`badge ${statusBadgeClass(myApp.status)}`}>
                        {statusLabel(myApp.status)}
                      </span>
                    ) : j.already_started ? (
                      <span className="badge neutral">Started</span>
                    ) : j.is_full ? (
                      <span className="badge neutral">Full</span>
                    ) : j.conflict_with ? (
                      <span className="badge bad">Conflict</span>
                    ) : (
                      <button
                        type="button"
                        className={`primary sm ${busyId === `accept-${j.id}` ? "is-loading" : ""}`}
                        disabled={!canApply || busyId === `accept-${j.id}`}
                        onClick={() => acceptJob(j.id)}
                      >
                        {busyId === `accept-${j.id}` ? <span className="btn-spinner" /> : null}
                        {t("applyNow")}
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="sd-shell">
      {/* Mobile backdrop */}
      <div
        className={`sd-drawer-backdrop ${mobileMenuOpen ? "open" : ""}`}
        onClick={onCloseMobileMenu}
        aria-hidden="true"
      />

      {/* Left Sidebar (10 items matching reference) */}
      <aside className={`sd-sidebar ${mobileMenuOpen ? "open" : ""}`} aria-label="Student navigation">
        <div className="sd-sidebar-head">
          {user.avatar_data ? (
            <img className="sd-avatar" src={user.avatar_data} alt={user.name} />
          ) : (
            <div className="sd-avatar" aria-hidden="true">
              {(user.name || "S").slice(0, 1).toUpperCase()}
            </div>
          )}
          <div className="sd-user-meta">
            <div className="welcome">Welcome back,</div>
            <div className="name">{user.name}</div>
            <div className="role">{t("role_student")}</div>
          </div>
          <button
            type="button"
            className="sd-sidebar-close"
            aria-label="Close navigation menu"
            onClick={onCloseMobileMenu}
          >
            <IconX size={18} />
          </button>
        </div>

        <nav className="sd-nav">
          <button type="button" aria-current={activeTab === "dashboard"} onClick={() => navigate("dashboard")}>
            <IconDashboard size={18} />
            <span className="nav-label">Dashboard</span>
          </button>
          <button type="button" aria-current={activeTab === "browse"} onClick={() => navigate("browse")}>
            <IconBriefcase size={18} />
            <span className="nav-label">Browse Jobs</span>
          </button>
          <button type="button" aria-current={activeTab === "apps"} onClick={() => navigate("apps")}>
            <IconSend size={18} />
            <span className="nav-label">{t("stuTabApps")}</span>
            {(appsData.applications?.length || 0) > 0 && (
              <span className="nav-badge">{appsData.applications.length}</span>
            )}
          </button>
          <button type="button" aria-current={activeTab === "schedule"} onClick={() => navigate("schedule")}>
            <IconCalendar size={18} />
            <span className="nav-label">{t("stuTabSchedule")}</span>
            {upcomingSchedule.length > 0 && (
              <span className="nav-badge">{upcomingSchedule.length}</span>
            )}
          </button>
          <button
            type="button"
            aria-current={activeTab === "earnings" || activeTab === "payments"}
            onClick={() => navigate("earnings")}
          >
            <IconWallet size={18} />
            <span className="nav-label">Earnings &amp; Payments</span>
          </button>
          <button type="button" aria-current={activeTab === "ratings"} onClick={() => navigate("ratings")}>
            <IconStar size={18} />
            <span className="nav-label">Ratings &amp; Reviews</span>
          </button>
          <button type="button" aria-current={activeTab === "notifications"} onClick={() => navigate("notifications")}>
            <IconBell size={18} />
            <span className="nav-label">Notifications</span>
            {unreadCount > 0 && <span className="nav-badge warn">{unreadCount}</span>}
          </button>
          <button type="button" aria-current={activeTab === "profile"} onClick={() => navigate("profile")}>
            <IconUser size={18} />
            <span className="nav-label">My Profile</span>
          </button>
          <button type="button" aria-current={activeTab === "password"} onClick={() => navigate("password")}>
            <IconLock size={18} />
            <span className="nav-label">Change Password</span>
          </button>
          <button type="button" className="logout" onClick={signOut}>
            <IconLogOut size={18} />
            <span className="nav-label">{t("signOut")}</span>
          </button>
        </nav>
      </aside>

      {/* Main Content Area */}
      <div className="sd-main">
        {/* Verification Alert Banner */}
        <div
          className={`sd-verify-banner ${
            user.verified_status === "verified" ? "ok" : user.verified_status === "rejected" ? "bad" : ""
          }`}
        >
          <div className="sd-verify-left">
            <div className="sd-verify-icon">
              <IconShield size={18} />
            </div>
            <span>
              {user.verified_status === "verified"
                ? "Account Verified: Your Verified badge is active across Thanal."
                : user.verified_status === "rejected"
                ? `Verification rejected${user.verification_note ? `: ${user.verification_note}` : ". Please update your profile documents."}`
                : "Verification pending: Admin review is required for your Verified badge."}
            </span>
          </div>
          {user.verified_status !== "verified" && (
            <button type="button" className="sd-link-btn" onClick={() => navigate("profile")}>
              Profile &amp; Verification <IconArrowRight size={15} />
            </button>
          )}
        </div>

        {user.profile?.is_minor && !user.profile?.guardian_consent_ok && (
          <div className="banner bad" style={{ marginBottom: 0 }}>
            Under-18 student: Admin approval of parent/guardian consent is required before accepting jobs.
          </div>
        )}

        {error && (
          <div className="banner bad row between" style={{ marginBottom: 0 }}>
            <span>{error}</span>
            <button type="button" className="sm" onClick={() => loadData()}>{t("retry")}</button>
          </div>
        )}

        {/* ==================== DASHBOARD OVERVIEW ==================== */}
        {activeTab === "dashboard" && (
          <>
            {/* Kerala EWYL Tracker */}
            <div className="sd-ewyl">
              <div className="row between">
                <strong style={{ fontSize: "1.05em" }}>{t("ewylTitle")}</strong>
                <span className="badge ok">
                  {ewylCompleted} / {ewylLimit} {t("ewylCompletedDays")}
                </span>
              </div>
              <div className="sd-ewyl-track" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
                <div className="sd-ewyl-fill" style={{ width: `${pct}%` }} />
              </div>
              <div className="row between mut" style={{ fontSize: "0.88em" }}>
                <span>
                  Total earned: <strong style={{ color: "var(--pri)" }}>₹{stats.total_earnings ?? appsData.total_earned ?? 0}</strong>
                </span>
                <span>
                  {ewylScheduled > 0 ? `+${ewylScheduled} ${t("ewylScheduledNote")} · ` : ""}
                  {pct}% of annual limit
                </span>
              </div>
            </div>

            {/* 6 Statistics Cards */}
            <div className="sd-kpis" aria-label="Dashboard statistics">
              <div className="sd-kpi">
                <div className="sd-kpi-icon"><IconBriefcase size={19} /></div>
                <div>
                  <div className="sd-kpi-val">{stats.available_jobs ?? jobs.length}</div>
                  <div className="sd-kpi-lbl">{t("kpiAvailableJobs")}</div>
                </div>
              </div>
              <div className="sd-kpi">
                <div className="sd-kpi-icon"><IconSend size={19} /></div>
                <div>
                  <div className="sd-kpi-val">{stats.total_applications ?? 0}</div>
                  <div className="sd-kpi-lbl">{t("kpiTotalApps")}</div>
                </div>
              </div>
              <div className="sd-kpi">
                <div className="sd-kpi-icon"><IconCheckCircle size={19} /></div>
                <div>
                  <div className="sd-kpi-val green">{stats.accepted_jobs ?? 0}</div>
                  <div className="sd-kpi-lbl">{t("kpiAcceptedJobs")}</div>
                </div>
              </div>
              <div className="sd-kpi">
                <div className="sd-kpi-icon"><IconTrophy size={19} /></div>
                <div>
                  <div className="sd-kpi-val green">{stats.completed_jobs ?? 0}</div>
                  <div className="sd-kpi-lbl">{t("kpiCompletedJobs")}</div>
                </div>
              </div>
              <div className="sd-kpi">
                <div className="sd-kpi-icon"><IconRupee size={19} /></div>
                <div>
                  <div className="sd-kpi-val green">₹{stats.total_earnings ?? 0}</div>
                  <div className="sd-kpi-lbl">{t("kpiTotalEarnings")}</div>
                </div>
              </div>
              <div className="sd-kpi">
                <div className="sd-kpi-icon gold"><IconWallet size={19} /></div>
                <div>
                  <div className="sd-kpi-val gold">₹{stats.pending_payments ?? 0}</div>
                  <div className="sd-kpi-lbl">{t("kpiPendingPayments")}</div>
                </div>
              </div>
            </div>

            {/* 60% / 40% Main Layout */}
            <div className="sd-main-grid">
              <div>{renderJobBoard(true)}</div>

              <div className="sd-right-col">
                {/* Upcoming Work */}
                <div className="card">
                  <div className="sd-card-head">
                    <h2>
                      <IconCalendar size={18} />
                      <span>Upcoming Work</span>
                    </h2>
                    <button type="button" className="sd-link-btn" onClick={() => navigate("schedule")}>
                      View All <IconArrowRight size={14} />
                    </button>
                  </div>
                  {upcomingSchedule.length === 0 ? (
                    <div className="empty-state" style={{ padding: "16px 8px" }}>
                      No upcoming shifts yet. Apply for a job to see it here!
                    </div>
                  ) : (
                    upcomingSchedule.slice(0, 3).map((a) => {
                      const reminder = getReminderLabel(a.job_date);
                      return (
                        <div key={a.id} className="sd-upcoming-box">
                          <div className="row between" style={{ marginBottom: 4 }}>
                            <strong style={{ fontSize: "0.95em" }}>{a.title}</strong>
                            <span className={`badge ${reminder ? reminder.cls : statusBadgeClass(a.status)}`}>
                              {reminder ? reminder.text : statusLabel(a.status)}
                            </span>
                          </div>
                          <div className="sd-job-meta">
                            <span><IconCalendar size={12} /> {a.job_date}</span>
                            <span><IconClock size={12} /> {a.start_time}–{a.end_time}</span>
                            <span><IconMapPin size={12} /> {a.location}</span>
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>

                {/* Earnings & Payments */}
                <div className="card">
                  <div className="sd-card-head">
                    <h2>
                      <IconWallet size={18} />
                      <span>Earnings &amp; Payments</span>
                    </h2>
                    <button type="button" className="sd-link-btn" onClick={() => navigate("earnings")}>
                      {t("viewDetails")} <IconArrowRight size={14} />
                    </button>
                  </div>
                  <div className="sd-earn-total">₹{stats.total_earnings ?? 0}</div>
                  <div className="mut" style={{ fontSize: "0.84em" }}>Total completed earnings</div>
                  <div className="sd-pending-pill">
                    <IconClock size={14} />
                    Pending: ₹{stats.pending_payments ?? 0}
                  </div>
                  <div className="row" style={{ marginTop: 14 }}>
                    <button type="button" className="primary sm" onClick={() => navigate("payments")}>
                      <IconCreditCard size={14} style={{ verticalAlign: "middle", marginRight: 6 }} />
                      {hasPayoutMethod ? "Manage Payment Setup" : t("setupPayments")}
                    </button>
                  </div>
                </div>

                {/* Quick Links */}
                <div className="card">
                  <div className="sd-card-head" style={{ marginBottom: 10 }}>
                    <h2>Quick Links</h2>
                  </div>
                  <div className="sd-quick-links">
                    <button type="button" className="sd-quick-btn" onClick={() => navigate("profile")}>
                      <IconUser size={19} />
                      <span>My Profile</span>
                    </button>
                    <button type="button" className="sd-quick-btn" onClick={() => navigate("apps")}>
                      <IconFileText size={19} />
                      <span>My Applications</span>
                    </button>
                    <button type="button" className="sd-quick-btn" onClick={() => navigate("earnings")}>
                      <IconCreditCard size={19} />
                      <span>Payment History</span>
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </>
        )}

        {/* ==================== BROWSE JOBS ==================== */}
        {activeTab === "browse" && renderJobBoard(false)}

        {/* ==================== MY APPLICATIONS ==================== */}
        {activeTab === "apps" && (
          <div className="card">
            <div className="sd-card-head">
              <h2><IconSend size={18} /> <span>{t("stuTabApps")}</span></h2>
              <span className="badge neutral">{appsData.applications?.length || 0}</span>
            </div>
            {loading ? (
              <p className="empty-state">{t("loading")}</p>
            ) : (appsData.applications || []).length === 0 ? (
              <p className="empty-state">{t("noData")}</p>
            ) : (
              appsData.applications.map((a) => (
                <div key={a.id} className="list-item">
                  <div className="list-item-main">
                    <div className="row">
                      <strong>{a.title}</strong>
                      <span className={`badge ${statusBadgeClass(a.status)}`}>{statusLabel(a.status)}</span>
                      <span className="badge neutral">{a.category}</span>
                    </div>
                    <div className="sd-job-meta">
                      <span>{a.business_name}</span>
                      <span><IconCalendar size={13} /> {a.job_date} ({a.start_time}–{a.end_time})</span>
                      <span><IconMapPin size={13} /> {a.location}</span>
                      <span>Applied: {formatDateTime(a.created_at)}</span>
                    </div>
                    {a.employer_note && <div className="mut">Employer update: {a.employer_note}</div>}
                    {a.employer_rating && (
                      <div className="mut">
                        Employer rated you: <span className="stars">{renderStars(a.employer_rating.stars)}</span>{" "}
                        {a.employer_rating.review && `“${a.employer_rating.review}”`}
                      </div>
                    )}
                  </div>
                  <div className="row">
                    <strong>₹{a.pay}</strong>
                    {a.can_withdraw && (
                      <button
                        type="button"
                        className="sm danger"
                        disabled={busyId === `withdraw-${a.job_id}`}
                        onClick={() => withdrawApp(a.job_id)}
                      >
                        {t("withdraw")}
                      </button>
                    )}
                    {a.can_rate && (
                      <button
                        type="button"
                        className="sm gold"
                        onClick={() => {
                          setRateTarget(a);
                          setRateStars(5);
                          setRateReview("");
                        }}
                      >
                        Rate Employer
                      </button>
                    )}
                    {a.my_rating && <span className="badge gold">Rated {a.my_rating.stars}/5</span>}
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {/* ==================== MY SCHEDULE ==================== */}
        {activeTab === "schedule" && (
          <div className="grid-2">
            <div className="card">
              <div className="sd-card-head">
                <h2><IconCalendar size={18} /> <span>Upcoming Accepted Jobs</span></h2>
              </div>
              {upcomingSchedule.length === 0 ? (
                <p className="empty-state">No upcoming shifts booked yet.</p>
              ) : (
                upcomingSchedule.map((a) => {
                  const reminder = getReminderLabel(a.job_date);
                  return (
                    <div key={a.id} className="sd-upcoming-box">
                      <div className="row between">
                        <strong>{a.title}</strong>
                        <span className={`badge ${reminder ? reminder.cls : statusBadgeClass(a.status)}`}>
                          {reminder ? reminder.text : statusLabel(a.status)}
                        </span>
                      </div>
                      <div className="sd-job-meta">
                        <span><IconCalendar size={13} /> {a.job_date}</span>
                        <span><IconClock size={13} /> {a.start_time}–{a.end_time}</span>
                        <span><IconMapPin size={13} /> {a.location}</span>
                      </div>
                      <div className="row between" style={{ marginTop: 4 }}>
                        <span className="mut">
                          Employer: <strong>{a.business_name}</strong>
                          {a.employer_mobile ? ` · ${a.employer_mobile}` : ""}
                        </span>
                        <strong style={{ color: "var(--pri)" }}>₹{a.pay}</strong>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
            <div className="card">
              <div className="sd-card-head">
                <h2><IconTrophy size={18} /> <span>Completed Work</span></h2>
              </div>
              {completedSchedule.length === 0 ? (
                <p className="empty-state">No completed shifts yet.</p>
              ) : (
                completedSchedule.map((a) => (
                  <div key={a.id} className="list-item">
                    <div className="list-item-main">
                      <div className="row">
                        <strong>{a.title}</strong>
                        <span className={`badge ${statusBadgeClass(a.status)}`}>{statusLabel(a.status)}</span>
                      </div>
                      <div className="sd-job-meta">
                        <span>{a.business_name}</span>
                        <span><IconCalendar size={13} /> {a.job_date} ({a.start_time}–{a.end_time})</span>
                      </div>
                    </div>
                    <strong>₹{a.pay}</strong>
                  </div>
                ))
              )}
            </div>
          </div>
        )}

        {/* ==================== EARNINGS & PAYMENTS ==================== */}
        {activeTab === "earnings" && (
          <div className="stack">
            <div className="card">
              <div className="row between">
                <div>
                  <strong>Payout Destination</strong>
                  <div className="mut">
                    {hasPayoutMethod
                      ? `${payoutMethods.length} payout method(s) saved (${payoutMode === "demo" ? "Demo Mode" : "Live Provider"})`
                      : "No payout method configured yet. Set up Bank Account or UPI to receive payouts."}
                  </div>
                </div>
                <button type="button" className="primary sm" onClick={() => navigate("payments")}>
                  {hasPayoutMethod ? "Manage Payment Setup" : t("setupPayments")}
                </button>
              </div>
            </div>

            <div className="grid-3">
              <div className="sd-kpi">
                <div className="sd-kpi-val">{ewylCompleted} / {ewylLimit}</div>
                <div className="sd-kpi-lbl">EWYL Days ({ewyl.year || new Date().getFullYear()})</div>
              </div>
              <div className="sd-kpi">
                <div className="sd-kpi-val green">₹{stats.total_earnings ?? 0}</div>
                <div className="sd-kpi-lbl">Completed Payments</div>
              </div>
              <div className="sd-kpi">
                <div className="sd-kpi-val gold">₹{stats.pending_payments ?? 0}</div>
                <div className="sd-kpi-lbl">Pending Payments</div>
              </div>
            </div>

            <div className="card">
              <h2>Earnings by Job</h2>
              {(ewyl.earnings_by_job || []).length === 0 ? (
                <p className="empty-state">No completed or paid jobs recorded yet.</p>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Job</th>
                        <th>Employer</th>
                        <th>Date</th>
                        <th>EWYL</th>
                        <th>Status</th>
                        <th>Amount</th>
                      </tr>
                    </thead>
                    <tbody>
                      {ewyl.earnings_by_job.map((row) => (
                        <tr key={row.job_id}>
                          <td><strong>{row.title}</strong></td>
                          <td>{row.business_name}</td>
                          <td>{row.job_date}</td>
                          <td>{row.ewyl_eligible ? "Eligible" : "No"}</td>
                          <td><span className={`badge ${statusBadgeClass(row.status)}`}>{statusLabel(row.status)}</span></td>
                          <td><strong>₹{row.amount}</strong></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="card">
              <h2>Payment History</h2>
              {(appsData.payments || []).length === 0 ? (
                <p className="empty-state">No payment transactions yet.</p>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Date</th>
                        <th>Job / Description</th>
                        <th>From</th>
                        <th>Order ID</th>
                        <th>Status</th>
                        <th>Amount</th>
                      </tr>
                    </thead>
                    <tbody>
                      {appsData.payments.map((p) => (
                        <tr key={p.id}>
                          <td>{formatDateTime(p.created_at)}</td>
                          <td>{p.job_title}</td>
                          <td>{p.payer_name}</td>
                          <td><code>{p.gateway_payment_id || p.gateway_order_id}</code></td>
                          <td><span className={`badge ${statusBadgeClass(p.status)}`}>{statusLabel(p.status)}</span></td>
                          <td><strong>₹{p.amount}</strong></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}

        {/* ==================== PAYMENT SETUP ==================== */}
        {activeTab === "payments" && (
          <div className="stack">
            <div className="row">
              <button type="button" className="sd-link-btn" onClick={() => navigate("earnings")}>
                ← Back to Earnings &amp; Payments
              </button>
            </div>
            {payoutMode === "demo" ? (
              <div className="banner warn" style={{ marginBottom: 0 }}>
                <strong>Demo Mode Active:</strong> Live payout provider credentials (RazorpayX) are not configured on this server. Payout details are encrypted and saved to the database for testing, and verification/payout statuses are simulated — <strong>no real money is transferred</strong>.
              </div>
            ) : (
              <div className="banner ok" style={{ marginBottom: 0 }}>
                <strong>Live Provider Connected:</strong> {providerLabel}. Payout methods must be verified before payouts are enabled.
              </div>
            )}

            <div className="banner" style={{ marginBottom: 0 }}>
              <strong>Security Notice:</strong> Thanal never asks for or stores debit/credit card numbers, CVVs, ATM/UPI PINs, OTPs, or banking passwords. Bank account numbers are encrypted at rest and displayed masked.
            </div>

            <div className="grid-2">
              <div className="card">
                <h2>
                  <span>{editingPayoutId ? "Edit Payout Method" : "Add Payout Method"}</span>
                  {editingPayoutId && (
                    <button type="button" className="sm" onClick={resetPayoutForm}>Cancel Edit</button>
                  )}
                </h2>

                {!editingPayoutId && (
                  <div className="row" style={{ marginBottom: 12 }}>
                    <button
                      type="button"
                      className={`chip ${payoutFormType === "bank" ? "active" : ""}`}
                      onClick={() => setPayoutFormType("bank")}
                    >
                      Bank Account
                    </button>
                    <button
                      type="button"
                      className={`chip ${payoutFormType === "upi" ? "active" : ""}`}
                      onClick={() => setPayoutFormType("upi")}
                    >
                      UPI ID
                    </button>
                  </div>
                )}

                <form onSubmit={savePayoutMethod} className="stack">
                  {payoutFormType === "bank" ? (
                    <>
                      <label className="field">
                        <span>Account Holder Name</span>
                        <input
                          required
                          minLength={2}
                          placeholder="As shown on bank passbook"
                          value={payoutForm.account_holder_name}
                          onChange={(e) => setPayoutForm({ ...payoutForm, account_holder_name: e.target.value })}
                        />
                      </label>
                      <label className="field">
                        <span>{editingPayoutId ? "New Account Number (leave blank to keep existing)" : "Account Number"}</span>
                        <input
                          type="text"
                          inputMode="numeric"
                          required={!editingPayoutId}
                          placeholder="9 to 18 digits"
                          autoComplete="off"
                          value={payoutForm.account_number}
                          onChange={(e) => setPayoutForm({ ...payoutForm, account_number: e.target.value.replace(/\D/g, "") })}
                        />
                      </label>
                      <label className="field">
                        <span>IFSC Code</span>
                        <input
                          required
                          maxLength={11}
                          placeholder="e.g. SBIN0001234"
                          style={{ textTransform: "uppercase" }}
                          value={payoutForm.ifsc_code}
                          onChange={(e) => setPayoutForm({ ...payoutForm, ifsc_code: e.target.value.toUpperCase() })}
                        />
                      </label>
                    </>
                  ) : (
                    <>
                      <label className="field">
                        <span>Account Holder Name (optional)</span>
                        <input
                          placeholder={user?.name || "Full name"}
                          value={payoutForm.account_holder_name}
                          onChange={(e) => setPayoutForm({ ...payoutForm, account_holder_name: e.target.value })}
                        />
                      </label>
                      <label className="field">
                        <span>UPI ID</span>
                        <input
                          required
                          placeholder="e.g. studentname@okaxis"
                          autoComplete="off"
                          value={payoutForm.upi_id}
                          onChange={(e) => setPayoutForm({ ...payoutForm, upi_id: e.target.value })}
                        />
                      </label>
                    </>
                  )}

                  <label className="inline">
                    <input
                      type="checkbox"
                      checked={payoutForm.is_default}
                      onChange={(e) => setPayoutForm({ ...payoutForm, is_default: e.target.checked })}
                    />
                    <span>Set as default payout method</span>
                  </label>

                  <div className="row">
                    <button type="submit" className="primary" disabled={savingPayout}>
                      {savingPayout ? "Saving…" : editingPayoutId ? "Update Payout Method" : "Save Payout Method"}
                    </button>
                  </div>
                </form>
              </div>

              <div className="card">
                <h2>
                  <span>Saved Payout Methods</span>
                  <span className="badge neutral">{payoutMethods.length}</span>
                </h2>
                {payoutMethods.length === 0 ? (
                  <p className="empty-state">No bank account or UPI ID added yet.</p>
                ) : (
                  payoutMethods.map((pm) => (
                    <div key={pm.id} className="list-item">
                      <div className="list-item-main">
                        <div className="row">
                          <strong>{pm.method_type === "bank" ? "Bank Account" : "UPI"}</strong>
                          <span className={`badge ${statusBadgeClass(pm.verification_status)}`}>
                            {pm.verification_status === "verified" ? "✓ Verified" : pm.verification_status}
                          </span>
                          {pm.is_default && <span className="badge gold">Default</span>}
                          {pm.provider === "demo" && <span className="badge neutral">Demo</span>}
                        </div>
                        <div className="sd-job-meta">
                          {pm.method_type === "bank" ? (
                            <>
                              <span>{pm.account_holder_name}</span>
                              <span>{pm.account_masked}</span>
                              <span>IFSC: {pm.ifsc_code}</span>
                            </>
                          ) : (
                            <>
                              <span>{pm.account_holder_name}</span>
                              <span>{pm.upi_id}</span>
                            </>
                          )}
                        </div>
                        {pm.verification_note && <div className="mut">{pm.verification_note}</div>}
                      </div>
                      <div className="row">
                        {pm.verification_status !== "verified" && (
                          <button
                            type="button"
                            className="sm primary"
                            disabled={busyId === `verify-pm-${pm.id}`}
                            onClick={() => verifyPayoutMethod(pm.id)}
                          >
                            {payoutMode === "demo" ? "Demo Verify" : "Request Verification"}
                          </button>
                        )}
                        {!pm.is_default && (
                          <button type="button" className="sm" onClick={() => setDefaultPayoutMethod(pm.id)}>
                            Set Default
                          </button>
                        )}
                        <button type="button" className="sm" onClick={() => editPayoutMethod(pm)}>
                          Edit
                        </button>
                        <button type="button" className="sm danger" onClick={() => deletePayoutMethod(pm.id)}>
                          Remove
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="card">
              <h2>
                <span>Payout Status</span>
                <span className="badge neutral">{payoutStatuses.length}</span>
              </h2>
              {payoutStatuses.length === 0 ? (
                <p className="empty-state">No pending, processing, paid, or failed payouts yet.</p>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Job Reference</th>
                        <th>Employer</th>
                        <th>Date</th>
                        <th>Transaction Ref</th>
                        <th>Status</th>
                        <th>Amount</th>
                      </tr>
                    </thead>
                    <tbody>
                      {payoutStatuses.map((ps) => (
                        <tr key={ps.id}>
                          <td>
                            <strong>{ps.job_title}</strong>
                            {ps.is_demo && <span className="badge neutral" style={{ marginLeft: 6 }}>Demo</span>}
                          </td>
                          <td>{ps.business_name}</td>
                          <td>{formatDateTime(ps.date)}</td>
                          <td><code>{ps.reference || "—"}</code></td>
                          <td>
                            <span className={`badge ${statusBadgeClass(ps.status)}`}>
                              {statusLabel(ps.status)}
                            </span>
                          </td>
                          <td><strong>₹{ps.amount}</strong></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}

        {/* ==================== RATINGS & REVIEWS ==================== */}
        {activeTab === "ratings" && (
          <div className="card">
            <div className="sd-card-head">
              <h2><IconStar size={18} /> <span>Ratings &amp; Reviews</span></h2>
              <span className="badge gold">
                {user.profile?.rating_avg ? `${user.profile.rating_avg} ★` : "New"} ({user.profile?.rating_count || 0})
              </span>
            </div>
            {(appsData.ratings_received || []).length === 0 ? (
              <p className="empty-state">Complete jobs to receive employer ratings and feedback.</p>
            ) : (
              appsData.ratings_received.map((r) => (
                <div key={r.id} className="list-item">
                  <div className="list-item-main">
                    <div className="row between">
                      <strong>{r.from_name}</strong>
                      <span className="stars">{renderStars(r.stars)}</span>
                    </div>
                    <div className="mut">{r.job_title} · {formatDateTime(r.created_at)}</div>
                    {r.review && <p className="sd-job-desc">{r.review}</p>}
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {/* ==================== NOTIFICATIONS ==================== */}
        {activeTab === "notifications" && (
          <div className="card">
            <div className="sd-card-head">
              <h2><IconBell size={18} /> <span>Notifications</span></h2>
              {unreadCount > 0 && (
                <button type="button" className="sm" onClick={markAllNotificationsRead}>
                  Mark all read
                </button>
              )}
            </div>
            {notifications.length === 0 ? (
              <p className="empty-state">{t("noData")}</p>
            ) : (
              notifications.map((n) => (
                <div key={n.id} className="list-item">
                  <div className="list-item-main">
                    <div className="row between">
                      <strong>{n.title}</strong>
                      <span className="badge info">{(n.channel || "app").toUpperCase()}</span>
                    </div>
                    <div>{n.body}</div>
                    <div className="mut">{formatDateTime(n.created_at)}</div>
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {/* ==================== MY PROFILE & VERIFICATION ==================== */}
        {activeTab === "profile" && (
          <div className="grid-2">
            <div className="card">
              <h2>
                <span>Student Profile</span>
                <span className={`badge ${statusBadgeClass(user.verified_status)}`}>
                  {user.verified_status === "verified"
                    ? `✓ ${t("verified")}`
                    : user.verified_status === "rejected"
                    ? t("rejected")
                    : t("pending")}
                </span>
              </h2>

              <form onSubmit={saveProfile} className="stack">
                <div className="row">
                  {profileForm.avatar_data ? (
                    <img className="avatar-lg" src={profileForm.avatar_data} alt={user.name} />
                  ) : (
                    <div className="avatar-lg" aria-hidden="true">
                      {(user.name || "S").slice(0, 1).toUpperCase()}
                    </div>
                  )}
                  <div className="stack" style={{ gap: 4, minWidth: 0 }}>
                    <strong>{user.email}</strong>
                    <label className="mut" style={{ cursor: "pointer" }}>
                      Upload photo (PNG/JPG/WebP, max 280 KB)
                      <input type="file" accept="image/png,image/jpeg,image/webp" onChange={handlePhotoChange} style={{ marginTop: 4 }} />
                    </label>
                  </div>
                </div>

                <div className="form-grid">
                  <label className="field">
                    <span>{t("fullName")}</span>
                    <input required value={profileForm.name} onChange={(e) => setProfileForm({ ...profileForm, name: e.target.value })} />
                  </label>
                  <label className="field">
                    <span>{t("mobile")}</span>
                    <input value={profileForm.mobile} onChange={(e) => setProfileForm({ ...profileForm, mobile: e.target.value })} />
                  </label>
                  <label className="field">
                    <span>Age</span>
                    <input type="number" min="15" max="45" value={profileForm.age} onChange={(e) => setProfileForm({ ...profileForm, age: e.target.value })} />
                  </label>
                  <label className="field">
                    <span>College Name</span>
                    <input value={profileForm.college} onChange={(e) => setProfileForm({ ...profileForm, college: e.target.value })} />
                  </label>
                  <label className="field">
                    <span>College ID Number</span>
                    <input value={profileForm.college_id_no} onChange={(e) => setProfileForm({ ...profileForm, college_id_no: e.target.value })} />
                  </label>
                  <label className="field">
                    <span>Course</span>
                    <input value={profileForm.course} onChange={(e) => setProfileForm({ ...profileForm, course: e.target.value })} />
                  </label>
                  <label className="field">
                    <span>Year of Study</span>
                    <input placeholder="e.g. 2nd Year" value={profileForm.year_of_study} onChange={(e) => setProfileForm({ ...profileForm, year_of_study: e.target.value })} />
                  </label>
                  <label className="field">
                    <span>Preferred Locations</span>
                    <input placeholder="Thrissur, Kochi" value={profileForm.preferred_locations} onChange={(e) => setProfileForm({ ...profileForm, preferred_locations: e.target.value })} />
                  </label>
                </div>

                <label className="field">
                  <span>Previous Work Experience</span>
                  <textarea
                    placeholder="Describe any catering, event, or campus work experience"
                    value={profileForm.experience}
                    onChange={(e) => setProfileForm({ ...profileForm, experience: e.target.value })}
                  />
                </label>

                <div>
                  <div className="mut" style={{ fontWeight: 600 }}>Skills</div>
                  <div className="chip-group">
                    {categories.map((c) => (
                      <button
                        type="button"
                        key={c}
                        className={`chip ${(profileForm.skills || []).includes(c) ? "active" : ""}`}
                        onClick={() => toggleChip("skills", c)}
                      >
                        {c}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <div className="mut" style={{ fontWeight: 600 }}>Available Days</div>
                  <div className="chip-group">
                    {WEEKDAYS.map((d) => (
                      <button
                        type="button"
                        key={d}
                        className={`chip ${(profileForm.available_days || []).includes(d) ? "active" : ""}`}
                        onClick={() => toggleChip("available_days", d)}
                      >
                        {d}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <div className="mut" style={{ fontWeight: 600 }}>Preferred Working Hours</div>
                  <div className="chip-group">
                    {timeSlots.map((s) => (
                      <button
                        type="button"
                        key={s}
                        className={`chip ${(profileForm.free_slots || []).includes(s) ? "active" : ""}`}
                        onClick={() => toggleChip("free_slots", s)}
                      >
                        {s}
                      </button>
                    ))}
                  </div>
                </div>

                {Number(profileForm.age) < 18 && (
                  <div className="banner warn">
                    <strong>Parent / Guardian Consent (Under-18)</strong>
                    <div className="form-grid" style={{ marginTop: 8, marginBottom: 0 }}>
                      <label className="field">
                        <span>Guardian Name</span>
                        <input value={profileForm.guardian_name} onChange={(e) => setProfileForm({ ...profileForm, guardian_name: e.target.value })} />
                      </label>
                      <label className="field">
                        <span>Guardian Phone</span>
                        <input value={profileForm.guardian_phone} onChange={(e) => setProfileForm({ ...profileForm, guardian_phone: e.target.value })} />
                      </label>
                    </div>
                  </div>
                )}

                <div className="row">
                  <button type="submit" className="primary" disabled={savingProfile}>
                    {savingProfile ? "Saving…" : "Save Profile"}
                  </button>
                </div>
              </form>
            </div>

            <div className="card">
              <h2>Verification Documents</h2>
              <div className="form-grid">
                <label className="field">
                  <span>Document Type</span>
                  <select value={docCategory} onChange={(e) => setDocCategory(e.target.value)}>
                    <option>College ID</option>
                    <option>Student Bonafide</option>
                    <option>Guardian Consent Letter</option>
                    <option>Other</option>
                  </select>
                </label>
                <label className="field">
                  <span>Title (optional)</span>
                  <input value={docTitle} onChange={(e) => setDocTitle(e.target.value)} placeholder="e.g. Semester 4 ID" />
                </label>
              </div>
              <label className="field">
                <span>Upload File (PDF, PNG, JPG)</span>
                <input type="file" disabled={uploadingDoc} onChange={handleUploadDoc} />
              </label>
              <div style={{ marginTop: 12 }}>
                {docs.length === 0 ? (
                  <p className="mut">No documents uploaded yet.</p>
                ) : (
                  docs.map((d) => (
                    <div key={d.id} className="list-item">
                      <div className="list-item-main">
                        <strong>{d.title}</strong>
                        <div className="mut">{d.category} · {d.orig_filename}</div>
                      </div>
                      <span className={`badge ${statusBadgeClass(d.review_status)}`}>{d.review_status}</span>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        )}

        {/* ==================== CHANGE PASSWORD ==================== */}
        {activeTab === "password" && (
          <div className="card" style={{ maxWidth: 520 }}>
            <div className="sd-card-head">
              <h2><IconLock size={18} /> <span>Change Password</span></h2>
            </div>
            <form onSubmit={handleChangePassword} className="stack">
              <label className="field">
                <span>Current Password</span>
                <input
                  type="password"
                  required
                  value={pwForm.current_password}
                  onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })}
                />
              </label>
              <label className="field">
                <span>New Password (min 6 characters)</span>
                <input
                  type="password"
                  required
                  minLength={6}
                  value={pwForm.new_password}
                  onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })}
                />
              </label>
              <label className="field">
                <span>Confirm New Password</span>
                <input
                  type="password"
                  required
                  minLength={6}
                  value={pwForm.confirm_password}
                  onChange={(e) => setPwForm({ ...pwForm, confirm_password: e.target.value })}
                />
              </label>
              <div className="row">
                <button type="submit" className="primary" disabled={pwBusy}>
                  {pwBusy ? "Updating…" : "Update Password"}
                </button>
              </div>
            </form>
          </div>
        )}
      </div>

      {/* Rating Modal */}
      {rateTarget && (
        <div className="backdrop" role="dialog" aria-modal="true" aria-label="Rate Employer">
          <form className="modal stack" onSubmit={submitRating}>
            <h2>Rate {rateTarget.business_name}</h2>
            <div className="mut">{rateTarget.title} · {rateTarget.job_date}</div>
            <div className="row">
              {[1, 2, 3, 4, 5].map((s) => (
                <button
                  type="button"
                  key={s}
                  className={`star-btn ${rateStars >= s ? "active" : ""}`}
                  onClick={() => setRateStars(s)}
                >
                  ★
                </button>
              ))}
              <span className="mut">{rateStars} / 5</span>
            </div>
            <label className="field">
              <span>Feedback</span>
              <textarea
                placeholder="Share your experience (payment punctuality, work environment, clarity)"
                value={rateReview}
                onChange={(e) => setRateReview(e.target.value)}
              />
            </label>
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <button type="button" onClick={() => setRateTarget(null)}>Cancel</button>
              <button type="submit" className="primary" disabled={rateBusy}>
                {rateBusy ? "Submitting…" : "Submit Review"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
