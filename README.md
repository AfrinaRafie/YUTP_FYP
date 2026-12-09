# YUTP Donor Intelligence: AI-powered donor management dashboard

A fundraising workspace for Yayasan Universiti Teknologi PETRONAS (YUTP). It shows staff **who is likely to give in the next 12 months, why, and what to do next**.
It started as my UTP final year project and was later rebuilt into a properly evaluated AI system.

**Live demo:** _add your Streamlit link here_ · Demo login: `admin@utp.my` / `admin123`

> Academic project. All donor data is **simulated**, because real YUTP data is confidential. This is not an official YUTP system.

![AI donor outlook](docs/screenshots/03_ai_donor_outlook.png)

---

## What it does

| For staff | Powered by |
|---|---|
| **Donor outlook**: the likelihood of each donor giving in the next 12 months, plus an expected amount in RM | Random Forest classifier + gradient-boosting value model |
| **Key factors**: why a donor got their score, in plain words | SHAP (explainable AI) |
| **Donor segments**: Loyal Champions, Regular Supporters, New & Growing, Lapsed | K-Means clustering |
| **Major donors at risk**: big past givers whose likelihood has dropped, flagged for a call | Model output + business rule |
| **Scenario planner**: "what if this donor attends 2 events?", re-scored live | The trained model, run on edited inputs |
| **AI briefing**: a written monthly summary for management | Google Gemini, using only figures from the database |
| **Ask the data**: questions in plain English, answered with a table | Gemini text-to-SQL on a **read-only** connection |
| **Campaign performance**, retention, corporate and alumni giving | Pandas + Plotly |

<p>
<img src="docs/screenshots/04_donor_profile_key_factors.png" width="49%">
<img src="docs/screenshots/05_scenario_planner.png" width="49%">
</p>

## Results (honest evaluation)

The model is tested with a **time-based split**. It learns from donor history up to Oct 2024 and what happened in the following year.
It is then tested on a year it has **never seen**: history up to Oct 2025, predicting Nov 2025 to Oct 2026. No future information is used as an input.

| Model (predict: gives again in the next 12 months) | ROC-AUC | Accuracy | F1 |
|---|---|---|---|
| Simple rule: "gave in the last 12 months" | n/a | 0.763 | 0.775 |
| Logistic Regression | 0.845 | 0.780 | 0.782 |
| **Random Forest (used)** | **0.851** | **0.780** | **0.788** |
| Gradient Boosting | 0.843 | 0.775 | 0.778 |

* Value model: **16% lower error** than a "same as last year" forecast (R² 0.84 on gift size, log scale). Totals are conservative, because very large corporate gifts are hard to predict.
* Top drivers: days since last gift, gifts in the last 12 months, days since last event attended.

## The v1 → v2 story

My original FYP (v1) claimed to "use AI to predict donor behaviour". When I revisited it, I found that:

* the model scored **100% accuracy because of target leakage**: the target (`frequency > 10`) was also an input feature;
* without the leak, the model scored **52%**, because the simulated dataset had no real behavioural patterns to learn;
* "predicted donations", "next donation date" and "recommendations" were **fixed formulas and if/else rules**, not AI.

v2 fixes each of these:

1. **Realistic data generator** (`scripts/generate_dataset.py`): donors are simulated month by month, with real-world effects such as event attendance, lapsing, seasonality (Ramadan and year-end) and noise.
2. **Leak-free features** (`ai/features.py`): features use only data before a cutoff date, and the target uses only data after it.
3. **Model comparison against a baseline**, SHAP explanations, K-Means segments and a value model (`ai/train_models.py`).
4. **Generative AI with guardrails** (`ai/llm.py`): Gemini writes SQL but never touches the database. Queries are checked (SELECT only, no private tables, row limit) and run on a read-only connection. If a model is busy, the app falls back to another automatically.
5. **Staff-focused redesign**: plain language, a priority list sorted by expected giving, suggested next steps, and real campaigns instead of placeholder events.

## Tech stack

Python · Streamlit · scikit-learn · SHAP · Pandas · Plotly · SQLite · Google Gemini API

## Project structure

```
app.py                  Streamlit app (login, navigation, Executive Overview)
pages/                  Engagement, AI Donor Insights, Donor Portal, Database Management
ai/features.py          leak-free feature engineering (shared by training and app)
ai/train_models.py      trains + evaluates models, writes predictions to the database
ai/llm.py               Gemini: AI briefing + safe "Ask the data" chatbot
models/                 trained models + metrics.json
scripts/                dataset generator, dataset check, Gemini connection test
styles.py               design system (colours, typography, chart theme)
yutp_donor_system_v2.db SQLite database (simulated)
```

## Run it locally

```bash
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt

# optional - only for the AI briefing and "Ask the data" tabs
mkdir -p .streamlit && echo 'GEMINI_API_KEY = "your-key"' > .streamlit/secrets.toml

streamlit run app.py
```

To rebuild everything from scratch:

```bash
python scripts/generate_dataset.py   # new simulated dataset
python scripts/check_dataset.py      # quick leak-free learnability check
python ai/train_models.py            # train, evaluate, save predictions (~30 s)
```

## Screenshots

| | |
|---|---|
| ![Executive overview](docs/screenshots/02_executive_overview.png) | ![Campaign performance](docs/screenshots/06_engagement_campaigns.png) |
| ![Login](docs/screenshots/01_login.png) | ![Donor outlook](docs/screenshots/03_ai_donor_outlook.png) |

## Author

**Nor Afrina binti Rafie**, Bachelor of Information Technology, Universiti Teknologi PETRONAS
