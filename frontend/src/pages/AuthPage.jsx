import React, { useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";

const ROLES = ["family", "senior", "coordinator", "student", "employer"];

export default function AuthPage() {
  const { t, showToast, signInSuccess } = useAuth();
  const [mode, setMode] = useState("login"); // login | register | forgot
  const [step, setStep] = useState(0);
  const [loading, setLoading] = useState(false);
  const [target, setTarget] = useState("");
  const [otp, setOtp] = useState("");

  // Login fields
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");

  // Register fields
  const [role, setRole] = useState("family");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [mobile, setMobile] = useState("");
  const [regLang, setRegLang] = useState("en");
  const [age, setAge] = useState(20);
  const [college, setCollege] = useState("");
  const [course, setCourse] = useState("");
  const [guardianConsent, setGuardianConsent] = useState(false);
  const [bizName, setBizName] = useState("");
  const [location, setLocation] = useState("Thrissur");

  const handleLogin = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      const res = await apiRequest("/api/auth/login/step1", { method: "POST", body: { identifier, password } });
      if (res.otp_required === false && res.token) {
        signInSuccess(res.user, res.token, res.refresh);
        showToast(`Welcome back, ${res.user.name}!`);
      } else {
        setTarget(res.target);
        setStep(1);
        showToast(res.message);
      }
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyOtp = async (e, endpoint) => {
    e.preventDefault();
    setLoading(true);
    try {
      const res = await apiRequest(endpoint, { method: "POST", body: { target, otp } });
      signInSuccess(res.user, res.token, res.refresh);
      showToast(`Welcome, ${res.user.name}!`);
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      const res = await apiRequest("/api/auth/register", {
        method: "POST",
        body: {
          role, name, email, mobile, password, preferred_lang: regLang,
          age: Number(age), college, course, business_name: bizName, location,
          guardian_consent_ok: guardianConsent,
        },
      });
      setTarget(res.target);
      setStep(1);
      showToast(res.message);
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setLoading(false);
    }
  };

  const handleResend = async (purpose) => {
    setLoading(true);
    try {
      const res = await apiRequest("/api/auth/resend-otp", { method: "POST", body: { target, purpose } });
      showToast(res.message);
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setLoading(false);
    }
  };

  const handleForgot = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      const res = await apiRequest("/api/auth/password/forgot", { method: "POST", body: { identifier } });
      setTarget(res.target);
      setStep(1);
      showToast(res.message);
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setLoading(false);
    }
  };

  const handleReset = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      const res = await apiRequest("/api/auth/password/reset", { method: "POST", body: { target, otp, new_password: newPassword } });
      showToast(res.message);
      setMode("login");
      setStep(0);
      setOtp("");
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-wrap">
      <div className="auth-hero">
        <h1>തണൽ Thanal</h1>
        <p>{t("brandSub")}</p>
        <ul>
          <li>Live elder-care visit logs, vitals &amp; encrypted prescriptions</li>
          <li>Transparent UPI / escrow payments released after confirmation</li>
          <li>Student part-time job board aligned with Kerala EWYL guidelines</li>
          <li>Admin-verified IDs, NSS/NCC/nurse proofs &amp; guardian consent</li>
          <li>Malayalam-first experience with large-text elderly mode</li>
        </ul>
      </div>
      <div className="card">
        <div className="auth-switch">
          <button className={mode === "login" ? "active" : ""} onClick={() => { setMode("login"); setStep(0); }}>{t("signIn")}</button>
          <button className={mode === "register" ? "active" : ""} onClick={() => { setMode("register"); setStep(0); }}>{t("register")}</button>
        </div>

        {mode === "login" && step === 0 && (
          <form onSubmit={handleLogin} className="stack">
            <label className="field">{t("identifier")}<input required value={identifier} onChange={(e) => setIdentifier(e.target.value)} /></label>
            <label className="field">{t("password")}<input type="password" required value={password} onChange={(e) => setPassword(e.target.value)} /></label>
            <button type="submit" className={`primary ${loading ? "is-loading" : ""}`} disabled={loading}>
              {loading && <span className="btn-spinner" />}
              <span>{loading ? t("signingIn") : t("signIn")}</span>
            </button>
            <button type="button" className="ghost" onClick={() => { setMode("forgot"); setStep(0); }}>{t("forgotPw")}</button>
          </form>
        )}

        {mode === "login" && step === 1 && (
          <form onSubmit={(e) => handleVerifyOtp(e, "/api/auth/login/verify")} className="stack">
            <div className="banner ok"><strong>{t("otpSentNote")}</strong><br />Sent to <strong>{target}</strong></div>
            <label className="field">{t("enterOtp")}<input maxLength={6} required value={otp} onChange={(e) => setOtp(e.target.value)} /></label>
            <button type="submit" className="primary" disabled={loading}>{loading ? t("verifying") : t("verifyContinue")}</button>
            <div className="row between">
              <button type="button" className="sm" onClick={() => handleResend("login")} disabled={loading}>{t("resendOtp")}</button>
              <button type="button" className="sm ghost" onClick={() => setStep(0)}>{t("backToLogin")}</button>
            </div>
          </form>
        )}

        {mode === "register" && step === 0 && (
          <form onSubmit={handleRegister} className="stack">
            <strong>{t("chooseRole")}</strong>
            <div className="role-grid">
              {ROLES.map((r) => (
                <button key={r} type="button" aria-pressed={role === r} onClick={() => setRole(r)}>{t("role_" + r)}</button>
              ))}
            </div>
            <div className="form-grid">
              <label className="field">{t("fullName")}<input required value={name} onChange={(e) => setName(e.target.value)} /></label>
              <label className="field">{t("email")}<input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
              <label className="field">{t("mobile")}<input required value={mobile} onChange={(e) => setMobile(e.target.value)} /></label>
              <label className="field">{t("password")}<input type="password" minLength={6} required value={password} onChange={(e) => setPassword(e.target.value)} /></label>
              <label className="field">Language<select value={regLang} onChange={(e) => setRegLang(e.target.value)}><option value="en">English</option><option value="ml">മലയാളം</option></select></label>
            </div>
            {role === "student" && (
              <div className="form-grid">
                <label className="field">Age<input type="number" value={age} onChange={(e) => setAge(e.target.value)} /></label>
                <label className="field">College<input value={college} onChange={(e) => setCollege(e.target.value)} /></label>
                <label className="field">Course<input value={course} onChange={(e) => setCourse(e.target.value)} /></label>
                {Number(age) < 18 && (
                  <label className="field">
                    <input type="checkbox" checked={guardianConsent} onChange={(e) => setGuardianConsent(e.target.checked)} />
                    {" "}Parent/guardian consent confirmed
                  </label>
                )}
              </div>
            )}
            {role === "employer" && (
              <div className="form-grid">
                <label className="field">Business name<input required value={bizName} onChange={(e) => setBizName(e.target.value)} /></label>
                <label className="field">Location<input value={location} onChange={(e) => setLocation(e.target.value)} /></label>
              </div>
            )}
            <button type="submit" className={`primary ${loading ? "is-loading" : ""}`} disabled={loading}>
              {loading && <span className="btn-spinner" />}
              <span>{loading ? t("creatingAccount") : `${t("register")} & ${t("sendOtp")}`}</span>
            </button>
          </form>
        )}

        {mode === "register" && step === 1 && (
          <form onSubmit={(e) => handleVerifyOtp(e, "/api/auth/verify-registration-otp")} className="stack">
            <div className="banner ok"><strong>{t("otpSentNote")}</strong><br />Sent to <strong>{target}</strong></div>
            <label className="field">{t("enterOtp")}<input maxLength={6} required value={otp} onChange={(e) => setOtp(e.target.value)} /></label>
            <button type="submit" className="primary" disabled={loading}>{loading ? t("verifying") : t("verifyContinue")}</button>
            <button type="button" className="sm" onClick={() => handleResend("register")} disabled={loading}>{t("resendOtp")}</button>
          </form>
        )}

        {mode === "forgot" && step === 0 && (
          <form onSubmit={handleForgot} className="stack">
            <label className="field">{t("identifier")}<input required value={identifier} onChange={(e) => setIdentifier(e.target.value)} /></label>
            <button type="submit" className="primary" disabled={loading}>{loading ? t("sendingOtp") : t("sendOtp")}</button>
            <button type="button" className="ghost" onClick={() => setMode("login")}>{t("backToLogin")}</button>
          </form>
        )}

        {mode === "forgot" && step === 1 && (
          <form onSubmit={handleReset} className="stack">
            <div className="banner ok"><strong>{t("otpSentNote")}</strong><br />Sent to <strong>{target}</strong></div>
            <label className="field">{t("enterOtp")}<input maxLength={6} required value={otp} onChange={(e) => setOtp(e.target.value)} /></label>
            <label className="field">{t("newPassword")}<input type="password" minLength={6} required value={newPassword} onChange={(e) => setNewPassword(e.target.value)} /></label>
            <button type="submit" className="primary" disabled={loading}>{t("resetPw")}</button>
          </form>
        )}
      </div>
    </div>
  );
}
