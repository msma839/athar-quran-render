"""Offline regression for actual ink centring and long-ayah image pagination.

Install the normal renderer dependencies and run:
  python -m unittest discover -s tests -p test_card_layout.py
"""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("cards", ROOT / "bin/cards.py")
cards = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cards)


class LayoutTest(unittest.TestCase):
    def test_page_one_basmala_negative_bearings(self):
        # The rahman word has a large negative side bearing. The old renderer
        # centred its oversized transparent canvas, leaving the visible words
        # shifted to the right and potentially cut by the screen edge.
        words = list("\ufc41\ufc42\ufc43\ufc44\ufc45")
        with tempfile.TemporaryDirectory() as tmp:
            color = cards.page_font(str(ROOT / "node_modules/@tlawat/mushaf-fonts-qpc-v4-tajweed/fonts"), 1, tmp, "-color", 1)
            plain = cards.page_font(str(ROOT / "node_modules/@tlawat/mushaf-fonts-qpc-v4/fonts"), 1, tmp, "-plain")
            f = ImageFont.truetype(color, 199)
            bf = ImageFont.truetype(plain, 199)
            kinds = ["word"] * 4 + ["end"]
            img, _ = cards.word_line_image(words, f, cards.MUSHAF_COLOR, 199 * .08,
                                           True, kinds, bf)
            left, top, right, bottom = img.getchannel("A").getbbox()
            self.assertEqual(left, img.width - right)
            self.assertGreaterEqual(left, 20)
            self.assertGreaterEqual(top, 20)
            self.assertEqual(top, img.height - bottom)
            base = Image.new("RGBA", (1920, 1080))
            shadow = Image.new("RGBA", base.size)
            cards.draw_word_line(base, shadow, words, f, 960, 250,
                                 cards.MUSHAF_COLOR, 199 * .08, 16, 6, True,
                                 kinds=kinds, body_font=bf)
            self.check_ink(base)

    def check_ink(self, image):
        a = np.array(image.convert("RGBA"))
        ink = (a[:, :, 3] > 150) & (a[:, :, :3].max(axis=2) > 140)
        ys, xs = np.where(ink)
        self.assertGreater(len(xs), 1000)
        self.assertLessEqual(abs((xs.min() + xs.max() + 1) / 2 - image.width / 2), 2)
        self.assertGreater(xs.min(), 10)
        self.assertLess(xs.max(), image.width - 11)
        self.assertGreater(ys.min(), 10)
        self.assertLess(ys.max(), image.height - 11)

    def test_real_six_line_ayah_in_both_aspects(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            subprocess.run([sys.executable, str(ROOT / "bin/fromfile.py"),
                            "--file", str(ROOT / "surahs/058.json"),
                            "--data-out", str(p / "all.json"),
                            "--timeline-out", str(p / "timeline.json")],
                           cwd=ROOT, check=True, capture_output=True)
            data = json.loads((p / "all.json").read_text())
            entry = next(e for e in data["ayahs"] if e["ayah"] == 22)
            self.assertEqual(len(entry["fragments"]), 6)
            data["ayahs"] = [entry]
            data["ayahCount"] = 1
            data["basmala"] = None
            ids = {(f["page"], f["line"]) for f in entry["fragments"]}
            data["lines"] = [l for l in data["lines"] if (l["page"], l["line"]) in ids]
            (p / "data.json").write_text(json.dumps(data))
            for size in ("16x9", "9x16"):
                out = p / size
                subprocess.run([sys.executable, str(ROOT / "bin/cards.py"),
                                "--data", str(p / "data.json"), "--size", size,
                                "--out", str(out), "--font-dir",
                                str(ROOT / "node_modules/@tlawat/mushaf-fonts-qpc-v4-tajweed/fonts"),
                                "--assets", str(ROOT / "assets"), "--reciter-label", "عاقب عزيز",
                                "--work", str(p), "--tajweed"], cwd=ROOT, check=True, capture_output=True)
                split = json.loads((out / "splits.json").read_text())["22"]
                self.assertEqual(len(split["cards"]), 2)
                self.assertEqual(split["shares"][-1], 1)
                self.assertEqual(split["en_shares"][-1], 1)
                for ar, en in zip(split["shares"], split["en_shares"]):
                    self.assertLessEqual(abs(ar-en), cards.ALIGN_TOL)
                for name in split["cards"]:
                    self.check_ink(Image.open(out / name))


if __name__ == "__main__":
    unittest.main()
