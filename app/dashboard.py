"""Backhaul dashboard for fleet managers. Run:  streamlit run app/dashboard.py

Reads the warehouse read-only, so it can never change your data. The first four numbers come
from REAL truck GPS records (Kampala, 2015). The corridor tab is a SIMULATION and says so.
"""

from __future__ import annotations

import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from backhaul import config, warehouse  # noqa: E402
from backhaul.geo import RoadModel  # noqa: E402
from backhaul.scenario import make_scenario  # noqa: E402
from backhaul.simulate import simulate  # noqa: E402

BLUE, GREY = "#257de0", "#8c8c8c"
st.set_page_config(page_title="Backhaul", layout="wide")
cfg = config.load()
db = config.ROOT / cfg["warehouse"]
if not db.exists():
    st.title("Backhaul")
    st.info(
        "No warehouse yet. Put trips.csv and trucks.csv in data/inbox, run `python scripts/ingest.py`, "
        "then `python scripts/build.py`, then reload this page."
    )
    st.stop()
con = warehouse.connect(db, read_only=True)


def q(sql: str, params: list | None = None) -> pd.DataFrame:
    return con.execute(sql, params or []).df()


has_marts = not q("SELECT * FROM information_schema.tables WHERE table_name = 'mart_job_legs'").empty
st.title("Backhaul: how far do our trucks drive with nothing in them?")
tab1, tab2, tab3, tab4, tab5 = st.tabs(
    ["Summary for fleet managers", "Map", "Per truck", "Corridor simulation (SIMULATED)", "Data health"]
)

with tab1:
    if not has_marts:
        st.warning("No results yet. Run `python scripts/build.py`.")
    else:
        s = q("""SELECT count(*) AS jobs, count(DISTINCT truck_id) AS trucks, min(day) AS d0, max(day) AS d1,
                        sum(loaded_km) + sum(coalesce(empty_km, 0)) AS km,
                        sum(loaded_km_nearest) + sum(coalesce(empty_km_nearest, 0)) AS km_nearest,
                        sum(coalesce(empty_km, 0)) AS empty_km,
                        count(*) FILTER (WHERE plant <> nearest_plant) AS not_nearest
                 FROM mart_job_legs""").iloc[0]
        saved = s.km - s.km_nearest
        n_out = int(q("SELECT count(*) AS n FROM mart_outside_area").n[0])
        st.markdown(
            f"**From {s.d0:%d %b %Y} to {s.d1:%d %b %Y}, {int(s.trucks)} trucks did {int(s.jobs):,} jobs and drove "
            f"about {s.km:,.0f} km. {int(s.not_nearest):,} loads ({s.not_nearest / s.jobs:.0%}) went to the "
            f"farther treatment plant. Sending each load to the nearer plant would have saved about "
            f"{saved:,.0f} km ({saved / s.km:.0%}).**"
        )
        c1, c2, c3 = st.columns(3)
        c1.metric("Km driven per job", f"{s.km / s.jobs:.1f}")
        c2.metric("Empty km (plant back to next customer)", f"{s.empty_km:,.0f}")
        c3.metric(
            "Km saved if every load went to the nearer plant",
            f"{saved:,.0f}",
            f"{-saved / s.km:.0%} of all km",
            delta_color="inverse",
        )
        w = q("""SELECT date_trunc('week', day) AS week,
                        sum(loaded_km) + sum(coalesce(empty_km, 0)) AS "What happened",
                        sum(loaded_km_nearest) + sum(coalesce(empty_km_nearest, 0)) AS "Nearer plant (what-if)"
                 FROM mart_job_legs GROUP BY ALL ORDER BY week""")
        w = w.melt("week", var_name="series", value_name="km")
        st.altair_chart(
            alt.Chart(w)
            .mark_line(point=True, strokeWidth=2)
            .encode(
                x=alt.X("week:T", title="Week"),
                y=alt.Y("km:Q", title="Km driven that week"),
                color=alt.Color(
                    "series:N",
                    title=None,
                    scale=alt.Scale(domain=["What happened", "Nearer plant (what-if)"], range=[BLUE, GREY]),
                ),
                tooltip=[
                    alt.Tooltip("week:T", format="%d %b %Y"),
                    "series:N",
                    alt.Tooltip("km:Q", format=",.0f"),
                ],
            )
            .properties(height=320),
            width="stretch",
        )
        st.markdown(
            "**How to read this.** Each point is one week. The blue line is the distance the trucks really drove. "
            "The grey line is the same jobs if every load had gone to whichever treatment plant was closer.\n\n"
            "**Why half the km are empty, and why that is normal here.** A sludge truck fills up at a customer, "
            "drives to the plant, empties, and drives to the next customer with nothing in the tank. "
            "Nothing can be carried back, so the empty legs cannot be filled with return cargo. "
            "The lever is making the empty legs shorter: pick the nearer plant, and pick the next job near it.\n\n"
            "**What to do.** Ask why loads go to the farther plant. There may be good reasons (opening hours, "
            "queues, fees, a plant being full). If there are none, a simple rule could cut the distance.\n\n"
            "**Caveats.** Distances are straight lines times "
            f"{cfg['city_circuity']} for winding city roads, not road-network distances. The first job of each day "
            "starts from an unknown parking place, so its empty leg is not counted. "
            "The Lubigi plant location is approximate and needs checking on a map. "
            f"{n_out} jobs more than {cfg['max_km_from_plant']} km from both plants were set aside "
            "(out-of-town trips or GPS errors); see Data health."
        )

