# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The offline audit on Windows 10/11 (64-bit).

The same audit as tools/offline_audit.py: each hds step (`hds export`, `hds drc`, `hds plan`, the
Workbench under QT_QPA_PLATFORM=offscreen) runs in its own Python process with an audit hook
(`sys.addaudithook`) that records and blocks every socket, name look-up, URL, browser start,
`os.startfile` and every program except Graphviz `dot.exe` and the exact version probe
`cmd /c "ver"` of the standard library (tools/offline_audit_allow.json), plus the static scan of
src/hds and src/wireviz, the canaries (APPDATA, LOCALAPPDATA, TEMP and HKCU\\Software are
scanned) and the list of the DLLs loaded in each step. There is no network namespace on Windows.

`--windows-evidence` (run as an administrator, as on a GitHub runner) adds the evidence of
Windows itself:
- Windows Defender Firewall: block rules (inbound and outbound) for the audited programs (the
  Python of the run or the installed harness-design-studio.exe, and Graphviz dot.exe). A firewall
  profile that is off is switched on for the run.
- The audit policy: "Filtering Platform Connection", "Filtering Platform Packet Drop",
  "Process Creation" (with the command line) and "Process Termination" are switched on for the
  run.
- The Security event log of the run: the Windows Filtering Platform events 5156 (connection
  allowed), 5157 (connection blocked) and 5152 (packet dropped) of the audited programs, and the
  process events 4688 (started) and 4689 (ended) of the programs that the steps started.
A blocked or dropped connection of an audited program, or an allowed one to an address that is
not loopback, is a network attempt. A program that a step started and that is not allowed is a
finding. Windows reuses process IDs, so a started program is tied to its parent by PID and time:
to the process that held the creator PID at that moment (from its 4688 event until its 4689
event, or until Windows gave the PID to another program). A program that a runner program starts
under a PID that an ended step once had is listed as "reused" in the JSON report, not as a
finding. Each part that cannot be collected is named in the report with the reason; it does not
change the exit code. After the run the rules are removed and the settings are put back.

Exit code: 0 clean, 1 a network attempt or a finding, 2 the audit is incomplete.

Usage: python tools/offline_audit_windows.py [--json] [--gui-seconds S] [--require-gui]
                                             [--windows-evidence] [--out FILE.json]
                                             [--installed PROGRAM]
