# Cloudera AI Application entry: starts Streamlit on the platform-provided port.
import os
import subprocess
import sys

subprocess.run(
    [
        sys.executable, "-m", "streamlit", "run", "app.py",
        "--server.port", os.environ.get("CDSW_APP_PORT", "8090"),
        "--server.address", "127.0.0.1",
        "--server.headless", "true",
    ],
    check=True,
)
