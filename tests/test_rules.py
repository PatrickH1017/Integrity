"""Detection-rule tests. They replay recorded or hand-built event lists; no Windows, server or clock needed."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from server import rules
from tests.helpers import ALLOWED, CONFIG, SIGNATURES, at, evaluate_fixture, load_fixture, make_events


def run(*specs, now=None, ended_at=None, config=CONFIG, steady=True):
    """Evaluate hand-built events.

    `steady=True` adds an ordinary heartbeat every 5 s across the whole span, as a healthy agent would
    send, so tests about other rules do not also trip the monitoring-stopped rule. The monitoring tests
    below pass steady=False and supply their own heartbeats.
    """
    specs = list(specs)
    if steady and specs:
        last = max(spec[0] for spec in specs)
        specs += [(t, "heartbeat", {}) for t in range(0, int(last) + 1, 5)]
    return rules.evaluate(make_events(*specs), config, SIGNATURES, ended_at=ended_at, now=now)


def hidden(seconds=10, process="overlay.exe", pid=4412, window=1312, verified=None):
    data = {"process_name": process, "pid": pid, "window_id": window}
    if verified is not None:
        data["verified"] = verified
    return (seconds, "window_capture_excluded", data)


def paste(seconds, chars, process="Code.exe"):
    return (seconds, "paste", {"process_name": process, "chars": chars})


def types(flags):
    return [f.flag_type for f in flags]


# --- Recorded sessions --------------------------------------------------------

def test_honest_session_produces_no_flags():
    flags = evaluate_fixture("honest_session")
    assert flags == []
    assert rules.risk_level(flags) == "clean"


def test_demo_session_is_one_flag_with_correct_timing():
    flags = evaluate_fixture("demo_session")
    assert types(flags) == ["hidden_window"]  # the paste is part of it, not a second flag
    flag = flags[0]
    assert flag.severity == "high"
    assert flag.title == "A window hidden from screen sharing opened, followed by a large paste"
    assert "overlay.exe" in flag.explanation
    assert "15 seconds later" in flag.explanation  # 41.12 s -> 56.2 s, rounded
    assert "1,240 characters into Code.exe" in flag.explanation
    assert rules.risk_level(flags) == "high"


def test_killed_agent_is_flagged_while_session_is_live():
    flags = evaluate_fixture("agent_killed")
    assert types(flags) == ["monitoring_stopped"]
    assert flags[0].severity == "high"
    assert "25 seconds" in flags[0].explanation
    assert "has not resumed" in flags[0].explanation


def test_known_app_fixture():
    flags = evaluate_fixture("known_app")
    assert types(flags) == ["known_app"]
    assert flags[0].title == "Known cheating app running: Cluely"
    assert flags[0].severity == "high"


# --- Hidden windows -----------------------------------------------------------

def test_hidden_window_alone_is_high_and_mentions_no_paste():
    flags = run(hidden())
    assert types(flags) == ["hidden_window"]
    assert flags[0].title == "A window hidden from screen sharing opened"
    assert "paste" not in flags[0].explanation


def already_open_window(seconds=1, process="overlay.exe", pid=4412, window=1312):
    """A hidden window the agent found at its very first look (the tool was started before monitoring)."""
    return (seconds, "window_capture_excluded", {"process_name": process, "pid": pid, "window_id": window, "already_open": 1})


def test_window_already_open_when_monitoring_began_is_not_called_opened():
    flags = run(already_open_window())
    assert types(flags) == ["hidden_window"]
    assert flags[0].severity == "high"  # starting the tool first must not make it any less suspicious
    assert flags[0].title == "A window hidden from screen sharing was already open when monitoring began"
    assert "already had a window open when monitoring began" in flags[0].explanation
    assert "opened a window" not in flags[0].explanation


def test_paste_after_an_already_open_window_is_timed_from_monitoring_start():
    flags = run(already_open_window(1), paste(19, 1294))
    assert len(flags) == 1  # still one flag, the paste is folded in
    assert flags[0].title.endswith("was already open when monitoring began, followed by a large paste")
    assert "1,294 characters were pasted into Code.exe 18 seconds after monitoring began" in flags[0].explanation


def test_verified_video_call_app_may_hide_a_window_case_insensitively():
    assert run(hidden(process="Zoom.exe", verified=1)) == []
    assert run(hidden(process="ZOOM.EXE", verified=1)) == []


def test_program_renamed_to_an_app_that_may_hide_windows_is_still_flagged():
    flags = run(hidden(process="zoom.exe", verified=0))
    assert types(flags) == ["hidden_window"]
    assert flags[0].severity == "high"
    assert flags[0].title == "An app calling itself zoom.exe opened a window hidden from screen sharing"
    assert "may be a different program that was renamed" in flags[0].explanation


def test_the_name_alone_is_not_enough():
    assert types(run(hidden(process="zoom.exe"))) == ["hidden_window"]  # nobody verified it


@pytest.mark.parametrize("process", ["powershell.exe", "chrome.exe", "Code.exe", "explorer.exe", "windowsterminal.exe"])
def test_apps_you_may_switch_to_may_not_hide_windows_even_when_genuine(process):
    flags = run(hidden(process=process, verified=1))
    assert types(flags) == ["hidden_window"]
    assert flags[0].title == "A window hidden from screen sharing opened"  # genuine, so not called an impostor


def test_impostor_that_was_already_open_when_monitoring_began():
    event = (1, "window_capture_excluded",
             {"process_name": "chrome.exe", "pid": 7, "window_id": 9, "already_open": 1, "verified": 0})
    flags = run(event)
    assert flags[0].title == "An app calling itself chrome.exe had a window hidden from screen sharing when monitoring began"


def test_impostor_window_followed_by_a_paste_is_still_one_flag():
    flags = run(hidden(10, process="chrome.exe", verified=0), paste(20, 900))
    assert types(flags) == ["hidden_window"]
    assert flags[0].title == "An app calling itself chrome.exe opened a window hidden from screen sharing, followed by a large paste"


def test_the_shipped_config_only_lets_video_call_apps_hide_windows():
    shipped = rules.RuleConfig.load(Path(rules.__file__).with_name("rules_config.json"))
    assert shipped.allowed_to_hide == {"zoom.exe", "teams.exe", "ms-teams.exe"}


def test_several_windows_of_one_process_make_one_flag():
    flags = run(hidden(10, window=1), hidden(11, window=2), hidden(12, window=3))
    assert len(flags) == 1
    assert "3 such windows" in flags[0].explanation
    assert len(flags[0].event_ids) == 3


def test_two_different_processes_make_two_flags():
    assert len(run(hidden(10, pid=1), hidden(11, process="other.exe", pid=2))) == 2


@pytest.mark.parametrize("chars, attached", [(299, False), (300, True), (1240, True)])
def test_paste_threshold_after_hidden_window(chars, attached):
    flags = run(hidden(10), paste(20, chars))
    assert types(flags) == ["hidden_window"]
    assert ("followed by a large paste" in flags[0].title) is attached


def test_paste_after_the_60_second_window_is_not_attached():
    flags = run(hidden(10), paste(10 + 61, 400))  # too late to attach, too small to flag on its own
    assert types(flags) == ["hidden_window"]
    assert "paste" not in flags[0].explanation

    flags = run(hidden(10), paste(10 + 60, 400))  # exactly 60 s still counts
    assert "followed by a large paste" in flags[0].title


def test_big_paste_long_after_hidden_window_gets_its_own_flag():
    flags = run(hidden(10), paste(300, 800))
    assert sorted(types(flags)) == ["hidden_window", "large_paste"]


def test_two_pastes_after_hidden_window_are_both_listed():
    flags = run(hidden(10), paste(20, 400), paste(40, 900, process="notepad.exe"))
    assert types(flags) == ["hidden_window"]
    assert flags[0].title.endswith("followed by large pastes")
    assert "2 large pastes" in flags[0].explanation
    assert "400 characters into Code.exe" in flags[0].explanation
    assert "900 characters into notepad.exe" in flags[0].explanation


def test_paste_before_the_hidden_window_is_not_attached():
    flags = run(paste(5, 700), hidden(10))
    assert sorted(types(flags)) == ["hidden_window", "large_paste"]


# --- Large pastes -------------------------------------------------------------

@pytest.mark.parametrize("chars, flagged", [(499, False), (500, True), (5000, True)])
def test_large_paste_threshold(chars, flagged):
    assert (types(run(paste(10, chars))) == ["large_paste"]) is flagged


def test_risk_levels_follow_the_plan():
    assert rules.risk_level(run()) == "clean"
    assert rules.risk_level(run(paste(10, 600))) == "low"                              # 1 suspicious
    assert rules.risk_level(run(paste(10, 600), paste(20, 700))) == "medium"           # 2 suspicious
    assert rules.risk_level(run(hidden())) == "high"                                   # any high
    assert rules.risk_level(run((5, "foreground_changed", {"process_name": "Slack.exe"}))) == "clean"  # info never counts


# --- Known apps ---------------------------------------------------------------

def test_known_app_matches_case_insensitively_and_dedupes_by_tool():
    flags = run((5, "process_seen", {"process_name": "CLUELY.EXE", "pid": 1}),
                (9, "process_seen", {"process_name": "cluely.exe", "pid": 2}))
    assert types(flags) == ["known_app"]
    assert len(flags[0].event_ids) == 2
    assert flags[0].occurred_at == at(5)


def test_unknown_process_is_not_flagged():
    assert run((5, "process_seen", {"process_name": "Code.exe", "pid": 1})) == []


# --- App switches -------------------------------------------------------------

def test_switch_to_allowed_app_is_silent_and_to_other_app_is_info():
    assert run((5, "foreground_changed", {"process_name": "Code.exe"})) == []
    flags = run((5, "foreground_changed", {"process_name": "Slack.exe"}))
    assert types(flags) == ["foreground_change"]
    assert flags[0].severity == "info"
    assert "Slack.exe" in flags[0].explanation


# --- Monitoring stopped -------------------------------------------------------

def beats(start, end):
    return [(t, "heartbeat", {}) for t in range(start, end + 1, 5)]


def test_no_gap_flag_while_heartbeats_keep_coming():
    assert run(*beats(0, 60), now=at(64), steady=False) == []


@pytest.mark.parametrize("silence, flagged", [(14, False), (15, True), (40, True)])
def test_trailing_gap_threshold_while_live(silence, flagged):
    flags = run(*beats(0, 30), now=at(30 + silence), steady=False)
    assert (types(flags) == ["monitoring_stopped"]) is flagged


def test_gap_in_the_middle_is_flagged_even_after_monitoring_resumes():
    flags = run(*beats(0, 20), *beats(50, 70), now=at(72), steady=False)
    assert types(flags) == ["monitoring_stopped"]
    assert "30 seconds" in flags[0].explanation
    assert "then it resumed" in flags[0].explanation


def test_gap_to_the_end_of_an_ended_session_is_flagged_but_not_after_a_clean_end():
    stopped = run(*beats(0, 30), ended_at=at(80), now=at(500), steady=False)
    assert types(stopped) == ["monitoring_stopped"]
    assert "50 seconds" in stopped[0].explanation  # measured to the end of the session, not to `now`
    assert "when the session ended" in stopped[0].explanation

    clean_end = run(*beats(0, 30), ended_at=at(33), now=at(500), steady=False)
    assert clean_end == []


def test_explanation_says_when_the_agent_reported_shutting_down():
    flags = run(*beats(0, 30), (31, "agent_stopped", {"reason": "user_closed"}), now=at(60), steady=False)
    assert "reported shutting down" in flags[0].explanation
    assert "closed it" in flags[0].explanation


def test_no_events_means_no_flags():
    assert run(now=at(1000)) == []


# --- Properties the server relies on ------------------------------------------

def test_evaluation_is_deterministic_and_keys_are_stable_as_events_arrive():
    first = run(hidden(10), paste(20, 600), (30, "heartbeat", {}))
    again = run(hidden(10), paste(20, 600), (30, "heartbeat", {}))
    assert first == again

    later = run(hidden(10), paste(20, 600), (30, "heartbeat", {}), paste(500, 700), (510, "heartbeat", {}))
    assert {f.key for f in first} <= {f.key for f in later}  # existing flags keep their identity


def test_flags_are_sorted_oldest_first():
    flags = run(paste(50, 700), hidden(10, pid=1), (30, "process_seen", {"process_name": "cluely.exe", "pid": 3}))
    assert [f.occurred_at for f in flags] == sorted(f.occurred_at for f in flags)


def test_thresholds_come_from_the_config():
    strict = replace(CONFIG, large_paste_chars=100)
    assert types(run(paste(10, 150), config=strict)) == ["large_paste"]
    assert run(paste(10, 150)) == []


def test_every_fixture_loads():
    for name in ("honest_session", "demo_session", "agent_killed", "known_app"):
        events, now, _ = load_fixture(name)
        assert events and now
    assert "code.exe" in ALLOWED
