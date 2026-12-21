import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.parse_args()
    raise NotImplementedError("Implement the planning command")


if __name__ == "__main__":
    main()
