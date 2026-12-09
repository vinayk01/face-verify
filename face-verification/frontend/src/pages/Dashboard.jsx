
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, session } from "../api";

export default function Dashboard() {
  const nav = useNavigate();
  const questionRef = useRef(null);

  const [data, setData] = useState(null);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [error, setError] = useState("");
  const [asking, setAsking] = useState(false);
  const [active, setActive] = useState("Dashboard");
  const [history, setHistory] = useState([]);
  // Keeps all questions in the same chat so the assistant can remember them
  const [conversationId, setConversationId] = useState(() => {
    const saved = sessionStorage.getItem("conversationId");
    return saved ? Number(saved) : null;
  });

  useEffect(() => {
    api("/secure/hello", { faceToken: session.faceToken })
      .then(setData)
      .catch(() => {
        session.faceToken = null;
        nav("/scan");
      });
  }, [nav]);

  const welcome = data?.message || "Welcome";
  const email = welcome.replace(/^Welcome,?\s*/i, "").trim();
  const displayEmail = email || "Authenticated user";

  async function askAssistant(event) {
    event.preventDefault();

    if (!question.trim() || asking) return;

    const submittedQuestion = question.trim();

    setAsking(true);
    setError("");
    setAnswer("");

    try {
      const result = await api("/assistant/ask", {
        method: "POST",
        json: {
          question: submittedQuestion,
          conversation_id: conversationId,
        },
      });

      if (result.conversation_id) {
        setConversationId(result.conversation_id);
        sessionStorage.setItem("conversationId", String(result.conversation_id));
      }

      setAnswer(result.answer || "No answer received.");

      setHistory((previous) => [
        {
          question: submittedQuestion,
          answer: result.answer || "No answer received.",
          time: new Date().toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
          }),
        },
        ...previous,
      ]);

      setQuestion("");
      setActive("Dashboard");
    } catch (err) {
      setError(err.message || "Could not get an answer.");
    } finally {
      setAsking(false);
    }
  }

  function newChat() {
    setConversationId(null);
    sessionStorage.removeItem("conversationId");
    setAnswer("");
    setError("");
    setQuestion("");
    questionRef.current?.focus();
  }

  function logout() {
    sessionStorage.removeItem("conversationId");
    session.clear();
    nav("/");
  }

  function openAssistant() {
    setActive("Dashboard");
    setTimeout(() => questionRef.current?.focus(), 50);
  }

  return (
    <div className="dash-layout">

      <aside className="dash-sidebar">
        <div className="dash-brand">
          <div className="dash-brand-icon">✦</div>
          <h2>AI Assistant</h2>
          <p>Smart. Helpful. Always On.</p>
        </div>

        <nav className="dash-nav">
          {[
            ["⌂", "Dashboard"],
            ["▤", "Chat History"],
            ["⚙", "Settings"],
            ["ⓘ", "About"],
          ].map(([icon, label]) => (
            <button
              key={label}
              className={`dash-nav-item ${active === label ? "active" : ""}`}
              onClick={() => setActive(label)}
            >
              <span>{icon}</span>
              {label}
            </button>
          ))}

          <button className="dash-nav-item logout-item" onClick={logout}>
            <span>⇥</span>
            Logout
          </button>
        </nav>

        <div className="dash-sidebar-footer">
          <span className="online-dot"></span>
          System Online
          <small>FaceGuard AI · v1.0.0</small>
        </div>
      </aside>

      <main className="dash-main">

        <header className="dash-header">
          <div>
            <h1>{active}</h1>
            <p>Welcome to your intelligent workspace.</p>
          </div>

          <div className="dash-user">
            <div className="dash-avatar">
              {displayEmail.charAt(0).toUpperCase()}
            </div>
            <div>
              <small>Welcome back</small>
              <strong>{displayEmail}</strong>
            </div>
          </div>
        </header>

        <div className="dash-security">
          <span className="security-check">✓</span>
          <div>
            <strong>Face verification successful</strong>
            <small>Your identity is verified. Secure access granted.</small>
          </div>
          <span className="verified-label">Verified</span>
        </div>

        {active === "Dashboard" && (
          <>
            <section className="dash-hero">
              <div className="hero-decoration">✦</div>
              <div className="hero-content">
                <span className="hero-tag">YOUR AI COMPANION</span>
                <h2>How can I help you today?</h2>
                <p>
                  Ask anything. Get intelligent answers and useful insights
                  from your AI assistant.
                </p>

                <form className="dash-question-form" onSubmit={askAssistant}>
                  <span className="question-icon">✧</span>
                  <textarea
                    ref={questionRef}
                    placeholder="Type your question here..."
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    onKeyDown={(e) => {
                      // Enter sends, Shift+Enter adds a new line
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        e.currentTarget.form?.requestSubmit();
                      }
                    }}
                    maxLength={500}
                    required
                  />
                  <button type="submit" disabled={asking}>
                    {asking ? "Thinking..." : "➤ Ask"}
                  </button>
                </form>

                <div className="hero-hint">
                  ✨ Your AI assistant is ready to help
                  {conversationId && (
                    <>
                      {" · "}
                      <button
                        type="button"
                        className="new-chat-link"
                        onClick={newChat}
                      >
                        Start new chat
                      </button>
                    </>
                  )}
                </div>
              </div>
            </section>

            {error && (
              <div className="dash-error" role="alert">{error}</div>
            )}

            {answer && (
              <section className="dash-answer">
                <div className="answer-heading">
                  <span>✦</span>
                  <strong>AI Assistant Response</strong>
                </div>
                <p>{answer}</p>
              </section>
            )}

            <section className="dash-section">
              <div className="section-heading">
                <div>
                  <h2>Quick Actions</h2>
                  <p>Everything you need in one place.</p>
                </div>
              </div>

              <div className="dash-actions">
                <button className="action-card action-blue" onClick={openAssistant}>
                  <span className="action-icon">✧</span>
                  <span>
                    <strong>Ask a Question</strong>
                    <small>Get instant AI assistance</small>
                  </span>
                  <b>→</b>
                </button>

                <button className="action-card action-green" onClick={() => setActive("Chat History")}>
                  <span className="action-icon">▤</span>
                  <span>
                    <strong>View History</strong>
                    <small>Review your questions</small>
                  </span>
                  <b>→</b>
                </button>

                <button className="action-card action-purple" onClick={() => setActive("Settings")}>
                  <span className="action-icon">⚙</span>
                  <span>
                    <strong>Settings</strong>
                    <small>Account preferences</small>
                  </span>
                  <b>→</b>
                </button>

                <button className="action-card action-orange" onClick={() => setActive("About")}>
                  <span className="action-icon">ⓘ</span>
                  <span>
                    <strong>About</strong>
                    <small>Learn about this app</small>
                  </span>
                  <b>→</b>
                </button>
              </div>
            </section>

            <Activity history={history} setActive={setActive} />
          </>
        )}

        {active === "Chat History" && (
          <section className="dash-content-card">
            <h2>Recent Conversations</h2>
            <p className="content-subtitle">Your questions in this session.</p>
            {history.length === 0 ? (
              <div className="dash-empty">
                <span>▤</span>
                <h3>No conversations yet</h3>
                <p>Start asking questions to see your history here.</p>
                <button onClick={openAssistant}>Ask a Question</button>
              </div>
            ) : (
              history.map((item, index) => (
                <div className="history-entry" key={index}>
                  <small>{item.time}</small>
                  <strong>{item.question}</strong>
                  <p>{item.answer}</p>
                </div>
              ))
            )}
          </section>
        )}

        {active === "Settings" && (
          <section className="dash-content-card">
            <h2>Account Settings</h2>
            <p className="content-subtitle">Your current account information.</p>
            <div className="settings-row">
              <span>Account Email</span>
              <strong>{displayEmail}</strong>
            </div>
            <div className="settings-row">
              <span>Face Verification</span>
              <strong className="verified-text">✓ Verified</strong>
            </div>
            <div className="settings-row">
              <span>Application</span>
              <strong>FaceGuard AI</strong>
            </div>
          </section>
        )}

        {active === "About" && (
          <section className="dash-content-card about-card">
            <div className="about-logo">✦</div>
            <h2>FaceGuard AI</h2>
            <p>
              An intelligent assistant application combining secure
              face authentication with AI-powered question answering.
            </p>
            <span className="about-version">Version 1.0.0</span>
          </section>
        )}

        <footer className="dash-footer">
          © 2026 FaceGuard AI. Secure access. Intelligent assistance.
        </footer>

      </main>
    </div>
  );
}

function Activity({ history, setActive }) {
  return (
    <section className="dash-section activity-section">
      <div className="section-heading">
        <div>
          <h2>Recent Activity</h2>
          <p>Your latest AI interactions.</p>
        </div>
        <button onClick={() => setActive("Chat History")}>View All →</button>
      </div>

      {history.length === 0 ? (
        <div className="activity-empty">
          <span>▤</span>
          <strong>No recent questions</strong>
          <p>Start by asking a question above.</p>
        </div>
      ) : (
        history.slice(0, 3).map((item, index) => (
          <div className="activity-entry" key={index}>
            <span className="activity-symbol">✧</span>
            <div>
              <strong>{item.question}</strong>
              <small>{item.time}</small>
            </div>
          </div>
        ))
      )}
    </section>
  );
}


