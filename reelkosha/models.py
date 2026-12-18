"""Pinned Sentence Transformers exports. No network calls during retrieval."""

import os
from functools import lru_cache
from pathlib import Path
from threading import Lock

import numpy as np

ENCODER = ("sentence-transformers/all-MiniLM-L6-v2", "1110a243fdf4706b3f48f1d95db1a4f5529b4d41")
RERANKER = ("cross-encoder/ms-marco-MiniLM-L-6-v2", "233902d25c440f23af6f7d6e94d2946bac0bee0a")
LLM = ("Qwen/Qwen2.5-1.5B-Instruct-GGUF", "91cad51170dc346986eccefdc2dd33a9da36ead9")
GGUF = "qwen2.5-1.5b-instruct-q4_k_m.gguf"
VERSION = "window-v2-" + ENCODER[1][:12]


def fetch(repo, filename, offline=True):
    from huggingface_hub import hf_hub_download

    return hf_hub_download(repo[0], filename, revision=repo[1], local_files_only=offline)


def prepare(include_llm=False):
    for model in (ENCODER, RERANKER):
        print("Preparing", model[0], flush=True)
        for filename in ("tokenizer.json", "onnx/model.onnx"):
            fetch(model, filename, False)
    if include_llm:
        print("Preparing", LLM[0], flush=True)
        fetch(LLM, GGUF, False)


class Network:
    def __init__(self, repo):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(fetch(repo, "tokenizer.json"))
        self.tokenizer.enable_padding()
        self.tokenizer.enable_truncation(max_length=256)
        ort.disable_telemetry_events()
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = min(os.cpu_count() or 1, 4)
        opt.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            fetch(repo, "onnx/model.onnx"), sess_options=opt, providers=["CPUExecutionProvider"]
        )
        self.lock = Lock()

    def run(self, inputs):
        pieces = []
        for start in range(0, len(inputs), 16):
            with self.lock:
                batch = self.tokenizer.encode_batch(inputs[start : start + 16])
                args = {
                    k: np.asarray([getattr(enc, name) for enc in batch], dtype=np.int64)
                    for k, name in (
                        ("input_ids", "ids"),
                        ("attention_mask", "attention_mask"),
                        ("token_type_ids", "type_ids"),
                    )
                }
                out = self.session.run(None, args)[0]
            if out.ndim == 3:
                mask = args["attention_mask"][:, :, None].astype("float32")
                pooled = (out * mask).sum(axis=1) / np.maximum(mask.sum(axis=1), 1)
                out = pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)
            pieces.append(out)
        return np.concatenate(pieces, axis=0)


@lru_cache(maxsize=1)
def networks():
    return Network(ENCODER), Network(RERANKER)


def cached():
    try:
        return all(
            Path(fetch(m, f)).is_file()
            for m in (ENCODER, RERANKER)
            for f in ("tokenizer.json", "onnx/model.onnx")
        )
    except (ImportError, OSError, ValueError):
        return False


def enabled():
    mode = os.getenv("REELKOSHA_SEARCH", "auto")
    if mode not in ("auto", "keyword", "hybrid"):
        raise ValueError("REELKOSHA_SEARCH must be auto, keyword or hybrid")
    if mode == "keyword":
        return False
    if cached():
        return True
    if mode == "hybrid":
        raise RuntimeError("Missing models. Run python -m reelkosha.models first.")
    return False


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--llm", action="store_true", help="Also download Qwen 2.5 1.5B GGUF for llama-cpp-python."
    )
    prepare(parser.parse_args().llm)
    print("Models ready.")
