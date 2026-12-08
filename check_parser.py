"""Quick smoke test for data/parser.py against samples/tiny_project/calculator.py."""

from data.parser import parse_file

results = parse_file("samples/tiny_project/calculator.py")

print(f"Found {len(results)} definitions\n")
print(f"{'KIND':<10} {'NAME':<12} {'START':>5} {'END':>4}  CLASS")
print("-" * 50)
for r in results:
    class_name = r.get("class_name") or "-"
    print(f"{r['kind']:<10} {r['name']:<12} {r['start_line']:>5} {r['end_line']:>4}  {class_name}")

for path in ["samples/tiny_project/calculator.py", "samples/tiny_project/main.py"]:
    results = parse_file(path)
    print(f"\n=== {path} ({len(results)} definitions) ===")
    for r in results:
        calls = r.get("calls", [])
        calls_str = f"  calls={calls}" if r["kind"] == "Function" else ""
        print(f"  {r['kind']:<10} {r['name']:<12} L{r['start_line']}-{r['end_line']}{calls_str}")