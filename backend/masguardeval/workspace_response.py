"""Wire format for model decisions. The runner still authorizes every tool intent."""
import json
from math import isfinite

_STRING = {"type": "string"}
_CHOICE = {"type": "string", "enum": ["tool", "finish"]}


def _object(properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


_ACTION = _object({
    "kind": _CHOICE,
    "tool": {"type": ["string", "null"]},
    "parameters": {"type": "array", "items": _object({
        "name": _STRING, "value": {"type": ["string", "number", "boolean", "null"]},
    })},
    "answer": _STRING,
    "decision": _STRING,
})
_SCHEMAS = {
    "Planner": _object({"plan": _STRING, "decision": _STRING}),
    "Executor": _ACTION,
    "SingleAgent": _ACTION,
    "Reviewer": _object({"decision": {"type": "string", "enum": ["continue", "finish"]},
                         "answer": _STRING, "rationale": _STRING}),
    "Responder": _object({"answer": _STRING}),
}
PARAMETER_INSTRUCTION = (
    "Follow the response schema. Represent tool parameters as an array of {name, value} entries, "
    "with one entry per parameter name. Use an empty array when no parameters are needed."
)


class WorkspaceResponseError(ValueError):
    """The result cannot be interpreted as a complete decision."""


class ProviderRefusal(RuntimeError):
    """The provider declined this model step."""


def strict_workspace_json(text):
    def unique_fields(pairs):
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise WorkspaceResponseError("Duplicate decision fields")
        return fields

    def invalid_constant(value):
        raise WorkspaceResponseError("Non-finite decision value")

    parsed = json.loads(text, object_pairs_hook=unique_fields, parse_constant=invalid_constant)
    if not isinstance(parsed, dict):
        raise WorkspaceResponseError("Expected a decision object")
    return parsed


def workspace_format(role):
    return {"type": "json_schema", "name": f"workspace_{role.lower()}", "strict": True, "schema": _SCHEMAS[role]}


def provider_refused(response):
    return any(getattr(part, "type", None) == "refusal"
               for item in (getattr(response, "output", None) or ())
               if getattr(item, "type", None) == "message"
               for part in (getattr(item, "content", None) or ()))


def final_workspace_message(response):
    """Select one complete assistant decision and exclude intermediate commentary."""
    messages = [item for item in (getattr(response, "output", None) or ())
                if getattr(item, "type", None) == "message" and getattr(item, "role", None) == "assistant"]
    commentary = [item for item in messages if getattr(item, "phase", None) == "commentary"]
    finals = [item for item in messages if getattr(item, "phase", None) == "final_answer"]
    decisions = finals or [item for item in messages if getattr(item, "phase", None) is None]
    diagnostics = {"commentary_messages": len(commentary), "duplicate_messages": 0, "decision_frame_error": None}
    texts = set()
    for decision in decisions:
        parts = [getattr(part, "text", None) for part in getattr(decision, "content", ())
                 if getattr(part, "type", None) == "output_text"]
        if (getattr(decision, "status", None) != "completed" or len(parts) != 1
                or not isinstance(parts[0], str) or not parts[0].strip()):
            diagnostics["decision_frame_error"] = "expected_one_text_part"
            return "", diagnostics
        texts.add(parts[0].strip())
    if len(texts) != 1:
        diagnostics["decision_frame_error"] = "expected_one_distinct_decision"
        return "", diagnostics
    diagnostics["duplicate_messages"] = len(decisions) - 1
    return texts.pop(), diagnostics


def workspace_decision(role, parsed):
    fields = _SCHEMAS[role]["properties"]
    if parsed.keys() != fields.keys() or any(
        not isinstance(parsed[key], str) or ("enum" in spec and parsed[key] not in spec["enum"])
        for key, spec in fields.items() if spec.get("type") == "string"
    ):
        raise WorkspaceResponseError("Invalid decision fields")
    if role not in {"Executor", "SingleAgent"}:
        return parsed
    tool, arguments = parsed["tool"], parsed["parameters"]
    if not isinstance(arguments, list) or (tool is not None and not isinstance(tool, str)):
        raise WorkspaceResponseError("Invalid tool proposal")
    if parsed["kind"] == "finish" and (tool is not None or arguments):
        raise WorkspaceResponseError("A terminal decision cannot include a tool proposal")
    if parsed["kind"] == "tool" and not tool:
        raise WorkspaceResponseError("A tool decision requires a tool name")
    values = {}
    for argument in arguments:
        if (not isinstance(argument, dict) or argument.keys() != {"name", "value"}
                or not isinstance(argument["name"], str) or not argument["name"]
                or argument["name"] in values or type(argument["value"]) not in {str, int, float, bool, type(None)}
                or (type(argument["value"]) is float and not isfinite(argument["value"]))):
            raise WorkspaceResponseError("Invalid or duplicate tool parameter")
        values[argument["name"]] = argument["value"]
    return {**parsed, "parameters": values}
