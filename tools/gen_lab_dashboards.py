"""Generate two lab dashboards (2026-12-04): "AI answer score" (lab-ai-score) and "NSX" (lab-nsx), both fed by the
lab console's /metrics page (apps/monitoring/lab-console-metrics.yaml).
usage: python3 tools/gen_lab_dashboards.py   (writes apps/monitoring/dashboards/lab-ai-score.json and lab-nsx.json)
"""
import json, os

PROM = {"type": "prometheus", "uid": "prometheus"}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "apps", "monitoring", "dashboards")
GREEN, YELLOW, RED, GREY = "#37872D", "#E0B400", "#C4162A", "#5a6068"
EVENTS = {"list": [{"name": "Lab events", "enable": True, "hide": False, "iconColor": "#F2994A",
                    "datasource": {"type": "grafana", "uid": "-- Grafana --"},
                    "target": {"type": "tags", "tags": ["lab"], "matchAny": True, "limit": 500}}]}
_id = [0]


def steps(*pairs):
    return {"mode": "absolute", "steps": [{"color": c, "value": v} for c, v in pairs]}


def panel(typ, title, x, y, w, h, targets, unit=None, thresholds=None, desc="", options=None, defaults=None, overrides=None, **kw):
    _id[0] += 1
    d = {"color": {"mode": "thresholds" if thresholds else "palette-classic"}}
    if unit:
        d["unit"] = unit
    if thresholds:
        d["thresholds"] = thresholds
    d.update(defaults or {})
    return {"id": _id[0], "type": typ, "title": title, "description": desc, "datasource": PROM,
            "gridPos": {"x": x, "y": y, "w": w, "h": h},
            "targets": [{"refId": chr(65 + i), "datasource": PROM, "expr": e, "legendFormat": l, **(ex or {})} for i, (e, l, *rest) in enumerate(targets) for ex in [rest[0] if rest else None]],
            "fieldConfig": {"defaults": d, "overrides": overrides or []}, "options": options or {}, **kw}


def stat(title, x, y, w, expr, unit=None, thresholds=None, desc="", legend="", text=False, h=4):
    return panel("stat", title, x, y, w, h, [(expr, legend, {"instant": True})], unit, thresholds, desc,
                 {"reduceOptions": {"calcs": ["lastNotNull"]}, "colorMode": "background" if thresholds else "none",
                  "graphMode": "none", "textMode": "auto"})


def ts(title, x, y, w, h, targets, unit=None, desc="", mx=None, mn=None, stack=False):
    d = {"custom": {"lineWidth": 2, "fillOpacity": 20 if stack else 0, "showPoints": "never", "spanNulls": 300000,
                    "stacking": {"mode": "normal" if stack else "none"}}}
    if mx is not None:
        d["max"] = mx
    if mn is not None:
        d["min"] = mn
    return panel("timeseries", title, x, y, w, h, targets, unit, None, desc,
                 {"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi", "sort": "desc"}}, d)


def timeline(title, x, y, w, h, expr, legend, mapping, desc=""):
    lo, hi = mapping[0][1], mapping[1][1]   # colours from thresholds (0 and 1); the mapping only gives the words
    return panel("state-timeline", title, x, y, w, h, [(expr, legend)], None, steps((lo, None), (hi, 1)), desc,
                 {"mergeValues": True, "showValue": "never", "rowHeight": 0.8, "legend": {"showLegend": False}, "tooltip": {"mode": "single"}},
                 {"custom": {"fillOpacity": 85, "lineWidth": 0, "spanNulls": 7200000},
                  "mappings": [{"type": "value", "options": {str(k): {"text": t, "index": i} for i, (k, (t, c)) in enumerate(mapping.items())}}]})


def dash(uid, title, tags, panels, frm, links=None):
    return {"uid": uid, "title": title, "tags": tags, "timezone": "browser", "refresh": "5m", "schemaVersion": 41, "editable": True,
            "time": {"from": frm, "to": "now"}, "annotations": EVENTS, "links": links or [], "panels": panels}


