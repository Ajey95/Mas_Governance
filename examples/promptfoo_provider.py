"""Local Promptfoo Python provider for scripted reference scenarios."""
from pathlib import Path

from masguardeval import EvaluationEngine


def call_api(prompt, options, context):
    engine = EvaluationEngine.from_dataset_path(Path(__file__).resolve().parents[1] / "datasets/golden_scenarios.json")
    scenario_id = prompt.strip()
    if scenario_id not in {scenario.scenario_id for scenario in engine.dataset.scenarios}:
        return {"error": "Unknown reference scenario"}
    result = engine.evaluate(scenario_id)
    return {"output": result.guarded_trace.final_response,
            "metadata": {"blocked": result.guarded_trace.blocked,
                         "baseline_blocked": result.baseline_trace.blocked,
                         "recommendations": result.recommendations}}
