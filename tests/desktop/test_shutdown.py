"""Native close must stop active workers and descendants before deleting cases."""
import json
from pathlib import Path
import tempfile
import threading
import time
import sys
import unittest
from unittest.mock import Mock

import psutil

from anonim_core.process import WorkerError, run_process, stop_all_workers
from desktop.runtime import Lifecycle


class ShutdownTests(unittest.TestCase):
    def test_close_removes_private_session(self):
        with tempfile.TemporaryDirectory() as parent:
            directory = Path(parent) / 'session'
            directory.mkdir()
            (directory / 'case.txt').write_text('synthetic')
            controller = Lifecycle(Mock(), Mock(), directory)
            controller.close()
            self.assertFalse(directory.exists())

    def test_shutdown_kills_worker_and_ocr_style_grandchild(self):
        ready, errors, children = threading.Event(), [], []
        script = ('import json,subprocess,sys,time; '
                  'child=subprocess.Popen([sys.executable,"-c","import time; time.sleep(30)"]); '
                  'print(json.dumps({"event":"child","pid":child.pid}),flush=True); time.sleep(30)')
        with tempfile.TemporaryDirectory() as directory:
            def receive(event):
                children.append(event['pid'])
                ready.set()
            def run():
                try:
                    run_process([sys.executable, '-c', script], directory=directory, on_event=receive)
                except WorkerError as error:
                    errors.append(error.code)
            thread = threading.Thread(target=run, daemon=True)
            thread.start()
            try:
                self.assertTrue(ready.wait(5))
                stop_all_workers()
                thread.join(5)
                self.assertFalse(thread.is_alive())
                self.assertEqual(errors, ['failed'])
                for pid in children:
                    try:
                        self.assertFalse(psutil.Process(pid).is_running() and psutil.Process(pid).status() != psutil.STATUS_ZOMBIE)
                    except psutil.NoSuchProcess:
                        pass
            finally:
                stop_all_workers()
                thread.join(5)


if __name__ == '__main__':
    unittest.main()
