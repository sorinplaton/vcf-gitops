"""Generate four lab dashboards (2026-12-04): "VCF domains" (lab-vcf, at the end of this file), "AI answer score"
(lab-ai-score) and "NSX" (lab-nsx), all fed by the
lab console's /metrics page (apps/monitoring/lab-console-metrics.yaml), and "Lab demo app" (lab-demo-app): podinfo's
traffic and latency with its log lines from Loki and the lab events (Argo CD syncs, alerts) drawn on the graphs.
usage: python3 tools/gen_lab_dashboards.py   (writes apps/monitoring/dashboards/lab-ai-score.json, lab-nsx.json, lab-demo-app.json, lab-vcf.json)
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


def dash(uid, title, tags, panels, frm, links=None, variables=None):
    return {"uid": uid, "title": title, "tags": tags, "timezone": "browser", "refresh": "5m", "schemaVersion": 41, "editable": True,
            "time": {"from": frm, "to": "now"}, "annotations": EVENTS, "links": links or [], "panels": panels,
            "templating": {"list": variables or []}}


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

# ---------------------------------------------------------------- demo app
_id[0] = 0
REAL = 'app="podinfo",path!~"delay.*|status.*"'
P95 = f'histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{{{REAL}}}[5m])))'
LOKI = {"type": "loki", "uid": "loki"}
logs = {"id": 9, "type": "logs", "title": "Pod logs (Loki)", "datasource": LOKI, "gridPos": {"x": 0, "y": 14, "w": 24, "h": 9},
        "description": "Log lines of the podinfo pods, newest first.",
        "targets": [{"refId": "A", "datasource": LOKI, "expr": '{source="mon-mgmt", app="podinfo"}', "maxLines": 200}],
        "options": {"showTime": True, "wrapLogMessage": True, "sortOrder": "Descending", "enableLogDetails": True, "dedupStrategy": "none"}}
demo = [
    stat("p95 latency", 0, 0, 6, P95, "s", steps((GREEN, None), (YELLOW, 0.3), (RED, 0.5)), "Real requests only: the deliberate slow and failing test calls are left out. The alert LabDemoAppSlow fires above 0.5 s for 10 minutes."),
    stat("Requests per second", 6, 0, 6, 'sum(rate(http_requests_total{app="podinfo"}[5m]))', "reqps"),
    stat("Errors (real requests)", 12, 0, 6, f'100 * (sum(rate(http_request_duration_seconds_count{{{REAL},status=~"5.."}}[5m])) or vector(0)) / sum(rate(http_request_duration_seconds_count{{{REAL}}}[5m]))',
         "percent", steps((GREEN, None), (YELLOW, 1), (RED, 5))),
    stat("Pods ready", 18, 0, 6, 'sum(kube_deployment_status_replicas_ready{deployment="podinfo"})', None, steps((RED, None), (YELLOW, 1), (GREEN, 2))),
    ts("p95 latency", 0, 4, 12, 10, [(P95, "p95"), (f'histogram_quantile(0.5, sum by (le) (rate(http_request_duration_seconds_bucket{{{REAL}}}[5m])))', "median")], "s",
       "The dashed markers are lab events: Argo CD syncs with their commit, and alerts as shaded spans.", mn=0),
    ts("Requests per second by status", 12, 4, 12, 10, [('sum by (status) (rate(http_requests_total{app="podinfo"}[5m]))', "{{status}}")], "reqps", "", mn=0, stack=True),
    logs,
]
json.dump(dash("lab-demo-app", "Lab demo app", ["lab", "demo"], demo, "now-1h"), open(os.path.join(OUT, "lab-demo-app.json"), "w"), indent=2)
# ---------------------------------------------------------------- VCF domains
# A second, outside reading of the VCF management and workload domains: VCF Operations watches the stack from inside
# it, this page is fed from the jump host (lab console /metrics: vcfmetrics.py, nsxmetrics.py) and the vCenter exporter.
_id[0] = 0
D = 'domain="$domain"'
VC, NSXM, DS = 'vcenter="vc-$domain-a"', 'manager="nsx-$domain-01a"', 'ds_name=~"vsan-$domain-.*"'
okbad, badok = steps((RED, None), (GREEN, 1)), steps((GREEN, None), (RED, 1))
words = lambda one, zero: {"mappings": [{"type": "value", "options": {"1": {"text": one, "index": 0}, "0": {"text": zero, "index": 1}}}]}


def state(title, x, w, expr, one="working", zero="DOWN", desc=""):
    p = stat(title, x, 1, w, expr, None, okbad, desc)
    p["fieldConfig"]["defaults"].update(words(one, zero), noValue="off")
    return p


def row(title, y):
    _id[0] += 1
    return {"id": _id[0], "type": "row", "title": title, "collapsed": False, "gridPos": {"x": 0, "y": y, "w": 24, "h": 1}, "panels": []}


def table(title, x, y, w, h, expr, rename, desc="", unit=None, hide=()):
    return panel("table", title, x, y, w, h, [(expr, "", {"instant": True, "format": "table"})], unit, None, desc,
                 {"showHeader": True}, {"color": {"mode": "thresholds"}, "thresholds": steps((GREY, None))}, None,
                 transformations=[{"id": "organize", "options": {"excludeByName": {"Time": True, **{h_: True for h_ in hide}}, "renameByName": rename}}])


vcf = [
    row("Is the platform working (read from the jump host, outside VCF)", 0),
    state("VCF Operations", 0, 4, 'max(vcf_appliance_up{kind="vcf-operations"})', desc="The tool that normally watches VCF. If it is down, its own alerts stop: the alert LabVcfOperationsDown reaches the phone from here."),
    state("SDDC Manager", 4, 4, 'min(vcf_appliance_up{kind="sddc-manager"} * on () group_left vcf_sddc_manager_api_up)', desc="Login and API answer."),
    state("VCF services runtime", 8, 4, 'max(vcf_appliance_up{kind="vcf-services-runtime"})', desc="vsp-01a: the runtime behind fleet management and the VCF services."),
    state("vCenter", 12, 3, f'max(vcf_appliance_up{{kind="vcenter",{D}}})', desc="SDK answers and a REST login works."),
    state("NSX Manager", 15, 3, f'max(vcf_appliance_up{{kind="nsx-manager",{D}}})', "stable", "DOWN", "Cluster status STABLE."),
    state("Supervisor", 18, 3, f'max(vcf_appliance_up{{kind="supervisor",{D}}})', "ready", "DOWN", "config RUNNING and kubernetes READY."),
    state("Domain in SDDC Manager", 21, 3, f'max(vcf_domain_active{{{D}}})', "ACTIVE", "NOT ACTIVE"),
    timeline("Appliances over time", 0, 5, 16, 9, f'max by (appliance) (vcf_appliance_up{{domain=~"$domain|mgmt"}})', "{{appliance}}",
             {1: ("working", GREEN), 0: ("down", RED)}, "Each appliance is asked to do something real every 5 minutes. A gap means it was powered off on purpose."),
    stat("Alerts firing now", 16, 5, 4, 'count(ALERTS{alertstate="firing", alertname!~"Watchdog|InfoInhibitor"}) or vector(0)', None, steps((GREEN, None), (YELLOW, 1), (RED, 3)),
         "Every firing alert is also pushed to the phone by the lab console."),
    stat("Monitoring heartbeat", 20, 5, 4, "lab_monitoring_heartbeat_age_seconds", "s", steps((GREEN, None), (YELLOW, 600), (RED, 900)),
         "Seconds since Alertmanager last told the lab console it is alive. Past 15 minutes the console itself pushes 'monitoring stack silent' to the phone."),
    stat("Health reading age", 16, 9, 4, "vcf_appliance_check_age_seconds", "s", steps((GREEN, None), (YELLOW, 900), (RED, 1200))),
    stat("Upgrade available", 20, 9, 4, f'max(vcf_domain_upgrade_available{{{D}}})', None, None, "1 when SDDC Manager offers an upgrade for this domain."),

    row("vSAN of the domain", 14),
    stat("Objects inaccessible", 0, 15, 4, f'max(vsan_objects{{{D},state="inaccessible"}})', None, badok, "Data that cannot be read right now. On 2 December this reached 101."),
    stat("Objects with reduced availability", 4, 15, 4, f'max(vsan_objects{{{D},state="reduced"}})', None, steps((GREEN, None), (YELLOW, 1))),
    stat("Objects healthy", 8, 15, 4, f'max(vsan_objects{{{D},state="healthy"}})'),
    stat("Resync left", 12, 15, 4, f'max(vsan_resync_gb{{{D}}})', "decgbytes", steps((GREEN, None), (YELLOW, 1))),
    stat("Free space", 16, 15, 4, f'100 * max(vmware_datastore_freespace_size{{{DS}}}) / max(vmware_datastore_capacity_size{{{DS}}})', "percent", steps((RED, None), (YELLOW, 15), (GREEN, 25))),
    stat("Hosts not answering", 20, 15, 4, f'max(vsan_hosts_unreachable{{{D}}})', None, badok),
    ts("Cache write backlog per host", 0, 19, 12, 8, [(f'max by (host) (vsan_host_cache_backlog_gb{{{D}}})', "{{host}}")], "decgbytes",
       "Data waiting in each host's cache tier to be written down. Above 5 GB the host is falling behind: this preceded both vSAN incidents.", mn=0),
    ts("vSAN objects not healthy", 12, 19, 12, 8, [(f'max by (state) (vsan_objects{{{D},state!="healthy"}})', "{{state}}"), (f'max(vsan_resync_objects{{{D}}})', "resyncing")], None, "", mn=0),

    row("ESXi hosts of the domain", 27),
    ts("Host CPU", 0, 28, 8, 8, [(f'100 * max by (host_name) (vmware_host_cpu_usage{{{VC}}}) / max by (host_name) (vmware_host_cpu_max{{{VC}}})', "{{host_name}}")], "percent", "", 100, 0),
    ts("Host memory", 8, 28, 8, 8, [(f'100 * max by (host_name) (vmware_host_memory_usage{{{VC}}}) / max by (host_name) (vmware_host_memory_max{{{VC}}})', "{{host_name}}")], "percent", "", 100, 0),
    timeline("Hosts connected, not in maintenance", 16, 28, 8, 8,
             f'max by (host_name) (vmware_host_connection_state{{{VC}, state="connected"}}) * (1 - max by (host_name) (vmware_host_maintenance_mode{{{VC}}}))', "{{host_name}}",
             {1: ("in service", GREEN), 0: ("out", RED)}, "As the domain's vCenter sees each host."),

    row("NSX of the domain", 36),
    timeline("Transport nodes", 0, 37, 12, 7, f'max by (node) (nsx_transport_node_up{{{NSXM}}})', "{{node}}", updown, "Edges are often powered off on purpose in this lab."),
    ts("NSX Manager load and memory", 12, 37, 6, 7, [(f'max(nsx_manager_load1{{{NSXM}}})', "load (1 min)"), (f'max(nsx_manager_memory_used_percent{{{NSXM}}}) / 10', "memory used / 10 %")], None, "", mn=0),
    stat("Open NSX alarms", 18, 37, 3, f'sum(max by (severity, event) (nsx_alarms_open{{{NSXM}}}))', None, None, "A lab always carries some; the Lab NSX dashboard lists them.", h=7),
    stat("Tunnels down", 21, 37, 3, f'sum(max by (node) (nsx_transport_node_tunnels_down{{{NSXM}}})) or vector(0)', None, badok, h=7),

    row("vCenter of the domain", 44),
    timeline("Appliance health checks", 0, 45, 10, 8, f'max by (check) (vcenter_appliance_health{{{VC}}} < bool 2)', "{{check}}",
             {1: ("green or yellow", GREEN), 0: ("orange or red", RED)}, "The appliance's own health: load, memory, disks, database space, swap."),
    table("Triggered alarms", 10, 45, 14, 8, f'max by (status, alarm, entity) (vcenter_alarm_triggered{{{VC}}})', {"status": "Status", "alarm": "Alarm", "entity": "On"},
          "Every red or yellow alarm vCenter shows right now. Many vSphere HA ones are long-standing in this lab; a NEW red one raises the alert LabVcenterNewRedAlarm.", hide=("Value",)),

    row("SDDC Manager (whole VCF instance)", 53),
    stat("Services up", 0, 54, 4, "sum(vcf_service_up)", None, steps((RED, None), (GREEN, 5)), "Of its 5 services (LCM, domain manager, operations manager, common services, UI)."),
    stat("Tasks failed, last 24 h", 4, 54, 4, "vcf_tasks_failed_24h", None, steps((GREEN, None), (YELLOW, 1))),
    stat("Tasks running", 8, 54, 4, "vcf_tasks_in_progress"),
    stat("Last successful backup", 12, 54, 4, "vcf_backup_last_success_timestamp_seconds * 1000", "dateTimeFromNow", None, "SDDC Manager has no backup schedule in this lab: backups run with the lab shutdown job."),
    stat("Open warnings", 16, 54, 4, "sum(vcf_resource_warnings)", None, None, "Resource warnings kept by SDDC Manager, mostly from past workflows."),
    stat("Shortest certificate", 20, 54, 4, f'min(vcf_certificate_expiry_timestamp_seconds{{{D}}} - time()) / 86400', "d", steps((RED, None), (YELLOW, 30), (GREEN, 90))),
    table("Certificates of the domain, days left", 0, 58, 24, 9, f'sort((max by (resource, type) (vcf_certificate_expiry_timestamp_seconds{{{D}}}) - time()) / 86400)',
          {"resource": "Resource", "type": "Type", "Value": "Days left"}, "As SDDC Manager reports them.", "d"),
]
# Claude's verdict for the selected domain, written by the lab console every 10 minutes (vcfai.review) and read
# through the Infinity data source "lab-console"; the page behind it shows the facts it was given.
INF = {"type": "yesoreyeram-infinity-datasource", "uid": "lab-console"}
for p_ in vcf:
    p_["gridPos"]["y"] += 3
_id[0] += 1
vcf.insert(0, {
    "id": _id[0], "type": "table", "title": "Claude's reading of this domain (every 10 min)", "datasource": INF, "gridPos": {"x": 0, "y": 0, "w": 24, "h": 3},
    "description": "Verdict and one line written by Claude from the numbers on this board. Reasons, things to do, alarm triage and outage rehearsals: Lab console > VCF by Claude.",
    "targets": [{"refId": "A", "datasource": INF, "type": "json", "source": "url", "format": "table", "parser": "backend",
                 "url": "http://10.0.6.27:8099/api/vcf-status?domain=${domain}", "url_options": {"method": "GET"},
                 "columns": [{"selector": "verdict", "text": "Verdict", "type": "string"}, {"selector": "status", "text": "Reading", "type": "string"},
                             {"selector": "updated", "text": "At", "type": "string"}]}],
    "fieldConfig": {"defaults": {"custom": {"cellOptions": {"type": "auto"}}}, "overrides": [
        {"matcher": {"id": "byName", "options": "Verdict"}, "properties": [
            {"id": "custom.width", "value": 130}, {"id": "custom.cellOptions", "value": {"type": "color-background", "mode": "basic"}},
            {"id": "mappings", "value": [{"type": "value", "options": {"HEALTHY": {"color": GREEN, "index": 0}, "WATCH": {"color": YELLOW, "index": 1},
                                                                     "ACT": {"color": RED, "index": 2}, "?": {"color": GREY, "index": 3}}}]}]},
        {"matcher": {"id": "byName", "options": "At"}, "properties": [{"id": "custom.width", "value": 80}]}]},
    "options": {"showHeader": False, "cellHeight": "md"},
    "transformations": [{"id": "organize", "options": {"indexByName": {"Verdict": 0, "Reading": 1, "At": 2}}}],
    "links": [{"title": "Reasons, alarm triage, outage rehearsal", "url": "http://10.0.6.27:8099/vcf?domain=${domain}", "targetBlank": True}]})
json.dump(dash("lab-vcf", "VCF domains", ["lab", "vcf"], vcf, "now-6h",
               [{"title": "VCF by Claude", "url": "http://10.0.6.27:8099/vcf", "type": "link", "targetBlank": True},
                {"title": "Lab NSX", "url": "/d/lab-nsx", "type": "link"}],
               [{"name": "domain", "label": "Domain", "type": "custom", "query": "mgmt,wld01", "current": {"text": "mgmt", "value": "mgmt"},
                 "options": [{"text": "mgmt", "value": "mgmt", "selected": True}, {"text": "wld01", "value": "wld01", "selected": False}],
                 "multi": False, "includeAll": False}]),
          open(os.path.join(OUT, "lab-vcf.json"), "w"), indent=2)
print("written")
