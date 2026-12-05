#!/usr/bin/env python3
"""Split a narration script into <=10-second talking-head video segments.

Stdlib only, Python 3.9+.

Estimation (rough, for pacing, not exact speech timing):
  - Chinese: ~4.5 characters per second
  - English: ~2.5 words per second
  - Mixed text: both parts are counted and added together.

Splitting keeps a fixed prompt header identical and only changes the
dialogue line per segment, so segments can be generated separately and
stitched together afterwards.
"""

import argparse
import re
import sys
from pathlib import Path

CHINESE_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
# English / numeric words: sequences of letters or digits.
WORD_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?|\d+")

# Sentence terminators. The delimiter stays attached to its sentence.
SENTENCE_RE = re.compile(r"[^。！？；.!?;\n]+[。！？；.!?;]?|\n")
COMMA_RE = re.compile(r"[^，、,]+[，、,]?")

DEFAULT_MAX_SECONDS = 10.0
CHINESE_CHARS_PER_SEC = 4.5
ENGLISH_WORDS_PER_SEC = 2.5


def estimate_seconds(text: str) -> float:
    """Estimate spoken duration in seconds for *text*.

    Chinese characters are counted at 4.5 chars/sec and English words
    at 2.5 words/sec. Punctuation, whitespace and other symbols are
    not counted.
    """
    if not text:
        return 0.0
    chinese = len(CHINESE_RE.findall(text))
    # Remove Chinese characters before counting English words so a
    # mixed string is not double-counted.
    without_chinese = CHINESE_RE.sub(" ", text)
    english_words = len(WORD_RE.findall(without_chinese))
    return chinese / CHINESE_CHARS_PER_SEC + english_words / ENGLISH_WORDS_PER_SEC


def _split_sentences(text: str):
    """Split *text* into sentences, keeping each terminator attached.

    Sentence boundaries are ``。！？；.!?;`` and newlines. Blank
    fragments are dropped and surrounding whitespace is stripped.
    """
    sentences = []
    for part in SENTENCE_RE.findall(text):
        part = part.strip()
        if part:
            sentences.append(part)
    return sentences


def _split_on_commas(sentence: str, max_seconds: float):
    """Split one over-long sentence on commas / ``、``.

    If a comma chunk is still too long, fall back to a hard split by
    characters (Chinese) / words (English) so the result still fits
    the limit. This is the only case where a sentence is broken.
    """
    chunks = []
    for part in COMMA_RE.findall(sentence):
        part = part.strip()
        if not part:
            continue
        if estimate_seconds(part) <= max_seconds:
            chunks.append(part)
        else:
            chunks.extend(_hard_split(part, max_seconds))
    return chunks


def _hard_split(text: str, max_seconds: float):
    """Split *text* into pieces that each fit *max_seconds*.

    Works on whole words for Latin text and on single characters for
    Chinese text, so words are not broken mid-word when possible.
    """
    # Tokenise into words / Chinese characters, keeping spaces out.
    tokens = re.findall(r"[\u4e00-\u9fff\u3400-\u4dbf]|[A-Za-z]+(?:'[A-Za-z]+)?|\d+|[^\s]", text)
    pieces = []
    current = ""
    for token in tokens:
        candidate = f"{current}{token}" if _is_cjk(token) or not current else f"{current} {token}"
        if estimate_seconds(candidate) <= max_seconds:
            current = candidate
        else:
            if current:
                pieces.append(current)
            current = token
    if current:
        pieces.append(current)
    return pieces


def _is_cjk(token: str) -> bool:
    return bool(CHINESE_RE.match(token))


def split_script(text: str, max_seconds: float = DEFAULT_MAX_SECONDS):
    """Split *text* into dialogue segments of at most *max_seconds*.

    Sentences are packed greedily in order: sentences are added to
    the current segment until the next one would exceed the limit.
    A single sentence is never split unless it alone exceeds the
    limit, in which case it is split on commas (see
    :func:`_split_on_commas`).
    """
    if max_seconds <= 0:
        raise ValueError("max_seconds must be positive")
    if not text or not text.strip():
        return []

    sentences = _split_sentences(text)
    # Expand any over-long sentence into comma chunks first.
    units = []
    for sentence in sentences:
        if estimate_seconds(sentence) <= max_seconds:
            units.append(sentence)
        else:
            units.extend(_split_on_commas(sentence, max_seconds))

    segments = []
    current = ""
    for unit in units:
        if not current:
            current = unit
            continue
        candidate = f"{current} {unit}" if _needs_space(current, unit) else f"{current}{unit}"
        # For Chinese text the original had no space between sentences;
        # keep the packed form readable with a space only for Latin text.
        if estimate_seconds(candidate) <= max_seconds:
            current = candidate
        else:
            segments.append(current)
            current = unit
    if current:
        segments.append(current)
    return segments


