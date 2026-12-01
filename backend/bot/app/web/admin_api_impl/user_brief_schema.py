"""A person as admin list cells show them; kept free of imports so any schema can use it."""

from bot.app.web.http_contracts import HttpResponseModel


class AdminUserBriefOut(HttpResponseModel):
    """The fields the admin users list builds a user cell from (name, handle, avatar)."""

    user_id: int
    minishop_id: str
    first_name: str | None = None
    last_name: str | None = None
    username: str | None = None
    email: str | None = None
    avatar_url: str | None = None
    telegram_photo_url: str | None = None
