"""Generate apps/monitoring/dashboards/lab-map.json: a Grafana Canvas "Lab map" (2026-12-04).

The two Dells as frames with their nested ESXi hosts inside (home placement of the outer cluster's VM-host rules),
each host coloured by its CPU ready, each Dell with CPU and hottest CPU temperature, the vSAN datastores, and an AI
status line on top (Infinity data source "lab-console" -> http://10.0.6.27:8099/api/lab-status, written by Claude
through the Grafana LLM app).
usage: python3 tools/gen_lab_map.py > apps/monitoring/dashboards/lab-map.json
"""
import json

PROM = {"type": "prometheus", "uid": "prometheus"}
INF = {"type": "yesoreyeram-infinity-datasource", "uid": "lab-console"}
HOMES = {"R740": ["holo-esx-01a", "holo-esx-02a", "holo-esx-05a", "holo-esx-11a", "holo-esx-12a", "holo-esx-13a"],
         "R730xd": ["holo-esx-03a", "holo-esx-04a", "holo-esx-06a", "holo-esx-07a"]}
ROLE = {"01a": "mgmt", "02a": "mgmt", "03a": "mgmt", "04a": "mgmt", "05a": "wld01", "06a": "wld01", "07a": "wld01",
        "11a": "wld03", "12a": "wld03", "13a": "wld03"}
W, H = 1500, 760
FG, MUTED, LINE = "#d8d9da", "#8e9298", "#2a2e35"


def place(x, y, w, h):
    return {"constraint": {"horizontal": "left", "vertical": "top"}, "placement": {"left": x, "top": y, "width": w, "height": h}}


def text(name, s, x, y, w, h, size=14, color=MUTED, align="left"):
    return {"type": "text", "name": name, "config": {"text": {"mode": "fixed", "fixed": s}, "size": size, "color": {"fixed": color},
                                                     "align": align, "valign": "middle"},
            "background": {"color": {"fixed": "transparent"}}, "border": {"color": {"fixed": "transparent"}}, **place(x, y, w, h)}


def field_text(name, field, x, y, w, h, size=14, color=FG, align="left"):
    return {"type": "text", "name": name, "config": {"text": {"mode": "field", "field": field, "fixed": ""}, "size": size,
                                                     "color": {"fixed": color}, "align": align, "valign": "middle"},
            "background": {"color": {"fixed": "transparent"}}, "border": {"color": {"fixed": "transparent"}}, **place(x, y, w, h)}


def metric(name, field, x, y, w, h, size=22):
    return {"type": "metric-value", "name": name,
            "config": {"text": {"mode": "field", "field": field, "fixed": ""}, "size": size, "color": {"fixed": "#ffffff"},
                       "align": "center", "valign": "middle"},
            "background": {"color": {"field": field, "fixed": "#3a3f47"}},
            "border": {"color": {"fixed": LINE}, "width": 1, "radius": 8}, **place(x, y, w, h)}


def frame_box(name, x, y, w, h):
    return {"type": "rectangle", "name": name, "config": {"text": {"mode": "fixed", "fixed": ""}, "align": "center", "valign": "middle",
                                                          "color": {"fixed": FG}, "size": 14},
            "background": {"color": {"fixed": "#181b1f"}}, "border": {"color": {"fixed": "#3d434c"}, "width": 1, "radius": 12}, **place(x, y, w, h)}


els = [text("status-label", "Lab right now (AI, every 5 min)", 30, 18, 600, 24, 13),
       field_text("status", "status", 30, 44, 1440, 40, 22, FG),
       field_text("updated", "updated", 1360, 18, 110, 24, 13, MUTED, "right")]
