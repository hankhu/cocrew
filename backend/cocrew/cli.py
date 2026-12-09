import argparse
import sys
from pathlib import Path

import uvicorn

SKILL_FILE = Path(__file__).resolve().parent / "skills" / "cocrew-worker" / "SKILL.md"


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="cocrew",
        description="CoCrew - Communication & collaboration hub for Human-Agent hybrid teams",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000)")
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload for dev")
    parser.add_argument(
        "--print-skill",
        action="store_true",
        help="Print the bundled cocrew-worker SKILL.md and exit",
    )
    parser.add_argument(
        "--export-skill",
        metavar="DIR",
        help="Export bundled cocrew-worker/SKILL.md into DIR and exit",
    )
    args = parser.parse_args()

    if args.print_skill:
        sys.stdout.write(SKILL_FILE.read_text(encoding="utf-8"))
        return

    if args.export_skill:
        dest = Path(args.export_skill).expanduser() / "cocrew-worker" / "SKILL.md"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(SKILL_FILE.read_text(encoding="utf-8"), encoding="utf-8")
        print(f"Exported skill to {dest}")
        return

    uvicorn.run("cocrew.main:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
