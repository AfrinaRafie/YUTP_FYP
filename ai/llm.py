"""
ai/llm.py
---------
Generative-AI features powered by Google Gemini.

  1. generate_insight_summary()  - executive summary written from the REAL model
                                   results (no if/else templates).
  2. ask_data()                  - "Ask YUTP Data" chatbot: Gemini turns a staff
                                   question into a SQL query, we run it SAFELY
                                   (read-only), then Gemini explains the result.

Safety design (worth explaining in interviews):
  * Gemini never touches the database directly - it only WRITES a query.
  * Our code checks the query: SELECT/WITH only, one statement, no `users`
    table (passwords), and adds a row LIMIT.
  * The query runs on a READ-ONLY connection, so even a bad query cannot change data.
  * Gemini only sees summary numbers / small result tables, never the whole database.
  * If a model is busy (503) or retired (404), we automatically try the next one.
"""

import json
import os
import re
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "yutp_donor_system_v2.db"

# Preferred models, best first. Override with GEMINI_MODELS = "a,b,c" in secrets.toml
DEFAULT_MODELS = ["gemini-3.6-flash", "gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.5-flash",
                  "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]

MAX_ROWS = 200


# ---------------------------------------------------------------------------
# Gemini client with automatic fallback
# ---------------------------------------------------------------------------
def _read_secret(name):
    """Look for a secret in Streamlit secrets, then environment, then secrets.toml."""
    try:
        import streamlit as st
        if name in st.secrets:
            return st.secrets[name]
    except Exception:
        pass
    if os.getenv(name):
        return os.getenv(name)
    path = ROOT / ".streamlit" / "secrets.toml"
    if path.exists():
        m = re.search(rf'^{name}\s*=\s*"([^"]*)"', path.read_text(), re.M)
        if m:
            return m.group(1)
    return None


def _models():
    custom = _read_secret("GEMINI_MODELS")
    return [m.strip() for m in custom.split(",")] if custom else DEFAULT_MODELS


_client = None


def _get_client():
    global _client
    if _client is None:
        from google import genai
        key = _read_secret("GEMINI_API_KEY")
        if not key or key == "paste-your-key-here":
            raise RuntimeError("GEMINI_API_KEY is missing - add it to .streamlit/secrets.toml")
        _client = genai.Client(api_key=key)
    return _client


def ask_gemini(prompt, system=None, temperature=0.3):
    """Send a prompt to Gemini; returns (text, model_used). Falls back across models."""
    from google.genai import errors, types

    client = _get_client()
    config = types.GenerateContentConfig(system_instruction=system, temperature=temperature)
    last_error = None
    for model in _models():
        try:
            reply = client.models.generate_content(model=model, contents=prompt, config=config)
            return (reply.text or "").strip(), model
        except errors.APIError as e:  # 404 retired, 429 quota, 503 busy -> next model
            last_error = e
    raise RuntimeError(f"All Gemini models failed. Last error: {last_error}")


# ---------------------------------------------------------------------------
# 1. AI insight summary
# ---------------------------------------------------------------------------
INSIGHT_SYSTEM = """You are a fundraising analyst for Yayasan Universiti Teknologi PETRONAS (YUTP).
Write for busy foundation managers. Use ONLY the numbers provided - never invent figures.
Use Malaysian Ringgit (RM). Be specific, practical and concise."""


def build_insight_context(db_path=DB_PATH, metrics_path=ROOT / "models" / "metrics.json"):
    """Collect the real numbers Gemini is allowed to talk about."""
    con = sqlite3.connect(db_path)
    try:
        q = lambda sql: pd.read_sql(sql, con)
        seg = q("""SELECT segment, COUNT(*) donors, ROUND(AVG(predicted_likelihood)*100,1) avg_likelihood_pct,
                          ROUND(SUM(predicted_amount_12m)) expected_rm_next_12m
                   FROM ai_predictions GROUP BY segment ORDER BY expected_rm_next_12m DESC""")
        bands = q("SELECT likelihood_band, COUNT(*) donors FROM ai_predictions GROUP BY likelihood_band")
        cat = q("""SELECT d.donor_category, COUNT(*) donors, ROUND(AVG(p.predicted_likelihood)*100,1) avg_likelihood_pct,
                          ROUND(SUM(p.predicted_amount_12m)) expected_rm_next_12m
                   FROM ai_predictions p JOIN donors d USING(donor_id) GROUP BY d.donor_category""")
        yearly = q("""SELECT year, ROUND(SUM(donation_amount)) total_rm, COUNT(DISTINCT donor_id) active_donors
                      FROM donations GROUP BY year ORDER BY year""")
        risk = q("""SELECT d.donor_name, d.donor_category, ROUND(p.predicted_likelihood*100) likelihood_pct,
                           p.segment, p.predicted_interest_area
                    FROM ai_predictions p JOIN donors d USING(donor_id)
                    WHERE p.at_risk_high_value = 1
                    ORDER BY p.predicted_likelihood ASC LIMIT 5""")
        n_risk = q("SELECT COUNT(*) n FROM ai_predictions WHERE at_risk_high_value = 1")["n"][0]
    finally:
        con.close()

    metrics = json.loads(Path(metrics_path).read_text())
    best = metrics["best_model"]
    return {
        "prediction_window": metrics["prediction_window"],
        "model": {"name": best, **metrics["likelihood_comparison"][best],
                  "baseline_accuracy": metrics["likelihood_comparison"]["Simple rule (gave in last 12 months)"]["accuracy"]},
        "top_drivers": [f["label"] for f in metrics["global_feature_importance"][:5]],
        "segments": seg.to_dict("records"),
        "likelihood_bands": bands.to_dict("records"),
        "by_category": cat.to_dict("records"),
        "yearly_giving": yearly.to_dict("records"),
        "at_risk_high_value_count": int(n_risk),
        "at_risk_examples": risk.to_dict("records"),
    }


def generate_insight_summary(context=None):
    """Executive summary from real numbers. Returns (markdown_text, model_used)."""
    context = context or build_insight_context()
    prompt = f"""Here are this month's AI results for the YUTP donor base (JSON):

{json.dumps(context, indent=1, default=str)}

Write an executive briefing in Markdown with exactly these sections:
### Key findings
3-4 bullet points with the most important numbers.
### Donors to act on now
2-3 bullets on which segments / at-risk donors need attention and why.
### Recommended actions
3 numbered, concrete actions for the next campaign (link each to a segment or driver).
### About this prediction
One sentence on model accuracy vs the simple baseline, in plain words.

Keep it under 250 words."""
    return ask_gemini(prompt, system=INSIGHT_SYSTEM, temperature=0.4)


# ---------------------------------------------------------------------------
# 2. "Ask YUTP Data" chatbot (text-to-SQL, read-only)
# ---------------------------------------------------------------------------
ALLOWED_TABLES = ["donors", "donations", "donor_engagement", "event_attendance", "campaigns", "ai_predictions"]

SCHEMA_NOTES = """
Notes:
- donations.donation_date is TEXT 'YYYY-MM-DD'; donations.year/month/quarter are integers.
- donors.donor_category is one of: Alumni, Corporate, Individual, Staff, Student.
- donations.fund_category is one of: Scholarship Bursary, Student Development Program, Research and Innovation, Others.
- campaigns joins donations on campaign_id (1 = General Giving, 2 = Ramadan & Zakat Appeal, 3 = Year-End Giving Drive,
  4 = Convocation Alumni Drive, 5 = Scholarship Week).
- ai_predictions (one row per donor) holds the AI output:
  predicted_likelihood (0-1, chance of giving in next 12 months), likelihood_band (High/Moderate/Low Potential),
  predicted_amount_12m (RM expected next 12 months), segment (Loyal Champions, Regular Supporters, New & Growing, Lapsed),
  at_risk_high_value (1 = big past giver now unlikely to give), predicted_interest_area (preferred fund), top_reasons (JSON).
- Money is in RM. Today is the end of the data (latest donation date).
"""

SQL_SYSTEM = """You translate questions from YUTP foundation staff into ONE SQLite SELECT query.
Rules:
- Output ONLY the SQL, no explanation, no markdown fences.
- Read-only: SELECT or WITH ... SELECT only.
- Use only the tables and columns in the schema.
- Prefer readable column aliases (e.g. total_rm, donor_count) and ROUND money to 0 decimals.
- Always ORDER results sensibly and LIMIT to at most 50 rows unless the question needs a single number.
- If the question cannot be answered from the data, output exactly: CANNOT_ANSWER"""

ANSWER_SYSTEM = """You are the YUTP donor data assistant. Answer the staff question using ONLY the query result given.
Be brief (2-4 sentences), quote the key numbers with RM where relevant, and mention if the result is empty.
Never invent data that is not in the result."""


def get_schema(db_path=DB_PATH):
    con = sqlite3.connect(db_path)
    try:
        lines = []
        for t in ALLOWED_TABLES:
            cols = con.execute(f"PRAGMA table_info('{t}')").fetchall()
            if cols:
                lines.append(f"{t}({', '.join(f'{c[1]} {c[2]}' for c in cols)})")
        return "\n".join(lines) + "\n" + SCHEMA_NOTES
    finally:
        con.close()


class UnsafeQueryError(ValueError):
    pass


def validate_sql(sql):
    """Allow only a single read-only SELECT on permitted tables; add a LIMIT."""
    sql = sql.strip().strip("`").strip()
    sql = re.sub(r"^sql\s*", "", sql, flags=re.I).strip().rstrip(";").strip()
    low = sql.lower()

    if not (low.startswith("select") or low.startswith("with")):
        raise UnsafeQueryError("Only SELECT queries are allowed.")
    if ";" in sql:
        raise UnsafeQueryError("Only one statement is allowed.")
    banned = r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|vacuum|reindex)\b"
    if re.search(banned, low):
        raise UnsafeQueryError("This query tries to change the database, which is not allowed.")
    if re.search(r"\b(users|sqlite_master|sqlite_schema)\b", low):
        raise UnsafeQueryError("That table is private.")
    if not re.search(r"\blimit\s+\d+", low):
        sql = f"{sql}\nLIMIT {MAX_ROWS}"
    return sql


