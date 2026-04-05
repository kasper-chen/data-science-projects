"""
Important!
Enter your full name (as it appears on Canvas) and NetID.
If you're working in a group (maximum of 3 members), include the full names and NetIDs of all your partners.
If you're working alone, enter `None` for the partner fields.
"""

"""
Project: MP5
Student 1: <junkai chen>, <jchen2549>
"""

# Dataset source (required by MP5): students academic performance dataset (Kaggle).

import io
import json
import os
import re
import time

import matplotlib

# Required for headless SVG rendering.
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from flask import Flask, jsonify, make_response, request

app = Flask(__name__)

DATA_PATH = "main.csv"

# ------------ Load dataset ------------
main_df = pd.read_csv(DATA_PATH)


def _svg_response(svg_str: str):
    resp = make_response(svg_str)
    resp.headers["Content-Type"] = "image/svg+xml"
    resp.headers["Content-type"] = "image/svg+xml"
    return resp


def _fig_to_svg_str(fig: plt.Figure) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="svg")
    plt.close(fig)
    return buf.getvalue().decode("utf-8")


def _pick_numeric_cols(df: pd.DataFrame):
    numeric_cols = []
    for col in df.columns:
        # Coerce; for MP5 datasets, scores are usually already numeric.
        s = pd.to_numeric(df[col], errors="coerce")
        if int(s.notna().sum()) > 0:
            numeric_cols.append(col)
    return numeric_cols


NUMERIC_COLS = _pick_numeric_cols(main_df)

HIST_COL = NUMERIC_COLS[0] if len(NUMERIC_COLS) > 0 else None
LINE_COL1 = NUMERIC_COLS[1] if len(NUMERIC_COLS) > 1 else (NUMERIC_COLS[0] if len(NUMERIC_COLS) > 0 else None)
LINE_COL2 = NUMERIC_COLS[2] if len(NUMERIC_COLS) > 2 else None


def _choose_line_x_axis(df: pd.DataFrame):
    # Prefer a parseable datetime column; otherwise use index.
    for col in df.columns:
        parsed = pd.to_datetime(df[col], errors="coerce")
        if parsed.notna().mean() >= 0.5:
            return col, parsed
    return None, pd.RangeIndex(start=0, stop=len(df), step=1)


LINE_X_NAME, LINE_X = _choose_line_x_axis(main_df)


def dashboard1_svg(bins: int):
    """Histogram based on HIST_COL; `bins` comes from query string."""
    if HIST_COL is None:
        return '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="30"></svg>'
    bins = int(bins) if str(bins).isdigit() else 30
    bins = max(1, bins)

    fig, ax = plt.subplots()
    data = pd.to_numeric(main_df[HIST_COL], errors="coerce").dropna()
    ax.hist(data, bins=bins, color="#1f77b4", edgecolor="black")
    ax.set_xlabel(HIST_COL)
    ax.set_ylabel("Frequency")
    ax.set_title(f"{HIST_COL} histogram")
    return _fig_to_svg_str(fig)


def dashboard2_svg():
    """Line plot based on up to two numeric columns."""
    if LINE_COL1 is None:
        return '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="30"></svg>'

    fig, ax = plt.subplots()
    y1 = pd.to_numeric(main_df[LINE_COL1], errors="coerce")
    ax.plot(LINE_X, y1, label=str(LINE_COL1), linewidth=1.5)

    if LINE_COL2 is not None:
        y2 = pd.to_numeric(main_df[LINE_COL2], errors="coerce")
        ax.plot(LINE_X, y2, label=str(LINE_COL2), linewidth=1.5)

    ax.set_xlabel(LINE_X_NAME if LINE_X_NAME is not None else "index")
    ax.set_ylabel("Value")
    ax.set_title("Line plot of scores")
    if LINE_COL2 is not None:
        ax.legend(loc="best")
    return _fig_to_svg_str(fig)


def _ensure_dashboard_files():
    # Required by tester: local copies must exist.
    try:
        with open("dashboard1.svg", "w", encoding="utf-8") as f:
            f.write(dashboard1_svg(30))
        with open("dashboard1-query.svg", "w", encoding="utf-8") as f:
            f.write(dashboard1_svg(100))
        with open("dashboard2.svg", "w", encoding="utf-8") as f:
            f.write(dashboard2_svg())
    except Exception:
        # Don't fail import if plotting fails for an unexpected dataset schema.
        pass


_ensure_dashboard_files()


# ------------ Browse.json rate limiting ------------
_browse_last_request_ts_by_ip = {}  # ip -> timestamp
_browse_visitors = set()


# ------------ A/B testing ------------
_home_visit_count = 0
_donate_clicks = {"A": 0, "B": 0}  # donate.html?from=A/B click counters


