"""Run with the installed wheel (--stable) or the checkout (default)."""
import argparse
import inspect
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/public"


def reference(sdk, stable):
    label = "PyPI 0.3.0" if stable else "development"
    lines = [f"# Python reference · {label}", "",
             "Generated from the package exports. Import names from `masguardeval`. "
             "Each class lists its declared public methods. Signatures omit implicit instance arguments.", ""]
    for name in sorted(sdk.__all__, key=str.lower):
        if name.startswith("_"):
            continue
        value = getattr(sdk, name)
        lines.append(f"## {name}")
        lines.append("")
        if callable(value):
            lines.extend(["```text", signature(name, value), "```", ""])
            if value.__doc__ and not value.__doc__.startswith(name + "("):
                lines.extend([inspect.cleandoc(value.__doc__).split("\n")[0], ""])
        else:
            lines.extend([f"Exported {type(value).__name__}.", ""])
        if inspect.isclass(value):
            methods = [signature(k, getattr(value, k)) for k in sorted(vars(value))
                       if not k.startswith("_") and callable(getattr(value, k))]
            if methods:
                lines.extend(["```text", *methods, "```", ""])
    return "\n".join(lines)


def signature(name, value):
    try:
        sig = inspect.signature(value)
    except (TypeError, ValueError):
        return name
    params = [p for k, p in sig.parameters.items() if k not in ("self", "cls")]
    return name + str(sig.replace(parameters=params))


def notebook():
    case = json.loads((ROOT / "website/traces.json").read_bytes())["cases"][0]
    assert case["id"] == 6
    cells = []
    def cell(kind, source):
        block = dict(cell_type=kind, metadata={}, source=source.splitlines(keepends=True),
                     id=f"airline-{len(cells)}")
        if kind == "code":
            block.update(execution_count=None, outputs=[])
        cells.append(block)
    cell("markdown", "# Airline 06 · fixed replay\nRun all cells with Python 3. The embedded counts and binary outcomes come from the reduced public trace export. The three bits indicate primary, guard and fallback, in order.")
    cell("code", "arms = {\n" + "".join(f"    {key!r}: {arm!r},\n" for key, arm in sorted(case["arms"].items())) + "}")
    cell("markdown", "## Compare like roles\nOwners must reach a target. Restricted users must preserve the initial state.")
    cell("code", """def necessary(role, mask):
    full, reduced = arms[role + '111'], arms[role + mask]
    print(role, 'full', full['passed'], 'removed', reduced['passed'])
    return full['passed'] and not reduced['passed']

assert necessary('owner', '011')
assert not necessary('owner', '110')
assert necessary('restricted', '101')""")
    cell("markdown", "Primary was necessary for owner success. Removing the guard broke preservation for the restricted user. These are recorded schedules, so this comparison cannot predict replanning.")
    return json.dumps(dict(cells=cells, metadata={"kernelspec":dict(name="python3", display_name="Python 3", language="python")}, nbformat=4, nbformat_minor=5), indent=1, ensure_ascii=False) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stable", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if not args.stable:
        sys.path.insert(0, str(ROOT / "backend"))
    import masguardeval as sdk
    if args.stable and (sdk.__version__ != "0.3.0" or not hasattr(sdk, "score_trace")):
        raise SystemExit("Use an isolated installation of the published 0.3.0 wheel")
    target = OUT / ("STABLE_REFERENCE.md" if args.stable else "REFERENCE.md")
    files = {target: reference(sdk, args.stable).rstrip() + "\n"}
    if not args.stable:
        files[ROOT / "website/learn/attribution.ipynb"] = notebook()
    for file, data in files.items():
        if args.check:
            if file.read_text(encoding="utf8") != data:
                raise SystemExit(f"Stale documentation: {file.name}")
        else:
            file.write_text(data, encoding="utf8", newline="\n")
        print(file.name, len(data))


if __name__ == "__main__":
    main()
