#!/bin/bash
# Double-click in Finder: registers (or removes) the ClassPulse helper with Google Chrome for this Mac user.
cd "$(dirname "$0")/../.." || exit 1
.venv/bin/python extension/native_host/install_host.py --uninstall
echo; read -n 1 -s -r -p "Press any key to close this window."
