"""Controlled synthetic library project. Byte counts stand in for tokens."""
import json
import os
from pathlib import Path
import sys
import tempfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from slices import generate

with tempfile.TemporaryDirectory() as tmp:
    os.chdir(tmp)
    for folder, prefix in [("library", "BK"), ("archive", "ZZ")]:
        path = Path("specs") / folder / "lending.md"
        path.parent.mkdir(parents=True)
        path.write_text("# Library\n\n" + "".join(
            f"- {prefix}-{i:03d} Borrow a book and check the return date.\n"
            for i in range(120)))
        totals = []
        for size in (8192, 2048):
            r = generate("byte-counter", size, len)
            data = json.loads(Path(r["manifest"]).read_text())
            parts = data["files"][str(path)]["parts"]
            chunks = [Path(p["path"]).read_bytes() for p in parts]
            assert b"".join(chunks) == path.read_bytes()
            assert not any(p["oversized"] for p in parts)
            totals.append(len(parts))
            print(folder, prefix, size, len(parts), "exact")
        assert totals[0] < totals[1]
        if folder == "library":
            original = totals
        else:
            assert totals == original
        path.unlink()
