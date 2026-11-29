import datetime
import html
import zoneinfo

import pandas as pd
import plotly.express as px
import streamlit as st

from thetower.backend.tourney_results.constants import Graph, Options, league_min_patch, leagues
from thetower.backend.tourney_results.formatting import make_player_url

# Sidebar preferences, kept in cookies so Python reads them on a session's first render (st.context.cookies)
LINKS_NEW_TAB_COOKIE = "thetower_links_new_tab"  # "1" on, "0" off
TIME_24H_COOKIE = "thetower_time_24h"  # "true" or "false"
USER_TZ_COOKIE = "thetower_user_timezone"  # an IANA name; only ever a timezone the visitor picked
NAV_EMOJI_COOKIE = "thetower_nav_emoji"  # "1" for the classic emoji page icons, "0" for the line icons
PREF_COOKIE_MAX_AGE = 400 * 24 * 60 * 60  # browsers cap cookie lifetime at 400 days


def pref_cookie_js(name: str, value: str | None) -> str:
    """JavaScript that saves a preference cookie, or deletes it when value is None. Values must not need escaping."""
    max_age = 0 if value is None else PREF_COOKIE_MAX_AGE
    return f"document.cookie = '{name}={value or ''}; max-age={max_age}; path=/; SameSite=Lax' + (location.protocol === 'https:' ? '; Secure' : '')"


# Metal-tier chart colours by league name, so each league keeps its colour on every page whatever the order of `leagues`
LEAGUE_COLORS = {
    "Copper": "#c0804a",
    "Silver": "#c0c0c0",
    "Gold": "#d4af37",
    "Platinum": "#e5e4e2",
    "Champion": "#b9f2ff",
    "Legend": "#ff6347",
    "Mythic": "#a970ff",
}


def site_link_target() -> str:
    """The `target` for links to this site's own pages: same tab unless the visitor turned on new tabs in the sidebar.

    Links to other sites always open in a new tab, whatever this says.
    """
    return "_blank" if st.session_state.get("links_new_tab") else "_self"


def site_player_link(username: str, id: str | None = None) -> str:
    """A player-page link with the visitor's link target; usable directly as a Styler.format formatter."""
    return make_player_url(username, id=id, target=site_link_target())


def get_user_tz() -> zoneinfo.ZoneInfo:
    """Return the ZoneInfo for the user's selected timezone (falls back to UTC)."""
    tz_name = getattr(st.session_state, "user_timezone", "UTC") or "UTC"
    try:
        return zoneinfo.ZoneInfo(tz_name)
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return zoneinfo.ZoneInfo("UTC")


def _apply_time_format(fmt: str) -> str:
    """Rewrite 24-hour strftime tokens to 12-hour when the user prefers 12h."""
    if getattr(st.session_state, "time_24h", True):
        return fmt
    # Replace longest pattern first so %H:%M:%S doesn't partially match %H:%M
    for pattern, replacement in (
        ("%H:%M:%S", "%I:%M:%S %p"),
        ("%H:%M", "%I:%M %p"),
    ):
        if pattern in fmt:
            return fmt.replace(pattern, replacement)
    return fmt


def fmt_dt(dt: datetime.datetime, fmt: str = "%Y-%m-%d %H:%M:%S %Z") -> str:
    """Convert a UTC-aware datetime to the user's local timezone and format it.

    If *dt* is naive it is assumed to be UTC.
    The 24h/12h preference from session state is applied automatically.
    """
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(get_user_tz()).strftime(_apply_time_format(fmt))


def links_toggle():
    with st.sidebar:
        st.write("Toggles")
        links = st.checkbox("Links to users? (will make dataframe ugly)", value=False)

    return links


def escape_df_html(df: pd.DataFrame, escape_columns: list[str]) -> pd.DataFrame:
    """Escape HTML special characters in specified DataFrame columns.

    Args:
        df: DataFrame to process
        escape_columns: List of column names that need HTML escaping

    Returns:
        DataFrame with HTML-escaped values in specified columns
    """
    result = df.copy()
    for col in escape_columns:
        if col in result.columns:
            result[col] = result[col].apply(lambda x: html.escape(str(x)) if pd.notnull(x) else "")
    return result


def get_options(links=None):
    if links is not False:
        links = links_toggle()

    options = Options(links_toggle=links, default_graph=Graph.last_16.value, average_foreground=True)

    query = st.query_params

    player = query.get("player")
    player_id = query.get("player_id")
    compare_players = query.get_all("compare")
    league = query.get("league")

    options.current_player = player
    options.current_player_id = player_id
    options.compare_players = compare_players
    options.current_league = league

    if options.current_league:
        options.current_league = options.current_league.capitalize()

    return options


