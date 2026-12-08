# ADR-001: Architecture for an Adaptive Graph-Enhanced RAG Developer Assistant

**Status:** Accepted  
**Date:** 2026-12-08  
**Author:** Pratik Vanjari  
**Deciders:** Project author, project guide  

---

## 1. Context and Problem

Developers working on large codebases need to answer two structurally different
kinds of questions:

1. **Semantic / local questions** — *"What does the payment service do?"*  
   These are best answered by vector similarity search over natural-language
   descriptions of code.

2. **Structural / global questions** — *"What calls the `charge` function?"*,  
   *"Which classes extend `BaseController`?"*  
   These are best answered by traversing an explicit graph of code entities and
   their relationships.

Pure vector RAG fails on (2) because embeddings capture semantic similarity, not
call-graph topology. Pure graph search fails on (1) because graph nodes only
store names and locations, not the intent of the code.

The project must:

- Build the underlying structure **deterministically** from source code
  (not via LLM extraction, which is slow and unreliable).
- Select the right retrieval mode per query, either graph, vector, or both.
- Produce answers with **verifiable citations** (`file:line`).
- Support **change-impact analysis** as a first-class feature.

---

## 2. Decisions

### Decision 1 — Languages in scope (MVP)

**Chosen:** Python and Java.

**Rationale:**
- **Python** — excellent Tree-sitter grammar, simple ASTs, minimal parser
  maintenance burden.
- **Java** — representative of the large enterprise codebases the system targets.
  Java's explicit `extends`/`implements` syntax produces a deterministic and
  verifiable class-hierarchy graph, which strengthens the evaluation chapter.

**Consequence:** TypeScript, C#, Go are out of scope. Documented as future work.

---

### Decision 2 — Graph database: Neo4j via Docker

**Chosen:** Neo4j 5, launched as a Docker container.

**Rationale:**
- Cypher is expressive enough that the entire change-impact analysis is a
  single query (`MATCH (f)<-[:CALLS*1..3]-(caller)`).
- Docker gives one-command launch, one-command reset, and reproducibility on
  any machine (required for thesis defence).
- Neo4j's free Community Edition is sufficient.

**Alternatives rejected:**
- Neo4j Desktop — heavier install, per-machine state, harder to reproduce.
- AuraDB cloud — internet dependency; free tier is size-constrained.
- FalkorDB / Memgraph — Cypher-compatible but smaller learning ecosystem;
  not worth the migration risk for a single-developer project.

---

### Decision 3 — Graph schema

**Chosen:** Four node types, four edge types.

**Node types**

| Label      | Key properties                                              | Represents         |
| :--------- | :---------------------------------------------------------- | :----------------- |
| `File`     | `path`, `language`                                          | A source file      |
| `Class`    | `name`, `file_path`, `start_line`, `end_line`               | Class / interface  |
| `Function` | `name`, `file_path`, `start_line`, `end_line`, `is_method`, `class_name` | Function / method |
| `Module`   | `name`                                                      | Package / folder   |

**Edge types**

| Relationship   | Direction                     | Meaning                       |
| :------------- | :---------------------------- | :---------------------------- |
| `DEFINED_IN`   | `Function → File`, `Class → File` | Where the entity is defined |
| `CALLS`        | `Function → Function`         | Invocation relationship       |
| `IMPORTS`      | `File → File / File → Module` | Static import dependency      |
| `EXTENDS`      | `Class → Class`               | Inheritance / implementation  |

**Design constraints (all future changes must respect these):**

1. Every `Function` and `Class` node **must** have `file_path`, `start_line`,
   `end_line`. Otherwise citations are impossible.
2. Node identity for `MERGE` is `(label, name, file_path, start_line)` — never
   merge on name alone, or two same-named functions in different files collide.
3. **Do not add `VARIABLE`, `PARAMETER`, `ANNOTATION`, or `FIELD` nodes** in the
   MVP. They dramatically inflate graph size without contributing to any
   specified feature. Documented as future work.

**Why this schema is sufficient:**

- Change-impact analysis → `CALLS` (reverse traversal) + `IMPORTS` (reverse).
- Architecture visualisation → all nodes and edges.
- "What does X do?" → `Function`/`Class` properties → vector search over
  descriptions.
- "Where is X defined?" → `DEFINED_IN`.

