"""Validate the exact way VS Code will launch this server.

VS Code starts the server as a child process over stdin/stdout. Two failure modes matter:

 1. stdout pollution - ANY non-JSON-RPC byte on stdout corrupts the protocol. Banners,
    progress bars and stray prints are the classic cause of "server disconnected".
 2. working-directory assumptions - the client's cwd is not guaranteed, so the CSV must
    resolve from the module location, not the current directory.

This launches the server as a real subprocess, from an unrelated cwd, and speaks raw
MCP over stdin/stdout, asserting every stdout line is valid JSON.
"""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import threading
import time

PROJECT = pathlib.Path(__file__).resolve().parent
PYTHON = PROJECT / ".venv" / "Scripts" / "python.exe"
SERVER = PROJECT / "server.py"
# Deliberately not the project directory: proves cwd independence.
CWD = pathlib.Path(r"C:\AITesterBlueprint4x")

REQUEST = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
           "params": {"protocolVersion": "2025-06-18",
                      "capabilities": {},
                      "clientInfo": {"name": "probe", "version": "1"}}}
LIST = {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
INITIALIZED = {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}


def main() -> int:
    print(f"launching from cwd={CWD}")
    process = subprocess.Popen(
        [str(PYTHON), str(SERVER)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=str(CWD),
        text=True,
        encoding="utf-8",
        bufsize=1,
    )

    stdout_lines: list[str] = []
    stderr_chunks: list[str] = []

    def drain(stream, sink, label: str) -> None:
        for line in stream:
            sink.append(line)

    def drain_err() -> None:
        for line in process.stderr:
            stderr_chunks.append(line)

    threading.Thread(target=drain_err, daemon=True).start()

    try:
        for payload in (REQUEST, INITIALIZED, LIST):
            process.stdin.write(json.dumps(payload) + "\n")
            process.stdin.flush()
            time.sleep(1.5)
    except BrokenPipeError:
        print("FAIL: server closed stdin unexpectedly")
        process.kill()
        return 1
    finally:
        time.sleep(2.0)
        process.stdin.close()

    stdout_data = process.stdout.read()
    process.wait(timeout=15)
    stdout_lines = stdout_data.splitlines()

    print(f"\nstdout lines: {len(stdout_lines)}")
    non_json: list[str] = []
    tools: list[str] = []
    for line in stdout_lines:
        stripped = line.strip()
        if not stripped:
            continue
        try:
            message = json.loads(stripped)
        except json.JSONDecodeError:
            non_json.append(stripped)
            continue
        if message.get("id") == 2:
            tools = [tool["name"] for tool in message.get("result", {}).get("tools", [])]

    print(f"  valid JSON-RPC messages: {len(stdout_lines) - len(non_json)}")
    print(f"  NON-JSON pollution     : {len(non_json)}")
    for offender in non_json[:5]:
        print(f"      ! {offender[:110]}")
    print(f"  tools discovered       : {len(tools)}")
    for name in tools:
        print(f"      {name}")

    stderr_text = "".join(stderr_chunks)
    print(f"\nstderr captured: {len(stderr_text)} chars (expected - logs belong here)")
    if "loaded 5000 rows" in stderr_text:
        print("  CSV resolved correctly from an unrelated cwd: yes")

    ok = not non_json and len(tools) == 18
    print("\n" + ("PASS: VS Code can launch this over stdio" if ok else "FAIL: see issues above"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