def run_readonly(sql, db_path=DB_PATH):
    uri = f"file:{Path(db_path).resolve()}?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    try:
        return pd.read_sql(sql, con)
    finally:
        con.close()


def ask_data(question, history=None, db_path=DB_PATH):
    """
    Answer a staff question about the donor data.
    Returns dict: {answer, sql, data (DataFrame or None), model, error}
    """
    result = {"answer": None, "sql": None, "data": None, "model": None, "error": None}
    convo = ""
    if history:  # last few turns help with follow-ups like "and for 2024?"
        convo = "Previous questions in this chat:\n" + "\n".join(f"- {h}" for h in history[-3:]) + "\n\n"

    prompt = f"Database schema:\n{get_schema(db_path)}\n{convo}Question: {question}\nSQL:"
    try:
        raw_sql, model = ask_gemini(prompt, system=SQL_SYSTEM, temperature=0)
        result["model"] = model
        if "CANNOT_ANSWER" in raw_sql:
            result["answer"] = ("I can't answer that from the YUTP donor data. Try asking about donors, donations, "
                                "campaigns, events, segments or AI predictions.")
            return result

        sql = validate_sql(raw_sql)
        result["sql"] = sql
        try:
            df = run_readonly(sql, db_path)
        except Exception as e:  # one self-correction attempt: show Gemini the error
            fix_prompt = f"{prompt}\n\nYour previous query:\n{sql}\nfailed with: {e}\nWrite a corrected query.\nSQL:"
            raw_sql, model = ask_gemini(fix_prompt, system=SQL_SYSTEM, temperature=0)
            sql = validate_sql(raw_sql)
            result["sql"] = sql
            df = run_readonly(sql, db_path)
        result["data"] = df

        preview = df.head(30).to_csv(index=False)
        answer_prompt = (f"Question: {question}\n\nQuery result ({len(df)} rows, first 30 shown as CSV):\n"
                         f"{preview if len(df) else '(no rows)'}")
        result["answer"], result["model"] = ask_gemini(answer_prompt, system=ANSWER_SYSTEM, temperature=0.2)
    except UnsafeQueryError as e:
        result["error"] = f"Blocked for safety: {e}"
    except Exception as e:
        result["error"] = str(e)
    return result
