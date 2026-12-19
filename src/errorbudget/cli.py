"""Commands: errorbudget <command>."""

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="errorbudget", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch", help="download and unpack the two public datasets")
    commands.add_parser("verify", help="check the downloaded files against the published MD5s")
    commands.add_parser("check", help="run every check of the crack data")
    looks = commands.add_parser("realism", help="can drawn cracks be told from real ones?")
    looks.add_argument("sections", nargs="+", choices=["initial", "cycled", "stored"])
    learn = commands.add_parser("train", help="train with one section held out, and time it")
    learn.add_argument("held_out", choices=["initial", "cycled", "stored"])
    learn.add_argument("--steps", type=int, default=6000)
    learn.add_argument("--batch", type=int, default=6)
    learn.add_argument("--seed", type=int, default=0)
    detect = commands.add_parser("detect", help="detection rate of drawn and of real cracks")
    detect.add_argument("held_out", choices=["initial", "cycled", "stored"])
    coarse = commands.add_parser(
        "coarsen", help="measure the published labels at coarser pixels against full sharpness"
    )
    coarse.add_argument("sections", nargs="+", choices=["initial", "cycled", "stored"])
    commands.add_parser("cell-timing", help="time a cell model at two discharge rates")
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

        run(args.sections)
    elif args.command == "train":
        from errorbudget.train import run

        run(args.held_out, args.steps, args.batch, args.seed)
    elif args.command == "detect":
        from errorbudget.detect import run

        run(args.held_out)
    elif args.command == "coarsen":
        from errorbudget.degrade import labels_against_themselves, table
        from errorbudget.record import recorded

        for section in args.sections:
            done = recorded(
                f"coarsen-{section}",
                ["errorbudget", "coarsen", section],
                lambda section=section: labels_against_themselves(section),
            )
            print(table(done["result"]))
    elif args.command == "cell-timing":
        from errorbudget.cell import run

        run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
