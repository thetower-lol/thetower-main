# Standard library imports
import os
import zoneinfo
from importlib.metadata import version
from pathlib import Path

# Third-party imports
import django
import streamlit as st
from streamlit_js_eval import streamlit_js_eval

from thetower.backend.tourney_results.constants import Graph, Options
from thetower.web.maintenance import get_maintenance_state
from thetower.web.popups import show_site_popups
from thetower.web.request_logger import log_render_complete, log_request, start_render
from thetower.web.util import (
    LINKS_NEW_TAB_COOKIE,
    NAV_EMOJI_COOKIE,
    RAIN_EFFECT_AVAILABLE,
    TIME_24H_COOKIE,
    USER_TZ_COOKIE,
    makeitrain,
    pref_cookie_js,
)

# Django setup
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "thetower.backend.towerdb.settings")
django.setup()

# Local imports

hidden_features = os.environ.get("HIDDEN_FEATURES")

_maintenance = get_maintenance_state()
_maintenance_enabled = _maintenance["enabled"] and not hidden_features

# Visitor preferences live in cookies, which Python has on a session's first render. Every internal link is a
# full page load, which starts a new session, so the cookies are what carry the choices from page to page.
_cookies = st.context.cookies
if "nav_emoji" not in st.session_state:
    st.session_state.nav_emoji = _cookies.get(NAV_EMOJI_COOKIE) == "1"  # line icons unless chosen

# The emoji page icons the site used before the November 2026 theme, by url_path; offered in Settings
CLASSIC_NAV_ICONS = {
    "overview": "🏠",
    "discordbot": "🆕",
    "creatorcodes": "🏪",
    "about": "👴",
    "bcs": "🔮",
    "liveprogress": "⏱️",
    "liveresults": "📋",
    "livebracketview": "🔠",
    "peerwatch": "👥",
    "livebracketanalysis": "📉",
    "liveplacement": "📈",
    "livequantile": "📊",
    "player": "⛹️",
    "comparison": "🔃",
    "namechangers": "💩",
    "results": "🐳",
    "counts": "🐈",
    "winners": "🔥",
    "medianhistory": "📉",
    "staticplacement": "🌐",
    "tournamenttrends": "📈",
    "bcfilter": "🔎",
    "top": "🤑",
    "breakdown": "🪁",
    "relics": "👽",
    "fallen": "🪦",
    "leaguestats": "📊",
    "services": "🔧",
    "codebase": "📦",
    "migrations": "🔄",
    "sitesettings": "⚙️",
    "sitepopups": "📣",
    "resultslimits": "🔢",
    "accesslog": "🌐",
    "accesslogstats": "📊",
    "apilog": "🔑",
    "backupstatus": "☁️",
    "resourcemonitor": "📉",
    "visibilityadmin": "🛑",
    "susmoderation": "🚫",
    "activebans": "⛔",
    "multiplemoderation": "⚠️",
    "leagueprogression": "📈",
    "duplicates": "🔍",
    "bcmismatch": "⚖️",
}


def _page(path: str, **kwargs) -> st.Page:
    """Return st.Page, with the visitor's chosen icon set, pointing to message.py when maintenance mode is active on the public site."""
    if st.session_state.nav_emoji and kwargs.get("url_path") in CLASSIC_NAV_ICONS:
        kwargs["icon"] = CLASSIC_NAV_ICONS[kwargs["url_path"]]
    return st.Page("message.py" if _maintenance_enabled else path, **kwargs)


if hidden_features:
    page_title = "Admin: The Tower tourney results"
else:
    page_title = "The Tower tourney results"

st.set_page_config(
    page_title=page_title,
    layout="centered",
    initial_sidebar_state="auto",
    menu_items={
        "Get Help": "https://discord.com/channels/850137217828388904/1361353523601867034",
    },
)

options = Options(links_toggle=True, default_graph=Graph.last_16.value, average_foreground=True)

if st.session_state.get("options") is None:
    st.session_state.options = options

