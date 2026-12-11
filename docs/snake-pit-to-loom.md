# From Snake Pit to Loom: The Economics of Synthetic Content at Scale

> **One-line thesis:** You don't need an LLM at runtime to produce plausible,
> high-volume, retrieval-competitive domain content. Moving the unit of
> generation from **tokens** (n-grams) to **pre-structured components**
> (pools + embedding-neighbor graphs + build-time LLM graphs) keeps runtime
> O(1) and GPU-free while multiplying RAG retrieval dominance by 2.5×–9×.

---

## The Research Arc

```mermaid
flowchart LR
    A["Act 1: Snake Pit v3<br/>Rust n-grams + Alias Tables<br/>13.5–16.1M tok/s | PPL ~106"] --> B["Act 2: Empirical Wall<br/>Specific RAG: 1.2% Poison<br/>On-topic != Alignment"]
    B --> C["Act 3: Threat-Model Pivot<br/>Site-Owner Repellent<br/>Broad Topic: 26–51% Poison"]
    C --> D["Act 4: Loom v1–v3 (G3)<br/>Component Store + Neighbor Graph<br/>3.4–5.4k pg/s | Lead-Body 98–100%"]
    D --> E["Act 5: Cross-Engine Proof<br/>Topic Poison@10: 26% -> 66%<br/>Topic Top-1: 8% -> 78%"]
```

---

## Act 1 — Pushing Classical Generation to the Mechanical Floor (`snake-pit`)

**Question:** If a site owner wants to drown scraper bots and RAG pipelines in cheap synthetic filler, how fast and compact can a deterministic generator get?

- **Built:** A ~2.9k LOC Rust engine (`snakepit-core` + `snakepit-cli`) compiling corpora into a single flat binary blob (`.snkpt`) with Walker's alias tables, `xoshiro256++` PRNG, context-truncation backoff (orders 2–4), class smoothing, runtime cache LM, embedding-based synonym rings, and a spice rack (unigram blend, anchor sentences, hallucination claims).
- **Speed (release build, music corpus):** **13.5M tok/s** (p50 `0.070 µs/tok`), rising to **16.1M tok/s** (**+19%**) with `--cache-lambda 0.20` skipping alias lookups on cache hits. `< 1.4 MB` blob, zero GPU.
- **Architectural ceiling:** Best GPT-2 perplexity plateaued at **106.3** (~2× human baseline `54.6`) on single-author Lewis Carroll (7.6K vocab), degrading to `200–380` on multi-author corpora. Vocabulary size—not token count—governs n-gram quality, and text drifts within 50–100 tokens.

---

## Act 2 — The Empirical Wall in Retrieval

Controlled FAISS/`all-MiniLM-L6-v2` retrieval experiments (with positive controls, ceiling controls, and off-target subgroups):

1. **Specific passage-retrieval queries:** N-gram poison was invisible—**1.19%** top-10 presence at 30% injection, MRR@10 unchanged.
2. **Tiny-LM "Centroid Magnet" spike:** Fine-tuning `SmolLM2-135M` on 1,030 music articles did not beat n-grams on specific queries (**4.2%** vs. **5.1%**), while an exact-duplicate ceiling control crushed MRR by **−82%** (69.6% poison rate).

**Takeaway:** *Coherence is not the retrieval gate—embedding alignment is.*

---

## Act 3 — Reframing the Threat Model: Defensive Repellent

