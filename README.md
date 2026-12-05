# talking-head-segmenter

Split a long narration script into short talking-head video segments that
each fit a duration-capped video model (default: 10 seconds per clip).

The prompt header stays identical for every segment — only the dialogue
line changes — so clips generated one by one keep the same framing and
character and can be stitched together afterwards.

## Why 10 seconds?

Many video-generation models cap a single generation at about 10 seconds.
Instead of rewriting the prompt for each clip, this tool packs sentences
into segments of at most 10 seconds and emits one ready-to-paste prompt
per segment, in order.

## Install

None. Python 3.9+ and the standard library only.

```sh
python3 segmenter.py --help
```

## Usage

```sh
python3 segmenter.py --script example_script.txt --header header.txt --out prompts/
```

This writes:

- `prompts/prompts.md` — all prompts in order
- `prompts/prompt_01.txt`, `prompts/prompt_02.txt`, … — one file per segment,
  each containing the full prompt

Options:

```sh
python3 segmenter.py --script script.txt --header header.txt --out prompts/ \
  --max-seconds 10 --format md   # --format can also be txt
```

The CLI prints a summary table with the segment count, the estimated
seconds per segment, and a dialogue preview.

## How seconds are estimated

The estimate is rough, for pacing only — it is not exact speech timing:

- Chinese: ~4.5 characters per second
- English: ~2.5 words per second
- Mixed text: both parts are counted and added together

Punctuation and whitespace are not counted.

## How splitting works

1. The script is split on sentence boundaries (`。！？；.!?;` and newlines).
2. Sentences are packed greedily in order until the next sentence would
   exceed the limit.
3. A sentence is never split mid-sentence, unless that single sentence
   alone exceeds the limit — then it is split on commas / `、`, and only
   as a last resort by characters / words so the piece still fits.

## Limitations

- Duration estimates are approximate; real speech speed varies by
  speaker, pauses, and language mix. Check the first generated clip
  and adjust `--max-seconds` if your model runs fast or slow.
- Sentence detection is punctuation-based and will not handle
  abbreviations or decimal numbers perfectly.
- The tool does not generate video itself; it only prepares prompts.

## License

MIT — see `LICENSE`.
