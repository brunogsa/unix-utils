"""Unit tests for the live probe's tasklist cleanup helper.

The helper is pure, so these tests never start Codex. The probes
directory is on sys.path through probes/conftest.py.
"""

import probe_codex_phase1 as probe

NONCE = "probe_gap_1a2b3c4d"


def test_should_drop_the_whole_entry_whose_heading_names_the_nonce():
    text = (
        "### 1. [Harness] kept\nbody one\n\n"
        f"### 2. [Harness] {NONCE}\nbody two\nmore\n\n"
        "### 3. [Harness] also kept\nbody three\n")

    cleaned = probe.get_text_without_entry(text, NONCE)

    assert cleaned == (
        "### 1. [Harness] kept\nbody one\n\n"
        "### 3. [Harness] also kept\nbody three\n")


def test_should_keep_a_user_entry_when_the_nonce_is_only_a_line_under_it():
    text = (
        "### 49. [Harness] user task\n"
        f"- [Harness] {NONCE} gap line\n"
        "- other detail\n\n"
        "### 50. [Harness] next\nbody\n")

    cleaned = probe.get_text_without_entry(text, NONCE)

    assert cleaned == (
        "### 49. [Harness] user task\n"
        "- other detail\n\n"
        "### 50. [Harness] next\nbody\n")


def test_should_keep_the_file_header_when_the_nonce_precedes_the_first_entry():
    text = (
        f"# Tasklist\nnote {NONCE}\nintro line\n\n"
        "### 1. [Harness] kept\nbody\n")

    cleaned = probe.get_text_without_entry(text, NONCE)

    assert cleaned == (
        "# Tasklist\nintro line\n\n"
        "### 1. [Harness] kept\nbody\n")
