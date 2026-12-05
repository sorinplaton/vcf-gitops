#!/bin/bash
# Demo drill (2026-12-04): make a REAL VCF alert fire without touching the lab itself.
# "start" raises the threshold of LabVsanSpaceLow from 15 % to DRILL_PCT (default 30) and shortens its wait from
# 30 to DRILL_FOR minutes (default 6), commits and pushes; Argo CD applies it and the alert fires on the real free
# space of vsan-mgmt-01a, which sat between 25.9 and 26.4 % for the whole day (wld01 has 51 %, it stays quiet).
# It reaches the phone through the normal path about 8 minutes after the push. "stop" puts 15 % / 30 m back.
# Nothing but this one rule changes.
# (The first version used the vSAN cache backlog of esx-05a: that reading dropped from 2.4 to 0.1 GB during a dry
# run and the alert never fired. A drill needs a reading that does not move.)
# usage: tools/drill-vcf-alert.sh start|stop|status
set -euo pipefail
cd "$(dirname "$0")/.."
F=apps/monitoring/lab-alerts.yaml
PCT=${DRILL_PCT:-30}; FOR=${DRILL_FOR:-6}
K="kubectl --kubeconfig $HOME/.kube/config --context 10.1.1.85 -n platform-ops-mj3pd"
now=$(grep -A1 'alert: LabVsanSpaceLow' $F | grep -o '< [0-9.]*$' | awk '{print $2}')
set_rule() {   # threshold, minutes: only inside the LabVsanSpaceLow rule
  sed -i "/alert: LabVsanSpaceLow/,/labels:/ { s/< [0-9.]*\$/< $1/; s/for: [0-9]*m/for: $2m/ }" $F
}
push() {
  git add $F && git commit -q -m "$1" && git push -q origin mgmt-platform-ops
  $K annotate applications.argoproj.io monitoring-exporters argocd.argoproj.io/refresh=normal --overwrite >/dev/null \
    || echo "could not ask Argo CD to refresh (login expired?): it will notice by itself within a few minutes"
  echo "$(date +%H:%M:%S) pushed $(git log --oneline -1)"
}
case "${1:-status}" in
  start) [ "$now" = "15" ] || { echo "threshold is already $now %: run stop first"; exit 1; }
         set_rule "$PCT" "$FOR"
         push "Drill: LabVsanSpaceLow threshold 15 % -> $PCT %, wait 30 m -> $FOR m (demo, to be reverted)"
         echo "the alert should reach the phone in about $((FOR + 2)) minutes; run '$0 stop' afterwards" ;;
  stop)  [ "$now" != "15" ] || { echo "threshold is 15 %: no drill running"; exit 0; }
         set_rule 15 30
         push "Drill over: LabVsanSpaceLow back to 15 % / 30 m" ;;
  status) echo "LabVsanSpaceLow threshold: $now % $([ "$now" = "15" ] && echo '(normal)' || echo '(DRILL RUNNING)')" ;;
  *) echo "usage: $0 start|stop|status"; exit 2 ;;
esac
