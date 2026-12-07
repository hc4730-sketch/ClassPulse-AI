"""Register (or remove) the ClassPulse local helper with Chrome. Run once per computer; nothing else is installed.

    .venv/bin/python extension/native_host/install_host.py              # macOS
    .venv\\Scripts\\python extension\\native_host\\install_host.py         # Windows
    ... install_host.py --uninstall
    ... install_host.py --profile-dir DIR    (tests: register only for a Chrome/Chromium profile folder DIR)

What it writes (the "host manifest" tells Chrome which program to start and which extension may use it):
  macOS    ~/Library/Application Support/Google/Chrome/NativeMessagingHosts/edu.classpulse.host.json
           and, next to it, edu.classpulse.host.sh: a 20-line launcher that checks Chrome can open the project
           folder (macOS protects Desktop/Documents/Downloads) and the Python environment, tells the extension
           exactly what is missing if not, and otherwise starts extension/native_host/classpulse_host.sh
  Windows  extension\\native_host\\edu.classpulse.host.json (in this project) plus the registry value
           HKEY_CURRENT_USER\\Software\\Google\\Chrome\\NativeMessagingHosts\\edu.classpulse.host = path of that file
Only the extension ID derived from the "key" in extension/manifest.json is allowed to connect.
"""
import argparse
import base64
import hashlib
import json
import os
import sys
from pathlib import Path

HOST_NAME = "edu.classpulse.host"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
EXTENSION = HERE.parent


def extension_id() -> str:
    key = json.loads((EXTENSION / "manifest.json").read_text(encoding="utf-8"))["key"]
    digest = hashlib.sha256(base64.b64decode(key)).hexdigest()[:32]
    return "".join("abcdefghijklmnop"[int(c, 16)] for c in digest)


LAUNCHER = r"""#!/bin/bash
# ClassPulse local helper launcher, written by install_host.py (re-run it after moving the project folder).
# Lives outside the project because macOS may not let Chrome open the Desktop/Documents/Downloads folders;
# if so, it tells the extension why (as a native message) instead of failing silently.
export LC_ALL=C   # string lengths in bytes (the message length must be in bytes)
ROOT="__ROOT__"
fatal() {
  local msg="{\"type\":\"fatal\",\"code\":\"$1\",\"project_root\":\"$ROOT\"}"
  local n=${#msg}
  printf "$(printf '\\x%02x\\x%02x\\x%02x\\x%02x' $((n & 255)) $(((n >> 8) & 255)) $(((n >> 16) & 255)) $(((n >> 24) & 255)))"
  printf '%s' "$msg"
  sleep 2
  exit 1
}
# Diagnostics go outside the project (the project folder may be the thing that cannot be read).
DIAG="$HOME/Library/Logs/ClassPulse/launcher.log"
mkdir -p "$(dirname "$DIAG")" 2>/dev/null
# macOS may allow checking that a file exists but still refuse to read it, so actually read one byte.
if ! err=$(/usr/bin/head -c 1 "$ROOT/extension/native_host/classpulse_host.py" 2>&1 >/dev/null); then
  echo "$(date '+%Y-%m-%d %H:%M:%S') cannot read the project folder: $err (parent pid $PPID: $(ps -o comm= -p $PPID 2>/dev/null))" >> "$DIAG"
  fatal no_folder_access
fi
echo "$(date '+%Y-%m-%d %H:%M:%S') project folder readable, starting the helper" >> "$DIAG"
[ -x "$ROOT/.venv/bin/python" ] || fatal no_python_env
exec "$ROOT/extension/native_host/classpulse_host.sh" "$@"
"""


def host_manifest(launcher: Path | None = None) -> dict:
    program = launcher or HERE / ("classpulse_host.bat" if sys.platform == "win32" else "classpulse_host.sh")
    return {"name": HOST_NAME, "description": "ClassPulse AI local helper (masking, checks and storage on this computer)",
            "path": str(program), "type": "stdio", "allowed_origins": [f"chrome-extension://{extension_id()}/"]}


def chrome_dir() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Google" / "Chrome" / "NativeMessagingHosts"
    return Path.home() / ".config" / "google-chrome" / "NativeMessagingHosts"  # Linux (not tested)


def main():
    ap = argparse.ArgumentParser(description="Register the ClassPulse local helper with Chrome.")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--profile-dir", help="register only inside this Chrome/Chromium profile folder (tests)")
    args = ap.parse_args()
    python = ROOT / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not args.uninstall and not python.exists():
        sys.exit(f"The project's Python environment is missing ({python}). Set it up first (README, Run).")
    if not args.uninstall and not (ROOT / ".model_cache").exists():
        print("Note: the masking model is not downloaded yet (.model_cache). The first masking will download about "
              "1 GB and needs internet.")

    if args.profile_dir or sys.platform != "win32":
        target = (Path(args.profile_dir) / "NativeMessagingHosts") if args.profile_dir else chrome_dir()
        path, launcher = target / f"{HOST_NAME}.json", target / f"{HOST_NAME}.sh"
        if args.uninstall:
            path.unlink(missing_ok=True)
            launcher.unlink(missing_ok=True)
            print(f"Removed {path}\nRemoved {launcher}")
            return
        target.mkdir(parents=True, exist_ok=True)
        os.chmod(HERE / "classpulse_host.sh", 0o755)
        if '"' in str(ROOT) or "$" in str(ROOT) or "`" in str(ROOT):
            sys.exit("The project path contains a quote, $ or backquote; please move the project folder.")
        launcher.write_text(LAUNCHER.replace("__ROOT__", str(ROOT)), encoding="utf-8")
        os.chmod(launcher, 0o755)
        path.write_text(json.dumps(host_manifest(launcher), indent=2), encoding="utf-8")
        print(f"Registered the ClassPulse helper for Chrome:\n  {path}\n  launcher: {launcher}\n"
              f"  project: {ROOT}\n  allowed extension: {extension_id()}")
        protected = [Path.home() / d for d in ("Desktop", "Documents", "Downloads")]
        if sys.platform == "darwin" and any(ROOT.is_relative_to(d) for d in protected):
            print("\nWarning: the project is in a folder macOS protects (Desktop, Documents or Downloads). Chrome cannot\n"
                  "start the helper from there, and giving Chrome permissions does not help. Move the project folder,\n"
                  "for example to your home folder, and run this installer again.")
        return

    import winreg
    key_path = rf"Software\Google\Chrome\NativeMessagingHosts\{HOST_NAME}"
    manifest_file = HERE / f"{HOST_NAME}.json"
    if args.uninstall:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key_path)
        except FileNotFoundError:
            pass
        manifest_file.unlink(missing_ok=True)
        print(rf"Removed HKEY_CURRENT_USER\{key_path} and {manifest_file}")
        return
    manifest_file.write_text(json.dumps(host_manifest(), indent=2), encoding="utf-8")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, str(manifest_file))
    print(f"Registered the ClassPulse helper for Chrome:\n  HKEY_CURRENT_USER\\{key_path}\n  -> {manifest_file}\n"
          f"  allowed extension: {extension_id()}")


if __name__ == "__main__":
    main()
