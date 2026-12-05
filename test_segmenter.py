import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from segmenter import build_prompts, estimate_seconds, split_script

HEADER = "Photorealistic talking-head video, 9:16, front-facing, no camera movement."


class TestEstimateSeconds(unittest.TestCase):
    def test_chinese(self):
        # 45 Chinese chars / 4.5 chars per sec = 10s
        self.assertAlmostEqual(estimate_seconds("你" * 45), 10.0, places=2)

    def test_english(self):
        # 25 words / 2.5 words per sec = 10s
        self.assertAlmostEqual(estimate_seconds("word " * 25), 10.0, places=2)

    def test_empty(self):
        self.assertEqual(estimate_seconds(""), 0.0)


class TestSplitScript(unittest.TestCase):
    def test_short_script_stays_one_segment(self):
        self.assertEqual(split_script("你好，世界。"), ["你好，世界。"])

    def test_long_script_splits(self):
        # 8 short Chinese sentences, ~4s each: should pack into 4 segments.
        text = "。".join(["这是一个短句子"] * 8) + "。"
        segments = split_script(text, max_seconds=10.0)
        self.assertGreater(len(segments), 1)
        for seg in segments:
            self.assertLessEqual(estimate_seconds(seg), 10.0)

    def test_no_segment_exceeds_limit_unless_single_long_sentence(self):
        text = Path("example_script.txt").read_text(encoding="utf-8")
        for seg in split_script(text, max_seconds=10.0):
            self.assertLessEqual(estimate_seconds(seg), 10.0)

    def test_long_single_sentence_splits_on_commas(self):
        # One sentence, well over 10s, with commas: it must be broken up.
        sentence = "这是一个很长的句子，" * 10 + "结尾。"
        segments = split_script(sentence, max_seconds=10.0)
        self.assertGreater(len(segments), 1)
        for seg in segments:
            self.assertLessEqual(estimate_seconds(seg), 10.0)

    def test_empty_script(self):
        self.assertEqual(split_script(""), [])
        self.assertEqual(split_script("   \n  "), [])


class TestBuildPrompts(unittest.TestCase):
    def test_header_identical_across_prompts(self):
        text = "。".join(["这是一个短句子"] * 8) + "。"
        prompts = build_prompts(text, HEADER, max_seconds=10.0)
        self.assertGreater(len(prompts), 1)
        for item in prompts:
            self.assertTrue(item["prompt"].startswith(HEADER))
            self.assertIn("\nDialogue: ", item["prompt"])
        headers = {p["prompt"].split("\nDialogue: ")[0] for p in prompts}
        self.assertEqual(headers, {HEADER})

    def test_prompt_shape(self):
        prompts = build_prompts("你好，世界。", HEADER)
        self.assertEqual(len(prompts), 1)
        item = prompts[0]
        self.assertEqual(item["index"], 1)
        self.assertEqual(item["dialogue"], "你好，世界。")
        self.assertEqual(item["prompt"], f"{HEADER}\nDialogue: 你好，世界。")
        self.assertAlmostEqual(item["seconds"], estimate_seconds("你好，世界。"), places=2)


class TestCLI(unittest.TestCase):
    def test_cli_end_to_end_with_tmp_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            script = tmp / "script.txt"
            script.write_text("周二早晨，市场出现了一个奇怪的价格差。同一种资产，在两个平台上的报价完全不同。", encoding="utf-8")
            header = tmp / "header.txt"
            header.write_text(HEADER, encoding="utf-8")
            out = tmp / "prompts"
            result = subprocess.run(
                [sys.executable, "segmenter.py", "--script", str(script),
                 "--header", str(header), "--out", str(out)],
                capture_output=True, text=True, cwd=Path(__file__).parent,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Segments:", result.stdout)
            self.assertTrue((out / "prompts.md").exists())
            self.assertTrue((out / "prompt_01.txt").exists())
            content = (out / "prompt_01.txt").read_text(encoding="utf-8")
            self.assertTrue(content.startswith(HEADER))

    def test_cli_txt_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            script = tmp / "script.txt"
            script.write_text("你好，世界。", encoding="utf-8")
            header = tmp / "header.txt"
            header.write_text(HEADER, encoding="utf-8")
            out = tmp / "out"
            result = subprocess.run(
                [sys.executable, "segmenter.py", "--script", str(script),
                 "--header", str(header), "--out", str(out), "--format", "txt"],
                capture_output=True, text=True, cwd=Path(__file__).parent,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((out / "prompts.txt").exists())


if __name__ == "__main__":
    unittest.main()
