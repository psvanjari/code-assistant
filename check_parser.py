"""Smoke test for data/parser.py across Python and Java samples."""

from data.parser import parse_file

TARGETS = [
    "samples/tiny_project/calculator.py",
    "samples/tiny_project/main.py",
    "samples/tiny_java/Calculator.java",
    "samples/tiny_java/Main.java",
]

for path in TARGETS:
    results = parse_file(path)
    print(f"\n=== {path} ({len(results)} definitions) ===")
    for r in results:
        calls = r.get("calls", [])
        calls_str = f"  calls={calls}" if r["kind"] == "Function" else ""
        cls = r.get("class_name") or "-"
        print(f"  {r['kind']:<10} {r['name']:<12} L{r['start_line']:>2}-{r['end_line']:<2} class={cls:<12}{calls_str}")