import { useState } from "react";
import { askQuestion } from "../api/client";

export default function Chat() {
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  async function handleAsk(e) {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed) return;

    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const data = await askQuestion(trimmed);
      setResult(data);
      } catch (err) {
      let detail;
      if (err?.code === "ECONNABORTED" || err?.message?.includes("timeout")) {
        detail =
          "The request timed out. Gemini is likely rate-limited on the free tier. Wait 30 seconds and try again.";
      } else {
        detail =
          err?.response?.data?.detail || err?.message || "Request failed";
      }
      setError(detail);
    } finally {
      setLoading(false);
    }
  }

  function handleKeyDown(e) {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      handleAsk(e);
    }
  }

  return (
    <div className="panel chat-panel">
      <h2>Ask about the code</h2>

      <form onSubmit={handleAsk} className="chat-form">
        <textarea
          className="chat-input"
          placeholder="e.g. What calls the add function?"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={handleKeyDown}
          rows={2}
          disabled={loading}
        />
        <button type="submit" disabled={loading || !question.trim()}>
          {loading ? "Thinking…" : "Ask"}
        </button>
      </form>

      {error && <div className="chat-error">Error: {error}</div>}

      {result && (
        <div className="chat-result">
          <div className="chat-meta">
            <span>
              <strong>mode:</strong> {result.mode}
            </span>
            {result.seed && (
              <span>
                <strong>seed:</strong> {result.seed}
              </span>
            )}
            <span>
              <strong>latency:</strong>{" "}
              {(result.latency_ms / 1000).toFixed(1)}s
            </span>
          </div>

          <div className="chat-answer">{result.answer}</div>

          {result.sources?.length > 0 && (
            <div className="chat-sources">
              <h3>Sources</h3>
              <ul>
                {result.sources.map((s, i) => (
                  <li key={i} className="source-item">
                    <span className="source-name">{s.name}</span>
                    <span className="source-kind">({s.kind})</span>
                    <span className="source-loc">
                      {s.file_path}:{s.start_line}-{s.end_line}
                    </span>
                    <span className={`source-badge source-${s.source}`}>
                      {s.source}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}