def _needs_space(left: str, right: str) -> bool:
    """Return True if a space reads better between two packed units."""
    if not left or not right:
        return False
    # No space between two CJK fragments; a space otherwise.
    return not (_is_cjk(left[-1]) and _is_cjk(right[0]))


def build_prompts(script: str, header: str, max_seconds: float = DEFAULT_MAX_SECONDS):
    """Build one prompt per segment.

    Returns a list of dicts with ``index`` (1-based), ``dialogue``,
    ``seconds`` (estimated) and ``prompt``. The prompt is exactly
    ``header + "\\nDialogue: " + dialogue`` with the header stripped
    of trailing whitespace, so the header is identical in every
    prompt.
    """
    header = header.rstrip("\n")
    segments = split_script(script, max_seconds=max_seconds)
    prompts = []
    for i, dialogue in enumerate(segments, start=1):
        prompts.append(
            {
                "index": i,
                "dialogue": dialogue,
                "seconds": round(estimate_seconds(dialogue), 2),
                "prompt": f"{header}\nDialogue: {dialogue}",
            }
        )
    return prompts


def _render_markdown(prompts, max_seconds: float) -> str:
    lines = [
        "# Talking-head prompts",
        "",
        f"Segments: {len(prompts)} | Max per segment: {max_seconds:g}s | "
        f"Total estimated: {sum(p['seconds'] for p in prompts):.2f}s",
        "",
    ]
    for item in prompts:
        lines.append(f"## Segment {item['index']} — {item['seconds']:.2f}s")
        lines.append("")
        lines.append("```")
        lines.append(item["prompt"])
        lines.append("```")
        lines.append("")
    return "\n".join(lines)


def _render_text(prompts, max_seconds: float) -> str:
    lines = [
        "Talking-head prompts",
        f"Segments: {len(prompts)} | Max per segment: {max_seconds:g}s | "
        f"Total estimated: {sum(p['seconds'] for p in prompts):.2f}s",
        "",
    ]
    for item in prompts:
        lines.append(f"--- Segment {item['index']} — {item['seconds']:.2f}s ---")
        lines.append(item["prompt"])
        lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Split a narration script into <=10s talking-head segments."
    )
    parser.add_argument("--script", required=True, help="Path to the narration script (.txt)")
    parser.add_argument("--header", required=True, help="Path to the fixed prompt header (.txt)")
    parser.add_argument("--out", default="prompts", help="Output directory (default: prompts)")
    parser.add_argument("--max-seconds", type=float, default=DEFAULT_MAX_SECONDS,
                        help="Max seconds per segment (default: 10)")
    parser.add_argument("--format", choices=["md", "txt"], default="md",
                        help="Format of the combined prompts file (default: md)")
    args = parser.parse_args(argv)

    script = Path(args.script).read_text(encoding="utf-8")
    header = Path(args.header).read_text(encoding="utf-8")
    prompts = build_prompts(script, header, max_seconds=args.max_seconds)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.format == "md":
        combined = out_dir / "prompts.md"
        combined.write_text(_render_markdown(prompts, args.max_seconds), encoding="utf-8")
    else:
        combined = out_dir / "prompts.txt"
        combined.write_text(_render_text(prompts, args.max_seconds), encoding="utf-8")

    for item in prompts:
        (out_dir / f"prompt_{item['index']:02d}.txt").write_text(
            item["prompt"], encoding="utf-8"
        )

    total = sum(p["seconds"] for p in prompts)
    print(f"Segments: {len(prompts)}  |  Total estimated: {total:.2f}s  |  Max: {args.max_seconds:g}s")
    print(f"Combined file: {combined}")
    print(f"{'Seg':>4}  {'Seconds':>7}  Dialogue")
    print("-" * 72)
    for item in prompts:
        dialogue = item["dialogue"]
        preview = dialogue if len(dialogue) <= 52 else dialogue[:49] + "..."
        print(f"{item['index']:>4}  {item['seconds']:>7.2f}  {preview}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
