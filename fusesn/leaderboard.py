"""The public leaderboard: what each partner earned for a pay day (or would have earned, in shadow mode)."""
from __future__ import annotations

from .config import Config


def build(rec: dict, uid_of: dict[str, int], cfg: Config, alerts: list[dict] | None = None) -> dict:
    res = rec["result"]
    by_hotkey: dict[str, dict] = {}
    for code, ln in res["codes"].items():
        hk = ln.get("hotkey") or ""
        row = by_hotkey.setdefault(hk, {"hotkey": hk, "uid": uid_of.get(hk), "codes": [], "sales": 0, "counted_usd": 0.0,
                                        "early_sales": 0, "early_usd": 0.0, "gross_usd": 0.0, "early_paid_usd": 0.0, "deducted_usd": 0.0, "carry_in_usd": 0.0, "owed_usd": 0.0,
                                        "carry_out_usd": 0.0, "alpha": 0.0})
        row["codes"].append(code)
        row["rate"] = max(row.get("rate", 0.0), ln.get("rate", cfg.RATE))
        for k in ("sales", "counted_usd", "early_sales", "early_usd", "gross_usd", "early_paid_usd", "deducted_usd", "carry_in_usd", "owed_usd", "carry_out_usd", "alpha"):
            row[k] = round(row[k] + ln.get(k, 0), 6)
    rows = sorted(by_hotkey.values(), key=lambda r: (-r["alpha"], -r["owed_usd"], r["hotkey"]))
    for r in rows:
        r["weight"] = round(r["alpha"] / cfg.MINER_SLOT_ALPHA_DAY, 8)
    notes = list(res.get("notes", [])) + list(rec["inputs"].get("partner_notes", []))
    if res["shadow"]:
        notes.insert(0, "Shadow mode: these are the amounts partners WOULD earn. Nothing is paid; all weight goes to UID 0.")
    fb = rec["inputs"].get("founder_book") or {}
    for r in rows:
        r["founder"] = r["hotkey"] in (fb.get("founders") or {})
    founders = {"active": len(fb.get("founders") or {}), "slots": rec["inputs"]["rules"].get("FOUNDER_SLOTS", 0),
                "need_alpha": fb.get("need_alpha", 0.0), "hotkeys": fb.get("founders") or {}, "lost": fb.get("lost") or {}}
    return {"v": 1, "netuid": cfg.NETUID, "founders": founders, "day": rec["day"], "shadow": res["shadow"], "computed_at": rec["computed_at"],
            "version": rec.get("version", ""), "price_usd": res["price_usd"], "scale": res["scale"], "rules": rec["inputs"]["rules"],
            "totals": res["totals"], "partners": rows, "unpaid": res["unpaid"],
            "rejected_partner_entries": rec["inputs"].get("partner_rejects", []),
            "notes": notes, "alerts": alerts or []}


def markdown(b: dict) -> str:
    t = b["totals"]
    out = [f"# Fuse partners, pay day {b['day']}" + (" (shadow)" if b["shadow"] else ""), ""]
    if b["shadow"]:
        out += ["**Shadow mode.** These are the amounts partners would earn. Nothing is paid; all weight goes to UID 0.", ""]
    out += [f"- Alpha price (7-day average): ${b['price_usd']:.6f}",
            f"- Sales that cleared and counted: {t['sales']} (${t['counted_usd']:.2f})",
            f"- Card sales paid their early share: {t.get('early_sales', 0)} (${t.get('early_usd', 0):.2f})",
            f"- Partners paid at the holding rate: {t.get('holders_paid', 0)}",
            f"- Founders: {b.get('founders', {}).get('active', 0)} of {b.get('founders', {}).get('slots', 0)} places taken"
            f" (a new founder needs {b.get('founders', {}).get('need_alpha', 0):.2f} alpha bought and kept)",
            f"- Owed to partners: ${t['owed_usd']:.2f} = {t['alpha']:.4f} alpha" + (f" after scaling by {b['scale']:.4f} (more was owed than the miner emission)" if b["scale"] < 1 else ""),
            f"- {'Would be burned' if b['shadow'] else 'Burned'}: {t['burned_alpha']:.4f} of {b['rules']['MINER_SLOT_ALPHA_DAY']:g} alpha",
            f"- Cleared sales that earned nothing: {t['unpaid_sales']} (${t['unpaid_usd']:.2f})", ""]
    if b["alerts"]:
        out += ["## Alerts", ""] + [f"- **{a['text']}**" for a in b["alerts"]] + [""]
    out += ["| # | Hotkey | UID | Codes | Sales | Counted $ | Rate | Owed $ | Deducted $ | Carried $ | Alpha | Weight |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(b["partners"], 1):
        hk = r["hotkey"] or "(no valid partner)"
        out.append(f"| {i} | {hk} | {'' if r['uid'] is None else r['uid']} | {' '.join(r['codes'])} | {r['sales']} | "
                   f"{r['counted_usd']:.2f} | {r.get('rate', 0):.2f} | {r['owed_usd']:.2f} | {r['deducted_usd']:.2f} | {r['carry_out_usd']:.2f} | "
                   f"{r['alpha']:.4f} | {r['weight']:.6f} |")
    if not b["partners"]:
        out.append("| | no partner earned today | | | | | | | | | | |")
    if b["notes"]:
        out += ["", "## Notes", ""] + [f"- {n}" for n in b["notes"]]
    return "\n".join(out) + "\n"
