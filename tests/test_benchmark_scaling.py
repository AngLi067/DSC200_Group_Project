"""Verify that scaling samples preserve the user-history unit of analysis."""

import csv
from pathlib import Path
import tempfile
import unittest

from benchmark_scaling import FRACTIONS, sample_events


class ScalingSampleTests(unittest.TestCase):
    def test_samples_are_nested_and_keep_complete_histories(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "events.csv"
            header = ["timestamp", "visitorid", "event", "itemid", "transactionid"]
            rows = [[time, user, "view", user, ""] for time in (10, 90) for user in range(1000)]
            with source.open("w", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(header)
                writer.writerows(rows)
            before = source.read_bytes()
            directories = {fraction: root / str(fraction) for fraction in FRACTIONS}
            counts = sample_events(source, directories)
            memberships = []
            for fraction, directory in directories.items():
                with (directory / "events.csv").open(newline="") as stream:
                    reader = csv.DictReader(stream)
                    self.assertEqual(reader.fieldnames, header)
                    sampled = list(reader)
                self.assertEqual(len(sampled), counts[fraction])
                users = {row["visitorid"] for row in sampled}
                self.assertGreater(len(users), 0)
                self.assertLess(len(users), 1000)
                self.assertEqual(len(sampled), 2 * len(users))
                for user in users:
                    self.assertEqual({r["timestamp"] for r in sampled if r["visitorid"] == user}, {"10", "90"})
                memberships.append(users)
            self.assertLess(memberships[0], memberships[1])
            self.assertLess(memberships[1], memberships[2])
            self.assertEqual(before, source.read_bytes())
            second = {fraction: root / "repeat" / str(fraction) for fraction in FRACTIONS}
            sample_events(source, second)
            for fraction in FRACTIONS:
                self.assertEqual((directories[fraction] / "events.csv").read_bytes(),
                                 (second[fraction] / "events.csv").read_bytes())


if __name__ == "__main__":
    unittest.main()
