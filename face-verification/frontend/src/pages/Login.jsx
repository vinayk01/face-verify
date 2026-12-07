import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, session } from "../api";

export default function Login() {
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);

  async function submit(kind) {
    setErr("");

    if (!email.trim() || !password) {
      setErr("Please enter your email and password.");
      return;
    }

    setLoading(true);
    try {
      if (kind === "register") {
        await api("/auth/register", {
          method: "POST",
          json: { email, password },
        });
      }

      const { token } = await api("/auth/login", {
        method: "POST",
        json: { email, password },
      });

      session.clear();
      session.token = token;
      nav("/scan");
    } catch (e) {
      setErr(e.message || "Authentication failed. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="login-page">
      <section className="login-hero">
        <div className="hero-content">
          <div className="brand">
            <div className="brand-icon">
              <svg viewBox="0 0 40 40" fill="none" aria-hidden="true">
                <path
                  d="M13 5H8a3 3 0 0 0-3 3v5m22-8h5a3 3 0 0 1 3 3v5M5 27v5a3 3 0 0 0 3 3h5m22-8v5a3 3 0 0 1-3 3h-5"
                  stroke="currentColor" strokeWidth="3" strokeLinecap="round"
                />
                <circle cx="20" cy="17" r="6" stroke="currentColor" strokeWidth="2.5" />
                <path d="M11 31c1.5-5 5-7 9-7s7.5 2 9 7" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
              </svg>
            </div>
            <div>
              <div className="brand-name">FaceGuard AI</div>
              <div className="brand-subtitle">Intelligent Face Verification</div>
            </div>
          </div>

          <div className="hero-message">
            <h1>Secure Identity.<br /><span>Smarter Verification.</span></h1>
            <p>
              A simple and secure way to verify identities using
              face recognition technology.
            </p>
          </div>

          <div className="face-illustration" aria-hidden="true">
            <div className="face-frame">
              <div className="face-hair" />
              <div className="face-neck" />
              <div className="face-head">
                <span className="face-eye eye-left" />
                <span className="face-eye eye-right" />
                <span className="face-nose" />
                <span className="face-mouth" />
              </div>
              <div className="face-body" />
            </div>
          </div>

          <div className="feature-grid">
            <div className="feature-card">
              <div className="feature-icon">⌁</div>
              <div>
                <strong>Face Verification</strong>
                <span>Verify identity with face matching</span>
              </div>
            </div>
            <div className="feature-card">
              <div className="feature-icon">◈</div>
              <div>
                <strong>Secure Access</strong>
                <span>Protected access to your account</span>
              </div>
            </div>
            <div className="feature-card">
              <div className="feature-icon">◎</div>
              <div>
                <strong>Simple Experience</strong>
                <span>Easy-to-use verification workflow</span>
              </div>
            </div>
            <div className="feature-card">
              <div className="feature-icon">✓</div>
              <div>
                <strong>Fast Process</strong>
                <span>Quick and convenient identity checks</span>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="login-panel">
        <div className="login-form-wrap">
          <div className="mobile-brand">FaceGuard AI</div>

          <h2>Welcome back</h2>
          <p className="login-intro">Sign in to continue to your account</p>

          <form className="auth-form" onSubmit={(e) => {
            e.preventDefault();
            submit("login");
          }}>
            <label htmlFor="email">Email address</label>
            <div className="input-wrap">
              <span className="input-icon" aria-hidden="true">✉</span>
              <input
                id="email"
                type="email"
                placeholder="Enter your email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoComplete="email"
                required
              />
            </div>

            <div className="password-label-row">
              <label htmlFor="password">Password</label>
            </div>
            <div className="input-wrap">
              <span className="input-icon" aria-hidden="true">▣</span>
              <input
                id="password"
                type={showPassword ? "text" : "password"}
                placeholder="Enter your password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
                required
              />
              <button
                type="button"
                className="password-toggle"
                onClick={() => setShowPassword(!showPassword)}
              >
                {showPassword ? "Hide" : "Show"}
              </button>
            </div>

            <label className="remember-row">
              <input type="checkbox" />
              Remember me
            </label>

            {err && <p className="login-error" role="alert">{err}</p>}

            <button className="signin-button" type="submit" disabled={loading}>
              {loading ? "Please wait..." : "Sign in"}
            </button>
          </form>

          <div className="form-divider">
            <span />
            <small>New to FaceGuard AI?</small>
            <span />
          </div>

          <button
            className="create-account-button"
            type="button"
            disabled={loading}
            onClick={() => submit("register")}
          >
            Create an account
          </button>

          <div className="security-note">
            <span className="security-icon">♧</span>
            <p>
              Your account access is protected. Sign in with your registered
              email address to continue.
            </p>
          </div>

          <div className="login-footer">
            © {new Date().getFullYear()} FaceGuard AI. All rights reserved.
          </div>
        </div>
      </section>
    </main>
  );
}
