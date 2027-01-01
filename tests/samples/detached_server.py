"""Start the server in a new session, outside the process group of the app."""

import subprocess
import sys
import time
from pathlib import Path

server = Path(__file__).with_name("listener.py")
process = subprocess.Popen([sys.executable, str(server)], start_new_session=True)
Path("child.pid").write_text(str(process.pid))
time.sleep(30)
