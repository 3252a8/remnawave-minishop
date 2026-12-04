from aiogram.types import InlineKeyboardMarkup, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.middlewares.i18n import JsonI18n, locale_language_options
from bot.services.legal_document_links import legal_document_links
from bot.utils.mini_app_url import subscription_mini_app_path_url, subscription_mini_app_trial_url
from config.menu_buttons import configured_menu_buttons, telegram_menu_button_text
from config.settings import Settings
from config.support_links import normalize_support_link

from .menu_appearance import MenuButton, MenuKeyboardBuilder, menu_button
from .user_keyboards_context import BOT_MENU_CONTEXT, telegram_bot_menu_enabled_for_user


def _trial_activation_button(
    lang: str, i18n_instance: JsonI18n, settings: Settings, *, context: str | None = None
) -> MenuButton:
    _ = lambda key, **kwargs: i18n_instance.gettext(lang, key, **kwargs)
    if settings.SUBSCRIPTION_MINI_APP_URL:
        trial_url = subscription_mini_app_trial_url(settings) or settings.SUBSCRIPTION_MINI_APP_URL
        return menu_button(
            "trial",
            text=_(key="menu_activate_trial_button"),
            web_app=WebAppInfo(url=trial_url),
        )
    return menu_button(
        "trial",
        text=_(key="menu_activate_trial_button"),
        callback_data="main_action:request_trial" + (f":{context}" if context else ""),
    )


def _service_links(
    builder: MenuKeyboardBuilder, lang: str, i18n: JsonI18n, settings: Settings
) -> None:
    if status_url := settings.server_status_external_url:
        builder.row(
            menu_button(
                "server_status",
                text=i18n.gettext(lang, "menu_server_status_button"),
                url=status_url,
            )
        )
    elif (
        settings.SERVER_STATUS_ENABLED
        and settings.SERVER_STATUS_PROVIDER != "url"
        and (status_app := subscription_mini_app_path_url(settings, "status"))
    ):
        builder.row(
            menu_button(
                "server_status",
                text=i18n.gettext(lang, "menu_server_status_button"),
                web_app=WebAppInfo(url=status_app),
            )
        )

    support = settings.support_settings
    if support.tickets_enabled and (tickets := subscription_mini_app_path_url(settings, "support")):
        builder.row(
            menu_button(
                "support_tickets",
                text=i18n.gettext(lang, "menu_support_tickets_button"),
                web_app=WebAppInfo(url=tickets),
            )
        )
    if support_url := normalize_support_link(support.link):
        builder.row(
            menu_button("support", text=i18n.gettext(lang, "menu_support_button"), url=support_url)
        )