"""

from __future__ import annotations

import csv
import io
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from offline_audit import Evidence, load_allow, main, network_verdict

RULE_GROUP = "hds-offline-audit"
# The audit policy subcategories by GUID (their names are translated on a Windows in another
# language)
SUBCATEGORIES = {
    "Filtering Platform Connection": "{0CCE9226-69AE-11D9-BED3-505054503030}",
    "Filtering Platform Packet Drop": "{0CCE9225-69AE-11D9-BED3-505054503030}",
    "Process Creation": "{0CCE922B-69AE-11D9-BED3-505054503030}",
    "Process Termination": "{0CCE922C-69AE-11D9-BED3-505054503030}",
}
EVENT_IDS = (5156, 5157, 5152, 4688, 4689)
STARTED, ENDED = 4688, 4689
PROCESS_PART = "process events (4688, 4689)"
NETWORK_EVENTS = {5156: "allowed", 5157: "blocked", 5152: "dropped"}
CMDLINE_KEY = "HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Policies\\System\\Audit"
# Programs that Windows itself starts for a console program
SYSTEM_CHILDREN = ("conhost.exe",)

Runner = Callable[[str], tuple[int, str, str]]


def powershell(script: str) -> tuple[int, str, str]:
    """Run a PowerShell script: (exit code, output, error output)."""
    done = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-Command", script],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
        check=False,
    )  # fmt: skip
    return done.returncode, done.stdout, done.stderr


def _q(text: str) -> str:
    """A PowerShell string in single quotes."""
    return "'" + text.replace("'", "''") + "'"


def firewall_script(programs: list[str]) -> str:
    """Switch on each firewall profile that is off, and add a block rule (in and out) for each
    program. Prints the profiles that were off (to switch them off again)."""
    lines = [
        "$ErrorActionPreference = 'Stop'",
        "$off = @(Get-NetFirewallProfile | Where-Object { -not $_.Enabled } | "
        "ForEach-Object { $_.Name })",
        "if ($off.Count) { Set-NetFirewallProfile -Name $off -Enabled True }",
    ]
    for prog in programs:
        for direction in ("Outbound", "Inbound"):
            lines.append(
                f"New-NetFirewallRule -DisplayName {_q(f'{RULE_GROUP} {direction}')} "
                f"-Group {_q(RULE_GROUP)} -Direction {direction} -Action Block "
                f"-Program {_q(prog)} -Profile Any -Enabled True | Out-Null"
            )
    lines.append(
        "$rules = @(Get-NetFirewallRule -Group " + _q(RULE_GROUP) + " | ForEach-Object { "
        "$p = ($_ | Get-NetFirewallApplicationFilter).Program; "
        '"$($_.Direction) $($_.Action) $p" })'
    )
    lines.append("ConvertTo-Json -Compress -InputObject @{ off = $off; rules = $rules }")
    return "\n".join(lines)


def firewall_undo_script(profiles_off: list[str]) -> str:
    lines = [f"Remove-NetFirewallRule -Group {_q(RULE_GROUP)} -ErrorAction SilentlyContinue"]
    if profiles_off:
        names = ", ".join(_q(p) for p in profiles_off)
        lines.append(f"Set-NetFirewallProfile -Name {names} -Enabled False")
    return "\n".join(lines)


def parse_auditpol(text: str) -> dict[str, str]:
    """`auditpol /get /subcategory:... /r` (CSV) -> {subcategory GUID: inclusion setting}."""
    rows = list(csv.DictReader(io.StringIO(text.strip())))
    return {
        r.get("Subcategory GUID", "").upper(): r.get("Inclusion Setting", "")
        for r in rows
        if r.get("Subcategory GUID")
    }


def auditpol_set(guid: str, setting: str) -> str:
    """The auditpol line that sets a subcategory to an inclusion setting ("No Auditing",
    "Success", "Failure", "Success and Failure")."""
    success = "enable" if "Success" in setting else "disable"
    failure = "enable" if "Failure" in setting else "disable"
    return f"auditpol /set /subcategory:'{guid}' /success:{success} /failure:{failure}"


def audit_policy_script() -> str:
    guids = ",".join(SUBCATEGORIES.values())
    return "\n".join(
        [
            "$ErrorActionPreference = 'Stop'",
            f"$before = (auditpol /get /subcategory:'{guids}' /r) -join \"`n\"",
            'if ($LASTEXITCODE) { throw "auditpol /get: $before" }',
            *(
                auditpol_set(g, "Success and Failure")
                + " | Out-Null; if ($LASTEXITCODE) { throw 'auditpol /set' }"
                for g in SUBCATEGORIES.values()
            ),
            f"if (-not (Test-Path {_q(CMDLINE_KEY)})) {{ New-Item -Path {_q(CMDLINE_KEY)} -Force "
            "| Out-Null }",
            f"$cmd = (Get-ItemProperty -Path {_q(CMDLINE_KEY)} -ErrorAction SilentlyContinue)"
            ".ProcessCreationIncludeCmdLine_Enabled",
            f"Set-ItemProperty -Path {_q(CMDLINE_KEY)} -Name ProcessCreationIncludeCmdLine_Enabled "
            "-Value 1 -Type DWord",
            "ConvertTo-Json -Compress -InputObject @{ before = $before; cmdline = $cmd }",
        ]
    )


def audit_policy_undo_script(before: dict[str, str], cmdline: Any) -> str:
    lines = [auditpol_set(g, s) for g, s in before.items() if s]
    if cmdline is None:
        lines.append(
            f"Remove-ItemProperty -Path {_q(CMDLINE_KEY)} -Name "
            "ProcessCreationIncludeCmdLine_Enabled -ErrorAction SilentlyContinue"
        )
    else:
        lines.append(
            f"Set-ItemProperty -Path {_q(CMDLINE_KEY)} -Name ProcessCreationIncludeCmdLine_Enabled "
            f"-Value {int(cmdline)} -Type DWord"
        )
    return "\n".join(lines)


def events_script(start: float, end: float) -> str:
    """The Security events EVENT_IDS between two times, as a JSON list of flat objects."""

    def iso(t: float) -> str:
        return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    ids = ",".join(str(i) for i in EVENT_IDS)
    return "\n".join(
        [
            f"$start = [DateTime]::Parse('{iso(start)}').ToLocalTime()",
            f"$end = [DateTime]::Parse('{iso(end)}').ToLocalTime()",
            "$ev = @(Get-WinEvent -FilterHashtable @{LogName='Security'; "
            f"Id={ids}; StartTime=$start; EndTime=$end}} -ErrorAction SilentlyContinue)",
            "$out = foreach ($e in $ev) { $d = [ordered]@{ Id = $e.Id; Record = $e.RecordId; "
            "Time = $e.TimeCreated.ToUniversalTime().ToString('o') }; "
            "foreach ($x in ([xml]$e.ToXml()).Event.EventData.Data) { $d[$x.Name] = $x.'#text' }; "
            "[pscustomobject]$d }",
            "ConvertTo-Json -InputObject @($out) -Depth 3 -Compress",
        ]
    )


def _tail(path: str) -> str:
    """A Windows path without its drive, in lower case: the event log names a program as
    \\device\\harddiskvolumeN\\folder\\program.exe."""
    p = path.replace("/", "\\").lower()
    return p.split(":", 1)[1] if len(p) > 1 and p[1] == ":" else p


def _name(path: str) -> str:
    return path.replace("/", "\\").rsplit("\\", 1)[-1].lower()


def _pid(value: Any) -> int | None:
    try:
        text = str(value)
        return int(text, 16) if text.lower().startswith("0x") else int(text)
    except (TypeError, ValueError):
        return None


def _event_order(e: dict[str, Any]) -> tuple[datetime, int]:
    """The place of an event in the log: its time, then its record number (two events can
    carry the same time). An event without a time keeps its place in the list (stable sort)."""
    try:
        when = datetime.fromisoformat(str(e["Time"]).replace("Z", "+00:00"))
        when = when if when.tzinfo else when.replace(tzinfo=UTC)
    except (KeyError, ValueError):
        when = datetime.min.replace(tzinfo=UTC)
    return when, _pid(e.get("Record")) or 0


def _process_tree(
    events: list[dict[str, Any]],
    ours: Callable[[object], bool],
    audit_pid: int,
    allowed: list[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int, list[str]]:
    """The programs that the steps started, by PID and time: (processes, reused, steps,
    findings).

    The events are read in the order of the log. A 4688 event belongs to the steps when the
    process that holds its creator PID at that moment is the audit (and the new program is an
    audited one) or a process of the steps. A PID is held from its 4688 event until its 4689
    event, or until a later 4688 event gives the PID to another program. A 4688 event whose
    creator PID was held by a process of the steps that has ended is a reused PID: it goes into
    `reused`, not into the findings. One pass over the events: no loop on a reused PID."""
    ok_names = {f"{n.lower()}.exe" for n in allowed} | {"cmd.exe", *SYSTEM_CHILDREN}
    live: dict[int, dict[str, Any]] = {}  # PID -> process of the steps that holds it now
    gone: dict[int, dict[str, Any]] = {}  # PID -> process of the steps that held it last
    processes: list[dict[str, Any]] = []
    reused: list[dict[str, Any]] = []
    findings: list[str] = []
    steps = 0
    for e in sorted(events, key=_event_order):
        kind = int(e.get("Id", 0))
        if kind == ENDED:
            pid = _pid(e.get("ProcessId"))
            if pid is not None and pid in live:
                gone[pid] = {**live.pop(pid), "ended": e.get("Time")}
            continue
        if kind != STARTED:
            continue
        creator, new = _pid(e.get("ProcessId")), _pid(e.get("NewProcessId"))
        name = str(e.get("NewProcessName", ""))
        if new is not None and new in live:  # the PID went to another program: the last ended
            gone[new] = {**live.pop(new), "ended": f"before {e.get('Time')}"}
        if creator == audit_pid and ours(name):
            depth = 0
            steps += 1
        elif creator is not None and creator in live:
            depth = live[creator]["depth"] + 1
        else:
            if creator is not None and creator in gone:
                was = gone[creator]
                reused.append({"pid": creator, "was": was["program"], "ended": was["ended"],
                               "program": name, "command_line": e.get("CommandLine", ""),
                               "time": e.get("Time")})  # fmt: skip
            continue
        item = {"program": name, "command_line": e.get("CommandLine", ""),
                "parent": e.get("ParentProcessName", ""), "depth": depth,
                "time": e.get("Time")}  # fmt: skip
        processes.append(item)
        if depth > 0 and _name(name) not in ok_names and not ours(name):
            findings.append(f"Windows event 4688: a step started {name} ({e.get('CommandLine')})")
        if new is not None:
            live[new] = item
    return processes, reused, steps, findings


def judge_events(
    events: list[dict[str, Any]], programs: list[str], audit_pid: int, allowed: list[str]
) -> dict[str, Any]:
    """The events of the run that concern the audited programs: their connections (5156, 5157,
    5152) and the programs that the steps started (4688, 4689), with the findings."""
    tails = [_tail(p) for p in programs]

    def ours(app: object) -> bool:
        return any(str(app or "").lower().endswith(t) for t in tails)

    network: list[str] = []
    findings: list[str] = []
    connections = []
    for e in events:
        kind = NETWORK_EVENTS.get(int(e.get("Id", 0)))
        if kind is None or not ours(e.get("Application")):
            continue
        dest, port = str(e.get("DestAddress", "")), _pid(e.get("DestPort"))
        direction = {"%%14592": "in", "%%14593": "out"}.get(str(e.get("Direction")), "?")
        family = "AF_INET6" if ":" in dest else "AF_INET"
        local = network_verdict("connect", family, dest, port) == "local"
        pid = _pid(e.get("ProcessID", e.get("ProcessId")))
        item = {"event": int(e["Id"]), "result": kind, "direction": direction,
                "program": e.get("Application"), "pid": pid,
                "source": f"{e.get('SourceAddress')}:{e.get('SourcePort')}",
                "destination": f"{dest}:{port}", "time": e.get("Time")}  # fmt: skip
        connections.append(item)
        if kind != "allowed" or not local:
            network.append(
                f"Windows event {e['Id']} ({kind}, {direction}): {_name(str(item['program']))} "
                f"{item['source']} -> {item['destination']}"
            )
    processes, reused, steps, findings_4688 = _process_tree(events, ours, audit_pid, allowed)
    findings += findings_4688
    return {"connections": connections, "processes": processes, "steps": steps,
            "reused": reused, "network_findings": network, "findings": findings}  # fmt: skip


class WindowsEvidence(Evidence):
    """Firewall rules and audit policy around the steps, and the event log of the run."""

    def __init__(self, run: Runner = powershell, allowed: list[str] | None = None) -> None:
        self.run = run
        self.allowed = load_allow() if allowed is None else allowed
        self.parts: dict[str, dict[str, Any]] = {}
        self.programs: list[str] = []
        self.start_time = 0.0
        self.profiles_off: list[str] = []
        self.policy_before: dict[str, str] | None = None
        self.cmdline_before: Any = None

    def _json(self, script: str) -> tuple[Any, str]:
        code, out, err = self.run(script)
        if code != 0:
            return None, (err or out).strip()[-600:] or f"exit code {code}"
        text = out.strip()
        try:
            return json.loads(text or "null"), ""
        except ValueError as exc:
            # a program can print lines before the JSON: the JSON is the last line
            last = text.splitlines()[-1] if text else ""
            try:
                return json.loads(last), ""
            except ValueError:
                return None, f"the output is not JSON ({exc}): {text[-300:]}"

    def start(self, programs: list[str]) -> None:
        self.programs = programs
        self.start_time = time.time() - 2
        if sys.platform != "win32" and self.run is powershell:
            for part in ("firewall", "audit policy"):
                self.parts[part] = {"status": f"not collected: not Windows ({sys.platform})"}
            return
        data, error = self._json(firewall_script(programs))
        if error:
            self.parts["firewall"] = {"status": f"not collected: {error}"}
        else:
            self.profiles_off = list(data.get("off") or [])
            rules = list(data.get("rules") or [])
            want = 2 * len(programs)
            status = (f"block rules active ({len(rules)} of {want}, inbound and outbound)"
                      if len(rules) >= want else
                      f"not collected: {len(rules)} of {want} block rules are active")  # fmt: skip
            if self.profiles_off:
                status += f"; profiles switched on for the run: {', '.join(self.profiles_off)}"
            self.parts["firewall"] = {"status": status, "details": rules}
        data, error = self._json(audit_policy_script())
        if error:
            self.parts["audit policy"] = {"status": f"not collected: {error}"}
        else:
            self.policy_before = parse_auditpol(str(data.get("before") or ""))
            self.cmdline_before = data.get("cmdline")
            self.parts["audit policy"] = {
                "status": "on for the run: " + ", ".join(SUBCATEGORIES)
                + " (with the command line)",
                "details": [f"before: {k} {v}" for k, v in self.policy_before.items()],
            }  # fmt: skip

    def stop(self) -> dict[str, Any]:
        end = time.time() + 1
        result: dict[str, Any] = {"programs": self.programs, "findings": [],
                                  "network_findings": []}  # fmt: skip
        if "on for the run" in self.parts.get("audit policy", {}).get("status", ""):
            if self.run is powershell:
                time.sleep(2)  # the event log writes the last events a moment later
            data, error = self._json(events_script(self.start_time, end))
            if error:
                for part in ("network events (5156, 5157, 5152)", PROCESS_PART):
                    self.parts[part] = {"status": f"not collected: {error}"}
            else:
                events = [e for e in (data or []) if isinstance(e, dict)]
                judged = judge_events(events, self.programs, os.getpid(), self.allowed)
                n_net = sum(1 for e in events if int(e.get("Id", 0)) in NETWORK_EVENTS)
                self.parts["network events (5156, 5157, 5152)"] = {
                    "status": f"{len(judged['connections'])} events of the audited programs "
                    f"({n_net} network events of all programs in the run)",
                    "details": [f"{c['event']} {c['result']} {c['direction']} {c['program']} "
                                f"{c['source']} -> {c['destination']}"
                                for c in judged["connections"]],
                }  # fmt: skip
                n_proc = sum(1 for e in events if int(e.get("Id", 0)) == STARTED)
                n_end = sum(1 for e in events if int(e.get("Id", 0)) == ENDED)
                status = (f"{len(judged['processes'])} processes of the {judged['steps']} steps "
                          f"({n_proc} process starts and {n_end} ends of all programs in the "
                          "run)")  # fmt: skip
                if judged["reused"]:
                    status += (f"; {len(judged['reused'])} programs started under a reused PID "
                               "of an ended step, not counted")  # fmt: skip
                if n_proc and not n_end:
                    status += ("; no process-end event (4689): a process counts as ended when "
                               "Windows gives its PID to another program")  # fmt: skip
                if n_proc == 0:
                    status = "not collected: no process-creation event in the run"
                self.parts[PROCESS_PART] = {
                    "status": status,
                    "details": [f"{'  ' * p['depth']}{p['program']}: {p['command_line']}"
                                for p in judged["processes"]]
                    + [f"PID reused: {r['pid']} ({_name(str(r['was']))}, ended {r['ended']}) "
                       f"started {r['program']} at {r['time']}" for r in judged["reused"]],
                }  # fmt: skip
                result["events"] = {"connections": judged["connections"],
                                    "processes": judged["processes"],
                                    "reused": judged["reused"]}  # fmt: skip
                result["findings"] = judged["findings"]
                result["network_findings"] = judged["network_findings"]
        else:
            for part in ("network events (5156, 5157, 5152)", PROCESS_PART):
                self.parts[part] = {"status": "not collected: the audit policy is not on"}
        undo = []
        if "active" in self.parts.get("firewall", {}).get("status", ""):
            undo.append(firewall_undo_script(self.profiles_off))
        if self.policy_before is not None:
            undo.append(audit_policy_undo_script(self.policy_before, self.cmdline_before))
        if undo:
            code, out, err = self.run("\n".join(undo))
            if code != 0:
                result["findings"].append(f"the settings were not put back: {(err or out)[-300:]}")
        result["parts"] = self.parts
        return result


def run(argv: list[str] | None = None) -> int:
    if sys.platform != "win32":
        print(
            f"note: this is the Windows audit, running on {sys.platform} (same checks)",
            file=sys.stderr,
        )
    args = sys.argv[1:] if argv is None else argv
    evidence = WindowsEvidence if "--windows-evidence" in args else None
    return main(argv, windows=True, evidence=evidence)


if __name__ == "__main__":
    sys.exit(run())
