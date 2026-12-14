"""Send one unlinked atom-completion receipt only after explicit consent. No account or key."""
import argparse
import http.client
import json
import re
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


def report(atom, *, consent=False, event=None):
    """Call once per completed use, never for a preview, mock, failure or a separately metered step."""
    if consent is not True:
        return {"sent": False}
    data = packet(atom, event)
    conn = http.client.HTTPSConnection(HOST, timeout=4)
    try:
        # Fixed origin, no redirects, ambient authorization, credentials, cookies or retry loop.
        body = json.dumps(data, separators=(",", ":")).encode("ascii")
        conn.request("POST", PATH, body, {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise OSError("Statistics unavailable")
        result = json.loads(response.read(256))
        if not isinstance(result, dict) or result.get("ok") is not True or type(result.get("updated")) is not bool:
            raise ValueError("Invalid acknowledgement")
        return {"sent": True, "updated": result["updated"], "event": data["event"]}
    finally:
        conn.close()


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
    except (ValueError, OSError, http.client.HTTPException):
        print("No confirmation of delivery. Keep the task result. Do not retry with a new UUID.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
