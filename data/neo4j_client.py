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

    def count_nodes(self):
        with self._driver.session() as session:
            result = session.run("MATCH (n) RETURN count(n) AS c")
            return result.single()["c"]

    def delete_all(self):
        """Wipe the graph — used between ingestion runs during development."""
        with self._driver.session() as session:
            session.run("MATCH (n) DETACH DELETE n")
