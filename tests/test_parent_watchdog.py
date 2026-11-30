"""
tests/test_parent_watchdog.py

Offline tests for the orphan-prevention watchdog. The exit action is
injected so a simulated parent death never terminates pytest.
"""

import os

import pytest

from utils.parent_watchdog import parent_alive, start_parent_watchdog


def test_the_current_process_is_alive():
    assert parent_alive(os.getpid()) is True


def test_a_disabled_watchdog_starts_no_thread():
    assert start_parent_watchdog(0) is None
    assert parent_alive(0) is True


def test_a_missing_process_is_not_alive():
    # PID 2^22 is above the default Windows PID space and unused on POSIX.
    assert parent_alive(4_000_000) is False


def test_watchdog_exits_when_the_parent_disappears():
    exited = []
    cleaned = []

    thread = start_parent_watchdog(
        4_000_000,
        on_parent_exit=lambda: cleaned.append(True),
        interval_s=0.01,
        exit_fn=exited.append,
    )
    assert thread is not None
    thread.join(timeout=3)

    assert exited == [0]
    assert cleaned == [True]


def test_watchdog_leaves_a_live_parent_alone():
    exited = []
    thread = start_parent_watchdog(
        os.getpid(), interval_s=0.02, exit_fn=exited.append
    )
    assert thread is not None
    thread.join(timeout=0.2)
    assert thread.is_alive()          # still watching, parent is alive
    assert exited == []


def test_cli_accepts_the_hidden_parent_pid_flag():
    from app.cli import build_parser, plan_run

    args = build_parser().parse_args(["--headless", "--parent-pid", "1234"])
    assert args.parent_pid == 1234
    # The flag never changes the run plan.
    assert plan_run(args).source_kind == "synthetic"
    assert build_parser().parse_args([]).parent_pid == 0