def get_main_menu_inline_keyboard(
    lang: str,
    i18n_instance: JsonI18n,
    settings: Settings,
    show_trial_button: bool = False,
    *,
    user_id: int | None = None,
    is_admin: bool = False,
    button_ids: list[list[str]] | None = None,
) -> InlineKeyboardMarkup:
    _ = lambda key, **kwargs: i18n_instance.gettext(lang, key, **kwargs)
    builder = MenuKeyboardBuilder(settings, button_ids)

    if show_trial_button and settings.TRIAL_ENABLED:
        builder.row(_trial_activation_button(lang, i18n_instance, settings))

    if settings.GIVEAWAY_ENABLED:
        builder.row(
            menu_button(
                "giveaway_join",
                text=_(key="menu_giveaway_join_button"),
                callback_data="giveaway:join",
            )
        )

    if settings.SUBSCRIPTION_MINI_APP_URL:
        builder.row(
            menu_button(
                "personal_account",
                text=_(key="menu_personal_account_button"),
                web_app=WebAppInfo(url=settings.SUBSCRIPTION_MINI_APP_URL),
            )
        )
    else:
        builder.row(
            menu_button(
                "personal_account",
                text=_(key="menu_my_subscription_inline"),
                callback_data="main_action:my_subscription",
            )
        )

    if telegram_bot_menu_enabled_for_user(settings, user_id=user_id, is_admin=is_admin):
        builder.row(
            menu_button(
                "bot_interface",
                text=_(key="menu_bot_interface_button"),
                callback_data="main_action:bot_interface",
            )
        )

    _service_links(builder, lang, i18n_instance, settings)

    privacy_url, user_agreement_url = legal_document_links(settings)
    if privacy_url or user_agreement_url:
        builder.row(
            menu_button(
                "information", text=_(key="menu_info_button"), callback_data="main_action:info"
            )
        )

    for button in configured_menu_buttons(settings.MENU_BUTTONS_JSON):
        if not button.show_in_bot:
            continue
        text = telegram_menu_button_text(
            button,
            lang,
            default_language=settings.DEFAULT_LANGUAGE,
        )
        if button.kind in {"webapp", "page"}:
            if button.target.startswith("/extensions/"):
                from bot.plugins.message_catalog import active_message_page

                if not active_message_page(button.target):
                    continue
            target_url = subscription_mini_app_path_url(
                settings, button.target, platform=button.platform, app=button.app
            )
            if target_url:
                builder.row(
                    menu_button(
                        f"custom:{button.id}", text=text, web_app=WebAppInfo(url=target_url)
                    )
                )
        else:
            builder.row(menu_button(f"custom:{button.id}", text=text, url=button.target))

    if is_admin:
        builder.row(
            menu_button(
                "admin_panel", text=_("menu_admin_panel_button"), callback_data="admin_action:main"
            )
        )

    return builder.as_markup()


def get_bot_interface_inline_keyboard(
    lang: str,
    i18n_instance: JsonI18n,
    settings: Settings,
    show_trial_button: bool = False,
    *,
    referral_program_enabled: bool = True,
    button_ids: list[list[str]] | None = None,
) -> InlineKeyboardMarkup:
    _ = lambda key, **kwargs: i18n_instance.gettext(lang, key, **kwargs)
    builder = MenuKeyboardBuilder(settings, button_ids)

    if show_trial_button and settings.TRIAL_ENABLED:
        builder.row(
            _trial_activation_button(lang, i18n_instance, settings, context=BOT_MENU_CONTEXT)
        )

    if settings.SUBSCRIPTION_MINI_APP_URL:
        builder.row(
            menu_button(
                "personal_account",
                text=_(key="menu_personal_account_button"),
                web_app=WebAppInfo(url=settings.SUBSCRIPTION_MINI_APP_URL),
            )
        )

    builder.row(
        menu_button(
            "subscribe",
            text=_(key="menu_subscribe_inline"),
            callback_data="main_action:bot_subscribe",
        ),
        menu_button(
            "my_subscription",
            text=_(key="menu_my_subscription_inline"),
            callback_data="main_action:bot_my_subscription",
        ),
    )

    promo_button = menu_button(
        "promo", text=_(key="menu_apply_promo_button"), callback_data="main_action:bot_apply_promo"
    )
    history_url = subscription_mini_app_path_url(settings, "payment-history")
    builder.row(
        menu_button(
            "payment_history",
            text=_("menu_payment_history_button"),
            **(
                {"web_app": WebAppInfo(url=history_url)}
                if history_url
                else {"callback_data": "main_action:bot_payment_history:0"}
            ),
        )
    )
    if referral_program_enabled:
        builder.row(
            menu_button(
                "referral",
                text=_(key="menu_referral_inline"),
                callback_data="main_action:bot_referral",
            )
        )
    builder.row(
        promo_button,
        menu_button(
            "language",
            text=_("menu_language_settings_inline"),
            callback_data="main_action:bot_language",
        ),
    )
    if settings.SUBSCRIPTION_MINI_APP_URL:
        builder.row(
            menu_button(
                "app_sections",
                text=_("menu_app_sections_button"),
                callback_data="main_action:bot_sections",
            )
        )

    _service_links(builder, lang, i18n_instance, settings)

    privacy_url, user_agreement_url = legal_document_links(settings)
    if privacy_url or user_agreement_url:
        builder.row(
            menu_button(
                "information", text=_(key="menu_info_button"), callback_data="main_action:bot_info"
            )
        )

    builder.row(
        menu_button(
            "back_to_main",
            text=_(key="back_to_main_menu_button"),
            callback_data="main_action:back_to_main",
        )
    )

    return builder.as_markup()


