import React, { createContext, useContext, useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { TRANSLATIONS } from "../i18n/translations";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem("thanal_token") || "");
  const [user, setUser] = useState(null);
  const [meta, setMeta] = useState(null);
  const [lang, setLang] = useState(() => localStorage.getItem("thanal_lang") || "en");
  const [big, setBig] = useState(() => localStorage.getItem("thanal_big") === "1");
  const [theme, setTheme] = useState(() => localStorage.getItem("thanal_theme") || "light");
  const [toastState, setToastState] = useState({ msg: "", isError: false });

  const t = (k) => (TRANSLATIONS[lang] && TRANSLATIONS[lang][k]) || TRANSLATIONS.en[k] || k;

  const showToast = (msg, isError = false) => {
    setToastState({ msg, isError });
    setTimeout(() => setToastState({ msg: "", isError: false }), 3400);
  };

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.setAttribute("data-theme", theme);
    document.body.classList.toggle("big", big);
  }, [lang, theme, big]);

  useEffect(() => {
    if (!meta) apiRequest("/api/meta").then(setMeta).catch(() => {});
    if (token && !user) {
      apiRequest("/api/auth/me", { token })
        .then((res) => setUser(res.user))
        .catch(() => {
          const refresh = localStorage.getItem("thanal_refresh");
          if (refresh) {
            apiRequest("/api/auth/refresh", { method: "POST", body: { refresh } })
              .then((res) => {
                localStorage.setItem("thanal_token", res.access);
                localStorage.setItem("thanal_refresh", res.refresh);
                setToken(res.access);
                setUser(res.user);
              })
              .catch(() => {
                localStorage.removeItem("thanal_token");
                localStorage.removeItem("thanal_refresh");
                setToken("");
              });
          } else {
            localStorage.removeItem("thanal_token");
            setToken("");
          }
        });
    }
  }, [token]);

  const signInSuccess = (newUser, newToken, newRefresh) => {
    localStorage.setItem("thanal_token", newToken);
    if (newRefresh) localStorage.setItem("thanal_refresh", newRefresh);
    else localStorage.removeItem("thanal_refresh");
    setToken(newToken);
    setUser(newUser);
  };

  const signOut = async () => {
    try { await apiRequest("/api/auth/logout", { method: "POST", token }); } catch (_) {}
    localStorage.removeItem("thanal_token");
    localStorage.removeItem("thanal_refresh");
    setToken("");
    setUser(null);
  };

  const toggleLang = async () => {
    const next = lang === "en" ? "ml" : "en";
    setLang(next);
    localStorage.setItem("thanal_lang", next);
    if (token) apiRequest("/api/preferences", { method: "POST", body: { preferred_lang: next }, token }).catch(() => {});
  };

  const toggleBig = async () => {
    const next = !big;
    setBig(next);
    localStorage.setItem("thanal_big", next ? "1" : "0");
    if (token) apiRequest("/api/preferences", { method: "POST", body: { large_text: next }, token }).catch(() => {});
  };

  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    localStorage.setItem("thanal_theme", next);
  };

  return (
    <AuthContext.Provider value={{
      token, user, setUser, meta, lang, big, theme, t, toastState,
      showToast, signInSuccess, signOut, toggleLang, toggleBig, toggleTheme,
    }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
