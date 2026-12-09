"""
pages/ai_insights.py - AI Donor Insights (staff view)

What staff see                 What powers it (for developers)
------------------------------ ---------------------------------------------------
Donor outlook                  Random Forest likelihood + value model + K-Means
                               segments + SHAP "key factors" (ai/train_models.py)
Scenario planner               the same trained model, re-scored live
AI briefing                    Gemini, using only figures from the database
Ask the data                   Gemini text-to-SQL on a read-only connection
"""

import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai.features import CATEGORIES, build_features, load_tables  # noqa: E402
from database import DB_NAME  # noqa: E402
from styles import panel, BAND_COLORS, GOLD, NAVY, SEGMENT_COLORS, TEAL, kpi_strip, page_header, section  # noqa: E402

BAND_LABEL = {"High Potential": "High", "Moderate Potential": "Moderate", "Low Potential": "Low"}
BAND_DOT = {"High Potential": "🟢", "Moderate Potential": "🟡", "Low Potential": "🔴"}

NEXT_STEP = {
    "Loyal Champions": "Thank personally",
    "Regular Supporters": "Ask to upgrade",
    "New & Growing": "Welcome & invite",
    "Lapsed": "Win back",
}
PLAYBOOK = {
    "Loyal Champions": "Thank them personally, share an impact report and invite them to lead or champion the next campaign.",
    "Regular Supporters": "Keep the habit going with impact updates, then ask for an upgrade such as monthly giving.",
    "New & Growing": "Show the impact of their first gifts and invite them to their first YUTP event.",
    "Lapsed": "Send a short appreciation note with an invitation to Alumni Homecoming or the next campaign.",
}


def _date(s):
    return pd.Timestamp(s).strftime("%-d %b %Y")


@st.cache_resource
def load_model():
    return joblib.load(ROOT / "models" / "likelihood_model.joblib")


@st.cache_data
def load_metrics():
    return json.loads((ROOT / "models" / "metrics.json").read_text())


@st.cache_data
def load_current_features(snapshot):
    donors, gifts, events = load_tables(DB_NAME)
    return build_features(donors, gifts, events, snapshot)


