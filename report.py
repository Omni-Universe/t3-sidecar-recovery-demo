"""Generate a self-contained case explorer from a new run."""
import json
from pathlib import Path
from html import escape
from demo import run

cases = [
    ("lost-reply", "Lost reply", "A worker committed before its reply arrived. Can the lead recover without dispatching twice?"),
    ("unsafe-baseline", "Unsafe retry", "Same failure, different retry key. The receiver treats it as another job. A unique wake alone cannot prevent duplicate work."),
    ("approved", "Exact approval", "Repeat the recovery with an approval fixture for the exact candidate. Eligibility is the last step. There is no deployment tool."),
    ("normal", "No restart", "The worker finishes normally. A redundant completion still arrives. A simulated approval is present."),
    ("stale", "Old revision", "A callback belongs to an older revision. Even an approval for the current candidate cannot make that result valid."),
    ("cancelled", "Cancellation", "The owner cancels the task before the result arrives. The worker must not restart the parent."),
    ("self-review", "Self-review", "The worker presents itself for review. A separate reviewer is required even when the approval fixture matches."),
    ("wrong-build", "Wrong approval", "A previous build had approval. A new candidate must earn its own."),
    ("failed-test", "Failed check", "The regression check failed. An approval cannot override the failure.")
]
rows = [run(k) for k, _, _ in cases]
Path("traces.json").write_text(json.dumps(rows, indent=2), encoding="utf8")
html = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>After the lost reply · Omni Universe</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f6f5ee;color:#122f30;font:16px/1.5 system-ui,sans-serif}
main{max-width:1060px;margin:auto;padding:30px 5%}header,footer,.stats{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}
header,footer{border-top:1px solid #aebdb4;padding-top:15px}small,header,b,.tag{font:600 12px/1.5 monospace;letter-spacing:.06em;text-transform:uppercase}
h1{font:normal clamp(38px,6vw,66px)/1.05 Georgia,serif;letter-spacing:-.04em;margin:28px 0 10px}p{max-width:740px;margin:8px 0 21px}
section{display:none;border:1px solid #cbd4cc;background:#fffefa;border-radius:14px;padding:22px;margin:16px 0}
input{position:absolute;opacity:0}label{display:inline-block;border:1px solid #a7bab0;border-radius:22px;margin:3px 2px;padding:7px 13px;cursor:pointer;font-size:14px}
input:focus-visible+label{outline:3px solid #ed974f}input:checked+label{background:#154744;color:white}
.stats{background:#e6f0e7;padding:16px;border-radius:9px;margin:12px 0 20px}
.stats span{display:block;font-size:22px;font-weight:650;line-height:1.3}h2{margin:0;font-size:22px}
ol{padding:0;margin:0}li{display:grid;grid-template-columns:36px 110px 1fr;gap:6px;border-top:1px solid #e2e4de;padding:9px 0;font-size:15px}i{font:14px monospace;color:#607970}b{color:#14605a}
footer{font-size:13px;color:#405c58}footer p{margin:0;max-width:680px}
@media(max-width:600px){li{grid-template-columns:24px 1fr}li span{grid-column:2}section{padding:14px}.stats{justify-content:start}}
@media print{label,input{display:none}section{display:block!important;break-inside:avoid}}
"""
for n in range(len(rows)):
    html += f"#c{n}:checked~#panel{n}{{display:block}}"
html += """</style><main><header><span>Omni Universe / Systems engineering</span><span>Offline replay · 09 scenarios</span></header>
<h1>After the lost reply</h1>
<p>A lead asks a worker to plan a capacity change. The worker saves the plan, but the lead never gets the reply. Compare <strong>Lost reply</strong> with <strong>Unsafe retry</strong> to see why the dispatch ID matters.</p>
<small>Choose a recorded run</small><br>"""
for n, (_, title, _) in enumerate(cases):
    checked = "checked" if n == 0 else ""
    html += f'<input type="radio" name="case" id="c{n}" {checked}><label for="c{n}">{title}</label> '
for n, ((_, title, note), row) in enumerate(zip(cases, rows)):
    html += f'<section id="panel{n}"><h2>{title}</h2><p>{note}</p><div class="stats">'
    for label, value in [("Worker jobs",row["jobs"]),("Lead wakes",row["wakes"]),("Final decision",row["decision"])]:
        html += f'<div><small>{label}</small><span>{escape(str(value))}</span></div>'
    html += '</div><ol>'
    for step,(actor,detail) in enumerate(row["events"],1):
        html += f'<li><i>{step:02}</i><b>{escape(actor)}</b><span>{escape(detail)}</span></li>'
    html += '</ol></section>'
html += """<footer><strong>Scope</strong><p>Independent reconstruction of a T3 Code and sidecar workflow. Real Python child processes and SQLite writes. Simulated workers, service, reviewer and approvals. No model calls, production access or deployments. Rebuild with <code>python report.py</code>.</p></footer></main></html>"""
Path("Demo.html").write_text(html, encoding="utf8")
