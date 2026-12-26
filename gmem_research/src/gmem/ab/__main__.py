"""CPU-only CLI for stage A0/A1. Later-stage commands are intentionally absent."""

from __future__ import annotations

import argparse
import json
import sys
import traceback

from gmem.ab import isolation
from gmem.ab.config import ConfigError, load_context
from gmem.ab.panel import DataHold
from gmem.ab.stages import COMMANDS

EXIT_OK, EXIT_HOLD, EXIT_EVIDENCE = 0, 20, 40


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="gmem.ab")
    parser.add_argument("--config", required=True)
    parser.add_argument("--data-root", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("preflight")
    audit = sub.add_parser("audit")
    audit.add_argument("what", choices=["sources", "parity", "mask", "archive"])
    for name in ("report", "verify", "status"):
        sub.add_parser(name).add_argument("--scope", required=True, choices=["a0-a1"])
    args = parser.parse_args(argv)
    name = f"audit {args.what}" if args.command == "audit" else args.command
    try:
        ctx = load_context(args.config, args.data_root)
        isolation.install(ctx.art, ctx.data)
        code, payload = COMMANDS[name](ctx)
    except isolation.IsolationError as exc:
        print(json.dumps({"command": name, "status": "ISOLATION_ERROR", "reason": str(exc)}, ensure_ascii=False))
        return EXIT_EVIDENCE
    except (DataHold, ConfigError) as exc:
        print(json.dumps({"command": name, "status": "HOLD", "reason": str(exc)}, ensure_ascii=False))
        return EXIT_HOLD
    except Exception:
        traceback.print_exc()
        return EXIT_EVIDENCE
    print(json.dumps({"command": name, "exit_code": code, **payload}, ensure_ascii=False, indent=1))
    return code


if __name__ == "__main__":
    sys.exit(main())
