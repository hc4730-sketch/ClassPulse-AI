"""ClassPulse local helper for the Chrome extension (Chrome Native Messaging over stdio).

Chrome starts this program when the extension connects (the side panel or the full page is open) and stops it when
they close; nobody has to start it by hand. It only answers the actions listed in classpulse.service.ACTIONS, using
the same code and the same data folder as the Streamlit app (outputs/classpulse/, or CLASSPULSE_DATA_DIR).
No network port is opened, and Chrome only lets the extension ID listed in the host manifest connect.

Protocol: every message is a 4-byte length (native byte order) followed by UTF-8 JSON. stdout carries only these
messages; everything printed by libraries goes to stderr, which the start scripts write to launcher/logs/.
"""
import json
import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
MAX_MESSAGE_TO_CHROME = 1024 * 1024 - 1024   # Chrome's limit for host -> extension messages is 1 MB


def read_message(stream) -> dict | None:
    header = stream.read(4)
    if len(header) < 4:
        return None  # Chrome closed the connection
    (length,) = struct.unpack("@I", header)
    return json.loads(stream.read(length).decode("utf-8"))


def write_message(stream, message: dict):
    data = json.dumps(message, ensure_ascii=False).encode("utf-8")
    if len(data) > MAX_MESSAGE_TO_CHROME:
        data = json.dumps({"id": message.get("id"), "ok": False,
                           "error": {"code": "too_large", "message": "The answer is too large for the extension."}}
                          ).encode("utf-8")
    stream.write(struct.pack("@I", len(data)))
    stream.write(data)
    stream.flush()


def main():
    if sys.platform == "win32":  # binary stdin/stdout, so Windows does not translate line endings
        import msvcrt
        msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
    proto_in, proto_out = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr  # keep library output out of the protocol stream
    from classpulse.service import Api
    api = Api()
    print(f"ClassPulse helper started (pid {os.getpid()}, data {api.store.root}, caller {sys.argv[1:]})", file=sys.stderr)
    while True:
        try:
            message = read_message(proto_in)
        except (ValueError, UnicodeDecodeError) as exc:
            write_message(proto_out, {"id": None, "ok": False, "error": {"code": "invalid", "message": str(exc)}})
            continue
        if message is None:
            break
        write_message(proto_out, api.handle(message))


if __name__ == "__main__":
    main()