home_info_pages = [
    _page("historical/overview.py", title="Overview", icon=":material/home:", url_path="overview"),
    _page("discord_bot.py", title="Discord Bot", icon=":material/smart_toy:", url_path="discordbot"),
    _page("historical/creator_codes.py", title="Creator Codes", icon=":material/storefront:", url_path="creatorcodes"),
    _page("historical/about.py", title="About", icon=":material/info:", url_path="about"),
]

current_tournament_pages = [
    _page("live/bcs.py", title="Battle Conditions", icon=":material/tune:", url_path="bcs"),
    _page("live/live_progress.py", title="Live Progress", icon=":material/timer:", url_path="liveprogress"),
    _page("live/live_results.py", title="Live Results", icon=":material/list_alt:", url_path="liveresults"),
    _page("live/live_bracket.py", title="Live Bracket View", icon=":material/grid_view:", url_path="livebracketview"),
    _page("live/peer_watch.py", title="Peer Watch", icon=":material/group:", url_path="peerwatch"),
]

live_analytics_pages = [
    _page("live/live_bracket_analysis.py", title="Live Bracket Analysis", icon=":material/analytics:", url_path="livebracketanalysis"),
    _page("live/live_placement_analysis.py", title="Live Placement Analysis", icon=":material/trending_up:", url_path="liveplacement"),
    _page("live/live_quantile_analysis.py", title="Live Quantile Analysis", icon=":material/bar_chart:", url_path="livequantile"),
]

player_statistics_pages = [
    _page("historical/player.py", title="Individual Player Stats", icon=":material/person:", url_path="player"),
    _page("historical/comparison.py", title="Player Comparison", icon=":material/compare_arrows:", url_path="comparison"),
    _page("historical/namechangers.py", title="Namechangers", icon=":material/badge:", url_path="namechangers"),
]

historical_data_pages = [
    _page("historical/results.py", title="League Standings", icon=":material/leaderboard:", url_path="results"),
    _page("historical/counts.py", title="Wave Cutoffs", icon=":material/waves:", url_path="counts"),
    _page("historical/winners.py", title="Winners", icon=":material/emoji_events:", url_path="winners"),
    _page("historical/median_history.py", title="Median History", icon=":material/show_chart:", url_path="medianhistory"),
    _page("historical/static_placement.py", title="Static Global Placement", icon=":material/public:", url_path="staticplacement"),
    _page("historical/regression_analysis.py", title="Tournament Trends", icon=":material/insights:", url_path="tournamenttrends"),
    _page("historical/bc_filter.py", title="Battle Condition Filter", icon=":material/filter_alt:", url_path="bcfilter"),
]

archive_pages = [
    _page("historical/deprecated/top_scores.py", title="Top Scores", icon=":material/star:", url_path="top"),
    _page("historical/deprecated/breakdown.py", title="Breakdown", icon=":material/pie_chart:", url_path="breakdown"),
    _page("historical/deprecated/various.py", title="Relics and Avatars", icon=":material/diamond:", url_path="relics"),
    _page("historical/deprecated/fallen_defenders.py", title="Fallen Defenders", icon=":material/person_off:", url_path="fallen"),
]

# Hidden admin pages (only available when HIDDEN_FEATURES env var is set)
admin_system_health_pages = []
admin_moderation_pages = []

admin_analytics_pages: list[st.Page] = []

