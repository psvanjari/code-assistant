"""
Neo4j client — thin wrapper around the official driver.

All Cypher queries live in this module, so the service layer
never contains raw Cypher (see ADR-001 §2 Decision 5, layered architecture).
"""

from neo4j import GraphDatabase
import config


class Neo4jClient:
    def __init__(self):
        self._driver = GraphDatabase.driver(
            config.NEO4J_URI,
            auth=(config.NEO4J_USER, config.NEO4J_PASSWORD),
        )

    def close(self):
        self._driver.close()

    def verify_connection(self):
        """Ping the server. Raises on failure."""
        self._driver.verify_connectivity()

    def create_function(self, name, file_path, start_line, end_line,
                        is_method=False, class_name=None):
        """Create (or merge) a Function node. Returns the node's identity."""
        with self._driver.session() as session:
            result = session.run(
                """
                MERGE (f:Function {
                    name: $name,
                    file_path: $file_path,
                    start_line: $start_line
                })
                SET f.end_line = $end_line,
                    f.is_method = $is_method,
                    f.class_name = $class_name
                RETURN elementId(f) AS node_id
                """,
                name=name, file_path=file_path,
                start_line=start_line, end_line=end_line,
                is_method=is_method, class_name=class_name,
            )
            return result.single()["node_id"]

    def create_file(self, path, language):
        """Create (or merge) a File node. Returns its elementId."""
        with self._driver.session() as session:
            result = session.run(
                """
                MERGE (f:File {path: $path})
                SET f.language = $language
                RETURN elementId(f) AS node_id
                """,
                path=path, language=language,
            )
            return result.single()["node_id"]

    def create_class(self, name, file_path, start_line, end_line):
        """Create (or merge) a Class node. Returns its elementId."""
        with self._driver.session() as session:
            result = session.run(
                """
                MERGE (c:Class {
                    name: $name,
                    file_path: $file_path,
                    start_line: $start_line
                })
                SET c.end_line = $end_line
                RETURN elementId(c) AS node_id
                """,
                name=name, file_path=file_path,
                start_line=start_line, end_line=end_line,
            )
            return result.single()["node_id"]

    def link_defined_in(self, kind, name, file_path, start_line, file_node_path):
        """
        Create a (:Function|:Class)-[:DEFINED_IN]->(:File) edge.

        `kind` must be "Function" or "Class". Using a whitelist keeps the
        label safe to interpolate — never interpolate user-supplied strings.
        """
        if kind not in ("Function", "Class"):
            raise ValueError(f"Unsupported kind: {kind}")

        with self._driver.session() as session:
            session.run(
                f"""
                MATCH (c:{kind} {{name: $name, file_path: $file_path, start_line: $start_line}})
                MATCH (f:File {{path: $file_node_path}})
                MERGE (c)-[:DEFINED_IN]->(f)
                """,
                name=name, file_path=file_path,
                start_line=start_line, file_node_path=file_node_path,
            )

    def create_calls_edge(self, caller_name, caller_file, caller_start,
                          callee_name, callee_file, callee_start):
        """Create a (a:Function)-[:CALLS]->(b:Function) edge."""
        with self._driver.session() as session:
            session.run(
                """
                MATCH (a:Function {name: $caller_name, file_path: $caller_file, start_line: $caller_start})
                MATCH (b:Function {name: $callee_name, file_path: $callee_file, start_line: $callee_start})
                MERGE (a)-[:CALLS]->(b)
                """,
                caller_name=caller_name, caller_file=caller_file, caller_start=caller_start,
                callee_name=callee_name, callee_file=callee_file, callee_start=callee_start,
            )

    def get_all_function_names(self):
        """Return a set of all Function names in the graph."""
        with self._driver.session() as session:
            result = session.run("MATCH (f:Function) RETURN DISTINCT f.name AS name")
            return {r["name"] for r in result}

    def get_callers_of_function(self, name, max_hops=2):
        """
        Return Function nodes that transitively call `name` within `max_hops`.
        Each item includes a `distance` field (1 = direct caller).
        """
        with self._driver.session() as session:
            result = session.run(
                """
                MATCH (target:Function {name: $name})<-[:CALLS*1..%d]-(caller:Function)
                RETURN DISTINCT caller.name AS name,
                                caller.file_path AS file_path,
                                caller.start_line AS start_line,
                                caller.end_line AS end_line,
                                length(shortestPath((target)<-[:CALLS*]-(caller))) AS distance
                ORDER BY distance
                """ % max_hops,
                name=name,
            )
            return [dict(r) for r in result]

    def get_callees_of_function(self, name, max_hops=2):
        """Symmetric to get_callers_of_function — functions that `name` calls."""
        with self._driver.session() as session:
            result = session.run(
                """
                MATCH (target:Function {name: $name})-[:CALLS*1..%d]->(callee:Function)
                RETURN DISTINCT callee.name AS name,
                                callee.file_path AS file_path,
                                callee.start_line AS start_line,
                                callee.end_line AS end_line,
                                length(shortestPath((target)-[:CALLS*]->(callee))) AS distance
                ORDER BY distance
                """ % max_hops,
                name=name,
            )
            return [dict(r) for r in result]
        
    def get_impact_of_function(self, function_name, max_hops=3):
        """
        Return all functions that transitively call `function_name` within
        `max_hops` — i.e., functions whose behaviour could be affected if
        `function_name` is modified.

        This is the core query of the change-impact feature (ADR §2 Decision 3):
        a reverse CALLS traversal from the target function outward.
        """
        with self._driver.session() as session:
            result = session.run(
                """
                MATCH (target:Function {name: $name})<-[:CALLS*1..%d]-(affected:Function)
                RETURN DISTINCT affected.name AS name,
                                affected.file_path AS file_path,
                                affected.start_line AS start_line,
                                affected.end_line AS end_line,
                                affected.class_name AS class_name,
                                length(shortestPath((target)<-[:CALLS*]-(affected))) AS distance
                ORDER BY distance, affected.name
                """ % max_hops,
                name=function_name,
            )
            return [dict(r) for r in result]

    def get_graph_for_visualization(self, limit=500):
        """
        Return all nodes and their edges for Cytoscape.js visualization.

        The `limit` bounds the node count so large repositories don't
        overwhelm the browser. Edges are filtered to those whose endpoints
        are both in the returned node set — otherwise Cytoscape would
        complain about dangling references.

        Returns:
            (node_records, edge_records) — both are lists of dicts with
            the raw Neo4j data (elementId, labels, properties).
        """
        with self._driver.session() as session:
            # Fetch nodes up to the limit
            node_records = list(session.run(
                """
                MATCH (n)
                RETURN elementId(n) AS id, labels(n) AS labels, properties(n) AS props
                LIMIT $limit
                """,
                limit=limit,
            ))
            node_ids = [r["id"] for r in node_records]

            if not node_ids:
                return node_records, []

            # Fetch edges where both endpoints are in the returned node set
            edge_records = list(session.run(
                """
                MATCH (a)-[r]->(b)
                WHERE elementId(a) IN $ids AND elementId(b) IN $ids
                RETURN elementId(r) AS id,
                       elementId(a) AS source,
                       elementId(b) AS target,
                       type(r) AS type
                """,
                ids=node_ids,
            ))
            return node_records, edge_records
        
    def get_function_details(self, name, file_path=None):
        """Return full metadata for a function, optionally disambiguated by file."""
        with self._driver.session() as session:
            if file_path:
                result = session.run(
                    """
                    MATCH (f:Function {name: $name, file_path: $file_path})
                    RETURN f.name AS name, f.file_path AS file_path,
                           f.start_line AS start_line, f.end_line AS end_line,
                           f.class_name AS class_name
                    LIMIT 1
                    """,
                    name=name, file_path=file_path,
                )
            else:
                result = session.run(
                    """
                    MATCH (f:Function {name: $name})
                    RETURN f.name AS name, f.file_path AS file_path,
                           f.start_line AS start_line, f.end_line AS end_line,
                           f.class_name AS class_name
                    LIMIT 1
                    """,
                    name=name,
                )
            record = result.single()
            return dict(record) if record else None


    def create_imports_edge(self, source_file_path, target_file_path):
        """
        Create a (:File)-[:IMPORTS]->(:File) edge.

        Both file nodes must exist. Called from ingestion pass 2.
        """
        with self._driver.session() as session:
            session.run(
                """
                MATCH (src:File {path: $src})
                MATCH (dst:File {path: $dst})
                MERGE (src)-[:IMPORTS]->(dst)
                """,
                src=source_file_path, dst=target_file_path,
            )

    def count_nodes(self):
        with self._driver.session() as session:
            result = session.run("MATCH (n) RETURN count(n) AS c")
            return result.single()["c"]

    def delete_all(self):
        """Wipe the graph — used between ingestion runs during development."""
        with self._driver.session() as session:
            session.run("MATCH (n) DETACH DELETE n")