---

### Decision 4 — Retrieval and router

**Chosen:** Three retrieval modes, selected by a keyword-based router.

| Mode       | Behaviour                                                |
| :--------- | :------------------------------------------------------- |
| `vector`   | Top-k semantic search over ChromaDB                      |
| `graph`    | Seed entity extraction + CALLS/IMPORTS traversal, depth 2 |
| `hybrid`   | Both in parallel; fuse with Reciprocal Rank Fusion (RRF) |

**Router rules (initial version):**

| Query contains one of …                                                                                  | Route    |
| :------------------------------------------------------------------------------------------------------- | :------- |
| `calls`, `depends on`, `imports`, `inherits`, `extends`, `implements`, `affected by`, `uses`, `references` | `graph`  |
| `what does`, `explain`, `purpose`, `how does`, `describe`, `summarize`                                    | `vector` |
| Neither category, or both                                                                                | `hybrid` |

**Rationale for starting rule-based:** a hand-written rule table is auditable,
cheap to run, and easy to evaluate (its confusion matrix becomes part of the
results chapter). An embedding-based classifier is a possible Phase 5 upgrade
if the rules underperform on the evaluation set.

---

### Decision 5 — Architecture style: layered, not MVC

**Chosen:** Four-layer service architecture.

```
Presentation  →  API  →  Service  →  Data
                (FastAPI)  (retrieval, routing, impact)  (Neo4j, ChromaDB, Tree-sitter, Gemini)
```

Plus a separate **ingestion pipeline** (offline, batch) that shares only the
data layer with the online query path.

**Rationale:** the project has two structurally different pipelines
(batch vs. request-response). MVC assumes one. A layered architecture
matches reality, keeps each service testable in isolation, and is what
FastAPI + React naturally support.

**Alternatives rejected:** MVC (does not model the ingestion pipeline),
hexagonal / clean architecture (over-engineered for a single-developer
final-year project).

---

### Decision 6 — LLM provider

**Chosen:** Google Gemini, via the current `google-genai` SDK.

**Models:**
- **Generation (final answers, descriptions):** `gemini-3.5-flash`
- **Embeddings:** Gemini embedding model (added in Phase 2)
- **Pro tier:** reserved as an optional upgrade, not used in MVP.

**Rationale:** free tier is sufficient; long context window suits
repository-scale retrieval; single provider simplifies configuration
and the thesis narrative.

**Explicitly excluded:** using an LLM to *build* the graph. The graph is a
deterministic AST artefact. LLMs appear only in the generation step.

---

## 3. Consequences

**Positive:**

- Every design choice is testable against a specific evaluation metric
  (see §4).
- The graph is deterministic and reproducible — running ingestion twice
  produces the same graph.
- Failures are localised by layer: a wrong answer is either a retrieval
  failure, a router misclassification, or a generation failure — each
  has its own test.

**Negative / risks:**

- Two languages to maintain grammars for. Mitigated by testing each
  independently before adding Java-specific logic.
- Rule-based router will misclassify some ambiguous queries. Accepted;
  measured in evaluation and listed as a limitation.
- `CALLS` resolution will be incomplete for dynamic dispatch, decorators,
  reflection, and higher-order functions. Accepted; resolution rate is
  reported as a limitation.

---

## 4. Evaluation plan (declared here so the design serves the metric)

| Metric              | Method                                                             |
| :------------------ | :----------------------------------------------------------------- |
| Retrieval accuracy  | Recall@1/5/10 on 30 hand-labelled queries                           |
| Router accuracy     | Confusion matrix on the same 30 queries, labelled by expected mode  |
| Answer correctness  | 3-point rubric (correct / partial / wrong) with citations checked   |
| Impact analysis     | Precision + recall vs. manual ground truth on 10 functions          |
| Ablation            | vector-only, graph-only, hybrid (no router), full system            |
| Latency             | Per-mode p50/p95 recorded during evaluation                         |

---

## 5. Out of scope (documented as future work)

- Languages beyond Python and Java.
- Variable, parameter, field nodes in the graph.
- Embedding-based router classifier.
- Cross-repository analysis.
- Fine-tuned embedding or generation models.
- Streaming answers / conversation memory.

---

## 6. Change log

- **2026-12-08** — Initial draft. All six decisions accepted.