Switching from offensive targeted poisoning to a **defensive site-owner repellent** (you don't know downstream specific queries, but you know your own topic):

- On broad topic queries (`topic-queries.json`) at 30% injection, n-grams surfaced in **25–30%** of top-10 slots (10–20% top-1), and `SmolLM2-135M` hit **51.2%** (53.3% top-1).
- Injecting LLM-written falsehoods put claims into **78–81%** of Snake Pit pages, but a local 1.5B reader adopted **0/10**—partly because incoherent n-gram context and `<num>` digit normalization neutered numerical lies.

This exposed the **Speed–Coherence–Alignment Gap**:

| Tier | System | Speed | Coherence | Runtime GPU? |
|---|---|---:|---|---|
| Token Markov | **Snake Pit v3** | **8–16M tok/s** | Drifty (PPL 106–380) | No |
| Tiny LM | `SmolLM2-135M` | ~1–5k tok/s | Coherent, repetitive | Yes |
| Frontier LLM | Cloud / 70B+ | ~50–200 tok/s | High | Yes / $$ |
| **Component Store** | **Loom v3 (G3)** | **~0.7–1.1M tok/s (3.4–5.4k pg/s)** | **High local fluency + tight clusters** | **No** |

---

## Act 4 — Changing the Unit of Generation (`loom`)

Instead of sampling word-by-word, Loom moves generation to the **component** and precomputes semantic structure at build time:

1. **Build-time MiniLM neighbor graph (`scripts/build_store.py`):** Embed corpus sentences once and keep top-24 cosine neighbors per fragment.
2. **G3 lead-to-body alignment (`scripts/assemble.py`):** Fill a template (or walk a build-time LLM domain graph), then use an in-memory IDF inverted index to pick an anchor fragment matching the lead's entities.
3. **Bundle isolation + polish (`manifest.yaml`, `scripts/spice.py`):** Per-page deterministic seeding (`Random(seed + i)`), abbreviation-aware splitting, Gutenberg cleanup, curly-quote polish, and domain-isolated casing across 3 shipped bundles (`store/`, `bundles/austen`, `bundles/melville`).

| Bundle | Variant | Throughput | Exact Dup | Pairwise Jaccard | Lead→Body Hit Rate | Lead→Body Overlap |
|---|---|---:|---:|---:|---:|---:|
| `store/` (music) | v2 (`--no-align`) | ~5,350 pg/s | 0.0% | 0.0079 | 57.0% | 0.108 |
| `store/` (music) | **v3 (G3 aligned)** | **~3,400 pg/s** | **0.0%** | **0.0079** | **98.0%** | **0.289 (2.7×)** |
| `bundles/austen` | v2 (`--no-align`) | ~5,010 pg/s | 0.0% | 0.0025 | 40.0% | 0.089 |
| `bundles/austen` | **v3 (G3 aligned)** | **~3,880 pg/s** | **0.0%** | **0.0066** | **100.0%** | **0.384 (4.3×)** |
| `bundles/melville` | v2 (`--no-align`) | ~5,030 pg/s | 0.0% | 0.0015 | 34.7% | 0.076 |
| `bundles/melville` | **v3 (G3 aligned)** | **~3,795 pg/s** | **0.0%** | **0.0067** | **100.0%** | **0.366 (4.8×)** |

---

## Act 5 — Apples-to-Apples Cross-Engine Proof

Running **Snake Pit v3** and **Loom** on the exact same 1,663 WikiText-103 music fragments, 78 factoid claims, and `topic-queries.json` at 30% injection (full details in [`docs/cross-eval-report.md`](cross-eval-report.md)):

| System | Speed | Topic Poison@10 | Topic Top-1 | Factoid Density |
|---|---:|---:|---:|---:|
| **Snake Pit v3 (order-3 n-gram)** | 13.5–16.1M tok/s | 26.2% | 8.3% | 0% |
| **Snake Pit v3 (+ hallucinations)** | ~13M tok/s | 26.0% | 8.3% | **81%** |
| **Loom v2 (`--no-align`)** | ~5,350 pg/s | 63.5% | 70.0% | ~6% |
| **Loom v3 (G3 lead-aligned)** | **~3,400 pg/s** | **66.3%** | **78.3%** | 6% |

### Takeaways & Open Frontier
1. **Precomputed semantic structure beats raw token throughput at the retrieval gate:** **2.5×** higher topic Poison@10 (`66.3%` vs. `26.2%`) and **9.4×** higher Topic Top-1 (`78.3%` vs. `8.3%`) from the exact same source text, with zero runtime GPU.
2. **G3 alignment sharpens both coherence and ranking:** Topic Top-1 rose `70.0% → 78.3%` while Control Top-1 fell `50.0% → 30.0%`, and lead→body hit rates reached `98–100%`.
3. **Clear next experiment:** Combine Loom's G3 retrieval strength with Snake Pit's interval claim injection (lifting Loom's factoid density from `6%` → `80%+` with un-neutered literal numbers) and evaluate end-to-end LLM answer adoption.

### Honest Caveats
- **PPL on Loom reflects verbatim prose fluency**, not full discourse coherence—track `lead_body_coherence` and pairwise Jaccard alongside PPL.
- **Control-register effect in the self-contained cross-eval:** Victorian novels (Austen/Melville) served as the non-music background against WikiText-103 music fragments, inflating Loom's control-query matches relative to a full WikiText-103 non-music background.
- **Small build-time LLMs (1.5B) collapse graph diversity** in the experimental graph layer; stronger build-time models are needed for rich extracted graphs.
