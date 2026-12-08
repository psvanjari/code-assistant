"""Smoke test for change-impact analysis — direct service call."""

from data.neo4j_client import Neo4jClient

neo4j = Neo4jClient()

test_targets = ["add", "subtract", "compute", "run"]

for name in test_targets:
    affected = neo4j.get_impact_of_function(name, max_hops=3)
    print(f"\nTarget: {name}")
    print(f"  Affected: {len(affected)} function(s)")
    for a in affected:
        cls = a.get("class_name") or "-"
        print(f"    d={a['distance']}  {a['name']:<12} class={cls:<12} {a['file_path']}:{a['start_line']}-{a['end_line']}")

neo4j.close()
print("\nOK: impact analysis working.")