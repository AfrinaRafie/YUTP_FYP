import streamlit as st
import pandas as pd
import plotly.express as px
import numpy as np
from styles import panel, BRAND


def show_engagement_page(
    df,
    selected_year,
    selected_month,
    selected_country,
    selected_category,
    selected_corporate,
    selected_corporate_name,
    selected_parent,
    show_title=True
):
    # Apply corporate parent filter only if the column exists
    if selected_parent and "corporate_parent" in df.columns:
        df = df[df["corporate_parent"].isin(selected_parent)]

    if show_title:
        st.markdown("<div class='page-title'>Donor Engagement Insights</div>", unsafe_allow_html=True)
    
    


    # =========================
    # APPLY FILTERS
    # =========================

    # Corporate subsidiary will always be the donor_name
    corp_name_col = "donor_name"

    eng_df = df.copy()

    # Campaign each gift belonged to (real data from the campaigns table)
    eng_df["event_name"] = eng_df["campaign_name"].fillna("General Giving")

    if selected_corporate_name:
        eng_df = eng_df[
            eng_df["donor_name"].isin(selected_corporate_name)
        ]

    camp_base = eng_df.copy()  # all years - used for "vs last year"

    if selected_year != "All":
        eng_df = eng_df[eng_df["year"] == selected_year]

    if selected_month:
        eng_df = eng_df[eng_df["month"].isin(selected_month)]

    if selected_country:
        eng_df = eng_df[eng_df["country"].isin(selected_country)]

    if selected_category:
        eng_df = eng_df[eng_df["donor_category"].isin(selected_category)]

    if selected_corporate:
        eng_df = eng_df[
            eng_df["corporate_core_business"].isin(selected_corporate)
        ]

    # =========================
    # CAMPAIGN PERFORMANCE (real campaigns table)
    # =========================
    # Period = selected year (or the latest year). "vs last year" compares the SAME months,
    # so a year that is still in progress is compared fairly.
    camp_year = int(camp_base["year"].max()) if selected_year == "All" else int(selected_year)
    last_month = int(camp_base.loc[camp_base["year"] == camp_year, "month"].max() or 12)
    months = selected_month if selected_month else list(range(1, last_month + 1))

    def campaign_totals(year):
        d = camp_base[(camp_base["year"] == year) & (camp_base["month"].isin(months))]
        return d.groupby("event_name").agg(raised=("donation_amount", "sum"),
                                           donors=("donor_id", "nunique"),
                                           gifts=("donation_amount", "size"))

    camp_now, camp_prev = campaign_totals(camp_year), campaign_totals(camp_year - 1)
    camp = camp_now.join(camp_prev[["raised"]].rename(columns={"raised": "prev"}), how="left").reset_index()
    camp["avg_gift"] = camp["raised"] / camp["gifts"]
    camp["vs_last_year"] = np.where(camp["prev"] > 0, (camp["raised"] / camp["prev"] - 1) * 100, np.nan)
    camp = camp.sort_values("raised", ascending=True)
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    camp_period = (f"{camp_year}" if len(months) == 12 else
                   f"{month_names[min(months) - 1]}–{month_names[max(months) - 1]} {camp_year}")

    fig_campaign = px.bar(
        camp, x="raised", y="event_name", orientation="h",
        color=np.where(camp["event_name"] == "General Giving", "General", "Campaign"),
        color_discrete_map={"Campaign": "#1D6F73", "General": "#8C9BAA"},
        text=camp["raised"].map(lambda v: f"RM {v / 1e6:,.1f}M" if v >= 1e6 else f"RM {v / 1e3:,.0f}k"),
        custom_data=["donors", "avg_gift"],
    )
    fig_campaign.update_traces(textposition="outside", cliponaxis=False,
                               hovertemplate="<b>%{y}</b><br>RM %{x:,.0f}<br>%{customdata[0]:,} donors"
                                             "<br>Average gift RM %{customdata[1]:,.0f}<extra></extra>")
    fig_campaign.update_layout(height=280, showlegend=False, xaxis_title=None, yaxis_title=None,
                               xaxis_showticklabels=False, margin=dict(r=70))

    # Campaigns that ran last year but fall outside this period (e.g. December's Year-End drive)
    not_yet = sorted(set(camp_base.loc[camp_base["year"] == camp_year - 1, "event_name"]) - set(camp["event_name"]))

    camp_table = camp.sort_values("raised", ascending=False)[
        ["event_name", "raised", "donors", "avg_gift", "vs_last_year"]]

    # =========================
    # ALUMNI MAP
    # =========================

    alumni_country = (
        eng_df[(eng_df["donor_category"] == "Alumni") & (eng_df["country"].notna())]
        .groupby("country")["donation_amount"]
        .sum()
        .reset_index()
    )

    fig_alumni_map = px.choropleth(
        alumni_country,
        locations="country",
        locationmode="country names",
        color="donation_amount",
        hover_name="country",
        title=None,
        color_continuous_scale=["#E3EFEF", "#1D6F73", "#0E2A3F"]
    )

    fig_alumni_map.update_layout(
        height=320,
        geo=dict(
            showland=True,
            landcolor="lightgrey",
            projection_scale=1.2,
            center=dict(lat=3, lon=101)
        )
    )
    fig_alumni_map.update_layout(coloraxis_colorbar_title=None)
    fig_alumni_map.update_coloraxes(colorbar_title=None)
    fig_alumni_map.for_each_annotation(lambda a: a.update(text=""))
    fig_alumni_map.update_layout(annotations=[])

    # Auto zoom when single country selected
    if selected_country and len(selected_country) == 1:
        fig_alumni_map.update_layout(
            geo=dict(projection_scale=3)
        )

    # =========================
    # CORPORATE INDUSTRY
    # =========================

    corp_df = eng_df[eng_df["donor_category"] == "Corporate"]

    # Ensure corporate_parent column exists but DO NOT overwrite it with donor names
    corp_df = corp_df.copy()

    if "corporate_parent" not in corp_df.columns:
        corp_df["corporate_parent"] = None

    # Only keep rows where corporate_parent exists for corporate analysis
    corp_df = corp_df[corp_df["corporate_parent"].notna()]

    # Clean data to prevent 'undefined' labels in charts
    corp_df = corp_df.dropna(subset=["corporate_core_business", "corporate_parent"])
    corp_df = corp_df[
        corp_df["corporate_core_business"].astype(str).str.strip() != ""
    ]
    corp_df["corporate_core_business"] = corp_df["corporate_core_business"].astype(str)
    corp_df["corporate_parent"] = corp_df["corporate_parent"].astype(str)

    corp_name_col = "corporate_parent"

    # Calculate total contribution per industry
    corp_breakdown = (
        corp_df.groupby("corporate_core_business")["donation_amount"]
        .sum()
        .reset_index()
    )

    corp_order = [
        "Education",
        "Energy",
        "Technology & Innovation",
        "Sustainability",
        "Community Development",
        "Healthcare",
        "Environment",
        "Social Impact",
        "Research & Development"
    ]

    corp_breakdown = (
        corp_breakdown
        .set_index("corporate_core_business")
        .reindex(corp_order, fill_value=0)
        .reset_index()
    )

    corp_breakdown = corp_breakdown.sort_values("donation_amount")
    fig_corp = px.bar(
        corp_breakdown,
        y="corporate_core_business",
        x="donation_amount",
        title=None,
        orientation="h",
        color_discrete_sequence=["#1D6F73"],
        text=corp_breakdown["donation_amount"].map(lambda v: f"RM {v/1e6:,.1f}M"),
    )
    fig_corp.update_traces(textposition="outside", cliponaxis=False,
                           hovertemplate="<b>%{y}</b><br>RM %{x:,.0f}<extra></extra>")
    fig_corp.update_xaxes(showticklabels=False, showgrid=False)
    fig_corp.update_layout(margin=dict(r=60))

    fig_corp.update_layout(
        xaxis_title=None,
        yaxis_title=None,
        legend_title=None,
        showlegend=False
    )
    fig_corp.update_layout(height=280)
    fig_corp.update_layout(title_font=dict(size=14))

    fig_corp.update_layout(title_x=0)
    fig_corp.update_traces(name="")
    fig_corp.for_each_annotation(lambda a: a.update(text=""))
    fig_corp.update_layout(annotations=[])
    for trace in fig_corp.data:
        trace.name = None

    # =========================
    # CORPORATE CONTRIBUTION LEADERBOARD
    # =========================

    corp_summary = (
        corp_df.groupby("corporate_parent", as_index=False)
        .agg(
            Total_Donation=("donation_amount", "sum"),
            Events_Sponsored=("event_name", "nunique"),
            Sample_Event=("event_name", "first")
        )
        .sort_values("Total_Donation", ascending=False)
    )

    fig_corp_leaderboard = px.bar(
        corp_summary.head(10),
        y="corporate_parent",
        x="Total_Donation",
        title=None,
        color_discrete_sequence=["#0E2A3F"],
        orientation="h",
        hover_data={
            "Events_Sponsored": True,
            "Sample_Event": True
        }
    )

    fig_corp_leaderboard.update_layout(
        xaxis_title=None,
        yaxis_title=None,
        legend_title=None,
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        title_font_size=14,
        showlegend=False
    )
    fig_corp_leaderboard.update_layout(height=280)
    fig_corp_leaderboard.update_layout(title_font=dict(size=14))

    fig_corp_leaderboard.update_layout(title_x=0)
    fig_corp_leaderboard.update_layout(yaxis=dict(autorange="reversed"), xaxis_tickprefix="RM ", xaxis_tickformat="~s")
    fig_corp_leaderboard.update_traces(name="")
    fig_corp_leaderboard.for_each_annotation(lambda a: a.update(text=""))
    fig_corp_leaderboard.update_layout(annotations=[])
    for trace in fig_corp_leaderboard.data:
        trace.name = None

    fig_corp_leaderboard.update_traces(
        hovertemplate="<b>%{y}</b><br>Total Donation: RM %{x:,.0f}<br>Campaigns supported: %{customdata[0]}"
    )

    # =========================
    # CORPORATE TABLE
    # =========================

    corporate_events = (
        corp_df
        .groupby([corp_name_col, "donor_name", "event_name", "year"])["donation_amount"]
        .sum()
        .reset_index()
        .sort_values("donation_amount", ascending=False)
    )

    corporate_events.rename(columns={
        corp_name_col: "Corporate Parent",
        "donor_name": "Corporate Subsidiary",
        "event_name": "Campaign",
        "year": "Year",
        "donation_amount": "Total Donation (RM)"
    }, inplace=True)

    # =========================
    # POWER BI STYLE GRID LAYOUT
    # =========================

    # ROW 1 - campaign performance
    with panel():
        st.markdown(f"### Campaign performance · {camp_period}")
        c_chart, c_table = st.columns([1, 1.25], gap="large")
        with c_chart:
            st.plotly_chart(fig_campaign, use_container_width=True)
        with c_table:
            st.dataframe(
                camp_table, hide_index=True, use_container_width=True,
                height=min(250, 38 + 35 * len(camp_table)),
                column_config={
                    "event_name": "Campaign",
                    "raised": st.column_config.NumberColumn("Raised", format="RM %,.0f"),
                    "donors": st.column_config.NumberColumn("Donors", format="%,d", width="small"),
                    "avg_gift": st.column_config.NumberColumn("Avg gift", format="RM %,.0f", width="small"),
                    "vs_last_year": st.column_config.NumberColumn("vs last yr", format="%+.0f%%", width="small"),
                })
            note = f"“vs last yr” compares the same months of {camp_year - 1}. General Giving = gifts outside a campaign."
            if not_yet:
                note += f" Not yet run in this period: {', '.join(not_yet)}."
            st.caption(note)

    # ROW 2
    col1, col2 = st.columns(2)

    with col1:
        with panel():
            st.markdown("### Alumni donations by country")
            st.plotly_chart(fig_alumni_map, use_container_width=True)

    with col2:
        with panel():
            st.markdown("### Corporate giving by sector")
            st.plotly_chart(fig_corp, use_container_width=True)

    # ROW 3
    with panel():
        st.markdown("### Top corporate contributors")
        st.plotly_chart(fig_corp_leaderboard, use_container_width=True)

    # ROW 4 (TABLE)
    with panel():
        st.markdown("### Corporate contributions by campaign")
        table = corporate_events.copy()
        if (table["Corporate Parent"] == table["Corporate Subsidiary"]).mean() > 0.8:
            table = table.drop(columns=["Corporate Subsidiary"]).rename(columns={"Corporate Parent": "Corporate donor"})
        st.dataframe(
            table,
            hide_index=True,
            use_container_width=True,
            height=300,
            column_config={"Total Donation (RM)": st.column_config.NumberColumn("Total donation", format="RM %,.0f"),
                           "Year": st.column_config.NumberColumn(format="%d")}
        )