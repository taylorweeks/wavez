"""Builds Wavez.exe, or Wavez.app on a Mac. Usage: build.py <build number> [folder, else dist]"""

import json
import sys
from pathlib import Path

import PyInstaller.__main__

number, folder = int(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "dist"
Path("build.json").write_text(json.dumps({"number": number}), encoding="utf-8")
system = ["--onefile", "--icon", "Wavez.ico"] if sys.platform == "win32" else ["--icon", "Wavez.icns", "--osx-bundle-identifier", "com.taylorweeks.wavez"]
parts = [arg for part in ("page.html:.", "peerjs.min.js:.", "icon.png:.", "fonts:fonts", "build.json:.") for arg in ("--add-data", part)]
PyInstaller.__main__.run(["--noconfirm", "--windowed", "--name", "Wavez", "--distpath", folder, *system, *parts,
                          "--hidden-import", "self_test", "--collect-data", "ytmusicapi", "app.py"])  # fmt: skip
