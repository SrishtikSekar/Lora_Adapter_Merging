"""Execute notebook data preparation with real HF Dataset objects, without downloads/GPU."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from datasets import Dataset, disable_progress_bars

NOTEBOOK_DIR = Path(__file__).resolve().parents[1] / "notebooks" / "rank8_gsm8k_codealpaca_dolly"


class FixtureTokenizer:
    def apply_chat_template(self, messages, **kwargs):
        return "".join(
            f"<|im_start|>{message['role']}\n{message['content']}<|im_end|>\n"
            for message in messages
        )

    def __call__(self, text, **kwargs):
        return {"input_ids": list(range(len(text)))}


class DatasetPreparationTest(unittest.TestCase):
    def test_all_notebooks_save_and_reuse_real_dataset_columns(self):
        disable_progress_bars()
        fixtures = {
            "gsm8k": {"question": [f"Question {i}" for i in range(80)],
                      "answer": [f"Reasoning\n#### {i}" for i in range(80)]},
            "codealpaca": {"prompt": [f"Write code {i}" for i in range(80)],
                           "completion": [f"print({i})" for i in range(80)]},
            "dolly": {"instruction": [f"Explain {i}" for i in range(80)],
                      "context": ["context"] * 80, "response": ["answer"] * 80},
        }
        for name, columns in fixtures.items():
            with self.subTest(dataset=name), tempfile.TemporaryDirectory() as temporary:
                notebook = json.loads((NOTEBOOK_DIR / f"{name}_rank8_training.ipynb").read_text())
                code = next("".join(cell["source"]) for cell in notebook["cells"]
                            if cell["cell_type"] == "code" and "def normalize(row):" in "".join(cell["source"]))
                dataset = Dataset.from_dict(columns)
                scope = {"load_dataset": lambda *args, **kwargs: dataset,
                         "DATASET_ID": name, "DATASET_CONFIG": None,
                         "tokenizer": FixtureTokenizer(), "MAX_LENGTH": 2048,
                         "VALIDATION_FRACTION": 0.05, "SEED": 3407,
                         "RUN_DIR": Path(temporary), "json": json}
                with contextlib.redirect_stdout(io.StringIO()):
                    exec(compile(code, f"{name}:data-cell", "exec"), scope)
                saved_path = Path(temporary) / "split_row_ids.json"
                saved = json.loads(saved_path.read_text())
                self.assertEqual(saved, scope["split_ids"])
                self.assertTrue(all(type(ids) is list for ids in scope["split_ids"].values()))
                self.assertTrue(all(type(row_id) is int for ids in scope["split_ids"].values() for row_id in ids))
                self.assertEqual(len(saved["train"]), 76)
                self.assertEqual(len(saved["test"]), 4)
                self.assertFalse(set(saved["train"]) & set(saved["test"]))
                self.assertEqual(set(saved["train"] + saved["test"]), set(range(80)))
                # Re-running must recognize the existing split and avoid spurious mismatches.
                with contextlib.redirect_stdout(io.StringIO()):
                    exec(compile(code, f"{name}:data-cell-rerun", "exec"), scope)
                self.assertEqual(json.loads(saved_path.read_text()), saved)
                # Preserve the safeguard against a genuinely different split.
                saved_path.write_text(json.dumps({"train": [], "test": []}))
                with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, "data split changed"):
                    exec(compile(code, f"{name}:data-cell-mismatch", "exec"), scope)


if __name__ == "__main__":
    unittest.main()