for i, (dell, hosts) in enumerate(HOMES.items()):
    x0 = 30 + i * 735
    els += [frame_box(f"{dell}-frame", x0, 104, 705, 520),
            text(f"{dell}-name", dell, x0 + 22, 118, 200, 34, 24, FG),
            text(f"{dell}-cpu-l", "CPU of nominal", x0 + 300, 118, 160, 18, 12),
            metric(f"{dell}-cpu", f"{dell} CPU", x0 + 300, 138, 180, 54, 26),
            text(f"{dell}-temp-l", "hottest CPU", x0 + 500, 118, 160, 18, 12),
            metric(f"{dell}-temp", f"{dell} temp", x0 + 500, 138, 180, 54, 26),
            text(f"{dell}-hosts-l", "Nested ESXi hosts: CPU ready per vCPU", x0 + 22, 212, 660, 22, 12)]
    for j, hname in enumerate(hosts):
        cx, cy = x0 + 22 + (j % 3) * 225, 244 + (j // 3) * 186
        short = hname.replace("holo-", "")
        els += [metric(f"{short}-ready", hname, cx, cy, 205, 120, 30),
                text(f"{short}-name", f"{short}  ({ROLE[short.split('-')[1]]})", cx, cy + 126, 205, 28, 14, FG, "center")]
els += [text("vsan-l", "vSAN free space", 30, 644, 300, 24, 13),
        metric("vsan-mgmt", "vsan-mgmt-01a", 30, 672, 340, 60, 22), text("vsan-mgmt-n", "vsan-mgmt-01a", 380, 672, 200, 60, 14, FG),
        metric("vsan-wld01", "vsan-wld01-01a", 600, 672, 340, 60, 22), text("vsan-wld01-n", "vsan-wld01-01a", 950, 672, 200, 60, 14, FG)]

ready = ('vmware_vm_cpu_ready_summation{vcenter="outer-10.0.6.21", vm_name=~"holo-esx-.*"} / on (vm_name, vcenter) '
         'group_left vmware_vm_num_cpu{vcenter="outer-10.0.6.21"} / 200')
dell_cpu = ('label_replace(label_replace(100*vmware_host_cpu_usage{vcenter=~"outer.*",host_name=~"10.0.6.5|10.0.6.6"}'
            '/vmware_host_cpu_max{vcenter=~"outer.*",host_name=~"10.0.6.5|10.0.6.6"}, "dell", "R740 CPU", "host_name", "10.0.6.5"),'
            ' "dell", "R730xd CPU", "host_name", "10.0.6.6")')
temp = ('label_replace(label_replace(max by (server) (idrac_sensors_temperature{name=~"CPU.*"}), "dell", "R740 temp", "server", "r740"),'
        ' "dell", "R730xd temp", "server", "r730xd")')
vsan = '100*vmware_datastore_freespace_size{ds_name=~"vsan-.*"}/vmware_datastore_capacity_size{ds_name=~"vsan-.*"}'


def target(ref, expr, legend):
    return {"refId": ref, "datasource": PROM, "expr": expr, "legendFormat": legend, "instant": True, "range": False}


def ov(regex, unit, steps, decimals=1, off=False):
    extra = [{"id": "mappings", "value": [{"type": "range", "options": {"from": -10, "to": -0.5,
                                                                     "result": {"text": "off", "color": "#3a3f47"}}}]}] if off else []
    return {"matcher": {"id": "byRegexp", "options": regex},
            "properties": extra + [{"id": "unit", "value": unit}, {"id": "decimals", "value": decimals},
                           {"id": "color", "value": {"mode": "thresholds"}},
                           {"id": "thresholds", "value": {"mode": "absolute", "steps": [{"color": c, "value": v} for c, v in steps]}}]}


panel = {
    "type": "canvas", "title": "", "id": 1, "gridPos": {"h": 26, "w": 24, "x": 0, "y": 0}, "transparent": True,
    "datasource": {"type": "datasource", "uid": "-- Mixed --"},
    # powered-off hosts have no CPU ready series: return -1 for them (from their power state), shown as a grey "off"
    "targets": [target("A", f'({ready}) or on (vm_name) (vmware_vm_power_state{{vcenter="outer-10.0.6.21", vm_name=~"holo-esx-.*"}} * 0 - 1)', "{{vm_name}}"), target("B", dell_cpu, "{{dell}}"), target("C", temp, "{{dell}}"), target("D", vsan, "{{ds_name}}"),
                {"refId": "E", "datasource": INF, "type": "json", "source": "url", "format": "table", "parser": "backend",
                 "url": "http://10.0.6.27:8099/api/lab-status", "url_options": {"method": "GET"},
                 "columns": [{"selector": "status", "text": "status", "type": "string"}, {"selector": "updated", "text": "updated", "type": "string"}]}],
    "fieldConfig": {"defaults": {"noValue": "off"}, "overrides": [
        ov("holo-esx-.*", "percent", [("#37872D", None), ("#E0B400", 3), ("#C4162A", 6)], off=True),
        ov("R740 CPU", "percent", [("#37872D", None), ("#E0B400", 85), ("#C4162A", 95)], 0),
        ov("R730xd CPU", "percent", [("#37872D", None), ("#E0B400", 120), ("#C4162A", 125)], 0),
        ov(".* temp", "celsius", [("#37872D", None), ("#E0B400", 90), ("#C4162A", 98)], 0),
        ov("vsan-.*", "percent", [("#C4162A", None), ("#E0B400", 15), ("#37872D", 25)], 0)]},
    "options": {"inlineEditing": False, "showAdvancedTypes": True, "panZoom": False, "infinitePan": False,
                "root": {"type": "frame", "name": "root", "elements": els,
                         "background": {"color": {"fixed": "transparent"}}, "border": {"color": {"fixed": "transparent"}},
                         "constraint": {"horizontal": "left", "vertical": "top"}, "placement": {"left": 0, "top": 0, "width": W, "height": H}}},
}
dash = {"uid": "lab-map", "title": "Lab map", "tags": ["lab", "ai"], "timezone": "browser", "refresh": "1m",
        "time": {"from": "now-15m", "to": "now"}, "schemaVersion": 41, "editable": True, "panels": [panel],
        "annotations": {"list": []}}
print(json.dumps(dash, indent=2))
