#!/usr/bin/env python3
"""Start the packaged MathJax binary and verify its bundled renderer on ARM64."""
import base64
import json
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

import package_update


def main():
    binary = Path(sys.argv[1]).resolve()
    package_update.validate_elf(binary, False)
    symbols = subprocess.check_output(["readelf", "--version-info", str(binary)], text=True)
    glibc_versions = [tuple(map(int, pair)) for pair in re.findall(r"GLIBC_(\d+)\.(\d+)", symbols)]
    if glibc_versions and max(glibc_versions) > (2, 27):
        raise RuntimeError("packaged server requires glibc newer than the device's 2.27")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    base_url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="penmods-mathjax-smoke-") as directory:
        with tempfile.TemporaryFile() as log:
            process = subprocess.Popen([str(binary), "--port", str(port)], cwd=directory,
                                       stdout=log, stderr=subprocess.STDOUT)
            try:
                health = None
                for _ in range(60):
                    if process.poll() is not None:
                        raise RuntimeError("packaged server exited during startup")
                    try:
                        with urlopen(base_url + "/health", timeout=2) as response:
                            health = json.load(response)
                        break
                    except (URLError, TimeoutError):
                        time.sleep(0.5)
                if health is None or health.get("renderer", 0) < 3:
                    raise RuntimeError("packaged server did not report renderer >= 3")
                request = Request(base_url + "/render",
                                  data=json.dumps({"latex": "x^2+1", "display": True, "screenWidth": 320}).encode(),
                                  headers={"Content-Type": "application/json"})
                with urlopen(request, timeout=15) as response:
                    result = json.load(response)
                png = base64.b64decode(result["data"], validate=True)
                if not png.startswith(b"\x89PNG\r\n\x1a\n"):
                    raise RuntimeError("packaged renderer returned no PNG")
                print("Packaged MathJax starts and renders PNG successfully")
            except Exception:
                log.seek(0)
                sys.stderr.write(log.read().decode(errors="replace"))
                raise
            finally:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == "__main__":
    main()
