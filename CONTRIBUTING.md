# Contributing

Thanks for wanting to build a bundle or improve the engine. This is a small,
honest project — keep it that way.

## What counts as a contribution

1. **A new bundle** — the most useful thing you can add. A bundle is a
   directory (see `bundles/austen/` as the reference) with:
   - `manifest.yaml` — bundle identity, license, `case`, `proper_pools`, optional `filter` / `extra_casing`
   - `corpus/` — public-domain (or clearly licensed) `.txt` files
   - `entities/*.txt` — typed pools, lowercase, one per line
   - `templates.txt` — `{{slot}}` skeletons (slots map to entity files)
   - optional `claims.txt`, `connectors.txt`, `style.yaml`
   - run `python3 scripts/build_store.py <corpus> --store-dir <bundle>`
     and commit the compiled `store.json` too
   - add a `REPORT.md` with the gate numbers (see the docs index)
2. **Engine improvements** — new spices, better stitching, faster assembly,
   the `loom` CLI (M0 in `docs/bundle-pipeline.md`).
3. **Bug reports** — including "this bundle produces garbage" with a seed
   and a sample page; those are the best reports.

## Ground rules

- **No AI co-author trailers in commit messages.** Messages look
  human-written and use conventional prefixes (`feat:`, `fix:`, `docs:`,
  `data:`, `test:`, `chore:`). Enforced by `.githooks/commit-msg`
  (`git config core.hooksPath .githooks`).
- **Corpus licensing is your responsibility.** Bundles ship public-domain
  texts here; if your corpus isn't public domain, don't commit it — point
  the build at a local path instead and say so in the manifest.
- **Determinism is sacred.** Same bundle + same seed must give the same
  page. If a change breaks that, it's a bug.

## Development

```bash
pip install -e ".[dev]"                       # or install optional [build], [eval], [graph]
pytest scripts/ -q                            # 44 tests, no LLM needed
python3 scripts/assemble.py --store bundles/austen/store.json --pages 3 --seed 7
python3 scripts/loom_metrics.py --pages-dir /tmp/pages --store store/store.json
```

## Pull requests

- One idea per PR. For bundles: source + compiled store + REPORT.md.
- Show before/after output for engine changes (same seed).
- Run the tests; add tests for new pure functions (no LLM in tests).
