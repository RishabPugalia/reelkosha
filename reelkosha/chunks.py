"""One overlapping window per playable cue. Keep the cue itself as the citation."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass

from .models import networks


@dataclass
class Window:
    start: float
    end: float
    text: str
    vector: object = None


def make_windows(cues, encode=False):
    groups = defaultdict(list)
    for idx, cue in enumerate(cues):
        groups[cue.source].append(idx)
    windows = [None] * len(cues)
    times = {k: [cues[i].start for i in g] for k, g in groups.items()}
    for source, group in groups.items():
        for pos, i in enumerate(group):
            focus = cues[i]
            previous = [
                cues[j]
                for j in group[max(0, pos - 1) : pos]
                if focus.start - cues[j].end <= 8 and focus.start - cues[j].start <= 25
            ]
            after = [
                cues[j]
                for j in group[pos + 1 : pos + 2]
                if cues[j].start - focus.end <= 8 and cues[j].start - focus.start <= 25
            ]
            simultaneous = []
            for name, ids in groups.items():
                if name == source:
                    continue
                lo = max(0, bisect_right(times[name], focus.start) - 1)
                hi = bisect_left(times[name], focus.end)
                for k in ids[lo : min(hi, lo + 3)]:
                    if cues[k].end > focus.start:
                        simultaneous.append(cues[k])
            context = previous + [focus] + after + simultaneous
            # Limit context so verbose OCR cannot crowd out the focal statement.
            text = " ".join(c.text[:350] if c is focus else c.text[:155] for c in context)
            windows[i] = Window(min(c.start for c in context), max(c.end for c in context), text)
    if encode and cues:
        model = networks()[0]
        for i in range(0, len(windows), 48):
            block = windows[i : i + 48]
            anchors = model.run([c.text for c in cues[i : i + 48]])
            embeds = model.run([w.text for w in block])
            for w, a, b in zip(block, anchors, embeds, strict=True):
                vec = 0.68 * a + 0.32 * b
                w.vector = vec / max(float(vec @ vec) ** 0.5, 1e-9)
    return windows