if hidden_features:
    admin_analytics_pages = [
        _page("historical/league_stats.py", title="League Statistics", icon=":material/query_stats:", url_path="leaguestats"),
    ]

    admin_system_health_pages = [
        _page("admin/service_status.py", title="Service Status", icon=":material/dns:", url_path="services"),
        _page("admin/codebase_status.py", title="Codebase Status", icon=":material/inventory_2:", url_path="codebase"),
        _page("admin/migrations.py", title="Migrations", icon=":material/sync:", url_path="migrations"),
        _page("admin/site_settings.py", title="Site Settings", icon=":material/settings:", url_path="sitesettings"),
        _page("admin/site_popups.py", title="Site Popups", icon=":material/campaign:", url_path="sitepopups"),
        _page("admin/results_limits.py", title="Results Limits", icon=":material/pin:", url_path="resultslimits"),
        _page("admin/access_log.py", title="Access Log Viewer", icon=":material/list:", url_path="accesslog"),
        _page("admin/access_log_stats.py", title="Access Log Stats", icon=":material/monitoring:", url_path="accesslogstats"),
        _page("admin/api_log.py", title="API Request Log", icon=":material/key:", url_path="apilog"),
        _page("admin/backup_status.py", title="Backup Status", icon=":material/cloud_done:", url_path="backupstatus"),
        _page("admin/resource_monitor.py", title="Resource Monitor", icon=":material/memory:", url_path="resourcemonitor"),
    ]

    admin_moderation_pages = [
        _page("admin/visibility_admin.py", title="Moderation Visibility Config", icon=":material/visibility_off:", url_path="visibilityadmin"),
        _page("admin/sus_moderation.py", title="Sus Moderation", icon=":material/gavel:", url_path="susmoderation"),
        _page("admin/active_bans.py", title="Active Bans", icon=":material/block:", url_path="activebans"),
        _page("admin/multiple_moderation.py", title="Multiple Moderation", icon=":material/warning:", url_path="multiplemoderation"),
        _page("admin/league_progression.py", title="League Progression", icon=":material/stairs:", url_path="leagueprogression"),
        _page("admin/duplicate_tournaments.py", title="Duplicate Tournaments", icon=":material/content_copy:", url_path="duplicates"),
        _page("admin/bc_mismatch.py", title="BC Mismatch Analysis", icon=":material/balance:", url_path="bcmismatch"),
    ]


page_dict = {}
page_dict["Home & Info"] = home_info_pages
page_dict["Current Tournament"] = current_tournament_pages
page_dict["Live Analytics"] = live_analytics_pages
page_dict["Player Statistics"] = player_statistics_pages
page_dict["Historical Data"] = historical_data_pages
page_dict["Archive"] = archive_pages

# Add admin pages only for hidden features
if hidden_features:
    if admin_analytics_pages:
        page_dict["Admin - Analytics"] = admin_analytics_pages
    if admin_system_health_pages:
        page_dict["Admin - System Health"] = admin_system_health_pages
    if admin_moderation_pages:
        page_dict["Admin - Moderation"] = admin_moderation_pages

pg = st.navigation(page_dict)

# Get absolute paths for logo images
current_dir = Path(__file__).parent
logo_path = current_dir / "static" / "images" / "TT.png"
icon_path = current_dir / "static" / "images" / "TTIcon.png"

# Only show logo if not on the overview page
# Check if we're navigating to the overview page
# Use getattr to guard against Streamlit 1.54+ not initialising _title outside a run context
if getattr(pg, "title", None) != "Overview":
    st.logo(str(logo_path), size="large", icon_image=str(icon_path))

# Only show toggle and make it rain if there are active rain periods
from thetower.backend.tourney_results.models import RainPeriod

active_period = RainPeriod.get_active_period() if RAIN_EFFECT_AVAILABLE else None

if active_period:
    with st.sidebar:
        if "rain" not in st.session_state:
            st.session_state.rain = True
        rainenabled = st.toggle("Make it rain?", key="rain")

    if rainenabled:
        makeitrain()

show_site_popups()

# Only the browser's own timezone needs JavaScript (returns None on the first render); the other preferences
# come from the cookies read at the top.
_browser_tz = streamlit_js_eval(
    js_expressions="Intl.DateTimeFormat().resolvedOptions().timeZone",
    key="browser_tz_detect",
)
_all_timezones = sorted(zoneinfo.available_timezones())


# The Settings dialog's widgets only exist while it is open, and Streamlit drops a widget's state on runs where it
# isn't drawn. So each widget has its own key, seeded from the preference each time the dialog draws, and its
# callback copies the choice back into the preference, which the rest of the site reads.
def _on_tz_change() -> None:
    """Take the picked timezone and mark it as user-picked so it gets saved to its cookie."""
    st.session_state.user_timezone = st.session_state.settings_timezone
    st.session_state.tz_user_picked = True
    st.session_state.tz_is_user_set = True


def _reset_tz() -> None:
    """Reset to browser-detected timezone and delete the saved preference."""
    st.session_state.user_timezone = st.session_state.tz_sniffed
    st.session_state.tz_is_user_set = False
    st.session_state.tz_user_picked = False
    st.session_state.tz_clear_count = st.session_state.get("tz_clear_count", 0) + 1


