"""Smoke test for data/neo4j_client.py."""

from data.neo4j_client import Neo4jClient

client = Neo4jClient()
client.verify_connection()
print("Connected to Neo4j.")

client.delete_all()
print("Graph cleared.")

node_id = client.create_function(
    name="add",
    file_path="samples/tiny_project/calculator.py",
    start_line=1,
    end_line=2,
)
print(f"Created Function 'add' with internal id {node_id}")
print(f"Total nodes: {client.count_nodes()}")

client.close()
print("\nOK: Neo4j client is working.")