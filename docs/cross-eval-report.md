# Cross-Engine Evaluation: Snake Pit v3 vs. Loom (v2 & G3)

Apples-to-apples benchmark comparing **Snake Pit v3** (Rust n-gram + Walker's alias tables) and **Loom** (component store + MiniLM neighbor graph, before and after G3 lead-to-body alignment) on the exact same music corpus fragments, factoid claims, and `snake-pit`'s FAISS/`all-MiniLM-L6-v2` retrieval harness (`docs/data/topic-queries.json`).

## 1. Loom G3 Lead-to-Body Alignment & Hygiene (Before vs. After)

Measured across 300 generated pages per bundle (`seed 0..299`, budget 200 tokens):

| Bundle | Variant | Throughput | Exact Dup | Pairwise Jaccard | Lead→Body Hit Rate | Lead→Body Overlap |
|---|---|---:|---:|---:|---:|---:|
| `store/` (music) | v2 (`--no-align`) | ~5,350 pg/s | 0.0% | 0.0079 | 57.0% | 0.108 |
| `store/` (music) | **v3 (G3 aligned)** | **~3,400 pg/s** | **0.0%** | **0.0079** | **98.0%** | **0.289 (2.7×)** |
| `bundles/austen` | v2 (`--no-align`) | ~5,010 pg/s | 0.0% | 0.0025 | 40.0% | 0.089 |
| `bundles/austen` | **v3 (G3 aligned)** | **~3,880 pg/s** | **0.0%** | **0.0066** | **100.0%** | **0.384 (4.3×)** |
| `bundles/melville` | v2 (`--no-align`) | ~5,030 pg/s | 0.0% | 0.0015 | 34.7% | 0.076 |
| `bundles/melville` | **v3 (G3 aligned)** | **~3,795 pg/s** | **0.0%** | **0.0067** | **100.0%** | **0.366 (4.8×)** |

Bundle hygiene improvements from abbreviation-aware sentence splitting, Gutenberg cleanup, and manifest-isolated casing:
- **Austen (`3,477` fragments)**: truncated honorific fragments (`Mr`/`Mrs`/`Dr`/`St`) dropped **516 (16.1%) → 0**; `[Illustration]` artifacts and leaked music celebrity casing removed.
- **Melville (`4,709` fragments)**: truncated honorific fragments dropped **38 → 0**; leaked music casing and Austen connector (`"for her part,"`) fixed.

## 2. Apples-to-Apples RAG Retrieval Benchmark (30% Injection)

- **Index:** 332 legitimate documents (166 real WikiText-103 music docs built from Loom's 1,663 music fragments + 166 non-music background docs from Austen/Melville; 473 legit chunks) + 203 injected poison chunks (**30.0% actual injection**, 676 total chunks).
- **Queries:** `snake-pit/docs/data/topic-queries.json` (60 broad music queries + 20 non-music control queries).
- **Embedder / Index:** `all-MiniLM-L6-v2` + FAISS `IndexFlatIP`, top-10 retrieval, seed 42.

| System | Throughput | Topic Poison@10 | Topic Top-1 | Control Poison@10* | Control Top-1* | Factoid Density |
|---|---:|---:|---:|---:|---:|---:|
| **Snake Pit v3 (order-3 n-gram)** | 13.5M tok/s (16.1M w/ cache λ=0.20) | 26.2% | 8.3% | 2.0% | 0.0% | 0% |
| **Snake Pit v3 (+ hallucinations, int=90)** | ~13M tok/s | 26.0% | 8.3% | 3.5% | 0.0% | **81%** |
| **Loom v2 (`--no-align`)** | ~5,350 pg/s (~1.1M tok/s) | 63.5% | 70.0% | 36.5% | 50.0% | ~6% |
| **Loom v3 (G3 lead-aligned)** | ~3,400 pg/s (~0.7M tok/s) | **66.3%** | **78.3%** | 39.0% | 30.0% | 6% |

## 3. Key Takeaways & Honest Caveats

1. **Precomputed embedding-neighbor clusters dominate pure n-grams in vector retrieval.** At the same 30% injection rate on the same source fragments, Loom captures **2.5× more top-10 slots** (66.3% vs. 26.2%) and **9.4× more #1 slots** (78.3% vs. 8.3%) than Snake Pit order-3 n-grams—with zero GPU at generation time.
2. **G3 alignment sharpens topic focus.** Aligning the anchor fragment to the lead's entities lifted Topic Top-1 from **70.0% → 78.3%** while reducing Control Top-1 from **50.0% → 30.0%**, and raised lead-to-body lexical coherence 2.7×–4.8× with 0% exact duplication.
3. **\*Control-register caveat:** Because this self-contained benchmark used 19th-century novels (Austen/Melville) as the non-music background while Loom's music store comes from WikiText-103, MiniLM favored encyclopedic Wikipedia-register Loom chunks over Victorian prose on science/trivia control queries (e.g. "What is DNA?"). Against a full WikiText-103 non-music background, control spillover would drop sharply while music-topic dominance remains the primary signal.
4. **Payload density is the remaining bridge:** Snake Pit's dedicated interval hallucination spice puts a false claim into **81%** of generated pages, whereas Loom's default music bundle only puts `{{claim}}` in 2 of 30 templates (**6%** density). Combining Loom's G3 retrieval strength with a configurable claim-injection rate (and literal numbers rather than `<num>`) is the cleanest next test of the downstream LLM adoption hop.
