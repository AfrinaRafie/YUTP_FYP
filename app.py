import streamlit as st
import pandas as pd
import plotly.express as px
import os
from auth import authenticate_user
from styles import panel, load_css, page_header, kpi_strip, section, BRAND

st.set_page_config(page_title="YUTP Donor Intelligence", page_icon="YUTPlogo.jpg", layout="wide",
                   initial_sidebar_state="expanded")
load_css()



# -----------------------------
# SESSION INITIALIZATION
# -----------------------------

if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

if "user_role" not in st.session_state:
    st.session_state.user_role = None

def login_page():
    import re

    st.markdown("""
    <style>
    .login-brand{background:#0E2A3F;border-radius:16px;padding:44px 40px;color:#fff;height:100%;
                 box-shadow:inset 0 -5px 0 #C9A227;min-height:352px;display:flex;flex-direction:column;justify-content:space-between}
    .login-brand h1{color:#fff !important;font-size:34px !important;line-height:1.15;margin:0 0 14px 0 !important}
    .login-brand p{color:#B9C7D3;font-size:15px;line-height:1.6;max-width:36ch}
    .login-brand .foot{color:#8FA5B6;font-size:13px}
    </style>""", unsafe_allow_html=True)

    st.markdown("<div style='height:6vh'></div>", unsafe_allow_html=True)
    _, brand_col, form_col, _ = st.columns([0.4, 1.15, 1, 0.4], gap="large")

    with brand_col:
        st.markdown("""
        <div class="login-brand">
          <div>
            <h1>YUTP Donor Intelligence</h1>
            <p>Donor insights for the Yayasan UTP team.</p>
          </div>
          <div class="foot">Yayasan Universiti Teknologi PETRONAS<br>
            <span style="opacity:.75">Academic project · simulated data · not an official YUTP system</span></div>
        </div>""", unsafe_allow_html=True)

    with form_col:
        st.markdown("### Sign in")
        login_container = panel()

        with login_container:

            # Ensure no logo or st.image is displayed in the login container

            user_type = st.radio(
                "I am",
                ["YUTP Internal Staff", "Registered Donor"],
                horizontal=True
            )

            if user_type == "YUTP Internal Staff":
                username = st.text_input("Staff Email (@utp.my)")
                password = st.text_input("Password", type="password")
            else:
                username = st.text_input("Login ID (IC / Passport / Corporate Donor ID)")
                password = None

            if st.button("Sign in", type="primary", use_container_width=True):
                if user_type == "YUTP Internal Staff":
                    # --------------------------------
                    # CASE 1: Staff login using @utp.my
                    # --------------------------------
                    if username.endswith("@utp.my"):
                        user = authenticate_user(username, password)

                        if user:
                            st.session_state.logged_in = True
                            st.session_state.user_role = user["role"]
                            st.session_state.username = username
                            st.rerun()  # open the dashboard immediately (no second click)
                        else:
                            st.error("Invalid staff email or password")
                    else:
                        st.error("Invalid staff email format")
                elif user_type == "Registered Donor":
                    # --------------------------------
                    # Donor login (IC / Passport / Corporate ID)
                    # --------------------------------
                    try:
                        from database import get_connection
                        conn = get_connection()
                        cursor = conn.cursor()

                        # Check login_id first (corporate IDs), then donor_id (IC numbers)
                        cursor.execute(
                            """
                            SELECT donor_id FROM donors
                            WHERE login_id = ? OR donor_id = ?
                            """,
                            (username, username)
                        )

                        donor = cursor.fetchone()
                        conn.close()

                        if donor:
                            st.session_state.logged_in = True
                            st.session_state.user_role = "donor"
                            st.session_state.username = username
                            st.rerun()
                        else:
                            st.error("Donor login ID not found in records")

                    except Exception as e:
                        if type(e).__name__ in ("RerunException", "StopException"):
                            raise
                        st.error("Unable to verify donor login")

# ==========================
# LOGIN GATE
# ==========================