with tab2:
    if has_marts:
        m = q("SELECT lat, lon, plant FROM mart_job_legs USING SAMPLE 2000 ROWS (reservoir, 7)")
        m["color"] = m.plant.map({"Lubigi": BLUE}).fillna(GREY)
        st.markdown("Each dot is one job (up to 2,000 shown). Blue went to Lubigi, grey to Bugolobi.")
        st.map(m, latitude="lat", longitude="lon", color="color", size=40)
        st.dataframe(pd.DataFrame(cfg["plants"], index=["lat", "lon"]).T.rename_axis("plant"))

with tab3:
    if has_marts:
        t = q("""SELECT truck_id AS truck, count(*) AS jobs, count(DISTINCT day) AS working_days,
                        round((sum(loaded_km) + sum(coalesce(empty_km, 0))) / count(*), 1) AS km_per_job,
                        round(100.0 * count(*) FILTER (WHERE plant <> nearest_plant) / count(*), 0)
                            AS pct_to_farther_plant,
                        count(*) FILTER (WHERE speed_flag) AS gps_flags
                 FROM mart_job_legs GROUP BY ALL ORDER BY km_per_job DESC""")
        st.markdown(
            "Trucks with many km per job or a high share of loads to the farther plant are the first "
            "ones to ask about. GPS flags are jumps too fast to be real driving."
        )
        st.altair_chart(
            alt.Chart(t)
            .mark_bar(color=BLUE, cornerRadiusEnd=4)
            .encode(
                x=alt.X("km_per_job:Q", title="Km per job"),
                y=alt.Y("truck:N", sort="-x", title=None),
                tooltip=list(t.columns),
            )
            .properties(height=max(200, 18 * len(t))),
            width="stretch",
        )
        st.dataframe(t, hide_index=True, width="stretch")

with tab4:
    st.warning(
        "SIMULATED. This tab uses made-up loads on a Mombasa corridor to teach the idea of backhaul. "
        "It is not evidence about any real fleet."
    )
    share = st.slider("Return cargo available, as a share of outbound loads", 0.0, 1.0, 0.5, 0.25)

    @st.cache_data
    def run(share: float) -> pd.DataFrame:
        trucks, loads = make_scenario(n_trucks=15, n_days=40, backhaul_share=share, seed=cfg["seed"])
        road = RoadModel(cfg["circuity"])
        rows = [
            simulate(
                trucks,
                loads,
                road,
                p,
                max_pickup_km=cfg["max_pickup_km"],
                patience_days=cfg["patience_days"],
                km_per_day=cfg["km_per_day"],
            )
            for p in ("return_home", "optimal")
        ]
        out = pd.DataFrame(rows)[["policy", "empty_km_ratio", "service_rate"]]
        out["policy"] = out.policy.map({"return_home": "Drive home empty", "optimal": "Match a return load"})
        return out

    r = run(share)
    st.altair_chart(
        alt.Chart(r)
        .mark_bar(cornerRadiusEnd=4)
        .encode(
            x=alt.X("empty_km_ratio:Q", title="Share of km driven empty", axis=alt.Axis(format="%")),
            y=alt.Y("policy:N", title=None),
            color=alt.Color(
                "policy:N",
                legend=None,
                scale=alt.Scale(domain=["Drive home empty", "Match a return load"], range=[GREY, BLUE]),
            ),
            tooltip=[
                "policy",
                alt.Tooltip("empty_km_ratio:Q", format=".0%"),
                alt.Tooltip("service_rate:Q", format=".0%"),
            ],
        )
        .properties(height=140),
        width="stretch",
    )
    st.markdown(
        "Move the slider to 0: with no return cargo, matching cannot help. That is the Kampala situation. "
        "With more return cargo, matching cuts empty km. The lever depends on the business."
    )

with tab5:
    st.subheader("Every file the ingestor has seen")
    st.dataframe(
        q(
            "SELECT received_at, status, kind, rows_loaded, file_name, reason FROM ops_file_ledger "
            "ORDER BY received_at DESC"
        ),
        hide_index=True,
        width="stretch",
    )
    st.dataframe(
        q(
            "SELECT count(*) AS jobs, count(DISTINCT truck_id) AS trucks, min(ts) AS first, max(ts) AS last "
            "FROM fact_job"
        ),
        hide_index=True,
    )
    if has_marts:
        n_flags = int(q("SELECT count(*) AS n FROM mart_job_legs WHERE speed_flag").n[0])
        st.caption(
            f"GPS flags: {n_flags} jobs where the truck would have needed more than {cfg['max_city_kmh']} km/h. "
            "They are kept, but worth checking."
        )
        st.subheader("Jobs set aside as outside the service area")
        st.dataframe(q("SELECT * FROM mart_outside_area ORDER BY ts"), hide_index=True, width="stretch")
