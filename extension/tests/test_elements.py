"""Regression coverage for complete sections and linked oversized elements."""
import unittest

from scripts import elements, layout
if __package__:
    from . import test_review
else:
    import test_review


class Elements(unittest.TestCase):
    setUp = test_review.ReviewCLI.setUp
    invoke = test_review.ReviewCLI.invoke
    start = test_review.ReviewCLI.start

    def test_complete_subtrees_move_to_fresh_pages(self):
        for title in ("### Entry", "**Descrição**", "Scenario: issue", "Field:", "Title\n-----"):
            with self.subTest(title=title):
                unit = (title + "\n\n" + "Body. " * 10 + "\n\n").encode()
                raw = b"intro " * 9 + b"\n\n" + unit * 3
                spans = list(elements.plan(raw, lambda a, b, *_: b-a <= 100, fragment=True))
                self.assertEqual([raw[a:b] for a,b,*_ in spans][1:], [unit]*3)

    def test_long_first_body_keeps_heading(self):
        raw = b"## Heading\n\n**Description**\n\n" + b"Word "*200
        first = next(elements.plan(raw, lambda a, b, *_: b-a <= 80, fragment=True))
        self.assertIn(b"Word", raw[:first[1]])

    def test_navigation_in_review_and_markdown(self):
        for sample in ("🧩"*200, "~~~\n" + "x"*600 + "\n~~~",
                       "|a|b|\n|---|---|\n" + "|row|value|\n"*55,
                       "- [ ] T111 Item\n" + "  - nested\n"*50):
            with self.subTest(sample=sample[:8]):
                original = ("## Entry\n\n" + sample).replace("\n","\r\n").encode()
                self.tasks.write_bytes(original)
                menu = self.start("--limit", 180)
                lo, hi = menu["files"][str(self.tasks)]
                self.assertGreater(hi, lo+1)
                bodies = []
                for i in range(lo, hi+1):
                    page = self.invoke("--page", i, *self.ref).encode()
                    header, body = page.split(b"\n",1)
                    self.assertLessEqual(len(page), 180)
                    self.assertEqual(f"prev:{i-1}".encode() in header, i > lo)
                    self.assertEqual(f"next:{i+1}".encode() in header, i < hi)
                    disk = layout.directory(self.tasks) / f"{i-lo+1:03}.md"
                    self.assertLessEqual(disk.stat().st_size, 180)
                    self.assertEqual(disk.read_bytes(), layout.decorate(body, i-lo+1, i>lo, i<hi))
                    self.assertFalse(body.endswith(b"\r"))
                    bodies.append(body)
                self.assertEqual(b"".join(bodies), original)
                self.invoke("--restore")
                self.assertEqual(self.tasks.read_bytes(), original)
