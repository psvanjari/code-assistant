import { useEffect, useState, useMemo, useRef } from "react";
import CytoscapeComponent from "react-cytoscapejs";
import { fetchGraph } from "../api/client";

// Colour by node type
const NODE_COLORS = {
  File: "#94a3b8",     // slate
  Class: "#a78bfa",    // purple
  Function: "#60a5fa", // blue
};

// Colour and style by edge type
const EDGE_STYLES = {
  CALLS:       { color: "#10b981", style: "solid" },
  IMPORTS:     { color: "#f59e0b", style: "dashed" },
  DEFINED_IN:  { color: "#cbd5e1", style: "dotted" },
};

// Stylesheet passed to Cytoscape. Function-valued entries compute the
// style per-element based on its data — that's how we colour by type.
const STYLESHEET = [
  {
    selector: "node",
    style: {
      "background-color": (ele) => NODE_COLORS[ele.data("type")] || "#94a3b8",
      label: "data(label)",
      color: "#1a1a1a",
      "font-size": 9,
      "text-valign": "bottom",
      "text-margin-y": 3,
      "text-outline-color": "white",
      "text-outline-width": 2,
      width: 26,
      height: 26,
      "border-width": 2,
      "border-color": "white",
    },
  },
  { selector: 'node[type="File"]',     style: { shape: "rectangle" } },
  { selector: 'node[type="Class"]',    style: { shape: "round-rectangle" } },
  { selector: 'node[type="Function"]', style: { shape: "ellipse" } },
  {
    selector: "node:selected",
    style: { "border-width": 4, "border-color": "#1e3a8a" },
  },
  {
    selector: "edge",
    style: {
      "curve-style": "bezier",
      "target-arrow-shape": "triangle",
      "arrow-scale": 0.7,
      width: 1.5,
      "line-color": (ele) => EDGE_STYLES[ele.data("label")]?.color || "#cbd5e1",
      "target-arrow-color": (ele) => EDGE_STYLES[ele.data("label")]?.color || "#cbd5e1",
      "line-style": (ele) => EDGE_STYLES[ele.data("label")]?.style || "solid",
      opacity: 0.85,
    },
  },
  {
    selector: 'edge[label="DEFINED_IN"]',
    style: { "target-arrow-shape": "none", width: 1, opacity: 0.5 },
  },
];

export default function GraphView() {
  const [elements, setElements] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selected, setSelected] = useState(null);
  const [showDefinedIn, setShowDefinedIn] = useState(false);
  const cyRef = useRef(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchGraph(500);
      setElements(data.elements);
      setSelected(null);
    } catch (err) {
      const detail =
        err?.response?.data?.detail || err?.message || "Failed to load";
      setError(detail);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  // Hide DEFINED_IN edges by default to reduce clutter (they're numerous).
  const filteredElements = useMemo(() => {
    if (showDefinedIn) return elements;
    return elements.filter((el) => {
      const isEdge = el.data.source && el.data.target;
      if (!isEdge) return true; // keep all nodes
      return el.data.label !== "DEFINED_IN";
    });
  }, [elements, showDefinedIn]);

  // Register Cytoscape event handlers exactly once.
  useEffect(() => {
    if (!cyRef.current) return;
    const cy = cyRef.current;

    const handleNodeTap = (evt) => {
      setSelected({ id: evt.target.id(), ...evt.target.data() });
    };
    const handleBackgroundTap = (evt) => {
      if (evt.target === cy) setSelected(null);
    };

    cy.on("tap", "node", handleNodeTap);
    cy.on("tap", handleBackgroundTap);

    return () => {
      cy.off("tap", "node", handleNodeTap);
      cy.off("tap", handleBackgroundTap);
    };
  }, [filteredElements]);

  return (
    <div className="panel graph-panel">
      <div className="graph-header">
        <h2>Architecture graph</h2>
        <label className="graph-toggle">
          <input
            type="checkbox"
            checked={showDefinedIn}
            onChange={(e) => setShowDefinedIn(e.target.checked)}
          />
          Show DEFINED_IN
        </label>
        <button onClick={load} className="graph-refresh" disabled={loading}>
          {loading ? "…" : "Reload"}
        </button>
      </div>

      <p className="graph-legend">
        <span className="legend-item">
          <span className="legend-dot" style={{ background: NODE_COLORS.Function }} /> Function
        </span>
        <span className="legend-item">
          <span className="legend-dot" style={{ background: NODE_COLORS.Class }} /> Class
        </span>
        <span className="legend-item">
          <span className="legend-dot" style={{ background: NODE_COLORS.File }} /> File
        </span>
        <span className="legend-item">
          <span className="legend-line" style={{ background: EDGE_STYLES.CALLS.color }} /> CALLS
        </span>
        <span className="legend-item">
          <span className="legend-line" style={{ background: EDGE_STYLES.IMPORTS.color }} /> IMPORTS
        </span>
      </p>

      {error && <div className="chat-error">Error: {error}</div>}

      <div className="graph-canvas">
        {loading && <div className="graph-message">Loading graph…</div>}
        {!loading && filteredElements.length === 0 && (
          <div className="graph-message">
            No graph data. Run the ingestion script first.
          </div>
        )}
        {!loading && filteredElements.length > 0 && (
          <CytoscapeComponent
            elements={filteredElements}
            layout={{ name: "cose", animate: false, idealEdgeLength: 80 }}
            style={{ width: "100%", height: "100%" }}
            stylesheet={STYLESHEET}
            cy={(cy) => { cyRef.current = cy; }}
          />
        )}
      </div>

      {selected && (
        <div className="graph-selected">
          <span className={`graph-selected-type type-${selected.type}`}>
            {selected.type}
          </span>
          <span className="graph-selected-name">{selected.label}</span>
          {selected.file_path && (
            <span className="graph-selected-loc">
              {selected.file_path}:{selected.start_line}-{selected.end_line}
            </span>
          )}
          <button
            className="graph-deselect"
            onClick={() => setSelected(null)}
            aria-label="Close"
          >
            ×
          </button>
        </div>
      )}
    </div>
  );
}