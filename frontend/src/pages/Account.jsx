import { useEffect, useState } from "react";
import { api } from "../api.js";
import { useI18n } from "../i18n.jsx";

export default function Account() {
  const { t } = useI18n();
  const [user, setUser] = useState(null);
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api.account()
      .then((account) => {
        if (active) setUser(account);
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const credentials = { email, password };
      const authenticatedUser = mode === "register"
        ? await api.register(credentials)
        : await api.login(credentials);
      setUser(authenticatedUser);
      setPassword("");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  };

  const signOut = async () => {
    setBusy(true);
    setError("");
    try {
      await api.logout();
      setUser(null);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page account-page">
      <section className="panel">
        <h1>{t("account")}</h1>
        <p className="account-description">{t("accountPrivacy")}</p>
        {loading ? (
          <p>{t("loadingAccount")}</p>
        ) : user ? (
          <div className="account-session">
            <p>{t("signedInAs")} <strong>{user.email}</strong></p>
            <button type="button" className="btn" onClick={signOut} disabled={busy}>
              {t("signOut")}
            </button>
          </div>
        ) : (
          <form className="account-form" onSubmit={submit}>
            <label>
              {t("email")}
              <input
                type="email"
                name="email"
                autoComplete="email"
                required
                maxLength={320}
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            </label>
            <label>
              {t("password")}
              <input
                type="password"
                name="password"
                autoComplete={mode === "register" ? "new-password" : "current-password"}
                required
                minLength={mode === "register" ? 12 : 1}
                maxLength={128}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
              {mode === "register" && <small>{t("passwordRequirement")}</small>}
            </label>
            {error && <p className="account-error" role="alert">{error}</p>}
            <div className="account-actions">
              <button type="submit" className="btn" disabled={busy}>
                {busy ? t("working") : mode === "register" ? t("createAccount") : t("signIn")}
              </button>
              <button
                type="button"
                className="btn ghost"
                disabled={busy}
                onClick={() => {
                  setMode(mode === "register" ? "login" : "register");
                  setError("");
                }}
              >
                {mode === "register" ? t("switchToSignIn") : t("switchToRegister")}
              </button>
            </div>
          </form>
        )}
        {error && user && <p className="account-error" role="alert">{error}</p>}
      </section>
    </div>
  );
}
