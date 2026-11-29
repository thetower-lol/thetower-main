"""The second step of a verification review, where a moderator decides what to do with a verified Tower ID.

The Discord review embed and the website's review card both render from here, so they show the same facts and
offer the same actions. Call ``intent_review_context`` off the event loop: it runs ORM queries.
"""

import logging
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IntentAction:
    """One action a moderator can apply at Intent review; ``code`` is the action_type for verification.mod_resolve_intent."""

    code: str
    label: str
    emoji: str


# In the order both review screens show them
INTENT_ACTIONS: tuple[IntentAction, ...] = (
    IntentAction("new_instance_keep_old", "New Instance — Keep Old", "🆕"),
    IntentAction("new_instance_retire_old", "New Instance — Retire Old", "⏸️"),
    IntentAction("merge_ids", "Merge IDs — Combine Histories", "🔗"),
    IntentAction("replace", "Replace — Delete Old ID", "🔄"),
    IntentAction("reject", "Reject — Don't Apply", "❌"),
)
INTENT_ACTION_CODES = frozenset(action.code for action in INTENT_ACTIONS)

REFRESH_NEW_ID_NOTICE = "The member chose Refresh Verification, but the screenshot's ID isn't on this account."
OWNED_ELSEWHERE_NOTICE = "This ID belongs to another player with an active linked account, so every action except Reject will fail."


def _id_histories(tower_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Tourney count, first and last tourney date, and open moderation types for each Tower ID."""
    from django.db.models import Count, Max, Min

    from thetower.backend.sus.models import ModerationRecord
    from thetower.backend.tourney_results.models import TourneyRow

    histories = {tower_id: {"id": tower_id, "tourneys": 0, "first": None, "last": None, "moderation": []} for tower_id in tower_ids}
    rows = (
        TourneyRow.objects.filter(player_id__in=tower_ids)
        .values("player_id")
        .annotate(n=Count("id"), first=Min("result__date"), last=Max("result__date"))
    )
    for row in rows:
        histories[row["player_id"]].update(tourneys=row["n"], first=row["first"], last=row["last"])
    open_records = ModerationRecord.objects.filter(tower_id__in=tower_ids, resolved_at__isnull=True).values_list("tower_id", "moderation_type")
    for tower_id, kind in open_records:
        if tower_id in histories:
            histories[tower_id]["moderation"].append(kind)
    return histories


def _shared_tourneys(first_id: str, second_id: str) -> int:
    """How many tourneys both Tower IDs played."""
    from thetower.backend.tourney_results.models import TourneyRow

    first = set(TourneyRow.objects.filter(player_id=first_id).values_list("result_id", flat=True))
    if not first:
        return 0
    return len(first & set(TourneyRow.objects.filter(player_id=second_id).values_list("result_id", flat=True)))


def intent_review_context(row: dict[str, Any]) -> dict[str, Any]:
    """Everything a moderator needs to pick an action for a submission in Intent review.

    Returns a dict with:
        - notices: warnings to show above everything else
        - instances: the submitting account's game instances, each {"name", "active", "primary", "ids": [history]},
          where a history is {"id", "tourneys", "first", "last", "moderation", "primary", "changing"}
        - new_id: the verified ID's history plus "on_account" and "owner" ({"pk", "name", "linked"} when another
          player holds it, else None)
        - shared_with_old: tourneys both the old ID and the verified ID played (0 without an old ID)
    """
    from thetower.backend.sus.constants import IdChangeReason
    from thetower.backend.sus.models import LinkedAccount, PlayerId

    verified_id = (row.get("verified_player_id") or "").upper()
    old_id = (row.get("old_player_id") or "").upper()

    link = LinkedAccount.objects.filter(platform=row.get("platform"), account_id=row.get("account_id"), active=True).select_related("player").first()
    instances = []
    account_ids: list[str] = []
    if link:
        for instance in link.player.game_instances.order_by("-active", "-primary", "created_at"):
            ids = list(instance.player_ids.order_by("-primary", "id").values_list("id", "primary"))
            account_ids.extend(tower_id for tower_id, _ in ids)
            instances.append({"name": instance.name or "Unnamed instance", "active": instance.active, "primary": instance.primary, "ids": ids})

    lookup_ids = list(dict.fromkeys(account_ids + ([verified_id] if verified_id else [])))
    histories = _id_histories(lookup_ids) if lookup_ids else {}
    for instance in instances:
        instance["ids"] = [
            {**histories[tower_id], "primary": primary, "changing": tower_id.upper() == old_id} for tower_id, primary in instance["ids"]
        ]

    notices = []
    new_id = None
    if verified_id:
        on_account = verified_id in {tower_id.upper() for tower_id in account_ids}
        owner = None
        holder = PlayerId.objects.filter(id=verified_id).select_related("game_instance__player").first()
        if holder and holder.game_instance and (not link or holder.game_instance.player_id != link.player_id):
            player = holder.game_instance.player
            owner = {"pk": player.pk, "name": player.name, "linked": LinkedAccount.objects.filter(player=player, active=True).exists()}
            if owner["linked"]:
                notices.append(OWNED_ELSEWHERE_NOTICE)
        new_id = {**histories.get(verified_id, {"id": verified_id, "tourneys": 0, "first": None, "last": None, "moderation": []})}
        new_id.update(on_account=on_account, owner=owner)
        if row.get("id_change_reason") == IdChangeReason.REFRESH_VERIFICATION.value and not on_account:
            notices.insert(0, REFRESH_NEW_ID_NOTICE)

    shared = _shared_tourneys(old_id, verified_id) if old_id and verified_id and old_id != verified_id else 0
    return {"notices": notices, "instances": instances, "new_id": new_id, "shared_with_old": shared}