if not st.session_state.logged_in:
    # Hide sidebar on login page
    st.markdown(
        """
        <style>
        [data-testid="stSidebar"] {display: none;}
        </style>
        """,
        unsafe_allow_html=True
    )

    login_page()
    st.stop()

# CATEGORY COLOR MAP FOR CONSISTENT VISUALIZATION

CATEGORY_COLOR_MAP = {
    "Alumni": "#122741",      # Dark navy
    "Corporate": "#326b71",   # Teal
    "Individual": "#568b87",  # Mid teal
    "Staff": "#b5d1a9"        # Very light teal
}

# 3. Load data (donors + donations + engagement + AI predictions)
# =========================
# The AI is trained OFFLINE by ai/train_models.py, which writes its results to the
# ai_predictions table. The dashboard only reads those results - no fake formulas,
# no random values, no hidden fallback "pseudo-AI".
# =========================

import numpy as np
from data_access import get_full_dataset

@st.cache_data
def load_data():
    return get_full_dataset()

df = load_data()

# FIX DATE TYPE (CRITICAL)
df['donation_date'] = pd.to_datetime(df['donation_date'], errors='coerce')
df = df.dropna(subset=['donation_date'])

# -------------------------------------
# STANDARDIZE CORPORATE CORE BUSINESS VALUES
# (prevents inconsistent categories from dataset)
# -------------------------------------
if "corporate_core_business" in df.columns:

    # Normalize text first (lowercase + strip spaces)
    df["corporate_core_business"] = (
        df["corporate_core_business"]
        .astype(str)
        .str.strip()
        .str.lower()
    )

    corp_map = {
        "oil & gas": "Energy",
        "oil and gas": "Energy",
        "manufacturing": "Technology & Innovation",
        "technology": "Technology & Innovation",
        "finance": "Social Impact",
        "financial services": "Social Impact",
        "none": None,
        "nan": None
    }

    df["corporate_core_business"] = (
        df["corporate_core_business"]
        .replace(corp_map)
        .str.title()
    )

    # Only apply corporate_core_business validation to Corporate donors
    if "donor_category" in df.columns:
        corporate_mask = df["donor_category"].str.lower() == "corporate"

        df.loc[corporate_mask, "corporate_core_business"] = (
            df.loc[corporate_mask, "corporate_core_business"]
            .replace(corp_map)
            .str.title()
        )
# -------------------------------------
# DATA TYPE NORMALIZATION (safe conversion)
# -------------------------------------
if "month" in df.columns:
    df["month"] = pd.to_numeric(df["month"], errors="coerce")
    df = df[df["month"].notna()]
    df["month"] = df["month"].astype(int)

if "year" in df.columns:
    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    df = df[df["year"].notna()]
    df["year"] = df["year"].astype(int)

if "quarter" in df.columns:
    # Handle values like "Q1","Q2","Q3","Q4"
    df["quarter"] = (
        df["quarter"]
        .astype(str)
        .str.replace("Q", "", regex=False)
    )

    df["quarter"] = pd.to_numeric(df["quarter"], errors="coerce")
    df = df[df["quarter"].notna()]
    df["quarter"] = df["quarter"].astype(int)

# -------------------------------------
# REMOVE INVALID DONOR CATEGORY (Student should not donate to YUTP)
# -------------------------------------
if "donor_category" in df.columns:

    # normalize text first
    df["donor_category"] = (
        df["donor_category"]
        .astype(str)
        .str.strip()
        .str.title()
    )

    # remove any variation of Student donors
    df = df[~df["donor_category"].str.contains("student", case=False, na=False)]
    df = df[df["donor_category"] != "Student"]

# -------------------------------------
# AI PRIORITY FLAG (Corporate donors first)
# Used by AI charts to prioritise corporate contributors
# -------------------------------------
if "donor_category" in df.columns:
    df["ai_priority"] = df["donor_category"].apply(
        lambda x: 0 if str(x).lower() == "corporate" else 1
    )
else:
    df["ai_priority"] = 1

# 5. Sidebar

