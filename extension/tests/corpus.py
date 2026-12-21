"""Deterministic stress matrix. Byte counter, no server."""
from pathlib import Path
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.slices import split

cases = {
    "fence": "~~~sql\n## fake\n" + "x" * 300 + "\n~~~",
    "table": "| a | b |\n|---|---|\n" + "| x | y |\n" * 25,
    "quote": "> example\n>\n> nested\n>\n> ## fake",
    "nested": "- item\n  - nested\n  - nested again",
    "mixed": "Café 🧪 e\u0301",
    "indent": "    # heading\n    code\n    code",
    "html": "<pre>\n## fake\n\nline\n</pre>",
    "long": "a" * 16000,
    "image": "![caption](./img/a.png)",
    "reference": "[origin]: https://example.org",
    "rule": "---",
    "ordered": "1. first\n   more text\n   - child",
}
total = 0
for name, text in cases.items():
    for eol in ("\n", "\r\n", "\r"):
        for cap in (1, 16, 64, 128, 256, 512, 1024, 4096):
            for tail in ("", "\n"):
                block = text.replace("\n", eol).encode()
                data = ("# title\n\n" + text + "\n\n## heading\n\nend" + tail).replace("\n", eol).encode()
                spans = list(split(data, cap, len))
                chunks = [data[a:b] for a,b in spans]
                assert b"".join(chunks) == data, name
                assert all(chunks), name
                assert any(block in c for c in chunks), (name, cap, eol)
                assert spans == list(split(data, cap, len))
                total += 1
print(json.dumps({"structures": list(cases), "variants": total, "checks":
                 ["exact bytes", "no empty chunk", "intact block", "repeatable"]}))
