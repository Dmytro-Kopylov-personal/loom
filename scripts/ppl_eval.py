#!/usr/bin/env python3
"""GPT-2-small perplexity over random Loom pages (port of snake-pit eval_quality.py)."""
import argparse, glob, math, os, random
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages-dir", required=True)
    ap.add_argument("--samples", type=int, default=500)
    ap.add_argument("--tokens", type=int, default=500)
    ap.add_argument("--seed", type=int, default=99)
    args = ap.parse_args()

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained("openai-community/gpt2")
    model = AutoModelForCausalLM.from_pretrained("openai-community/gpt2").to(device).eval()
    print(f"ppl eval on {device}", flush=True)

    paths = sorted(glob.glob(os.path.join(args.pages_dir, "page-*.txt")))
    sample = random.Random(args.seed).sample(paths, min(args.samples, len(paths)))
    print(f"sampled {len(sample)} pages", flush=True)

    total_nll, total_tokens = 0.0, 0
    for i, p in enumerate(sample):
        text = open(p, encoding="utf-8", errors="ignore").read()
        enc = tok(text[: args.tokens * 4], truncation=True, max_length=args.tokens + 1)
        ids = torch.tensor([enc["input_ids"]], device=device)
        with torch.no_grad():
            out = model(ids, labels=ids)
        total_nll += out.loss.item() * (ids.shape[1] - 1)
        total_tokens += ids.shape[1] - 1
        if (i + 1) % 50 == 0:
            print(f"  {i+1}/{len(sample)} running PPL {math.exp(total_nll / total_tokens):.1f}", flush=True)

    ppl = math.exp(total_nll / total_tokens)
    print(f"\nPPL: {ppl:.2f} over {total_tokens} tokens ({len(sample)} pages)")

if __name__ == "__main__":
    main()
