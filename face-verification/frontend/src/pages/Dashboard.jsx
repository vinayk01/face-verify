import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, session } from "../api";

export default function Dashboard() {
  const nav = useNavigate();
  const [data, setData] = useState(null);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [error, setError] = useState("");
  const [asking, setAsking] = useState(false);

  useEffect(() => {
    api("/secure/hello", { faceToken: session.faceToken })
      .then(setData)
      .catch(() => {
        session.faceToken = null;
        nav("/scan");
      });
  }, []);

  async function askAssistant(event) {
    event.preventDefault();
    setAsking(true);
    setError("");
    setAnswer("");

    try {
      const result = await api("/assistant/ask", {
        method: "POST",
        json: { question },
      });
      setAnswer(result.answer);
    } catch (err) {
      setError(err.message || "Could not get an answer.");
    } finally {
      setAsking(false);
    }
  }

  return (
    <main>
      <h1>Dashboard</h1>
      <div className="card">
        <p className="msg ok">Face matched. Access granted.</p>
        <p>{data ? data.message : "Checking…"}</p>
      </div>

      <div className="card">
        <h2>Ask the AI assistant</h2>
        <form onSubmit={askAssistant}>
          <label htmlFor="assistant-question">Your question</label>
          <textarea
            id="assistant-question"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            maxLength={500}
            required
          />
          <button type="submit" disabled={asking}>
            {asking ? "Thinking…" : "Ask"}
          </button>
        </form>
        {answer && <p>{answer}</p>}
        {error && <p role="alert">{error}</p>}
      </div>

      <button className="ghost" onClick={() => { session.clear(); nav("/"); }}>
        Log out
      </button>
    </main>
  );
}