def _on_time_format_change() -> None:
    """Take the clock choice and mark it as changed so it gets saved to its cookie."""
    st.session_state.time_24h = st.session_state.settings_time_24h
    st.session_state.time_24h_changed = True


def _on_links_new_tab_change() -> None:
    """Take the link-target choice and mark it as changed so it gets saved to its cookie."""
    st.session_state.links_new_tab = st.session_state.settings_links_new_tab
    st.session_state.links_new_tab_changed = True


def _on_nav_emoji_change() -> None:
    """Take the page-icon choice and mark it as changed so it gets saved to its cookie."""
    st.session_state.nav_emoji = st.session_state.settings_nav_emoji
    st.session_state.nav_emoji_changed = True


# Closing the dialog any way reruns the whole page, which applies the choices and saves the changed cookies below
@st.dialog("Settings", icon=":material/settings:", on_dismiss="rerun")
def _settings_dialog() -> None:
    st.session_state.settings_timezone = st.session_state.user_timezone
    st.session_state.settings_time_24h = st.session_state.time_24h
    st.session_state.settings_links_new_tab = st.session_state.links_new_tab
    st.session_state.settings_nav_emoji = st.session_state.nav_emoji

    _tz_label = "Timezone (set by you)" if st.session_state.tz_is_user_set else "Timezone"
    if st.session_state.tz_is_user_set and st.session_state.tz_sniffed:
        st.markdown(f"**{_tz_label}**")
        _tz_sel_col, _tz_reset_col = st.columns([5, 1])
        with _tz_sel_col:
            st.selectbox(_tz_label, options=_all_timezones, key="settings_timezone", on_change=_on_tz_change, label_visibility="collapsed")
        with _tz_reset_col:
            st.button(":material/restart_alt:", help="Reset to browser-detected timezone", on_click=_reset_tz, type="tertiary")
    else:
        st.selectbox(_tz_label, options=_all_timezones, key="settings_timezone", on_change=_on_tz_change)
    st.toggle("24-hour clock", key="settings_time_24h", on_change=_on_time_format_change)
    st.toggle(
        "Open site links in new tabs",
        key="settings_links_new_tab",
        on_change=_on_links_new_tab_change,
        help="For links to other thetower.lol pages. Links to other sites always open in a new tab.",
    )
    st.toggle(
        "Classic emoji page icons",
        key="settings_nav_emoji",
        on_change=_on_nav_emoji_change,
        help="The menu icons the site used before November 2026.",
    )
    if st.button("Done", type="primary"):
        st.rerun()


# Initialise session state defaults
if "user_timezone" not in st.session_state:
    st.session_state.user_timezone = "UTC"
if "tz_user_picked" not in st.session_state:
    st.session_state.tz_user_picked = False
if "tz_is_user_set" not in st.session_state:
    st.session_state.tz_is_user_set = False
if "tz_sniffed" not in st.session_state:
    st.session_state.tz_sniffed = None
# Restore the saved preferences once per session
if "time_24h" not in st.session_state:
    st.session_state.time_24h = _cookies.get(TIME_24H_COOKIE) != "false"  # 24-hour unless the visitor chose 12
if "links_new_tab" not in st.session_state:
    st.session_state.links_new_tab = _cookies.get(LINKS_NEW_TAB_COOKIE) == "1"  # same tab unless chosen
if not st.session_state.get("tz_initialized") and _cookies.get(USER_TZ_COOKIE) in _all_timezones:
    st.session_state.user_timezone = _cookies[USER_TZ_COOKIE]
    st.session_state.tz_is_user_set = True
    st.session_state.tz_initialized = True

# Capture sniffed timezone the first time JS responds
if _browser_tz in _all_timezones and not st.session_state.tz_sniffed:
    st.session_state.tz_sniffed = _browser_tz

# No saved timezone: use the browser's once JS responds
if not st.session_state.get("tz_initialized") and _browser_tz in _all_timezones:
    st.session_state.user_timezone = _browser_tz
    st.session_state.tz_initialized = True

