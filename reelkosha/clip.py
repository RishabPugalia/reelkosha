"""Image/text retrieval using the separate CLIP projection heads. CPU, offline at runtime."""

import os
from functools import lru_cache
from pathlib import Path
from threading import Lock

import numpy as np
from PIL import Image, ImageOps

from .models import fetch

REPO = ("Xenova/clip-vit-base-patch32", "6b7c523703ae26e39be4b03774966f8571c7f523")
FILES = ("tokenizer.json", "onnx/text_model_quantized.onnx", "onnx/vision_model_quantized.onnx")
VERSION = "clip-q8-" + REPO[1][:12]
LABELS = {
    "Line chart": "a line graph with curves plotted against axes",
    "Confusion matrix": "a confusion matrix heatmap grid with numbers in colored squares",
    "Bar chart": "a bar chart of different height bars",
    "Scatter plot": "a scatter plot of data points on a graph",
    "Network diagram": "a neural network diagram of nodes and connecting lines",
    "Code editor": "a screenshot of programming source code in a code editor",
    "Terminal": "a command line terminal console window with log output",
    "Table": "a spreadsheet grid with rows of tabular data",
    "Slide": "a presentation slide with a title and text",
    "Web page": "a website in a browser window",
    "Whiteboard": "handwriting on a whiteboard",
    "Presenter": "a person talking to the camera",
    "Photograph": "a photograph of a scene",
    "Drawing": "an illustration",
}


def available():
    if os.getenv("REELKOSHA_CLIP", "auto") == "off":
        return False
    try:
        return all(Path(fetch(REPO, f)).is_file() for f in FILES)
    except (OSError, ValueError, ImportError):
        return False


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


class Encoder:
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.lock = Lock()
        self.tokenizer = Tokenizer.from_file(fetch(REPO, FILES[0]))
        self.tokenizer.enable_truncation(max_length=77)
        self.tokenizer.enable_padding(pad_id=49407, pad_token="<|endoftext|>")
        ort.disable_telemetry_events()
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = min(4, os.cpu_count() or 1)
        opt.inter_op_num_threads = 1
        self.language, self.vision = [
            ort.InferenceSession(
                fetch(REPO, name), sess_options=opt, providers=["CPUExecutionProvider"]
            )
            for name in FILES[1:]
        ]
        self.prototypes = self.text(list(LABELS.values()))

    def text(self, strings):
        with self.lock:
            batch = self.tokenizer.encode_batch([s.lower() for s in strings])
            ids = np.asarray([item.ids for item in batch], dtype=np.int64)
            return unit(self.language.run(["text_embeds"], {"input_ids": ids})[0])

    def image(self, rgb):
        # Mix the standard centre crop with the full slide to retain side panels.
        views = [
            ImageOps.fit(rgb, (224, 224), method=Image.Resampling.BICUBIC),
            rgb.resize((224, 224), Image.Resampling.BICUBIC),
        ]
        x = np.stack([np.asarray(v, dtype=np.float32) for v in views]) / 255
        x -= np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
        x /= np.array([0.26862954, 0.26130258, 0.27577711], np.float32)
        with self.lock:
            out = self.vision.run(["image_embeds"], {"pixel_values": x.transpose(0, 3, 1, 2)})[0]
        return unit(unit(out).mean(axis=0))

    def classify(self, vec):
        scores = self.prototypes @ vec
        return list(LABELS)[int(scores.argmax())] if scores.max() >= 0.19 else "Scene"


@lru_cache(maxsize=1)
def encoder():
    return Encoder()


if __name__ == "__main__":
    for asset in FILES:
        print("Preparing CLIP", asset, flush=True)
        fetch(REPO, asset, False)
    encoder()
    print("Visual search ready.")
