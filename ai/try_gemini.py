"""
ai/try_gemini.py - try the two Gemini features in the terminal before they go into the dashboard.

Run from the project folder:
    python ai/try_gemini.py summary      -> AI executive summary from the real model results
    python ai/try_gemini.py chat         -> "Ask YUTP Data" chatbot (type 'exit' to stop)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ai.llm import ask_data, generate_insight_summary  # noqa: E402

mode = sys.argv[1] if len(sys.argv) > 1 else "summary"

if mode == "summary":
    print("Asking Gemini to write the executive summary...\n")
    text, model = generate_insight_summary()
    print(text)
    print(f"\n(written by {model})")

elif mode == "chat":
    print("Ask YUTP Data - type a question (or 'exit').")
    print("Try: Top 5 corporate donors in 2025? | How many Lapsed donors are there? | "
          "Which fund raised the most during Ramadan campaigns?\n")
    history = []
    while True:
        q = input("You: ").strip()
        if q.lower() in ("exit", "quit", ""):
            break
        r = ask_data(q, history=history)
        history.append(q)
        if r["error"]:
            print("⚠️ ", r["error"], "\n")
            continue
        if r["sql"]:
            print("\n[SQL]\n" + r["sql"])
        if r["data"] is not None:
            print("\n[Result]\n" + r["data"].head(10).to_string(index=False))
        print(f"\n🤖 {r['answer']}\n   ({r['model']})\n")
else:
    print(__doc__)
