"""Rank the English demo vacancies for CV text on stdin using the frozen new-CV model."""

import argparse
import json
import sys
from pathlib import Path

from english_ranker import EnglishRanker
from matching_inputs import scoring_text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=Path,
                        default=Path(__file__).resolve().parents[1] / "examples/matching/english-jobs.json",
                        help="English JD fixtures or a JSON list of vacancies from Job Service.")
    args = parser.parse_args()
    text = scoring_text(sys.stdin.read())
    postings = json.loads(args.jobs.read_text(encoding="utf8"))
    result = EnglishRanker().rank(text, postings) if postings else []
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
