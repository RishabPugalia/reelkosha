"""Regenerate the included, original narrated screencasts on a development machine.
Needs FFmpeg with libflite, CairoSVG and Pygments. No inputs are downloaded.
"""

import html
import json
import subprocess
import tempfile
import wave
from pathlib import Path

import cairosvg
from pygments import lex
from pygments.lexers import PythonLexer
from pygments.token import Keyword, Name, Number, Operator, String

OUT = Path(__file__).resolve().parents[1] / "samples"
LESSONS = [
    (
        "pandas",
        "Cleaning column names in pandas",
        "sales.ipynb",
        "01",
        "#19766e",
        "#283177",
        "#6ddab7",
        [
            (
                "Read the sales data",
                'import pandas as pd\nsales = pd.read_csv("sales.csv")\nprint(sales.shape)',
                "(3, 2)",
                "Load the sales CSV into a pandas DataFrame. It has three rows and two columns.",
            ),
            (
                "A missing column?",
                'months = sales["month_name"]\nprint(months.tolist())',
                "KeyError: 'month_name'",
                "Selecting month_name raises a KeyError. The header looks right, so why does the lookup fail?",
            ),
            (
                "Inspect the column names",
                "print(sales.columns.tolist())\nprint(repr(sales.columns[0]))",
                "['month_name ', 'sales']\n'month_name '",
                "Look at the column names. A trailing space after month_name changes the exact spelling.",
            ),
            (
                "Strip the extra space",
                "sales.columns = sales.columns.str.strip()\nprint(sales.columns.tolist())",
                "['month_name', 'sales']",
                "Fix the KeyError by applying str.strip() to the column names. It removes the trailing space.",
            ),
            (
                "Run the lookup again",
                'months = sales["month_name"]\nprint(months.tolist())',
                "['Jan', 'Feb', 'Mar']",
                "Rerun the cell. The lookup succeeds and prints all three months without a KeyError.",
            ),
        ],
    ),
    (
        "dictionary",
        "Safer dictionary lookups",
        "profiles.py",
        "02",
        "#6b3b98",
        "#28255b",
        "#efaae6",
        [
            (
                "Create a profile",
                'profile = {"name": "Sam", "id": 42}\nprint(profile["name"])',
                "Sam",
                "A Python dictionary maps each key to a value. This profile has a name and an ID.",
            ),
            (
                "Read an absent key",
                'print(profile["city"])',
                "KeyError: 'city'",
                "Reading a missing city with square brackets raises a KeyError in this dictionary.",
            ),
            (
                "Check for a key",
                'print("city" in profile)\nprint(list(profile))',
                "False\n['name', 'id']",
                "The membership test returns false. City is optional, so we can supply a default value.",
            ),
            (
                "Supply a default value",
                'city = profile.get("city", "Unknown")\nprint(city)',
                "Unknown",
                "Use dict.get() to avoid the KeyError. The fallback value is Unknown when city is missing.",
            ),
            (
                "Keep the original value",
                'profile["city"] = "Jaipur"\nprint(profile.get("city", "Unknown"))',
                "Jaipur",
                "Now the key exists. Run the lookup again and the dictionary returns Jaipur instead of the default.",
            ),
        ],
    ),
    (
        "lists",
        "List indexing and loop bounds",
        "scores.py",
        "03",
        "#c05a33",
        "#5e2456",
        "#ffcc87",
        [
            (
                "Start at zero",
                "scores = [12, 18, 21]\nprint(scores[0])",
                "12",
                "List indexing starts at zero. The first score is twelve.",
            ),
            (
                "Check the upper bound",
                "print(len(scores))\nprint(scores[3])",
                "IndexError: list index out of range",
                "Index three raises an IndexError because it falls outside this list of three scores.",
            ),
            (
                "Find the last index",
                "last = len(scores) - 1\nprint(scores[last])",
                "21",
                "Subtract one from the list length to find the last valid index.",
            ),
            (
                "Stop at the right point",
                "for i in range(len(scores)):\n    print(i, scores[i])",
                "0 12     1 18     2 21",
                "Fix the IndexError by stopping the loop at the list length. Range excludes its upper bound.",
            ),
            (
                "Iterate with enumerate",
                "for i, score in enumerate(scores):\n    print(i, score)",
                "0 12     1 18     2 21",
                "Use enumerate to get each index and its score together without tracking a separate counter.",
            ),
        ],
    ),
]


