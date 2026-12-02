"""Re-run every per-task check on a task folder from its files (wrapper for `mdrs validate`)."""

from mdrs.cli import app

if __name__ == "__main__":
    import sys

    app(["validate", *sys.argv[1:]])