# ------------ Email validation ------------
EMAIL_RE = re.compile(r"^[A-Za-z0-9]+@[A-Za-z0-9]+\.[A-Za-z]{3}$")


def _render_home(version: str) -> str:
    version = version if version in ("A", "B") else "A"
    bg = "#eef2ff" if version == "A" else "#fff7ed"
    donate_color = "#2563eb" if version == "A" else "#c2410c"
    version_label = "Version A" if version == "A" else "Version B"

    # Must include hyperlinks and SVG images. 
    return f"""
<html>
  <head>
    <script src="https://code.jquery.com/jquery-3.4.1.js"></script>
    <script>
      function subscribe() {{
        var email = prompt("What is your email?", "????");
        $.post({{
          type: "POST",
          url: "email",
          data: email,
          contentType: "application/text; charset=utf-8",
          dataType: "json"
        }}).done(function(data) {{
          alert(data);
        }}).fail(function(data) {{
          alert("POST failed");
        }});
      }}
    </script>
  </head>
  <body style="background:{bg};">
    <h1>Welcome! ({version_label})</h1>
    <p>Enjoy the data.</p>
    <a href="/browse.html">Browse</a><br/>
    <a href="/donate.html?from={version}" style="color:{donate_color};font-weight:bold;">Donate</a><br/>

    <div>
      <h2>Dashboard</h2>
      <img src="/dashboard1.svg"><br><br>
      <img src="/dashboard1.svg?bins=100"><br><br>
      <img src="/dashboard2.svg"><br><br>
    </div>

    <button onclick="subscribe()">Subscribe</button>
  </body>
</html>
""".strip()


@app.route("/")
def home():
    global _home_visit_count
    visit_idx = _home_visit_count
    _home_visit_count += 1

    if visit_idx < 10:
        # Alternate A/B for the first 10 visits (visit 0 is A).
        version = "A" if visit_idx % 2 == 0 else "B"
    else:
        version = "A" if _donate_clicks["A"] >= _donate_clicks["B"] else "B"
    return _render_home(version)


@app.route("/browse.html")
def browse_html():
    table = main_df.to_html(
        index=False,
        escape=False,
        float_format="%.15g",
    )
    return f"<html><body><h1>Browse Dataset</h1>{table}</body></html>"


@app.route("/browse.json")
def browse_json():
    ip = request.remote_addr or "unknown"
    now = time.time()
    last_ts = _browse_last_request_ts_by_ip.get(ip)
    if last_ts is not None and (now - last_ts) < 60:
        retry_after = int(60 - (now - last_ts))
        retry_after = retry_after if retry_after > 0 else 1
        resp = make_response(jsonify({"error": "Too many requests"}), 429)
        resp.headers["Retry-After"] = str(retry_after)
        return resp

    _browse_last_request_ts_by_ip[ip] = now
    _browse_visitors.add(ip)
    records = main_df.to_dict(orient="records")
    return jsonify(records)


@app.route("/visitors.json")
def visitors_json():
    return jsonify(list(_browse_visitors))


@app.route("/donate.html")
def donate_html():
    from_v = request.args.get("from", "")
    if from_v in ("A", "B"):
        _donate_clicks[from_v] += 1

    a = _donate_clicks["A"]
    b = _donate_clicks["B"]
    return f"""
<html>
  <body>
    <h1>Donate to MP5</h1>
    <p>Please support our project.</p>
    <p>Current click counts: A={a}, B={b}</p>
  </body>
</html>
""".strip()


@app.route("/email", methods=["POST"])
def email():
    email_str = str(request.data, "utf-8").strip()

    if EMAIL_RE.match(email_str):
        # Count current subscribers based on emails.txt (valid emails only).
        num_subscribed = 0
        if os.path.exists("emails.txt"):
            with open("emails.txt", "r", encoding="utf-8") as f:
                num_subscribed = sum(1 for line in f if line.strip())

        with open("emails.txt", "a", encoding="utf-8") as f:
            f.write(email_str + "\n")

        num_subscribed += 1
        return jsonify(f"thanks, your subscriber number is {num_subscribed}!")

    # Invalid email: must NOT include 'thank' substring.
    return jsonify("stop")


@app.route("/dashboard1.svg")
def dashboard1_route():
    bins = request.args.get("bins", "30")
    return _svg_response(dashboard1_svg(bins))


@app.route("/dashboard2.svg")
def dashboard2_route():
    return _svg_response(dashboard2_svg())


if __name__ == "__main__":
    # Do not change threaded=False (MP5 requirement).
    app.run(host="0.0.0.0", debug=True, threaded=False)