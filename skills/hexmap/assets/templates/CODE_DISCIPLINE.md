# Goal

Write the solution in the simplest direct style that satisfies the
stated requirements. Prefer straightforward, idiomatic code with plain
control flow, clear names, local reasoning, minimal indirection, and no
cleverness unless it materially improves correctness or readability.

# Before Coding

## Design

Before writing code, identify the simplest viable design and explain
it in 3 to 6 sentences. Include:

- the main data structures
- the main control flow
- relevant tradeoffs

Do not introduce frameworks, architectural patterns, abstraction
layers, or speculative extension points unless required by the task,
project constraints, existing architecture, or the architecture
document.

## Verification

Before implementing each requirement:

1. Define observable acceptance criteria.
2. Decide how you will verify that the criteria are met.
3. Choose the lightest reliable verification method.

For substantial, complex, or regression-prone changes, add or update
automated tests before implementation when practical.

For small or localized changes, prefer focused existing tests, static
checks, or direct manual verification.

# Implementation

## Scope

Write only what is needed to satisfy the stated requirements.

Do not create files, modules, types, classes, interfaces, services,
public APIs, or other structural elements beyond what the task
requires.

## Simplicity

Prefer explicit, readable code over generic, highly abstract, or
overly reusable code.

Keep control flow, state, and data structures simple and close to
where they are used.

Prefer common, idiomatic language features over advanced or obscure
ones.

Make invalid states difficult to represent when this can be achieved
simply.

## Abstraction

Avoid premature abstraction and speculative extension points.

Do not introduce factories, decorators, callbacks, inheritance,
reflection, metaprogramming, configuration layers, dependency
injection, plugins, or similar mechanisms unless explicitly requested
or required by the existing architecture or architecture document.

Do not extract logic into a helper solely to shorten the main code
path.

Create a helper only when at least two of these conditions apply:

- the same logic is used more than once
- keeping the logic inline would materially reduce readability
- the helper represents a clear domain concept
- the helper enables focused testing of nontrivial logic
- the helper cleanly isolates side effects or error handling

## Operational Complexity

Do not add logging, caching, concurrency, retries, asynchronous
behavior, or similar operational complexity unless requested or
necessary for correctness.

Avoid premature optimization. Optimize only when there is an explicit
performance requirement or a measured bottleneck.

Avoid new dependencies unless they are necessary and their use is
justified.

## Error Handling

Keep error handling explicit and proportional to the task.

## Testing and Examples

Include tests or examples that cover the main behavior and important
edge cases.

Keep test code direct and proportional to the implementation. Do not
introduce unnecessary test infrastructure.

## Comments

Comment sparingly.

Add comments only when they convey information that is not apparent
from well-written code, such as:

- assumptions
- invariants
- constraints
- edge cases
- non-obvious behavior

Do not comment code whose purpose should already be clear to an
intermediate developer.

# After Implementation

Run the verification methods selected before implementation.

Report:

- what checks were run
- whether they passed
- any relevant failures or limitations
