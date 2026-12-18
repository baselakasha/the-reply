"""Compare first-visit ranking policies offline using saved grades and embeddings."""
import argparse

from . import learned


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    inputs = ("benchmark/remarks/matches.json", "benchmark/remarks/results.json",
              "benchmark/remarks/queries.npz", "benchmark/summaries/original.npz",
              "benchmark/replies/reader_comments.npz", "reader_comments/comments.jsonl")
    missing = [path for path in inputs if not (learned.DATA / path).is_file()]
    if missing:
        parser.error("Missing files under data/\n" + "\n".join(missing)
                     + "\nSee docs/benchmark.md for setup.")
    learned.main()


if __name__ == "__main__":
    main()
