# Work with the published CLI

## Start with one file

The [first evaluation](/docs/stable/) runs without external files. To try the CLI, copy that example into `make_case.py`. Replace the temporary directory block with this line and run `python make_case.py` in an empty working directory.

```python
Path("case.json").write_text(json.dumps({"scenarios": [case]}), encoding="utf-8")
```

## Save a comparison

```sh
masguardeval validate --dataset case.json --summary
masguardeval evaluate --dataset case.json --scenario first_read --summary --out pair.json
masguardeval trace-report --input pair.json --mode guarded --md-out guarded.md
```

Look for one scenario, a stopped guarded run and a new Markdown report. Review the report before sharing. The paired JSON can contain raw inputs and outputs.

## Generate tests from a contract

Use `masguardeval generate --profile profile.json --budget 16 --out cases.json` with a [sample contract](https://github.com/Ajey95/Mas_Governance/blob/v0.4.0/examples/recovery-profile.json).
Inspect the result with `masguardeval discover --dataset cases.json` and run `masguardeval probe --profile profile.json`. Probes run scripted examples unless you specify a trusted factory. Use `regress --help` for trace conversion and `advise --help` for optional recommendations.

## Switch versions safely

`run-agent` executes trusted Python code. Only enable an unguarded comparison with isolated handlers. Use `masguardeval compare-agent --help` to review its opt-in requirement.

The 0.3.0 wheel includes the attribution scorers. Earlier versions through 0.2.2 lack these helpers. [Compare capabilities and migrate](/docs/versions/) in a new environment. Keep separate stores for stable and development runs.
