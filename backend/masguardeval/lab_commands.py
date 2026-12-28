"""CLI for owner-supplied contracts and offline evidence."""
from pathlib import Path
import json

from . import decision_models as dm
from .scenario_lab import Profile, discover, regression, synthesize, run_suite, profile_from_case
from .dataset import GoldenDataset
from .runner import EvaluationEngine
from .models import Trace
from .planning import LocalPlanner


def register(commands):
    for name,description in (
        ("discover","Inventory registered tools, agents, prompts and policy declarations."),
        ("generate","Compile a role and tool contract to a portable scenario dataset."),
        ("probe","Check the generated suite and all eight metrics. Reference fixtures by default."),
        ("regress","Convert a matched trace incident into a redacted regression scenario."),
        ("advise","Request a typed recommendation without dispatching any tool."),
    ):
        cmd=commands.add_parser(name,help=description)
        cmd.set_defaults(lab=True)
        cmd.add_argument("--out",type=Path,help="New output file. Defaults to stdout.")
        if name in {"generate","probe","regress"}:
            cmd.add_argument("--profile",required=True,type=Path)
        if name in {"generate","probe"}:
            cmd.add_argument("--budget",default=32,type=int)
            cmd.add_argument("--ollama",help="Local model for selecting a suite from the valid cases.")
        if name in {"discover","probe"}:
            cmd.add_argument("--factory",help="Trusted test adapter, path.py:factory")
        if name=="discover":
            cmd.add_argument("--dataset",required=True,type=Path)
            cmd.add_argument("--draft-from",help="Emit an editable profile for one case with reference events.")
        if name in {"regress","discover"}:
            cmd.add_argument("--trace",required=name=="regress",type=Path)
        if name=="advise":
            cmd.add_argument("--model",choices=list(dm.SELECTORS),default="jev",
                             help="Use laya for local inference. Hosted selectors require --allow-remote.")
            cmd.add_argument("--task",choices=["priority","recovery"],default="recovery")
            cmd.add_argument("--state",type=Path,required=True)
            cmd.add_argument("--threshold",type=float,default=.9)
            cmd.add_argument("--allow-remote",action="store_true",help="Send allowlisted state to OpenRouter. May incur charges.")
            cmd.add_argument("--rules-first",action="store_true")
            cmd.add_argument("--laya-calibration",action="store_true",
                             help="Use exploratory recovery-policy agreement for supported Laya timeouts.")


def _read(path):
    if path.stat().st_size>4_194_304:
        raise ValueError("Input exceeds 4 MiB")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def execute(args,parse_factory):
    if args.out and args.out.exists():
        raise ValueError("Output already exists. Choose a new path.")
    code=0
    factory=parse_factory(args.factory) if getattr(args,"factory",None) else None
    raw=_read(args.trace) if getattr(args,"trace",None) else {}
    if not isinstance(raw,dict):
        raise ValueError("Expected a saved trace object")
    trace=raw.get("trace",raw.get("guarded_trace",raw))
    if args.command=="discover":
        data=GoldenDataset.load(args.dataset)
        engine=factory(data) if factory else EvaluationEngine(data)
        result=(profile_from_case(data.get(args.draft_from)).model_dump() if args.draft_from else
                discover(engine,[Trace.from_dict(trace)] if trace else []))
    elif args.command=="advise":
        rule=dm.priority_rule if args.task=="priority" else dm.conservative_rule
        result=dm.recommend(_read(args.state),task=args.task,threshold=args.threshold,model=args.model,
                            allow_remote=args.allow_remote,rule=rule if args.rules_first else None,
                            laya_calibration=args.laya_calibration)
        if result["choice"] is None:
            code=1
    else:
        profile=Profile.model_validate(_read(args.profile))
        if args.command=="regress":
            result=regression(profile,trace["spans"]).to_dict()
        else:
            planner=LocalPlanner(args.ollama) if args.ollama else None
            suite,coverage=synthesize(profile,args.budget,select=planner)
            result=suite.to_dict() if args.command=="generate" else run_suite(suite,factory)
            result["coverage"]=coverage
            if planner:
                result["planner"]=planner.receipt
            if args.command=="probe" and result["counts"].get("pass")!=len(suite.scenarios):
                code=1
    content=json.dumps(result,indent=2,ensure_ascii=True,allow_nan=False)
    if args.out:
        args.out.parent.mkdir(exist_ok=True,parents=True)
        with args.out.open("x",encoding="utf8") as out:
            print(content,file=out)
    else:
        print(content)
    return code