def scene_svg(number, index, filename, a, b, c, heading, code, output):
    # Encode the code and its output as text for a pixel-exact screencast.
    parts = [
        f"""<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720">
    <defs><linearGradient id="bg" x2=".85" y2="1"><stop stop-color="{a}"/><stop offset="1" stop-color="{b}"/></linearGradient>
    <radialGradient id="light" cx=".00" cy=".0" r=".95"><stop stop-color="{c}" stop-opacity=".56"/><stop offset="1" stop-color="{a}" stop-opacity="0"/></radialGradient>
    </defs><rect width="1280" height="720" fill="url(#bg)"/><rect width="1280" height="720" fill="url(#light)"/>"""
    ]
    for j in range(36):
        parts.append(
            f'<ellipse cx="610" cy="{280 + j * 14}" rx="1000" ry="288" fill="none" stroke="{c}" stroke-opacity=".23" stroke-width="1.5" transform="rotate(-24 610 400)"/>'
        )

    def label(x, y, t, color="#fff", size=31, mono=False, bold=False):
        font = "DejaVu Sans Mono" if mono else "Inter, DejaVu Sans"
        parts.append(
            f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-family="{font}" font-weight="{700 if bold else 400}" xml:space="preserve">{html.escape(t)}</text>'
        )

    label(78, 79, f"P Y T H O N    /    {number}", size=23, bold=True)
    label(1088, 79, f"0{index + 1}  /  05", size=23, bold=True)
    label(74, 159, heading, size=56, bold=True)
    for j in range(18):
        parts.append(
            f'<rect x="{78 - j}" y="{210 - j}" rx="28" width="{1124 + j * 2}" height="{435 + j * 2}" fill="#0b0c29" opacity=".02"/>'
        )
    parts.append(
        '<rect x="78" y="203" width="1124" height="432" rx="25" fill="#1c2330" stroke="#ffffff" stroke-opacity=".3" stroke-width="2"/><rect x="78" y="277" width="1124" height="201" fill="#10161f"/>'
    )
    for j, col in enumerate(["#ff8079", "#ffd077", "#67d5a1"]):
        parts.append(f'<circle cx="{125 + j * 30}" cy="240" r="9.5" fill="{col}"/>')
    label(224, 249, filename, "#e1e7f0", 26, True)
    for row, line in enumerate(code.splitlines()):
        y = 338 + row * 51
        label(117, y, str(row + 1), "#7e8b9d", 32, True)
        x = 181.0
        for typ, text in lex(line, PythonLexer()):
            if text == "\n":
                continue
            color = (
                "#dbabff"
                if typ in Keyword or typ in Operator
                else "#afecb5"
                if typ in String
                else "#89d5ff"
                if typ in Name.Builtin or typ in Name.Namespace
                else "#ffc680"
                if typ in Number
                else "#eff5fe"
            )
            label(round(x), y, text, color, 32, True)
            x += len(text) * 19.27
    label(117, 523, "O U T P U T", "#aab5c8", 20, bold=True)
    for row, line in enumerate(output.splitlines()):
        label(
            117,
            574 + row * 40,
            line,
            "#ff9895" if "Error:" in output else "#8be6c5",
            33,
            True,
        )
    return ("".join(parts) + "</svg>").encode()


def run(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def stamp(t):
    return f"00:{int(t) // 60:02d}:{int(t) % 60:02d}.000"


def render(tmp, item):
    key, title, filename, number, a, b, c, scenes = item
    t = 0
    captions = ["WEBVTT\n"]
    segments = []
    for index, (heading, code, output, line) in enumerate(scenes):
        frame = tmp / f"{index}.png"
        cairosvg.svg2png(
            bytestring=scene_svg(number, index, filename, a, b, c, heading, code, output),
            write_to=str(frame),
        )
        run("-i", frame, "-vf", "scale=352:-2", "-q:v", "3", OUT / f"{key}-{t}.jpg")
        if index == 1:
            run("-i", frame, "-vf", "scale=480:-2", "-q:v", "2", OUT / f"{key}.jpg")
        spoken = (
            line.replace("month_name", "month name")
            .replace("KeyError", "key error")
            .replace("IndexError", "index error")
            .replace("str.strip()", "string dot strip")
            .replace("dict.get()", "dictionary dot get")
            .replace("CSV", "C S V")
        )
        (tmp / "text.txt").write_text(spoken)
        run(
            "-f",
            "lavfi",
            "-i",
            f"flite=textfile={tmp}/text.txt:voice=slt",
            tmp / "audio.wav",
        )
        with wave.open(str(tmp / "audio.wav")) as w:
            duration = max(7, int(w.getnframes() / w.getframerate() + 1.9))
        run(
            "-loop",
            "1",
            "-framerate",
            "8",
            "-i",
            frame,
            "-i",
            tmp / "audio.wav",
            "-af",
            "adelay=300:all=1,apad",
            "-t",
            duration,
            "-c:v",
            "libx264",
            "-threads",
            "3",
            "-tune",
            "stillimage",
            "-crf",
            "19",
            "-g",
            "120",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "pcm_s16le",
            tmp / f"{index}.mkv",
        )
        segments.append(f"file '{index}.mkv'")
        captions.append(f"{stamp(t)} --> {stamp(t + duration)}\n{line}\n")
        t += duration
    (tmp / "concat.txt").write_text("\n".join(segments))
    run(
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        tmp / "concat.txt",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "64k",
        "-movflags",
        "+faststart",
        OUT / f"{key}.mp4",
    )
    (OUT / f"{key}.vtt").write_text("\n".join(captions), encoding="utf8")
    return {"id": key, "title": title, "duration": t}


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        records = [render(Path(folder), item) for item in LESSONS]
        records.append(
            {
                "id": "charts",
                "title": "A visual guide to model diagnostics",
                "duration": 30,
                "silent": True,
            }
        )
        (OUT / "index.json").write_text(json.dumps(records, indent=2))
