import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    apply = commands.add_parser("apply")
    apply.add_argument("database", type=Path)
    apply.add_argument("events", type=Path)
    report = commands.add_parser("report")
    report.add_argument("database", type=Path)
    parser.parse_args()
    raise NotImplementedError("Implement cancellation billing and reporting")


if __name__ == "__main__":
    main()
