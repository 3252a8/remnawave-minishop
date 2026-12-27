import asyncio
from unittest.mock import AsyncMock, patch

from bot.services import user_selection


def test_viewer_squad_filter_never_loads_full_inventory():
    panel = AsyncMock()
    panel.get_user_by_uuid.return_value = {"activeInternalSquads": ["squad-a"]}
    sessions = AsyncMock()
    with patch.object(
        user_selection, "_owners_for_panel_filters", AsyncMock(return_value={"42": {7}})
    ) as owners:
        asyncio.run(
            user_selection.user_filter_predicates(
                {"squad": "squad-a"}, lambda: sessions, panel, viewer_id=7
            )
        )
        assert owners.await_args.args[2] == [7]
    panel.get_all_panel_users.assert_not_awaited()
    panel.get_user_by_uuid.assert_awaited_once_with("42", use_cache=True)
