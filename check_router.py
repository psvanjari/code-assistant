"""Smoke test for services/router_service.py."""

from services.router_service import route

test_queries = [
    # (query, expected_mode)
    ("What calls add?", "graph"),
    ("Which functions depend on Calculator?", "graph"),
    ("What does the Calculator class do?", "vector"),
    ("Explain the compute method", "vector"),
    ("Describe the subtract function", "vector"),
    ("What is the purpose of main?", "vector"),
    ("What calls add and how does it work?", "hybrid"),
    ("How does the run function use Calculator?", "hybrid"),
    ("Show me arithmetic", "hybrid"),
    ("subtract numbers", "hybrid"),
]

print(f"{'QUERY':<55} {'EXPECTED':<10} {'GOT':<10} {'OK'}")
print("-" * 90)

all_ok = True
for query, expected in test_queries:
    got = route(query)
    ok = "✅" if got == expected else "❌"
    if got != expected:
        all_ok = False
    print(f"{query:<55} {expected:<10} {got:<10} {ok}")

print()
if all_ok:
    print("OK: router matches all expected classifications.")
else:
    print("FAIL: some queries were misrouted — see table above.")