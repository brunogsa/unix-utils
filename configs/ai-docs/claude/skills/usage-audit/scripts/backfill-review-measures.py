#!/usr/bin/env python3
# backfill-review-measures.py - Backfill the review measures.
#
# Usage:
#   backfill-review-measures.py
#   backfill-review-measures.py --help
#
# stdin: none
# stdout: one line per source not read or problem absorbed
# exit: 0 when every source was read, 1 when one was not

import argparse
import importlib
import importlib.util
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

review_baseline = importlib.import_module("review_baseline")
review_runs = importlib.import_module("review_runs")
review_measures_report = importlib.import_module("review_measures_report")

CAPTURE_SCRIPT_NAME = "capture-review-measures.py"


def load_capture_module():
    spec = importlib.util.spec_from_file_location(
        "capture_review_measures", SCRIPTS_DIR / CAPTURE_SCRIPT_NAME)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def p90_minutes(field, values):
    """The report's percentile, rounded as it rounds minutes."""
    percentile = review_measures_report._percentile(
        values, review_baseline.PERCENTILE)
    return review_measures_report._shown_value(field, percentile)


def read_every_transcript(readers, transcript_reads):
    """readers whose changed_transcripts answers every
    transcript, never only the changed ones, and records each
    answer in transcript_reads."""
    def every_transcript(since):
        paths = readers.changed_transcripts(since=None)
        transcript_reads.append(paths)
        return paths

    return readers._replace(changed_transcripts=every_transcript)


def main(argv=None, *, stores=None, readers=None, repos_path=None,
         now=None):
    """Run the capture over every transcript, then write the
    baseline when every source was read; returns the exit
    code. The keyword arguments are for tests; each defaults to
    the real store, readers, list and clock."""
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    capture = load_capture_module()
    stores = stores or capture.default_stores()
    readers = capture.with_default_readers(
        readers or capture.default_readers(), stores.run_values_folder)
    transcript_reads = []
    exit_code = capture.main(
        [], stores=stores, repos_path=repos_path, now=now,
        readers=read_every_transcript(readers, transcript_reads))
    if exit_code == 0 and transcript_reads:
        run_values = review_runs.read_run_values(
            Path(stores.run_values_folder) / review_runs.RUN_VALUES_FILE_NAME)
        review_baseline.write_baseline(
            review_baseline.baseline_path(stores.counts_path),
            oldest_date=review_baseline.oldest_transcript_date(
                path for paths in transcript_reads for path in paths),
            skills=review_baseline.skill_baselines(
                run_values, capture.REVIEW_SKILLS, p90_minutes))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
