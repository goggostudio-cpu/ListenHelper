import contextlib
import io
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import generate_week as generator


class DailyContentGenerationTest(unittest.TestCase):
    def run_demo(self, directory, start, days=1, content_types=None):
        args = [
            "generate_week.py", "--demo", "--start", start.isoformat(),
            "--days", str(days), "--content-dir", str(directory),
        ]
        if content_types is not None:
            args += ["--types", content_types]
        with patch.object(sys, "argv", args), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(generator.main(), 0)

    def test_each_date_supports_one_regular_item_and_one_speaking_item(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            start = date(2026, 12, 6)
            next_day = start + timedelta(days=1)
            self.run_demo(root, start)
            self.run_demo(root, next_day, content_types="speaking")
            self.run_demo(root, start, days=2, content_types="speaking")
            self.run_demo(root, start, days=2)

            before_retry = {file.name: file.read_bytes() for file in root.glob("*.json")}
            self.run_demo(root, start, days=2)
            self.run_demo(root, start, days=2, content_types="speaking")
            after_retry = {file.name: file.read_bytes() for file in root.glob("*.json")}

            self.assertEqual(before_retry, after_retry)
            self.assertEqual(len(after_retry), 4)
            for day in (start, next_day):
                items = [name for name in after_retry if name.startswith(day.isoformat())]
                self.assertEqual(len(items), 2)
                self.assertEqual(sum(name.endswith("-speaking.json") for name in items), 1)

    def test_regular_rotation_is_stable_in_overlapping_batches(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            start = date(2026, 12, 6)
            self.run_demo(first, start, days=8)
            self.run_demo(second, start + timedelta(days=1), days=8)

            def date_to_type(directory):
                matches = (generator.FILE_NAME_RE.fullmatch(file.name) for file in Path(directory).glob("*.json"))
                return {match["date"]: match["type"] for match in matches}

            first_types, second_types = date_to_type(first), date_to_type(second)
            self.assertEqual(len(set(first_types.values())), 7)
            overlap = first_types.keys() & second_types.keys()
            self.assertEqual(len(overlap), 7)
            self.assertTrue(all(first_types[day] == second_types[day] for day in overlap))

    def test_speaking_assignment_rotates_topics_and_surprise_topics(self):
        start = generator.ROTATION_START
        self.assertEqual(generator.speaking_assignment(start)[0], generator.SPEAKING_TOPICS[0])
        self.assertEqual(generator.speaking_assignment(start + timedelta(days=1))[0], generator.SPEAKING_TOPICS[1])
        surprise = start + timedelta(days=len(generator.SPEAKING_TOPICS))
        next_surprise = surprise + timedelta(days=len(generator.SPEAKING_TOPICS) + 1)
        self.assertEqual(generator.speaking_assignment(surprise)[0], generator.SPEAKING_SURPRISE_TOPICS[0])
        self.assertEqual(generator.speaking_assignment(next_surprise)[0], generator.SPEAKING_SURPRISE_TOPICS[1])

    def test_speaking_validation_checks_required_fields_and_answer_length(self):
        demo = generator.demo_content("speaking")
        errors = []
        generator.validate_content("speaking", demo, errors, generator.SPEAKING_TOPICS[0])
        self.assertEqual(errors, [])

        demo.update(questionKo="", en="I stayed home.", expressions=[])
        generator.validate_content("speaking", demo, errors, generator.SPEAKING_TOPICS[1])
        for expected in ("questionKo", "word count", "scheduled topic", "separate lines", "expressions"):
            self.assertTrue(any(expected in error for error in errors), errors)


if __name__ == "__main__":
    unittest.main()
