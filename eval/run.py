"""Evaluate models on a task folder (wrapper for `mdrs eval`)."""

from mdrs.cli import app

if __name__ == "__main__":
    import sys

    app(["eval", *sys.argv[1:]])