def get_bot_app_sections_keyboard(
    lang: str, i18n: JsonI18n, settings: Settings
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    sections = [
        ("menu_account_settings_button", "settings"),
        ("menu_account_security_button", "settings/security"),
        ("menu_account_notifications_button", "settings/notifications"),
    ]
    if settings.GIFTS_ENABLED:
        sections.append(("menu_account_gifts_button", "invite/gifts"))
    if settings.PARTNER_PROGRAM_ENABLED:
        sections.append(("menu_account_partner_button", "partner"))
    for label, path in sections:
        if url := subscription_mini_app_path_url(settings, path):
            builder.button(text=i18n.gettext(lang, label), web_app=WebAppInfo(url=url))
    builder.button(
        text=i18n.gettext(lang, "back_to_main_menu_button"),
        callback_data="main_action:bot_interface",
    )
    builder.adjust(1)
    return builder.as_markup()


def get_information_links_keyboard(
    lang: str,
    i18n_instance: JsonI18n,
    privacy_policy_url: str | None,
    user_agreement_url: str | None,
    back_callback: str = "main_action:back_to_main",
    *,
    settings: Settings | None = None,
    button_ids: list[list[str]] | None = None,
) -> InlineKeyboardMarkup:
    _ = lambda key, **kwargs: i18n_instance.gettext(lang, key, **kwargs)
    builder = MenuKeyboardBuilder(settings, button_ids)
    if privacy_policy_url:
        builder.row(
            menu_button("privacy", text=_(key="privacy_policy_button"), url=privacy_policy_url)
        )
    if user_agreement_url:
        builder.row(
            menu_button(
                "user_agreement", text=_(key="user_agreement_button"), url=user_agreement_url
            )
        )
    builder.row(
        menu_button(
            "back_to_main", text=_(key="back_to_main_menu_button"), callback_data=back_callback
        )
    )
    return builder.as_markup()


def get_language_selection_keyboard(
    i18n_instance: JsonI18n, current_lang: str, back_callback: str = "main_action:back_to_main"
) -> InlineKeyboardMarkup:
    _ = lambda key, **kwargs: i18n_instance.gettext(current_lang, key, **kwargs)
    callback_suffix = ":bot" if back_callback == "main_action:bot_interface" else ""
    builder = InlineKeyboardBuilder()
    if hasattr(i18n_instance, "language_options"):
        languages = i18n_instance.language_options()
    else:
        locales_data = getattr(i18n_instance, "locales_data", {}) or {"ru": {}, "en": {}}
        languages = locale_language_options(locales_data.keys(), base_languages=locales_data.keys())
    for language in languages:
        lang_code = language["code"]
        checked = " ✅" if current_lang == lang_code else ""
        builder.button(
            text=f"{language['flag']} {language['label']}{checked}",
            callback_data=f"set_lang_{lang_code}{callback_suffix}",
        )
    builder.button(text=_(key="back_to_main_menu_button"), callback_data=back_callback)
    builder.adjust(1)
    return builder.as_markup()


def get_trial_confirmation_keyboard(lang: str, i18n_instance: JsonI18n) -> InlineKeyboardMarkup:
    _ = lambda key, **kwargs: i18n_instance.gettext(lang, key, **kwargs)
    builder = InlineKeyboardBuilder()
    builder.button(
        text=_(key="trial_confirm_activate_button"), callback_data="trial_action:confirm_activate"
    )
    builder.button(text=_(key="cancel_button"), callback_data="main_action:back_to_main")
    builder.adjust(1)
    return builder.as_markup()
