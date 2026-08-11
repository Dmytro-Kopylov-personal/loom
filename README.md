# Loom

A component-store content factory: generate a shit ton of unique domain
content by **mixing and shifting pieces from a store** — not by generating
every word from scratch.

The bet: content is not the unit of generation, the **component** is. Store
thousands of atomic pieces (templates, entities, claims, passage fragments,
styles); a specialized mixer assembles them into endlessly varying pages.
Volume comes from the combinatorics of the store, not from token sampling.

```
                 store (components)
                 ┌───────────────────────┐
                 │ templates             │
                 │ entities              │
                 │ claims (factoids)     │
                 │ passage fragments     │
                 │ style vectors         │
                 └──────────┬────────────┘
                            │ per-seed draw
                            ▼
                 ┌───────────────────────┐
                 │ mixer (V1: slot-fill) │──► pages
                 │       (V2: tiny LM)   │──► pages
                 └───────────────────────┘
```

## Status

- **2026-08-11**: V1 spike planned (`docs/plans/2026-08-11-loom-v1.md`).
  Build order: store → assembler → metrics → 10k-page run → decision
  (V1 slot-fill viable, or V2 tiny-LM assembler required).

## Why

The Snake Pit arc (n-gram engine, 8M tok/s but drifty; tiny LM, coherent
but 1-5k tok/s; frontier LLM, great but too slow for volume) leaves a gap:
nobody produces a SHIT TON of unique plausible domain content cheaply.
Loom is that tier — the delivery layer for the repellent/poison use case
and any content-at-scale problem.

Idea doc (vault): `projects/loom-content-factory.md` (notes repo).

## Conventions

- **No AI co-author trailers in commit messages** — enforced by
  `.githooks/commit-msg` (`git config core.hooksPath .githooks`).
  Messages look human-written, conventional prefixes (`feat:`, `fix:`,
  `docs:`, `data:`, `test:`, `chore:`).
- Private repo. HTTPS origin.
- Docs pattern: README + plans in `docs/plans/` + reports + committed data.

## Glossary

- **Store**: typed component collections (pools) the mixer draws from.
- **Mixer**: the assembly policy — V1 slot-fill (deterministic, fast),
  V2 tiny-LM (coherent recombination), V3 compile-time distillation.
- **Component**: an atomic content piece (template, entity, claim,
  fragment, style).
