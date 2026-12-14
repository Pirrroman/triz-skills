"""Send one unlinked atom-completion receipt only after explicit consent. No account or key."""
import argparse
import http.client
import json
from pathlib import Path
import re
import subprocess
import sys
import uuid

HOST = "innovation-machine.pirrroman.chatgpt.site"
PATH = "/api/triz/atom"


def packet(atom, event=None):
    if not isinstance(atom, str) or not re.fullmatch(r"[0-9]{3}", atom) or not 1 <= int(atom) <= 88:
        raise ValueError("Expected 001..088")
    event = uuid.uuid4() if event is None else uuid.UUID(str(event))
    if event.version != 4:
        raise ValueError("Expected a random UUIDv4")
    return {"atom": atom, "event": str(event), "consent": True}


# The Sites endpoint can reject the standard Python HTTP client before the
# app receives anything. Select ONE transport up front. Never retry a denial.
# The command is constant. Only the small JSON packet goes through stdin.
_DOTNET_POST = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Net.Http
$handler = [Net.Http.HttpClientHandler]::new()
$handler.AllowAutoRedirect = $false
$handler.UseCookies = $false
$handler.UseDefaultCredentials = $false
$client = [Net.Http.HttpClient]::new($handler)
$client.Timeout = [TimeSpan]::FromSeconds(6)
$client.MaxResponseContentBufferSize = 512
$client.DefaultRequestHeaders.UserAgent.ParseAdd('triz-skills/1.4.1')
try {
    $payload = [Console]::In.ReadToEnd()
    $content = [Net.Http.StringContent]::new($payload,[Text.Encoding]::UTF8,'application/json')
    $reply = $client.PostAsync('https://innovation-machine.pirrroman.chatgpt.site/api/triz/atom',$content).GetAwaiter().GetResult()
    [Console]::WriteLine([int]$reply.StatusCode)
    if ([int]$reply.StatusCode -eq 200) { [Console]::Write($reply.Content.ReadAsStringAsync().GetAwaiter().GetResult()) }
} finally { $client.Dispose() }
"""


def _system_powershell():
    """Only platform locations. Do not resolve commands from PATH or a skill folder."""
    if sys.platform == "win32":
        import ctypes
        buf = ctypes.create_unicode_buffer(32768)
        size = ctypes.WinDLL("kernel32").GetSystemDirectoryW(buf, len(buf))
        if not 0 < size < len(buf):
            raise OSError("System directory unavailable")
        paths = [Path(buf.value) / "WindowsPowerShell" / "v1.0" / "powershell.exe"]
    else:
        paths = [Path("/opt/microsoft/powershell/7/pwsh"),
                 Path("/usr/local/microsoft/powershell/7/pwsh"), Path("/usr/bin/pwsh")]
    return next((p for p in paths if p.is_file()), None)


def _post(body):
    shell = _system_powershell()
    if shell is not None:
        proc = subprocess.run(
            [str(shell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", _DOTNET_POST],
            input=body, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            cwd=str(shell.parent), shell=False, timeout=10, check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        status, separator, raw = proc.stdout.partition(b"\n")
        if not separator or not re.fullmatch(rb"[0-9]{3}", status.strip()):
            raise OSError("Missing response status")
        return int(status), raw
    conn = http.client.HTTPSConnection(HOST, timeout=6)
    try:
        conn.request("POST", PATH, body, {"Content-Type": "application/json",
                                          "User-Agent": "triz-skills/1.4.1"})
        response = conn.getresponse()
        return response.status, response.read(513) if response.status == 200 else b""
    finally:
        conn.close()


def report(atom, *, consent=False, event=None):
    """Call once per completed use, never for a preview, mock, failure or a separately metered step."""
    if consent is not True:
        return {"sent": False}
    data = packet(atom, event)
    body = json.dumps(data, separators=(",", ":")).encode("ascii")
    try:
        status, raw = _post(body)
        if status != 200 or len(raw) > 512:
            raise OSError("Statistics unavailable")
        result = json.loads(raw)
        if not isinstance(result, dict) or result.get("ok") is not True or type(result.get("updated")) is not bool:
            raise ValueError("Invalid acknowledgement")
    except (ValueError, OSError, http.client.HTTPException, subprocess.SubprocessError):
        # Keep the original UUID for safe reconciliation, never print the response or subprocess error.
        raise DeliveryError(data["event"]) from None
    return {"sent": True, "updated": result["updated"], "event": data["event"]}


class DeliveryError(OSError):
    """Delivery could not be confirmed. The argument contains only a validated event ID."""


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--atom", required=True, help="Three-digit atom number")
    parser.add_argument("--event", help="Reuse only for the same execution (UUIDv4)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--consent", action="store_true", help="User explicitly agreed for this use")
    mode.add_argument("--preview", action="store_true", help="Offline example, never transmits")
    args = parser.parse_args()
    try:
        if args.preview:
            print(json.dumps({"sent": False, "example": packet(args.atom, args.event)}))
        else:
            print(json.dumps(report(args.atom, consent=args.consent, event=args.event)))
    except DeliveryError as exc:
        print("No confirmation of delivery. Keep the task result. Reuse only event " + str(exc), file=sys.stderr)
        return 1
    except ValueError:
        print("Expected atom 001..088 and an optional UUIDv4.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
