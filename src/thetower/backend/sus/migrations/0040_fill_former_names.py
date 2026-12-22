# Former names from the renames already in the player history table.

from django.db import migrations


def fill(apps, schema_editor):
    KnownPlayer = apps.get_model("sus", "KnownPlayer")
    HistoricalKnownPlayer = apps.get_model("sus", "HistoricalKnownPlayer")
    PlayerFormerName = apps.get_model("sus", "PlayerFormerName")

    current = {pk: (name or "").strip() for pk, name in KnownPlayer.objects.values_list("pk", "name")}
    former = {}  # (player, casefolded name) -> (name, when it was last replaced)
    previous_id, previous_name = None, ""
    rows = HistoricalKnownPlayer.objects.order_by("id", "history_date", "history_id").values_list("id", "name", "history_date")
    for player_id, name, changed_at in rows.iterator():
        name = (name or "").strip()
        if player_id == previous_id and previous_name and name.casefold() != previous_name.casefold():
            former[(player_id, previous_name.casefold())] = (previous_name, changed_at)
        previous_id, previous_name = player_id, name

    PlayerFormerName.objects.bulk_create(
        [
            PlayerFormerName(player_id=player_id, name=name, replaced_at=replaced_at, changed_by="history")
            for (player_id, folded), (name, replaced_at) in former.items()
            if player_id in current and folded != current[player_id].casefold()
        ],
        ignore_conflicts=True,
    )


class Migration(migrations.Migration):

    dependencies = [
        ("sus", "0039_player_former_names"),
    ]

    operations = [
        migrations.RunPython(fill, migrations.RunPython.noop),
    ]
