"""Small measured resolver smoke set, explicitly not the 120-utterance release evaluation."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from isaac.storage import Store
from isaac.resolver import Resolver


def main():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        files = ["report.txt", "version2.0.txt", "Mentally.S01E02.mp4", "Mentally.S01E20.mp4"]
        for name in files:
            (root / name).write_text("fixture", encoding="utf-8")
        store = Store(root / "evaluation.sqlite3")
        resolver = Resolver(store)
        resolver.add_root(root)
        resolver.index()
        examples = [("report", "report.txt"), ("version2.0", "version2.0.txt"),
                    ("Mentally.S01E02", "Mentally.S01E02.mp4"), ("Mentally.S01E20", "Mentally.S01E20.mp4"),
                    ("version2", None), ("totally absent", None), ("reprot", "report.txt"),
                    ("Mentally.S01E03", None)]
        counts = dict(TP=0, FP=0, FN=0, TN=0)
        clarifications = 0
        for query, intended in examples:
            result = resolver.resolve(query)
            selected = result["candidates"][0]["name"] if result["status"] == "success" else None
            clarifications += result["status"] == "needs_selection"
            for candidate in files:
                label = "TP" if candidate == intended and selected == candidate else "FN" if candidate == intended else "FP" if selected == candidate else "TN"
                counts[label] += 1
        def ratio(a, b):
            return a / b if b else None
        tp, fp, fn, tn = (counts[k] for k in ("TP", "FP", "FN", "TN"))
        report = {"scope": "8 typed fixture utterances, 4 fixed candidates; initial resolution only; no OS execution or recorded audio",
                  "counts": counts, "precision": ratio(tp, tp + fp), "recall": ratio(tp, tp + fn),
                  "f1": ratio(2 * tp, 2 * tp + fp + fn), "clarifications": clarifications,
                  "wrong_target_execution_rate": None, "release_gate_evaluated": False}
        print(json.dumps(report, indent=2))
        store.close()


if __name__ == '__main__':
    main()