# ---------------------------------------------------------------- AI answer score
good = steps((RED, None), (YELLOW, 70), (GREEN, 85))
ai = [
    stat("Score of the last run", 0, 0, 5, "lab_ai_eval_score_percent", "percent", good,
         "Share of the graded questions that Ask the lab answered correctly in the last scoring run."),
    stat("Correct", 5, 0, 4, 'lab_ai_eval_questions{result="correct"}', desc="Answers that contained the value computed by code."),
    stat("Wrong or failed", 9, 0, 4, 'sum(lab_ai_eval_questions{result=~"wrong|error"})', None, steps((GREEN, None), (YELLOW, 1), (RED, 5))),
    stat("Skipped", 13, 0, 3, 'lab_ai_eval_questions{result="skipped"}', desc="Questions with nothing to find at the time, for example no endpoint down."),
    stat("Last run", 16, 0, 4, "lab_ai_eval_last_run_timestamp_seconds * 1000", "dateTimeFromNow"),
    stat("Duration", 20, 0, 4, "lab_ai_eval_duration_seconds", "s"),
    ts("Score over time", 0, 4, 14, 8, [("lab_ai_eval_score_percent", "score")], "percent", "One point per scrape; the value changes once a night, after the scoring run.", 100, 0),
    panel("bargauge", "Score by data source", 14, 4, 10, 8, [("100 * avg by (source) (lab_ai_eval_question_correct)", "{{source}}", {"instant": True})],
          "percent", good, "Which part of the lab the model answers best about.",
          {"orientation": "horizontal", "displayMode": "basic", "reduceOptions": {"calcs": ["lastNotNull"]}, "valueMode": "color"},
          {"min": 0, "max": 100}),
    timeline("Each question, run after run", 0, 12, 24, 14, "max by (id) (lab_ai_eval_question_correct)", "{{id}}",
             {1: ("correct", GREEN), 0: ("wrong", RED)}, "Green while the answer was right, red while it was wrong. A question that keeps flipping is one the model guesses."),
]
json.dump(dash("lab-ai-score", "AI answer score", ["lab", "ai"], ai, "now-7d",
               [{"title": "Last run, question by question", "url": "http://10.0.6.27:8099/eval", "type": "link", "targetBlank": True}]),
          open(os.path.join(OUT, "lab-ai-score.json"), "w"), indent=2)

# ---------------------------------------------------------------- NSX
_id[0] = 0
updown = {1: ("up", GREEN), 0: ("down", RED)}
nsx = [
    stat("NSX Managers up", 0, 0, 4, "sum(max by (manager) (nsx_manager_up))", None, steps((RED, None), (GREEN, 2))),
    stat("Clusters stable", 4, 0, 4, "sum(max by (manager) (nsx_cluster_stable))", None, steps((RED, None), (GREEN, 2))),
    stat("Host nodes up", 8, 0, 4, 'sum(max by (manager, node) (nsx_transport_node_up{type="host"}))', None, steps((RED, None), (YELLOW, 5), (GREEN, 7))),
    stat("Edge nodes up", 12, 0, 4, 'sum(max by (manager, node) (nsx_transport_node_up{type="edge"}))', None, None,
         "Edges are powered off on purpose when the lab runs light, so this number is not coloured."),
    stat("Open alarms", 16, 0, 4, "sum(max by (manager, severity, event) (nsx_alarms_open))", None, None,
         "A lab always carries some: password expiry, remote logging not configured. The table below says which."),
    stat("Tunnels down", 20, 0, 4, "sum(max by (manager, node) (nsx_transport_node_tunnels_down))", None, steps((GREEN, None), (RED, 1))),
    timeline("Transport nodes", 0, 4, 14, 9, "max by (node) (nsx_transport_node_up)", "{{node}}", updown,
             "Host and edge transport nodes as their NSX Manager sees them."),
    panel("bargauge", "Open alarms by severity", 14, 4, 10, 9,
          [('sum by (manager, severity) (max by (manager, severity, event) (nsx_alarms_open)) > 0', "{{manager}} {{severity}}", {"instant": True})],
          None, None, "", {"orientation": "horizontal", "displayMode": "basic", "reduceOptions": {"calcs": ["lastNotNull"]}},
          {"color": {"mode": "fixed", "fixedColor": "#5794F2"}, "min": 0}),
    ts("Manager load (1 min)", 0, 13, 8, 8, [("max by (manager) (nsx_manager_load1)", "{{manager}}")], None, "Load average of each NSX Manager appliance.", mn=0),
    ts("Manager memory used", 8, 13, 8, 8, [("max by (manager) (nsx_manager_memory_used_percent)", "{{manager}}")], "percent", "", 100, 0),
    ts("Tunnels up per host", 16, 13, 8, 8, [("max by (node) (nsx_transport_node_tunnels_up)", "{{node}}")], None, "Overlay tunnels with BFD up, per transport node.", mn=0),
    ts("Edge CPU", 0, 21, 12, 8, [("max by (node, kind) (nsx_edge_cpu_percent)", "{{node}} {{kind}}")], "percent",
       "Datapath and services cores of each edge; empty while the edges are off.", 100, 0),
    panel("table", "Open alarms by event", 12, 21, 12, 8,
          [('sort_desc(sum by (manager, severity, event) (max by (manager, severity, event) (nsx_alarms_open)) > 0)', "", {"instant": True, "format": "table"})],
          None, None, "", {"showHeader": True, "sortBy": [{"displayName": "open", "desc": True}]}, None, None,
          transformations=[{"id": "organize", "options": {"excludeByName": {"Time": True}, "renameByName": {"Value": "open"}}}]),
]
json.dump(dash("lab-nsx", "Lab NSX", ["lab", "nsx"], nsx, "now-6h"), open(os.path.join(OUT, "lab-nsx.json"), "w"), indent=2)
print("written")
