"""Bounded text expansion. See references/grammar.md for the supported dialect."""
from bisect import bisect_right
import json
import re
from typing import NamedTuple


# UTF-8 maxima are part of the contract between the stocking and text engines.
_CONTEXT = {"address": 4, "base": 128, "cover": 6, "kind": 16, "site": 32, "terrain": 9}
_NAME = re.compile("[a-z][a-z0-9_]{0,47}")


class _Rule(NamedTuple):
    alternatives: list
    cumulative: list
    max_bytes: int
    visits: int
    depth: int


def _parse(text):
    if not isinstance(text, str) or not text.strip() or re.search(r"[\x00-\x1f]", text):
        raise ValueError("expected nonblank single-line text")
    if len(text.encode()) > 512:
        raise ValueError("alternative exceeds 512 bytes")
    tokens = []
    start = i = 0
    while i < len(text):
        if text[i] in "[]":
            raise ValueError("actions are unsupported, escape literal brackets")
        if text[i] not in "#\\":
            i += 1
            continue
        if i > start:
            tokens.append(text[start:i])
        if text[i] == "\\":
            if i + 1 >= len(text) or text[i+1] not in "#\\[]":
                raise ValueError("invalid escape")
            tokens.append(text[i+1])
            i += 2
        else:
            end = text.find("#", i+1)
            if end < 0:
                raise ValueError("missing closing #")
            name, *mods = text[i+1:end].split(".")
            if not _NAME.fullmatch(name):
                raise ValueError("invalid reference")
            if len(mods) > 3 or set(mods) - {"a", "capitalize"}:
                raise ValueError("unknown modifier or more than three modifiers")
            tokens.append((name, mods))
            i = end + 1
        start = i
    if start < len(text):
        tokens.append(text[start:])
    return tokens


def compile_grammar(document):
    """Validate every choice and bound the worst path through the entire graph."""
    if (not isinstance(document, dict) or set(document) != {"schema", "rules"}
            or type(document["schema"]) is not int or document["schema"] != 1):
        raise ValueError("grammar: expected schema 1 and rules")
    try:
        size = len(json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode())
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError("grammar: invalid JSON data") from exc
    if size > 65536:
        raise ValueError("grammar: exceeds 64 KiB")
    raw = document["rules"]
    if not isinstance(raw, dict) or not 1 <= len(raw) <= 256:
        raise ValueError("grammar: expected 1 to 256 rules")
    parsed = {}
    for name, choices in raw.items():
        if not isinstance(name, str) or not _NAME.fullmatch(name) or name in _CONTEXT:
            raise ValueError(f"grammar: invalid or reserved name {name!r}")
        if not isinstance(choices, list) or not 1 <= len(choices) <= 64:
            raise ValueError(f"grammar: {name} needs 1 to 64 alternatives")
        parsed[name] = []
        for i, choice in enumerate(choices, 1):
            weight = 1
            if isinstance(choice, dict) and set(choice) == {"weight", "text"}:
                weight, choice = choice["weight"], choice["text"]
            try:
                if type(weight) is not int or not 1 <= weight <= 1000:
                    raise ValueError("weight must be an integer from 1 to 1000")
                parsed[name].append((weight, _parse(choice)))
            except ValueError as exc:
                raise ValueError(f"grammar: {name}[{i}]: {exc}") from exc

    compiled = {}
    active = []

    def visit(name):
        if name in compiled:
            return compiled[name]
        if name in active:
            raise ValueError("grammar: cyclic reference " + " -> ".join(active + [name]))
        if len(active) >= 12:
            raise ValueError(f"grammar: depth exceeds 12 at {name}")
        active.append(name)
        choices, cumulative = [], []
        total = max_size = max_visits = max_depth = 0
        for i, (weight, tokens) in enumerate(parsed[name], 1):
            size, visits, depth = 0, 1, 1
            for token in tokens:
                if isinstance(token, str):
                    size += len(token.encode())
                    continue
                key, mods = token
                if key in _CONTEXT:
                    size += _CONTEXT[key]
                    visits += 1
                elif key in parsed:
                    child = visit(key)
                    size += child.max_bytes
                    visits += child.visits
                    depth = max(depth, 1 + child.depth)
                else:
                    raise ValueError(f"grammar: {name}[{i}]: unknown rule {key}")
                size += 3 * mods.count("a")
            if depth > 12:
                raise ValueError(f"grammar: {name}[{i}] exceeds depth 12")
            if visits > 128:
                raise ValueError(f"grammar: {name}[{i}] exceeds 128 visits")
            if size > 1024:
                raise ValueError(f"grammar: {name}[{i}] exceeds 1024 bytes")
            total += weight
            cumulative.append(total)
            choices.append(tokens)
            max_size = max(size, max_size)
            max_visits = max(visits, max_visits)
            max_depth = max(depth, max_depth)
        active.pop()
        compiled[name] = _Rule(choices, cumulative, max_size, max_visits, max_depth)
        return compiled[name]

    for name in parsed:
        visit(name)
    return compiled


def expand(grammar, root, context, rng):
    """Expand a prevalidated rule. Context is literal and never parsed as grammar."""
    if root not in grammar:
        raise ValueError(f"grammar: unknown root {root}")

    def render(name):
        rule = grammar[name]
        index = 0
        if len(rule.alternatives) > 1:
            index = bisect_right(rule.cumulative, rng.randrange(rule.cumulative[-1]))
        parts = []
        for token in rule.alternatives[index]:
            if isinstance(token, str):
                parts.append(token)
                continue
            key, mods = token
            if key in _CONTEXT:
                value = context.get(key)
                if not isinstance(value, str) or len(value.encode()) > _CONTEXT[key]:
                    raise ValueError(f"grammar: missing or invalid context {key}")
            else:
                value = render(key)
            for mod in mods:
                if not value:
                    break
                if mod == "a":
                    value = ("an " if value[0] in "aeiouAEIOU" else "a ") + value
                elif "a" <= value[0] <= "z":
                    value = value[0].upper() + value[1:]
            parts.append(value)
        return "".join(parts)

    result = render(root)
    if not result.strip() or len(result.encode()) > 1024:
        raise ValueError(f"grammar: empty or oversized expansion of {root}")
    return result
