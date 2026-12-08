import Chat from "./components/Chat";
import "./App.css";

export default function App() {
  return (
    <div className="app">
      <header className="app-header">
        <h1>Code Assistant</h1>
        <p className="app-subtitle">
          Adaptive Graph-Enhanced RAG for source code
        </p>
      </header>

      <main className="app-main">
        <section className="app-column-left">
          <Chat />
          {/* Impact panel goes here in 4.2c */}
        </section>
        <section className="app-column-right">
          {/* Graph panel goes here in 4.2d */}
          <div className="panel graph-placeholder">
            <h2>Graph visualization</h2>
            <p>Coming in Step 4.2d.</p>
          </div>
        </section>
      </main>
    </div>
  );
}