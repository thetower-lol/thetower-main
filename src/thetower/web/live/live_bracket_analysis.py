import logging
import os
from time import perf_counter

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from thetower.backend.tourney_results.formatting import format_wave
from thetower.backend.tourney_results.league_rules import get_league_rules
from thetower.backend.tourney_results.shun_config import include_shun_enabled_for
from thetower.backend.tourney_results.sus_config import include_sus_enabled_for
from thetower.web.live.data_ops import (
    get_bracket_stats,
    get_latest_bracket_filtered_df,
    require_tournament_data,
    tie_positions,
    whole_percent_shares,
)
from thetower.web.live.ui_components import render_data_status, setup_common_ui

# Wave bins of the top-positions histogram
HISTOGRAM_BINS = 40


def show_bracket_table(ldf: pd.DataFrame, bracket_id: str) -> None:
    """Render one bracket's players numbered by their place within the bracket."""
    bracket_df = ldf[ldf.bracket == bracket_id][["real_name", "wave", "datetime"]]
    bracket_df.insert(0, "#", tie_positions(bracket_df["wave"]))
    st.dataframe(bracket_df.style.format(format_wave, subset=["wave"]), hide_index=True)


@require_tournament_data
def bracket_analysis():
    st.markdown("# Live Bracket Analysis")
    logging.info("Starting live bracket analysis")
    t2_start = perf_counter()

    options, league, is_mobile = setup_common_ui()
    rules = get_league_rules(league)

    render_data_status(league, "live_bracket_analysis")

    # Latest snapshot standings — everything on this page derives from them. Only fullish brackets
    # (>= 28 players) count, before and after entry closes: a bracket that never filled would always
    # win "lowest total" and "lowest median".
    include_shun = include_shun_enabled_for("live_bracket_analysis")
    include_sus = include_sus_enabled_for("live_bracket_analysis")
    ldf = get_latest_bracket_filtered_df(league, include_shun, include_sus).sort_values("wave", ascending=False)
    bracket_sizes = ldf.groupby("bracket", observed=True)["player_id"].transform("nunique")
    ldf = ldf[bracket_sizes >= 28]

    if ldf.empty:
        st.info("No brackets have filled yet.")
        return

    # Get bracket statistics
    bracket_stats = get_bracket_stats(ldf)
    if os.environ.get("HIDDEN_FEATURES"):
        st.write(f"Total closed brackets until now: {bracket_stats['total_brackets']}")

    # Calculate top positions for each bracket more efficiently
    def get_top_n(group, n):
        return group.nlargest(n).iloc[-1] if len(group) >= n else None

    group_by_bracket = ldf.groupby("bracket", observed=True).wave
    stats_dict = {f"Top {n}": group_by_bracket.apply(lambda x: get_top_n(x, n)) for n in [1, 4, 10, 15]}

    # One column of waves per top position, one row per bracket
    stats_df = pd.DataFrame(stats_dict)

    # Binned and rounded to whole percents here, not by plotly in the browser: a histogram trace carries
    # one raw value per bracket, and exact shares divide back to the bracket count, which the public
    # site must not reveal
    all_waves = stats_df.to_numpy(dtype=float).ravel()
    edges = np.histogram_bin_edges(all_waves[~np.isnan(all_waves)], bins=HISTOGRAM_BINS)
    fig1 = go.Figure()
    for position in stats_df.columns:
        counts, _ = np.histogram(stats_df[position].dropna().astype(float), bins=edges)
        shares = whole_percent_shares(counts)
        shown = shares > 0
        fig1.add_trace(
            go.Bar(
                x=((edges[:-1] + edges[1:]) / 2)[shown],
                y=shares[shown],
                width=np.diff(edges)[shown],
                name=position,
                opacity=0.7,
                customdata=np.column_stack([edges[:-1], edges[1:]])[shown],
                hovertemplate="%{customdata[0]:.0f}–%{customdata[1]:.0f}: %{y:.0f}%",
            )
        )

    fig1.update_xaxes(title_text="Wave Reached")
    fig1.update_yaxes(title_text="% of brackets")
    fig1.update_layout(
        title="Distribution of Top Positions per Bracket",
        barmode="overlay",
        height=300,
        margin=dict(l=20, r=20, t=40, b=20),
        legend=dict(title_text="Position", yanchor="top", y=0.99, xanchor="right", x=0.99),
    )
    st.plotly_chart(fig1, width="stretch")

    # Display bracket statistics in columns
    cols = st.columns(2 if not is_mobile else 1)

    with cols[0]:
        st.write(f"Highest total waves: {bracket_stats['highest_total']}")
        show_bracket_table(ldf, bracket_stats["highest_total"])

        st.write(f"Lowest total waves: {bracket_stats['lowest_total']}")
        show_bracket_table(ldf, bracket_stats["lowest_total"])

    with cols[1]:
        st.write(f"Highest median waves: {bracket_stats['highest_median']}")
        show_bracket_table(ldf, bracket_stats["highest_median"])

        st.write(f"Lowest median waves: {bracket_stats['lowest_median']}")
        show_bracket_table(ldf, bracket_stats["lowest_median"])

    # --- Salt Ranking ---
    st.markdown("---")
    st.markdown("## 🧂 Salt Ranking")
    st.caption("The brackets where the promotion/relegation cutoffs were hardest to reach this tournament.")

    salt_cols = st.columns(2 if not is_mobile else 1)

    with salt_cols[0]:
        if rules.promote_cutoff is None:
            st.info(f"{league} is the top tier — players cannot be promoted further.")
        elif bracket_stats["hardest_promotion"] is not None:
            bracket_id = bracket_stats["hardest_promotion"]
            wave = bracket_stats["hardest_promotion_wave"]
            st.write(f"**Hardest Promotion** — last-promoted wave: **{format_wave(wave)}**")
            st.caption(f"Bracket: {bracket_id}")
            show_bracket_table(ldf, bracket_id)
        else:
            st.info("Not enough data for promotion bracket (need at least 4 players per bracket).")

    with salt_cols[1] if not is_mobile else salt_cols[0]:
        if rules.relegate_cutoff is None:
            st.info(f"{league} is a protected tier — players cannot be demoted from it.")
        elif bracket_stats["hardest_relegation"] is not None:
            bracket_id = bracket_stats["hardest_relegation"]
            wave = bracket_stats["hardest_relegation_wave"]
            st.write(f"**Hardest Relegation** — first-demoted wave: **{format_wave(wave)}**")
            st.caption(f"Bracket: {bracket_id}")
            show_bracket_table(ldf, bracket_id)
        else:
            st.info("Not enough data for relegation bracket (need at least 25 players per bracket).")

    # --- Spoon Ranking ---
    st.markdown("---")
    st.markdown("## 🥄 Spoon Ranking")
    st.caption("The brackets where the promotion/relegation cutoffs were easiest to reach this tournament.")

    spoon_cols = st.columns(2 if not is_mobile else 1)

    with spoon_cols[0]:
        if rules.promote_cutoff is None:
            st.info(f"{league} is the top tier — players cannot be promoted further.")
        elif bracket_stats["easiest_promotion"] is not None:
            bracket_id = bracket_stats["easiest_promotion"]
            wave = bracket_stats["easiest_promotion_wave"]
            st.write(f"**Easiest Promotion** — last-promoted wave: **{format_wave(wave)}**")
            st.caption(f"Bracket: {bracket_id}")
            show_bracket_table(ldf, bracket_id)
        else:
            st.info("Not enough data for promotion bracket (need at least 4 players per bracket).")

    with spoon_cols[1] if not is_mobile else spoon_cols[0]:
        if rules.relegate_cutoff is None:
            st.info(f"{league} is a protected tier — players cannot be demoted from it.")
        elif bracket_stats["easiest_relegation"] is not None:
            bracket_id = bracket_stats["easiest_relegation"]
            wave = bracket_stats["easiest_relegation_wave"]
            st.write(f"**Easiest Relegation** — first-demoted wave: **{format_wave(wave)}**")
            st.caption(f"Bracket: {bracket_id}")
            show_bracket_table(ldf, bracket_id)
        else:
            st.info("Not enough data for relegation bracket (need at least 25 players per bracket).")

    # Log execution time
    t2_stop = perf_counter()
    logging.info(f"Full live_bracket_analysis for {league} took {t2_stop - t2_start}")


bracket_analysis()