with st.sidebar:
    if st.button("Settings", icon=":material/settings:", type="tertiary"):
        _settings_dialog()

# Save a manually chosen timezone to its cookie (never the auto-sniffed value). The value comes from the selectbox
# options, so it is always a valid IANA name and safe inside the script.
if st.session_state.tz_user_picked:
    _tz_to_save = st.session_state.user_timezone
    streamlit_js_eval(js_expressions=pref_cookie_js(USER_TZ_COOKIE, _tz_to_save) + "; true", key=f"tz_cookie_write_{_tz_to_save}")
    st.session_state.tz_user_picked = False

# Delete the cookie when the visitor resets to the browser timezone (key changes per reset to force re-execution)
if st.session_state.get("tz_clear_count", 0) > 0:
    streamlit_js_eval(
        js_expressions=pref_cookie_js(USER_TZ_COOKIE, None) + "; true",
        key=f"tz_cookie_clear_{st.session_state.tz_clear_count}",
    )

# Save the 24h/12h choice to its cookie only when the visitor changed the toggle
if st.session_state.get("time_24h_changed"):
    _time_24h_val = "true" if st.session_state.time_24h else "false"
    streamlit_js_eval(js_expressions=pref_cookie_js(TIME_24H_COOKIE, _time_24h_val) + "; true", key=f"time24h_cookie_write_{_time_24h_val}")
    st.session_state.time_24h_changed = False

# Save the link-target choice to its cookie only when the visitor changed the toggle
if st.session_state.get("links_new_tab_changed"):
    _links_val = "1" if st.session_state.links_new_tab else "0"
    streamlit_js_eval(js_expressions=pref_cookie_js(LINKS_NEW_TAB_COOKIE, _links_val) + "; true", key=f"links_new_tab_cookie_write_{_links_val}")
    st.session_state.links_new_tab_changed = False

# Save the page-icon choice to its cookie only when the visitor changed the toggle
if st.session_state.get("nav_emoji_changed"):
    _nav_emoji_val = "1" if st.session_state.nav_emoji else "0"
    streamlit_js_eval(js_expressions=pref_cookie_js(NAV_EMOJI_COOKIE, _nav_emoji_val) + "; true", key=f"nav_emoji_cookie_write_{_nav_emoji_val}")
    st.session_state.nav_emoji_changed = False

st.html("""
<style>
    .stMainBlockContainer {
        max-width:60rem;
    }
    /* Collapse the invisible iframes produced by streamlit_js_eval */
    iframe[title="streamlit_js_eval.streamlit_js_eval"] {
        display: none;
    }
</style>
""")
# Site stylesheet, once for every page (tables, podium cards, button links)
st.html(current_dir / "static" / "styles" / "style.css")

_path, _render_id = log_request()
_render_clock = start_render()
_render_status = "ok"
try:
    pg.run()
except BaseException as _exc:  # re-raised below; BaseException so Streamlit's control-flow exceptions are recorded too
    _render_status = type(_exc).__name__
    raise
finally:
    _render_stats = log_render_complete(_render_id, _path, _render_clock, _render_status)
# Unlabeled on purpose: wall ms | cpu ms | runs in flight, same order as the render log line.
_render_badge = f"{_render_stats.elapsed_ms} ms | {_render_stats.cpu_ms} | {_render_stats.inflight}"
st.sidebar.markdown(
    """<div class="tt-support">
        <div class="tt-support-title">🐟 Support the fishy</div>
        Use code <span class="tt-code">thedisasterfish</span>
        in the <a href="https://store.techtreegames.com/thetower/">TechTree Store</a>
    </div>""",
    unsafe_allow_html=True,
)
try:
    _pkg_version = version("thetower")
    _prefix = "Admin · " if hidden_features else ""
    # Timing on its own line, kept whole so it never wraps mid-figure
    _version_line = f'{_prefix}Version: {_pkg_version}<br><span style="white-space:nowrap;">{_render_badge}</span>'
except Exception:
    _version_line = _render_badge
st.sidebar.markdown(
    f'<div class="tt-meta" style="font-size:12px; margin-bottom:8px; font-variant-numeric:tabular-nums;">{_version_line}</div>',
    unsafe_allow_html=True,
)
