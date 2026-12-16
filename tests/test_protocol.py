import unittest
import bench


class Protocol(unittest.TestCase):
    def test_thresholds(self):
        for n in range(11):
            label = (["easy"] * 4 + ["medium"] * 4 + ["hard"] * 3)[n]
            scores = {k: min(2, max(0, n - i * 2)) for i, k in enumerate(bench.DIMENSIONS)}
            m = dict(difficulty=label, difficulty_scores=scores)
            self.assertEqual(bench.difficulty(m), (label, n))
            for bad in (True, -1, 3, 1.5, None):
                with self.assertRaises(ValueError):
                    bench.difficulty(m | dict(difficulty_scores=scores | {"impact_scope": bad}))
            with self.assertRaises(ValueError):
                bench.difficulty(m | dict(difficulty=label.upper()))
            with self.assertRaises(ValueError):
                bench.difficulty(m | dict(difficulty_scores={}))

    def test_protocol(self):
        cfg = bench.read(bench.ROOT / "configs/baseline.json")
        cfg.update(provider="test", network=False, environment_digest="demo", token_limit=900)
        bench.check_baseline(cfg)
        bench.check_baseline(cfg | dict(network=True, token_limit=3000))
        for k, v in dict(model="other", reasoning="low", context_mode="fresh", plugins=["x"],
                         temperature=0, enable_thinking=1, verifier_feedback=True).items():
            with self.assertRaisesRegex(ValueError, k):
                bench.check_baseline(cfg | {k: v})
