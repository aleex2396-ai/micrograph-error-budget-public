"""Commands: errorbudget <command>."""

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="errorbudget", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch", help="download and unpack the two public datasets")
    commands.add_parser("verify", help="check the downloaded files against the published MD5s")
    commands.add_parser("check", help="run every check of the crack data")
    commands.add_parser("realism", help="test whether drawn cracks can be told from real ones")
    args = parser.parse_args(argv)

    if args.command == "fetch":
        from errorbudget.fetch import fetch_all

        fetch_all()
    elif args.command == "verify":
        from errorbudget.fetch import verify

        return 0 if verify() else 1
    elif args.command == "check":
        from errorbudget.checks import run

        run()
    elif args.command == "realism":
        from errorbudget.realism import run

        run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
