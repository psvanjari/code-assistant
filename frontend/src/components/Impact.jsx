import { useState } from "react";
import { analyzeImpact } from "../api/client";

export default function Impact() {
  const [functionName, setFunctionName] = useState("");
  const [maxHops, setMaxHops] = useState(3);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  async function handleAnalyze(e) {
    e.preventDefault();
    const trimmed = functionName.trim();
    if (!trimmed) return;

    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const data = await analyzeImpact(trimmed, maxHops);
      setResult(data);
    } catch (err) {
      const detail =
        err?.response?.data?.detail || err?.message || "Request failed";
      setError(detail);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="panel impact-panel">
      <h2>Change-impact analysis</h2>
      <p className="panel-hint">
        If you modify a function, which functions could break?
      </p>

      <form onSubmit={handleAnalyze} className="impact-form">
        <input
          type="text"
          className="impact-input"
          placeholder="Function name (e.g. add)"
          value={functionName}
          onChange={(e) => setFunctionName(e.target.value)}
          disabled={loading}
        />
        <label className="impact-hops">
          Max hops
          <input
            type="number"
            min="1"
            max="10"
            value={maxHops}
            onChange={(e) => setMaxHops(parseInt(e.target.value) || 1)}
            disabled={loading}
          />
        </label>
        <button type="submit" disabled={loading || !functionName.trim()}>
          {loading ? "Analyzing…" : "Analyze"}
        </button>
      </form>

      {error && <div className="chat-error">Error: {error}</div>}

      {result && (
        <div className="impact-result">
          {result.count === 0 ? (
            <p className="impact-empty">
              No functions call <code>{result.function_name}</code> within{" "}
              {maxHops} hop{maxHops > 1 ? "s" : ""}.
              {maxHops < 5 && " Try increasing max hops."}
            </p>
          ) : (
            <>
              <p className="impact-summary">
                <strong>{result.count}</strong> function
                {result.count !== 1 ? "s" : ""} could be affected by changing{" "}
                <code>{result.function_name}</code>.
              </p>
              <ul className="impact-list">
                {result.affected.map((f, i) => (
                  <li
                    key={i}
                    className={`impact-item impact-distance-${Math.min(
                      f.distance,
                      3
                    )}`}
                  >
                    <span className="impact-distance">d={f.distance}</span>
                    <span className="impact-name">{f.name}</span>
                    {f.class_name && (
                      <span className="impact-class">({f.class_name})</span>
                    )}
                    <span className="impact-loc">
                      {f.file_path}:{f.start_line}-{f.end_line}
                    </span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}
    </div>
  );
}