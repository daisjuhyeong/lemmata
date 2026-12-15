"""S56 fix: `lemmata hub install` without --data used to pass None to the LaunchAgent writer and crash
(founder's Mac mini, 2026-12-15, after `hub uninstall`). It must use the default data folder.

    PYTHONPATH=app/src python3 -m unittest discover -s app/tests -p "test_s56_hub_install.py"
"""
import argparse
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lemmata.hub import cli, launchd


class HubInstallDefaultDataTest(unittest.TestCase):
    def test_install_without_data_uses_the_default_folder(self):
        with tempfile.TemporaryDirectory() as home:
            seen = {}
            with mock.patch.dict(os.environ, {"LEMMATA_HOME": str(Path(home) / "Lemmata")}), \
                    mock.patch.object(sys, "platform", "darwin"), \
                    mock.patch("lemmata.hub.guard.tailscale_info", return_value=(set(), set())), \
                    mock.patch.object(launchd, "install", side_effect=lambda d, p: seen.update(d=d, p=p) or Path(home) / "x.plist"), \
                    mock.patch("sys.stdout"):
                self.assertEqual(cli.cmd_install(argparse.Namespace(data=None, port=None)), 0)
            self.assertEqual(seen["d"], str(Path(home) / "Lemmata"))
            self.assertEqual(seen["p"], 8765)


if __name__ == "__main__":
    unittest.main()