def show_ai_page(df, likelihood_filter, selected_category, search_name, selected_country, selected_corporate,
                 selected_year, selected_amount_range, selected_ai_confidence, selected_fund_category,
                 selected_last_donate_year):

    if "predicted_likelihood" not in df.columns or df["predicted_likelihood"].isna().all():
        page_header("AI Donor Insights")
        st.warning("Donor predictions are not available yet. Ask the system administrator to refresh the "
                   "predictions (python ai/train_models.py), then reload this page.")
        return

    metrics = load_metrics()
    start, end = [x.strip() for x in metrics["prediction_window"].split(" to ")]
    page_header("AI Donor Insights",
                f"Who is likely to give between {_date(start)} and {_date(end)}, and what to do next · "
                f"based on records up to {_date(metrics['snapshot_date'])}")

    # ---- one row per donor --------------------------------------------------
    df = df.copy()
    df["donation_date"] = pd.to_datetime(df["donation_date"], errors="coerce")
    donors = (df.groupby("donor_id")
              .agg(donor_name=("donor_name", "first"), donor_category=("donor_category", "first"),
                   country=("country", "first"), corporate_core_business=("corporate_core_business", "first"),
                   total_donated=("donation_amount", "sum"), last_gift=("donation_date", "max"),
                   likelihood=("predicted_likelihood", "first"), band=("likelihood_band", "first"),
                   expected_rm=("predicted_amount_12m", "first"), segment=("segment", "first"),
                   at_risk=("at_risk_high_value", "first"), preferred_fund=("predicted_interest_area", "first"),
                   top_reasons=("top_reasons", "first"))
              .reset_index()
              .dropna(subset=["likelihood"]))
    donors["likelihood_pct"] = (donors["likelihood"] * 100).round(0)
    donors["last_donate_year"] = donors["last_gift"].dt.year

    view = donors
    if search_name:
        view = view[view["donor_name"].str.contains(search_name, case=False, na=False)]
    if selected_category:
        view = view[view["donor_category"].isin(selected_category)]
    if selected_country:
        view = view[view["country"].isin(selected_country)]
    if selected_corporate:
        view = view[view["corporate_core_business"].isin(selected_corporate)]
    if selected_fund_category:
        view = view[view["preferred_fund"].isin(selected_fund_category)]
    if selected_last_donate_year:
        view = view[view["last_donate_year"].isin(selected_last_donate_year)]
    if selected_ai_confidence:
        view = view[view["band"].isin(selected_ai_confidence)]
    if likelihood_filter > 0:
        view = view[view["likelihood_pct"] >= likelihood_filter]

    tab_outlook, tab_plan, tab_brief, tab_ask = st.tabs(
        ["Donor outlook", "Scenario planner", "AI briefing", "Ask the data"])

    # =======================================================================
    # DONOR OUTLOOK
    # =======================================================================
    with tab_outlook:
        exp = view["expected_rm"].sum()
        if len(view) > 1:
          kpi_strip([
            ("Likely to give", f"{(view['band'] == 'High Potential').sum():,}", "donors with 70%+ likelihood"),
            ("Expected giving", f"RM {exp / 1e6:,.1f}M" if exp >= 1e6 else f"RM {exp:,.0f}", "next 12 months"),
            ("Major donors at risk", f"{int(view['at_risk'].sum()):,}", "big past givers, now unlikely"),
            ("Lapsed to win back", f"{(view['segment'] == 'Lapsed').sum():,}", "no recent giving"),
          ])

        # --- one donor in focus -------------------------------------------------
        if search_name and not view.empty:
            d = view.sort_values("likelihood", ascending=False).iloc[0]
            with panel():
                section(d["donor_name"], f"{d['donor_category']} · {d['country']}")
                left, right = st.columns([1, 1.35], gap="large")
                with left:
                    kpi_strip([
                        ("Likelihood to give", f"{d['likelihood_pct']:.0f}%", BAND_LABEL.get(d["band"], "")),
                        ("Expected (12 mo)", f"RM {d['expected_rm']:,.0f}", d["segment"]),
                    ])
                    st.markdown(f"**Given so far:** RM {d['total_donated']:,.0f} · last gift "
                                f"{d['last_gift']:%-d %b %Y}  \n**Usually supports:** {d['preferred_fund']}")
                    if d["at_risk"] == 1:
                        st.warning("Major donor at risk - contact within the next two weeks.")
                        step = ("Call personally to thank them for past support, share the impact of their gifts "
                                f"to {d['preferred_fund']}, and invite them to the next YUTP event.")
                    else:
                        step = PLAYBOOK.get(d["segment"], "")
                    st.success(f"**Suggested next step:** {step}")
                with right:
                    reasons = pd.DataFrame(json.loads(d["top_reasons"]))
                    reasons["effect"] = np.where(reasons["impact"] > 0, "Raises the score", "Lowers the score")
                    reasons["label"] = reasons["text"].str[0].str.upper() + reasons["text"].str[1:]
                    section("Key factors behind this score")
                    fig = px.bar(reasons.iloc[::-1], x="impact", y="label", orientation="h", color="effect",
                                 color_discrete_map={"Raises the score": "#2E7D4F", "Lowers the score": "#B3412E"})
                    fig.update_layout(height=220, xaxis_title=None, yaxis_title=None, xaxis_showticklabels=False,
                                      legend=dict(orientation="h", y=-0.15), legend_title_text="",
                                      margin=dict(t=5, l=0, r=0, b=0))
                    st.plotly_chart(fig, width="stretch")
            if len(view) > 1:
                st.caption(f"{len(view)} donors match “{search_name}”. Showing the most likely one; "
                           "all matches are in the list below.")

        # --- priority list ----------------------------------------------------------
        with panel():
            head_l, head_r = st.columns([2.2, 1])
            sort_by = head_r.selectbox("Sort by", ["Expected giving", "Likelihood to give", "Major donors at risk first"],
                                       label_visibility="collapsed", key="priority_sort")
            with head_l:
                section("Donor priority list", f"{len(view):,} donor{'s' if len(view) != 1 else ''} · sorted by {sort_by.lower()}")
            if sort_by == "Expected giving":
                table = view.sort_values("expected_rm", ascending=False).copy()
            elif sort_by == "Likelihood to give":
                table = view.sort_values(["likelihood", "expected_rm"], ascending=False).copy()
            else:
                table = view.assign(_r=view["at_risk"] * view["total_donated"]).sort_values(
                    ["_r", "expected_rm"], ascending=False).copy()
            table["Outlook"] = table["band"].map(lambda b: f"{BAND_DOT.get(b, '')} {BAND_LABEL.get(b, b)}")
            table["Next step"] = table["segment"].map(NEXT_STEP)
            table.loc[table["at_risk"] == 1, "Next step"] = "⚠️ Call now"
            st.dataframe(
                table[["donor_name", "donor_category", "likelihood_pct", "Outlook", "expected_rm", "segment",
                       "Next step", "preferred_fund", "last_gift", "country"]],
                column_config={
                    "donor_name": "Donor", "donor_category": "Category",
                    "likelihood_pct": st.column_config.ProgressColumn("Likelihood", format="%d%%",
                                                                      min_value=0, max_value=100),
                    "expected_rm": st.column_config.NumberColumn("Expected (12 mo)", format="RM %,.0f"),
                    "segment": "Segment", "preferred_fund": "Usually supports",
                    "last_gift": st.column_config.DateColumn("Last gift", format="D MMM YYYY"),
                    "country": "Country",
                },
                hide_index=True, width="stretch", height=min(360, 38 + 35 * max(len(table), 1)))
            st.caption("Search a donor name in the sidebar to see the key factors behind their score.")

        # Group charts only make sense for a group of donors (hidden when one donor is searched)
        if len(view) >= 10:
            col_a, col_b = st.columns(2)
            with col_a, panel():
                section("Donor segments", "grouped by giving behaviour")
                seg = (view.groupby("segment").agg(donors=("donor_id", "size"), expected=("expected_rm", "sum"),
                                                   likelihood=("likelihood_pct", "mean")).reset_index())
                seg["segment"] = pd.Categorical(seg["segment"], list(SEGMENT_COLORS), ordered=True)
                seg = seg.sort_values("segment")
                fig = px.bar(seg, x="donors", y="segment", orientation="h", color="segment",
                             color_discrete_map=SEGMENT_COLORS, text="donors", custom_data=["expected", "likelihood"])
                fig.update_traces(textposition="outside", cliponaxis=False,
                                  hovertemplate="<b>%{y}</b><br>%{x} donors<br>Expected RM %{customdata[0]:,.0f}"
                                                "<br>Average likelihood %{customdata[1]:.0f}%<extra></extra>")
                fig.update_yaxes(categoryorder="array", categoryarray=list(SEGMENT_COLORS)[::-1])
                fig.update_layout(height=270, showlegend=False, xaxis_title=None, yaxis_title=None,
                                  xaxis_showgrid=False, xaxis_showticklabels=False, margin=dict(r=50))
                st.plotly_chart(fig, width="stretch")
            with col_b, panel():
                section("Likelihood to give", "number of donors at each level")
                fig = px.histogram(view, x="likelihood_pct", color="band", nbins=20, color_discrete_map=BAND_COLORS,
                                   category_orders={"band": list(BAND_COLORS)})
                fig.for_each_trace(lambda t: t.update(name=BAND_LABEL.get(t.name, t.name)))
                fig.update_layout(height=270, xaxis_title="Likelihood (%)", yaxis_title=None, bargap=0.08,
                                  legend=dict(orientation="h", y=1.12, x=0), legend_title_text="")
                st.plotly_chart(fig, width="stretch")

            with panel():
                section("Largest expected gifts", "next 12 months")
                top = view.nlargest(10, "expected_rm").iloc[::-1]
                fig = px.bar(top, x="expected_rm", y="donor_name", orientation="h", color="segment",
                             color_discrete_map=SEGMENT_COLORS,
                             text=top["expected_rm"].map(lambda v: f"RM {v / 1000:,.0f}k"))
                fig.update_traces(textposition="outside", cliponaxis=False)
                fig.update_yaxes(categoryorder="array", categoryarray=top["donor_name"].tolist())
                fig.update_layout(height=340, xaxis_title=None, yaxis_title=None, xaxis_showticklabels=False,
                                  xaxis_showgrid=False, legend=dict(orientation="h", y=1.08, x=0),
                                  legend_title_text="", margin=dict(r=70))
                st.plotly_chart(fig, width="stretch")

    # =======================================================================
    # SCENARIO PLANNER
    # =======================================================================
    with tab_plan:
        X_now = load_current_features(metrics["snapshot_date"])
        bundle = load_model()
        model, feats = bundle["model"], bundle["features"]

        options = view.sort_values("likelihood", ascending=False)
        names = options["donor_name"].tolist()
        if not names:
            st.info("No donors match the current filters. Clear a filter in the sidebar to plan a scenario.")
        else:
            # start on a donor with room to improve
            default = next((i for i, b in enumerate(options["band"]) if b == "Moderate Potential"), 0)
            top_l, top_r = st.columns([1.3, 1])
            with top_l:
                section("Plan an engagement", "change what you could influence and see the new outlook")
                who = st.selectbox("Donor", names, index=default, key="whatif_donor")
            donor_id = options.loc[options["donor_name"] == who, "donor_id"].iloc[0]
            base = X_now.loc[str(donor_id)].copy()

            with panel():
                s1, s2, s3 = st.columns(3, gap="large")
                recency = s1.slider("Days since last gift", 0, 2500, int(base["recency_days"]), step=5)
                gifts12 = s1.slider("Gifts in the last 12 months", 0, 24, int(base["gifts_12m"]))
                amt12 = s2.number_input("Amount given in the last 12 months (RM)", 0, 5_000_000,
                                        int(round(np.expm1(base["amount_12m_log"]))), step=100)
                events12 = s2.slider("Events attended in the last 12 months", 0, 6, int(base["events_12m"]))
                ev_days = s3.slider("Days since last event", 0, 3650, int(min(base["days_since_event"], 3650)),
                                    step=10)
                category = s3.selectbox("Donor category", CATEGORIES,
                                        index=CATEGORIES.index(next(c for c in CATEGORIES if base[f"cat_{c}"] == 1)))

            new = base.copy()
            new["recency_days"] = recency
            new["gifts_12m"] = gifts12
            new["frequency"] = max(base["frequency"], gifts12)
            new["amount_12m_log"] = np.log1p(amt12)
            new["events_12m"] = events12
            new["events_total"] = max(base["events_total"], events12)
            new["days_since_event"] = ev_days
            for c in CATEGORIES:
                new[f"cat_{c}"] = int(c == category)

            p_old = float(np.clip(model.predict_proba(base[feats].to_frame().T)[0, 1], 0.01, 0.99))
            p_new = float(np.clip(model.predict_proba(new[feats].to_frame().T)[0, 1], 0.01, 0.99))
            change = (p_new - p_old) * 100

            g1, g2 = st.columns([1.15, 1], gap="large")
            with g1, panel():
                fig = go.Figure(go.Indicator(
                    mode="gauge+number", value=p_new * 100,
                    number={"suffix": "%", "valueformat": ".0f", "font": {"size": 46, "color": NAVY}},
                    gauge={"axis": {"range": [0, 100], "tickvals": [0, 40, 70, 100], "tickcolor": "#C8D1D8"},
                           "bar": {"color": NAVY, "thickness": 0.28},
                           "bgcolor": "white", "borderwidth": 0,
                           "steps": [{"range": [0, 40], "color": "#F3DCD6"}, {"range": [40, 70], "color": "#F7E8C6"},
                                     {"range": [70, 100], "color": "#D7EBDD"}],
                           "threshold": {"line": {"color": GOLD, "width": 4}, "thickness": 0.9,
                                         "value": p_old * 100}}))
                fig.update_layout(height=250, margin=dict(t=20, b=0, l=30, r=30))
                st.plotly_chart(fig, width="stretch")
                st.caption("Gold marker = today's outlook. Dark bar = outlook in your scenario.")
            with g2:
                kpi_strip([("Today", f"{p_old:.0%}", "current outlook"),
                           ("In this scenario", f"{p_new:.0%}", f"{change:+.0f} points")])
                if change >= 5:
                    st.success(f"Worth pursuing: this plan lifts {who.split(' bin')[0].split(' binti')[0]}'s "
                               f"likelihood by {change:.0f} points.")
                elif change <= -5:
                    st.error("In this scenario the donor becomes less likely to give.")
                else:
                    st.info("Little change. Recent gifts and time since the last gift move the outlook most.")
            st.caption("Scenarios are for planning only. They do not change the saved donor outlook.")

    # =======================================================================
    # AI BRIEFING
    # =======================================================================
    with tab_brief:
        top_l, top_r = st.columns([3, 1])
        with top_l:
            section("Monthly donor briefing", "a written summary of the current outlook for management")
        with top_r:
            make = st.button("Generate briefing", type="primary", width="stretch")
        if make:
            with st.spinner("Writing the briefing..."):
                try:
                    from ai.llm import generate_insight_summary
                    text, _ = generate_insight_summary()
                    st.session_state["ai_summary"] = (text, pd.Timestamp.now().strftime("%-d %b %Y, %H:%M"))
                except Exception as e:
                    st.error(f"The briefing could not be generated right now ({e}). Try again in a minute.")
        if "ai_summary" in st.session_state:
            text, when = st.session_state["ai_summary"]
            with panel():
                st.markdown(text)
            c1, c2 = st.columns([3, 1])
            c1.caption(f"Generated {when} from the current donor records. Review before sharing.")
            c2.download_button("Download briefing", text, file_name="YUTP_donor_briefing.md", width="stretch")
        else:
            st.info("Click **Generate briefing** for a summary of key findings, donors to act on and "
                    "recommended actions.")

    # =======================================================================
    # ASK THE DATA
    # =======================================================================
    with tab_ask:
        section("Ask the data", "type a question in plain English")
        if "chat" not in st.session_state:
            st.session_state.chat = []

        examples = ["Top 5 corporate donors in 2025", "Donors in each segment",
                    "Best fund during Ramadan", "Major donors at risk in Singapore"]
        clicked = None
        for col, ex in zip(st.columns(len(examples)), examples):
            if col.button(ex, key=f"ex_{ex}", width="stretch"):
                clicked = ex

        with panel(height=440):
            if not st.session_state.chat:
                st.caption("Answers come from the donor database. Try one of the questions above.")
            for msg in st.session_state.chat:
                with st.chat_message(msg["role"], avatar="🧑‍💼" if msg["role"] == "user" else "📊"):
                    st.markdown(msg["content"])
                    if msg.get("data") is not None and len(msg["data"]):
                        st.dataframe(msg["data"], hide_index=True, width="stretch")
                    if msg.get("sql"):
                        with st.expander("How this was calculated"):
                            st.code(msg["sql"], language="sql")

        question = st.chat_input("Ask about donors, donations, campaigns or events", key="ask_yutp") or clicked
        if question:
            from ai.llm import ask_data
            history = [m["content"] for m in st.session_state.chat if m["role"] == "user"]
            st.session_state.chat.append({"role": "user", "content": question})
            with st.spinner("Looking it up..."):
                r = ask_data(question, history=history)
            if r["error"]:
                st.session_state.chat.append({"role": "assistant", "content": f"I couldn't answer that: {r['error']}"})
            else:
                st.session_state.chat.append({"role": "assistant", "content": r["answer"], "sql": r["sql"],
                                              "data": r["data"].head(50) if r["data"] is not None else None})
            st.rerun()

        if st.session_state.chat and st.button("Clear conversation"):
            st.session_state.chat = []
            st.rerun()