def get_league_filter(league=None):
    try:
        index = leagues.index(league)
    except ValueError:
        index = 0

    return index


def league_changed():
    """Callback for when league selection changes"""
    if "league_selector" in st.session_state:
        st.session_state.selected_league = st.session_state.league_selector


def get_league_selection(options=None, patch=None):
    """Get or set the league selection from session state

    Args:
        options: Options object containing settings
        patch: Optional patch object to enforce historical league selection

    Returns:
        str: Selected league name
    """
    if options is None:
        options = get_options(links=False)

    # Initialize league in session state if not present
    if "selected_league" not in st.session_state:
        league_index = get_league_filter(options.current_league)
        st.session_state.selected_league = leagues[league_index]

    with st.sidebar:
        # Use the session state value as the default
        league_index = leagues.index(st.session_state.selected_league)
        league = st.radio("League", leagues, league_index, key="league_selector", on_change=league_changed)

        # Historical patches predate the newest leagues: step down to the highest league that existed then.
        # The step-down is for this view only and is not written back to session state, so the selection
        # in the radio (or the bracket league set from the query string) survives reruns and other pages.
        version_minor = getattr(patch, "version_minor", None) if patch else None
        if isinstance(version_minor, (int, float)):
            requested = league
            while league in league_min_patch and version_minor < league_min_patch[league]:
                league = leagues[leagues.index(league) + 1]
            if league != requested:
                st.info(f"Using {league} league for historical patch ({requested} not available)")

    return league


def gantt(df):
    def get_borders(dates: list[datetime.date]) -> list[tuple[datetime.date, datetime.date]]:
        """Get start and finish of each interval. Assuming dates are sorted and tourneys are max 4 days apart."""

        borders = []

        start = dates[0]

        for date, next_date in zip(dates[1:], dates[2:]):
            if next_date - date > datetime.timedelta(days=4):
                end = date
                borders.append((start, end))
                start = next_date

        borders.append((start, dates[-1]))

        return borders

    gantt_data = []

    for i, row in df.iterrows():
        borders = get_borders(row.tourneys_attended)
        name = row.Player

        for start, end in borders:
            gantt_data.append(
                {
                    "Player": name,
                    "Start": start,
                    "Finish": end,
                    "Champion": name,
                }
            )

    gantt_df = pd.DataFrame(gantt_data)

    fig = px.timeline(gantt_df, x_start="Start", x_end="Finish", y="Player", color="Champion")
    fig.update_yaxes(autorange="reversed")
    return fig


# Keys of the two search boxes in historical/search.py, so callbacks can clear them.
SEARCH_NAME_KEY = "search_name_part"
SEARCH_ID_KEY = "search_id_part"


def clear_other_search_boxes(keep_key: str, box_keys: tuple[str, ...]) -> None:
    """on_change callback for a page's search boxes: empty every box except the one just submitted.

    Each box searches one thing (name, player ID, bracket ID), so only one may hold text at a time. Pressing Enter in
    a box runs that search alone instead of losing to text left in another box. The page must not pass `value=` to
    these boxes (pre-fill through session state instead), or Streamlit warns when a callback sets them.
    """
    for key in box_keys:
        if key != keep_key:
            st.session_state[key] = ""


def add_player_id(player_id):
    st.session_state.player_id = player_id


def add_to_comparison(player_id, nicknames):
    # Clear the search boxes so the next player can be typed straight away; a callback runs before the
    # widgets are rebuilt, which is the one place Streamlit lets a widget's value be set.
    st.session_state[SEARCH_NAME_KEY] = ""
    st.session_state[SEARCH_ID_KEY] = ""
    if "comparison" in st.session_state:
        st.session_state.comparison.add(player_id)
        st.session_state.addee_map[player_id] = nicknames
    else:
        st.session_state.comparison = {player_id}
        st.session_state.addee_map = {player_id: nicknames}

    st.session_state.counter = st.session_state.counter + 1 if st.session_state.get("counter") else 1


def deprecated():
    st.info(
        "This page is now deprecated and won't be updated past the end of Champ era. If you use or like this page, please let the site admins know on discord."
    )


# The rain effect came from streamlit-extras, which was dropped because that one function pulled in about 28
# packages. Until rain is rebuilt or removed for good, the effect is off: pages.py skips the toggle and this is a no-op.
RAIN_EFFECT_AVAILABLE = False


def makeitrain(icon: str | None = None, after: datetime.date | None = None, before: datetime.date | None = None) -> None:
    """Make it rain with emojis during active rain periods. Currently a no-op (see RAIN_EFFECT_AVAILABLE)."""
    return
