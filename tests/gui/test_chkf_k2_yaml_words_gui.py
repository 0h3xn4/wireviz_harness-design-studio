# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R175 batch K2: the R174 check pass findings CHKF-04 and CHKF-05 (R-CHKF-04, R-CHKF-05).

CHKF-04: after *Not now*, any save stored `false` for a relay contact `NO`, and Check then said
"write 'false'". Now a save writes each such word as the file wrote it, in quotes, where the
harness still has the value read, and the message for a `false` that is already in a file says
which names it may have been. CHKF-05: *Quote them* failed with a bare "X2:8 not found" when a
connection used the pin as read (010 is 8); now it says why. EXAMPLE data only."""

from __future__ import annotations

from pathlib import Path

import pytest

from hds.gui import file_commands
from hds.gui.main_window import MainWindow
from hds.yaml_words import harness_words, quote_conflicts

RELAY = """\
connectors:
  X1:
    pinlabels: [COM, NO, NC, 1.10, B]
    mpn: 0123
  X2:
    pins: [1, 2, 3, 4, 5]
cables:
  W1:
    wirecount: 5
connections:
  - - X1: [1, 2, 3, 4, 5]
    - W1: [1, 2, 3, 4, 5]
    - X2: [1, 2, 3, 4, 5]
"""

# the file works as read: 010 is the pin 8, and the connection names the pin 8
READ_PIN = """\
connectors:
  X1:
    pins: [1, 2, 3]
  X2:
    pins: [01, 02, 010]
cables:
  W1:
    wirecount: 3
connections:
  - - X1: [1, 2, 3]
    - W1: [1, 2, 3]
    - X2: [1, 2, 8]
"""


def _not_now(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(file_commands, "ask_quote_words", lambda *_args: False)


@pytest.fixture
def relay(tmp_path: Path) -> Path:
    path = tmp_path / "relay.yml"
    path.write_text(RELAY, encoding="utf-8")
    return path


# ---- CHKF-04 ---------------------------------------------------------------------------------
def test_a_save_after_not_now_writes_the_words_as_the_file_wrote_them(
    window: MainWindow, relay: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _not_now(monkeypatch)
    window.open_file(relay)
    assert len(window.store.yaml_words) == 3
    window.store.apply("Signal", lambda d: d.set_signal("X2", "5", "SPARE"))  # another edit
    window.store.save()
    text = relay.read_text(encoding="utf-8")
    assert "pinlabels: [COM, 'NO', NC, '1.10', B]" in text
    assert "mpn: '0123'" in text
    assert "false" not in text and "1.1," not in text
    assert window.store.yaml_words == ()
    assert relay.with_name("relay.yml.bak").read_text(encoding="utf-8") == RELAY


def test_a_value_changed_since_is_saved_as_it_is_now(
    window: MainWindow, relay: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _not_now(monkeypatch)
    window.open_file(relay)
    window.store.apply("Signal", lambda d: d.set_signal("X1", "2", "NO_CONTACT"))
    window.store.save()
    text = relay.read_text(encoding="utf-8")
    assert "pinlabels: [COM, NO_CONTACT, NC, '1.10', B]" in text


def test_save_as_keeps_the_words_too(
    window: MainWindow, relay: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _not_now(monkeypatch)
    window.open_file(relay)
    other = relay.with_name("relay2.yml")
    window.store.save(other)
    assert "pinlabels: [COM, 'NO', NC, '1.10', B]" in other.read_text(encoding="utf-8")


def test_a_false_in_the_file_names_the_words_it_may_have_been() -> None:
    text = RELAY.replace("[COM, NO, NC, 1.10, B]", "[COM, false, NC, D, B]")
    (word,) = [w for w in harness_words(text, "relay.yml") if w.place == "X1 pinlabels"]
    assert word.message == (
        "X1 pinlabels: false is read as false; if a name was meant, the file may once have said "
        "NO, OFF or N (an earlier copy may be in relay.yml.bak): write that name in quotes, or "
        "'false' (in quotes)"
    )


# ---- CHKF-05 ---------------------------------------------------------------------------------
def test_quote_conflicts_names_the_connection_that_uses_the_read_pin() -> None:
    words = harness_words(READ_PIN, "R1.yml")
    assert quote_conflicts(READ_PIN, words) == (
        "X2 pins: 010 would become 10, but connections[0] names the pin 8 of X2 (what 010 is "
        "read as); change that pin of the connection first",
    )
    fine = READ_PIN.replace("X2: [1, 2, 8]", "X2: [01, 02, 010]")
    assert quote_conflicts(fine, harness_words(fine)) == ()
    ranged = READ_PIN.replace("X2: [1, 2, 8]", "X2: [6-8]")
    assert len(quote_conflicts(ranged, harness_words(ranged))) == 1


def test_quote_them_says_why_and_changes_nothing(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "R1.yml"
    path.write_text(READ_PIN, encoding="utf-8")
    errors: list[str] = []
    monkeypatch.setattr(file_commands, "ask_quote_words", lambda *_args: True)
    monkeypatch.setattr(window, "show_error", lambda text, *_a, **_k: errors.append(str(text)))
    window.open_file(path)
    assert path.read_text(encoding="utf-8") == READ_PIN
    assert len(errors) == 1
    assert "connections[0] names the pin 8 of X2" in errors[0]
    assert "not found" not in errors[0]
    assert "Nothing was changed" in errors[0]
