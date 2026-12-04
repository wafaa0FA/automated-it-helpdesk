"""Runbook catalogue with approval gates.

Each step has a kind:
- "info":     read-only guidance the requester or operator can follow; no approval needed.
- "approval": a change to an account or service; an approver other than the requester must approve it first.
- "human":    physical or judgment work; a person records completion.

This module never touches a real system. Completing a step records that an operator says they did it.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    key: str
    kind: str        # info | approval | human
    text: str


RUNBOOKS: dict[str, list[Step]] = {
    "unlock_account": [
        Step("verify_identity", "human", "Confirm the requester's identity through the agreed callback number, not a reply to the ticket."),
        Step("check_lockout", "info", "Check the directory for the lockout source (recent failed sign-ins from one device or many)."),
        Step("unlock", "approval", "Unlock the account in the directory."),
        Step("tell_user", "info", "Ask the requester to sign in and confirm; mention that a lockout is logged."),
    ],
    "reset_password": [
        Step("verify_identity", "human", "Confirm the requester's identity through the agreed callback number."),
        Step("reset", "approval", "Issue a temporary password that must change at next sign-in. Send it through the approved channel only."),
        Step("tell_user", "info", "Remind the requester not to share the temporary password and to change it at once."),
    ],
    "vpn_checks": [
        Step("client_version", "info", "Check the VPN client version against the approved list."),
        Step("network_path", "info", "Check whether the home network blocks the VPN port; try the mobile hotspot to compare."),
        Step("reinstall", "approval", "Reinstall the VPN client from the software catalogue on the requester's device."),
    ],
    "printer_checks": [
        Step("queue", "info", "Clear the print queue on the requester's device and resubmit a one-page test."),
        Step("driver", "info", "Check the printer's status page and that the requester is on the correct floor's printer."),
        Step("hardware", "human", "If the printer shows an error light, a person checks paper, toner and jams on site."),
    ],
    "email_checks": [
        Step("status", "info", "Check the mail service status page for an incident."),
        Step("profile", "info", "Ask the requester to confirm the mail profile and password prompt behaviour."),
        Step("rebuild_profile", "approval", "Recreate the mail profile for the requester's device."),
    ],
    "network_checks": [
        Step("local", "info", "Ask whether other people at the same desk or floor are affected."),
        Step("device", "info", "Record the output of the network status command and the IP settings."),
        Step("switch", "human", "If a whole floor is affected, a network engineer checks the switch on site."),
    ],
    "software_request": [
        Step("catalogue", "info", "Check whether the software is in the approved catalogue; if so, point the requester to it."),
        Step("licence", "human", "A licence owner approves any purchase or licence above the approved list."),
        Step("install", "approval", "Install the approved software on the requester's device."),
    ],
    "disk_checks": [
        Step("usage", "info", "Ask the requester to list the largest folders and remove or move personal files."),
        Step("cleanup", "approval", "Clear temporary and cache folders on the requester's device."),
        Step("hardware", "human", "If storage keeps filling, a technician reviews the device for hardware faults."),
    ],
}


def steps_for(runbook: str | None) -> list[Step]:
    if runbook is None:
        return []
    return list(RUNBOOKS[runbook])


def find_step(runbook: str, key: str) -> Step:
    for s in RUNBOOKS[runbook]:
        if s.key == key:
            return s
    raise KeyError(key)
