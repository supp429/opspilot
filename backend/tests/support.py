"""An isolated CSV snapshot with external provider calls disabled by default."""
import os
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app.api import triage as triage_api
from app.storage import sample_data


class SampleDataTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory(prefix="opspilot-test-"))
        self.directory = Path(directory)
        for source in sample_data.DATA_DIR.iterdir():
            if source.suffix == ".csv" or source.name in {"as_of.txt", "cve_feed_snapshot.json"}:
                shutil.copy2(source, self.directory)
        self.enterContext(patch.object(sample_data, "DATA_DIR", self.directory))
        self.enterContext(patch.dict(os.environ, {"ANTHROPIC_API_KEY": "", "OPENAI_API_KEY": "",
                                                  "OPENROUTER_API_KEY": "", "LLM_PROVIDER": "",
                                                  "LLM_MODEL": "", "EMBEDDING_MODEL": "", "OPSPILOT_GPT_MODEL": "",
                                                  "OPSPILOT_SUPERVISOR": "rules", "OPSPILOT_STORAGE": "csv", "OPSPILOT_SAVE_TRACES": ""}))
        triage_api._triage_cache.clear()
        self.addCleanup(triage_api._triage_cache.clear)
