"""Public US Chess (USCF) Ratings API client for automatic OTB PGN header enrichment."""

from __future__ import annotations

import json
import os
import re
import urllib.request
from dataclasses import dataclass

API_BASE = "https://ratings-api.uschess.org/api/v1"
USER_AGENT = "scoresheet-validator/0.1"


def _get_json(path: str) -> dict:
    req = urllib.request.Request(f"{API_BASE}{path}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _title_name(first: str, last: str) -> str:
    def fix(part: str) -> str:
        part = part.strip()
        if part.isupper() or part.islower():
            return " ".join(w.capitalize() for w in part.split())
        return part

    return f"{fix(first)} {fix(last)}".strip()


def uscf_tc_to_pgn(tc: str | None) -> str | None:
    """Convert common USCF time controls like 'G/50;d5' or 'G/90;+30' to PGN TimeControl."""
    if not tc:
        return None
    m = re.match(r"G/(\d+)(?:;[d+](\d+))?", tc.strip(), re.I)
    if m:
        secs = int(m.group(1)) * 60
        inc = int(m.group(2)) if m.group(2) else 0
        return f"{secs}+{inc}"
    return tc.strip()


@dataclass
class USCFGameMeta:
    event_id: str
    event_name: str
    section_name: str
    site: str
    date: str
    round_num: int
    time_control: str | None
    white: str
    black: str
    white_elo: int | None
    black_elo: int | None
    result: str


def resolve_member_id(member_id: str | None = None) -> str:
    mid = (member_id or os.environ.get("USCF_MEMBER_ID") or "").strip()
    if not mid:
        raise ValueError("Missing USCF member ID. Pass --member-id or set USCF_MEMBER_ID.")
    return mid


def get_member_summary(member_id: str | None = None) -> dict:
    mid = resolve_member_id(member_id)
    return _get_json(f"/members/{mid}")


def list_recent_sections(member_id: str | None = None, size: int = 10) -> list[dict]:
    mid = resolve_member_id(member_id)
    data = _get_json(f"/members/{mid}/sections?size={size}")
    return data.get("items", [])


def fetch_event_rounds(
    event_id: str,
    section_number: int,
    member_id: str | None = None,
    owner_name: str | None = None,
) -> list[USCFGameMeta]:
    mid = resolve_member_id(member_id)
    event = _get_json(f"/rated-events/{event_id}")
    section = _get_json(f"/rated-events/{event_id}/sections/{section_number}")
    standings = _get_json(f"/rated-events/{event_id}/sections/{section_number}/standings").get("items", [])

    by_member = {}
    for p in standings:
        ratings = {r["ratingSystem"]: r.get("preRating") for r in p.get("ratings", [])}
        by_member[str(p["memberId"])] = {
            "name": _title_name(p.get("firstName", ""), p.get("lastName", "")),
            "reg": ratings.get("R"),
            "quick": ratings.get("Q"),
            "raw": p,
        }

    me = by_member.get(str(mid))
    if not me:
        raise ValueError(f"Member {mid} not found in event {event_id} section {section_number}")

    resolved_owner = (owner_name or os.environ.get("CHESS_OWNER_NAME") or me["name"]).strip()

    city = (event.get("city") or "").strip().title()
    state = (event.get("stateCode") or "").strip()
    site = f"{city}, {state}".strip(", ") or "OTB"
    date_pgn = (section.get("startDate") or event.get("startDate") or "????-??-??").replace("-", ".")
    tc = uscf_tc_to_pgn(section.get("timeControl"))
    sec_name = section.get("name") or f"Section {section_number}"
    ev_name = f"{event.get('name', 'USCF Event')} ({sec_name})"

    my_elo = me["reg"] or me["quick"]
    rounds: list[USCFGameMeta] = []

    for rd in sorted(me["raw"].get("roundOutcomes", []), key=lambda x: x.get("roundNumber", 0)):
        opp_id = str(rd.get("opponentMemberId") or "")
        opp = by_member.get(opp_id)
        opp_name = opp["name"] if opp else _title_name(
            rd.get("opponentFirstName", "Unknown"), rd.get("opponentLastName", "")
        )
        opp_elo = (opp["reg"] or opp["quick"]) if opp else None
        color = (rd.get("color") or "").lower()
        outcome = (rd.get("outcome") or "").lower()

        if color == "white":
            white, black = resolved_owner, opp_name
            w_elo, b_elo = my_elo, opp_elo
            res = {"win": "1-0", "loss": "0-1", "draw": "1/2-1/2"}.get(outcome, "*")
        elif color == "black":
            white, black = opp_name, resolved_owner
            w_elo, b_elo = opp_elo, my_elo
            res = {"win": "0-1", "loss": "1-0", "draw": "1/2-1/2"}.get(outcome, "*")
        else:
            continue

        rounds.append(
            USCFGameMeta(
                event_id=event_id,
                event_name=ev_name,
                section_name=sec_name,
                site=site,
                date=date_pgn,
                round_num=int(rd["roundNumber"]),
                time_control=tc,
                white=white,
                black=black,
                white_elo=w_elo,
                black_elo=b_elo,
                result=res,
            )
        )

    return rounds
