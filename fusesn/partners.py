"""The partner feed: which code belongs to which hotkey.

GET /api/partners -> {"v":1,"netuid":47,"message":"Fuse partner {code}",
                      "partners":[{"code":"AB12CD34","hotkey":"5F...","sig":"0x...","at":1798450000000}]}
An entry counts only if `sig` is the hotkey's signature over the text "Fuse partner <CODE>".
A hotkey may hold several codes. If a code is listed more than once, the earliest valid entry wins.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Callable

CODE_RE = re.compile(r"^[A-Z2-9]{8}$")


@dataclass
class PartnerList:
    by_code: dict[str, str] = field(default_factory=dict)     # code -> hotkey (signature verified)
    rejected: list[dict] = field(default_factory=list)        # {"code", "hotkey", "why"}
    notes: list[str] = field(default_factory=list)


def parse_partners(body: str, verify: Callable[[str, str, str], bool], message: str = "Fuse partner {code}",
                   netuid: int = 47) -> PartnerList:
    out = PartnerList()
    d = json.loads(body)
    if d.get("netuid") not in (None, netuid):
        out.notes.append(f"partner feed is for netuid {d.get('netuid')}, expected {netuid}")
    if d.get("message") not in (None, message):
        out.notes.append(f"partner feed names the message {d.get('message')!r}; this validator checks {message!r}")
    good: list[tuple[int, str, str]] = []
    for e in d.get("partners") or []:
        try:
            code, hotkey, sig, at = str(e["code"]), str(e["hotkey"]), str(e["sig"]), int(e.get("at") or 0)
        except (KeyError, TypeError, ValueError):
            out.rejected.append({"code": str(e.get("code", "")) if isinstance(e, dict) else "", "hotkey": "", "why": "malformed entry"})
            continue
        if not CODE_RE.match(code):
            out.rejected.append({"code": code, "hotkey": hotkey, "why": "code is not 8 characters from A-Z and 2-9"})
        elif not verify(hotkey, message.format(code=code), sig):
            out.rejected.append({"code": code, "hotkey": hotkey, "why": "signature does not verify"})
        else:
            good.append((at, hotkey, code))
    for at, hotkey, code in sorted(good):   # earliest first; a tie goes to the lower hotkey text
        if code in out.by_code:
            if out.by_code[code] != hotkey:
                out.rejected.append({"code": code, "hotkey": hotkey, "why": "code already held by an earlier entry"})
            continue
        out.by_code[code] = hotkey
    return out
