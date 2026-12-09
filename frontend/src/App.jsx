import Chat from "./components/Chat";
import Impact from "./components/Impact";
import GraphView from "./components/GraphView";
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
          <Impact />
        </section>
        <section className="app-column-right">
          <GraphView />
        </section>
      </main>
    </div>
  );
}