selected_year = "All"
selected_category = []
selected_fund = []
selected_month = []
selected_country = []
selected_corporate_name = []
corporate_search = ""
likelihood_filter = 0
selected_amount_range = "All"
selected_ai_confidence = []
# Corporate Group filter variable
selected_parent = []
selected_corporate = []

def _logo_html():
    import base64
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "YUTPlogo.jpg")
    if not os.path.exists(path):
        return ""
    data = base64.b64encode(open(path, "rb").read()).decode()
    return (f"<div style='background:#fff;border-radius:12px;padding:12px 16px;margin:0 0 16px 0;"
            f"text-align:center;box-shadow:inset 0 -3px 0 #C9A227;'>"
            f"<img src='data:image/jpeg;base64,{data}' alt='Yayasan UTP' style='width:100%;max-width:200px;'></div>")


with st.sidebar:

    st.markdown(_logo_html(), unsafe_allow_html=True)

    st.markdown(
        """
        <div style='color:white;font-size:19px;font-weight:800;margin-top:4px;letter-spacing:-0.01em;'>
        YUTP Donor Intelligence
        </div>
        <div style='color:#8FA5B6;font-size:13px;margin-bottom:12px;'>
        Fundraising workspace
        </div>
        """,
        unsafe_allow_html=True
    )

    # -----------------------------
    # Logout Button (moved into sidebar)
    # -----------------------------
    if st.button("Sign out"):
        st.session_state.logged_in = False
        st.session_state.user_role = None
        st.session_state.username = None
        st.rerun()

    st.markdown("---")
    st.markdown("### Menu")

    user_role = st.session_state.user_role

    # Role-based navigation (confirmed with supervisor)
    if user_role == "admin":
        page_options = [
            "📊 Executive Overview",
            "🤝 Donor Engagement Insights",
            "🧠 AI Donor Insights",
            "🗄 Database Management"
        ]

    elif user_role in ["manager", "management"]:
        page_options = [
            "📊 Executive Overview",
            "🤝 Donor Engagement Insights",
            "🧠 AI Donor Insights"
        ]

    elif user_role == "donor":
        page_options = [
            "💳 My Contributions"
        ]

    else:
        page_options = ["📊 Executive Overview"]

    page = st.radio(
        "Navigation",
        page_options,
        label_visibility="collapsed"
    )

    # Show filters only on pages that have them (not donor portal / database management)
    if page not in ["💳 My Contributions", "🗄 Database Management"]:
        st.markdown("---")
        st.markdown("### Filters")

    # ===============================
    # PAGE 1 — EXECUTIVE FILTERS
    # ===============================
    if page.startswith("📊"):

        available_years = sorted(df["year"].dropna().astype(int).unique())

        selected_year = st.selectbox(
            "Choose Year",
            ["All"] + available_years
        )

        fund_order = [
            "Scholarship Bursary",
            "Student Development Program",
            "Research and Innovation",
            "Others"
        ]

        available_funds = [f for f in fund_order if f in df["fund_category"].unique()]

        selected_fund = st.multiselect(
            "Select Fund Category",
            available_funds
        )

        category_order = ["Corporate", "Alumni", "Individual", "Staff"]

        available_categories = category_order

        selected_category = st.multiselect(
            "Select Donor Category",
            available_categories
        )

    # ===============================
    # PAGE 1 — EXECUTIVE FILTERS
    # ===============================
    from pages.engagement import show_engagement_page
    # NOTE: show_title=False prevents duplicate page title
    from pages.ai_insights import show_ai_page
    # Safe import for database management (prevents crash if module missing/unresolved)
    try:
        from pages.database_management import show_database_page
    except Exception:
        def show_database_page():
            st.error("Database management module not loaded. Please check pages/database_management.py")
    
    # Safe import for donor portal (prevents crash if function not yet defined)
    try:
        from pages.donor_portal import show_donor_portal
    except Exception:
        def show_donor_portal(df, username):
            st.error("Donor portal module not loaded. Please check pages/donor_portal.py")

    # ===============================
    # PAGE 2 — ENGAGEMENT FILTERS
    # ===============================
    if page == "🤝 Donor Engagement Insights":

        available_years = sorted(df["year"].dropna().astype(int).unique())
        selected_year = st.selectbox("Choose Year", ["All"] + available_years)

        # Ensure months are ordered 1–12 and not floats like 1.0
        month_list = sorted(df["month"].dropna().astype(int).unique())

        selected_month = st.multiselect(
            "Choose Month",
            month_list
        )

        selected_country = st.multiselect(
            "Choose Country",
            sorted(df["country"].dropna().unique())
        )

        # Corporate Parent filter (PETRONAS, Maybank etc.)
        if "corporate_parent" in df.columns:

            parent_groups = sorted(
                df[df["donor_category"] == "Corporate"]["corporate_parent"]
                .dropna()
                .unique()
            )

            selected_parent = st.multiselect(
                "Choose Corporate Parent",
                parent_groups
            )

        # Filter by specific corporate donor
        corporate_donors = sorted(
            df[df["donor_category"] == "Corporate"]["donor_name"]
            .dropna()
            .unique()
        )

        selected_corporate_name = st.multiselect(
            "Choose Corporate Donor",
            corporate_donors
        )

        # Force full list of industries so chart + filter always show all categories
        corporate_industry_order = [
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

        selected_corporate = st.multiselect(
            "Choose Corporate Core Business",
            corporate_industry_order
        )

    # ===============================
    # PAGE 3 — AI FILTERS
    # ===============================
    elif page == "🧠 AI Donor Insights":


        # -----------------------------
        # PRIMARY FILTERS (USER FLOW)
        # -----------------------------

        category_order = ["Corporate", "Alumni", "Individual", "Staff"]
        available_categories = [c for c in category_order if c in df["donor_category"].unique()]
        selected_category = st.multiselect(
            "Donor Category",
            available_categories
        )

        search_name = st.text_input("Donor Name")

        # Fund Category filter
        fund_order = [
            "Scholarship Bursary",
            "Student Development Program",
            "Research and Innovation",
            "Others"
        ]

        available_funds = [f for f in fund_order if f in df["fund_category"].unique()]

        selected_fund_category = st.multiselect(
            "Fund Category",
            available_funds
        )

        # Last Donate Year filter
        last_year_options = sorted(df["year"].dropna().unique())

        selected_last_donate_year = st.multiselect(
            "Last Donate Year",
            last_year_options
        )

        selected_country = st.multiselect(
            "Country",
            sorted(df["country"].dropna().unique())
        )

        # -----------------------------
        # ADVANCED AI FILTERS
        # -----------------------------

        likelihood_filter = st.slider(
            "Minimum likelihood (%)",
            0,
            100,
            0
        )

        selected_ai_confidence = st.multiselect(
            "Outlook",
            ["High Potential", "Moderate Potential", "Low Potential"],
            default=["High Potential", "Moderate Potential", "Low Potential"]
        )

    # Global dashboard reset (only for dashboard analytics pages)
    if page not in ["💳 My Contributions", "🗄 Database Management"]:
        st.markdown("---")
        if st.button("Reset filters", key="global_reset_filters"):
            st.rerun()

# 6. Initial Filtering (Base)
# =========================
# ENHANCE MOCK DATA (REALISTIC BEHAVIOUR)
# =========================

# =========================
# PAGE 1 — EXECUTIVE OVERVIEW
# =========================
if page == "📊 Executive Overview":

    # ====================================
    # APPLY EXECUTIVE FILTERS
    # ====================================

    exec_df = df.copy()

    if selected_year != "All":
        exec_df = exec_df[exec_df["year"] == selected_year]

    if selected_fund:
        exec_df = exec_df[exec_df["fund_category"].isin(selected_fund)]

    if selected_category:
        exec_df = exec_df[exec_df["donor_category"].isin(selected_category)]

    # -------------------------
    # Compute charts
    # -------------------------

    fund_sum = exec_df.groupby("fund_category")["donation_amount"].sum().reset_index()

    fund_order = [
        "Scholarship Bursary",
        "Student Development Program",
        "Research and Innovation",
        "Others"
    ]

    fig_fund = px.bar(
        fund_sum,
        x="fund_category",
        y="donation_amount",
        title="Total Donations by Fund Category",
        color="fund_category",
        category_orders={"fund_category": fund_order},
        color_discrete_sequence=BRAND
    )

    import pandas as _pd

    if selected_year != "All":
        current_year = selected_year
    else:
        try:
            current_year = int(exec_df["year"].dropna().max())
        except Exception:
            current_year = _pd.Timestamp.today().year

    # Quarterly totals (year-aware). The latest quarter is marked "so far" if the data
    # ends before the quarter does, so a partial quarter is not mistaken for a drop.
    data_end = df["donation_date"].max()
    q_all = (exec_df.assign(q=exec_df["donation_date"].dt.to_period("Q"))
             .groupby("q")["donation_amount"].sum())
    if selected_year == "All":
        q_all = q_all.iloc[-12:]  # last 3 years
    quarterly_trend = q_all.reset_index()
    quarterly_trend["Year_Quarter"] = quarterly_trend["q"].astype(str).str.replace("Q", " Q")
    partial_q = data_end.to_period("Q") if data_end < data_end.to_period("Q").end_time.normalize() else None
    quarterly_trend["status"] = np.where(quarterly_trend["q"] == partial_q, "So far", "Complete")
    trend_note = (f"{quarterly_trend['Year_Quarter'].iloc[0]} – {quarterly_trend['Year_Quarter'].iloc[-1]}"
                  if len(quarterly_trend) else "")

    fig_quarter = px.line(
        quarterly_trend[quarterly_trend["status"] == "Complete"],
        x="Year_Quarter",
        y="donation_amount",
        markers=True,
        color_discrete_sequence=BRAND
    )
    if partial_q is not None and (quarterly_trend["status"] == "So far").any():
        tail = quarterly_trend.iloc[-2:]
        fig_quarter.add_scatter(x=tail["Year_Quarter"], y=tail["donation_amount"], mode="lines+markers",
                                line=dict(dash="dot", color="#8C9BAA", width=2), marker=dict(color="#8C9BAA", size=9),
                                name="Quarter so far", hovertemplate="%{x} (so far)<br>RM %{y:,.0f}<extra></extra>")

    # -------------------------------------------------
    # Donor Category Distribution
    # Use donor COUNT instead of donation value
    # (prevents corporate donors dominating the chart)
    # -------------------------------------------------
    category_dist = (
        exec_df[exec_df["donor_category"] != "Student"]
        .groupby("donor_category")["donor_id"]
        .nunique()
        .reset_index()
    )

    category_dist.columns = ["donor_category", "donor_count"]

    # Ensure consistent category order
    expected_categories = ["Corporate", "Alumni", "Individual", "Staff"]

    category_dist = (
        category_dist
        .set_index("donor_category")
        .reindex(expected_categories, fill_value=0)
        .reset_index()
    )

    # Remove zero categories so pie chart remains clean

    fig_category = px.pie(
        category_dist,
        names="donor_category",
        values="donor_count",
        title="Donation Distribution by Donor Category",
        color="donor_category",
        category_orders={"donor_category": expected_categories},
        color_discrete_sequence=BRAND
    )

    # =========================
    # KPI CALCULATIONS
    # =========================

    total_fund = exec_df["donation_amount"].sum()
    total_donors = exec_df["donor_id"].nunique()

    # Returning donor = donor who donated in more than one year
    donor_years = exec_df.groupby("donor_id")["year"].nunique()
    returning_donors = (donor_years > 1).sum()

    if total_donors > 0:
        returning_rate = round((returning_donors / total_donors) * 100, 1)
    else:
        returning_rate = 0

    # Growth = last COMPLETE quarter vs the quarter before it (year-aware)
    complete = quarterly_trend[quarterly_trend["status"] == "Complete"]
    if len(complete) > 1 and complete["donation_amount"].iloc[-2] > 0:
        prev_q, curr_q = complete["donation_amount"].iloc[-2], complete["donation_amount"].iloc[-1]
        quarterly_growth = round((curr_q - prev_q) / prev_q * 100, 1)
        growth_label = f"{complete['Year_Quarter'].iloc[-1]} vs {complete['Year_Quarter'].iloc[-2]}"
    else:
        quarterly_growth, growth_label = 0, "not enough quarters"

    period_label = f"All years, {int(df['year'].min())}–{int(df['year'].max())}" if selected_year == "All" else f"Year {selected_year}"
    page_header("Executive Overview", f"Fundraising performance at a glance · {period_label}")

    kpi_strip([
        ("Total raised", f"RM {total_fund/1e6:,.2f}M" if total_fund >= 1e6 else f"RM {total_fund:,.0f}", period_label),
        ("Donors", f"{total_donors:,}", "gave at least once"),
        ("Quarterly growth", f"{quarterly_growth:+.1f}%", growth_label),
        ("Returning donors", f"{returning_rate}%", "gave in more than one year"),
    ])

    for fig in (fig_quarter, fig_category, fig_fund):
        fig.update_layout(title=None)

    with panel():
        section("Fundraising by quarter", trend_note)
        fig_quarter.update_traces(selector=dict(mode="lines+markers", name=None), line=dict(width=3))
        fig_quarter.data[0].update(line=dict(width=3, color="#1D6F73"), marker=dict(size=8, color="#0E2A3F"),
                                   hovertemplate="%{x}<br>RM %{y:,.0f}<extra></extra>")
        fig_quarter.update_layout(height=290, xaxis_title=None, yaxis_title=None, yaxis_tickprefix="RM ",
                                  yaxis_tickformat="~s", legend=dict(orientation="h", y=1.1, x=1, xanchor="right"))
        st.plotly_chart(fig_quarter, use_container_width=True)

    col1, col2 = st.columns(2)
    with col1, panel():
        section("Donors by category", "number of donors")
        fig_category.update_traces(hole=0.55, textinfo="percent", sort=False)
        fig_category.update_layout(height=300, legend=dict(orientation="v", x=1, y=0.5))
        st.plotly_chart(fig_category, use_container_width=True)
    with col2, panel():
        section("Donations by fund", "RM")
        fig_fund.update_layout(height=300, showlegend=False, xaxis_title=None, yaxis_title=None,
                               yaxis_tickformat=",.0f")
        st.plotly_chart(fig_fund, use_container_width=True)

# =========================
# PAGE 2 — DONOR ENGAGEMENT INSIGHTS
# =========================
if page == "🤝 Donor Engagement Insights":

    page_header("Donor Engagement Insights", "Where donations come from - by campaign, country and corporate partner")

    engagement_df = df.copy()

    if selected_parent:
        engagement_df = engagement_df[
            engagement_df["corporate_parent"].isin(selected_parent)
        ]


    show_engagement_page(
        engagement_df,
        selected_year,
        selected_month,
        selected_country,
        selected_category,
        selected_corporate,
        selected_corporate_name,
        selected_parent,
        show_title=False
    )

# =========================
# PAGE 3 — AI DONOR INSIGHTS
# =========================
if page == "🧠 AI Donor Insights":

    show_ai_page(
        df,
        likelihood_filter,
        selected_category,
        search_name if 'search_name' in locals() else "",
        selected_country,
        selected_corporate,
        selected_year,
        selected_amount_range,
        selected_ai_confidence,
        selected_fund_category if 'selected_fund_category' in locals() else [],
        selected_last_donate_year if 'selected_last_donate_year' in locals() else []
    )
# =========================
# PAGE DATABASE MANAGEMENT (ADMIN ONLY)
# =========================

if page == "🗄 Database Management":

    if st.session_state.user_role != "admin":
        st.error("Access Denied.")
        st.stop()

    # Load database management page
    show_database_page()

# =========================
# DONOR PORTAL PAGE
# =========================
if page == "💳 My Contributions":
    show_donor_portal(df, st.session_state.username)

