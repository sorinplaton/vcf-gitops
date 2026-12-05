#!/bin/bash
# Demo drill (2026-12-04): make a REAL VCF alert fire without touching the lab itself.
# "start" lowers the threshold of LabVsanCacheBacklogHigh from 5 GB to DRILL_GB (default 1.8: esx-05a idles at
# about 2.2 GB of cache backlog), commits and pushes it; Argo CD applies it, the alert fires about 12 minutes later
# on a real reading and reaches the phone through the normal path. "stop" puts 5 GB back the same way.
# Nothing but this one rule changes. usage: tools/drill-vcf-alert.sh start|stop|status
set -euo pipefail
cd "$(dirname "$0")/.."
F=apps/monitoring/lab-alerts.yaml
GB=${DRILL_GB:-1.8}
K="kubectl --kubeconfig $HOME/.kube/config --context 10.1.1.85 -n platform-ops-mj3pd"
now=$(grep -o 'vsan_host_cache_backlog_gb) > [0-9.]*' $F | awk '{print $3}')
push() {
  git add $F && git commit -q -m "$1" && git push -q origin mgmt-platform-ops
  $K annotate applications.argoproj.io monitoring-exporters argocd.argoproj.io/refresh=normal --overwrite >/dev/null \
    || echo "could not ask Argo CD to refresh (login expired?): it will notice by itself within a few minutes"
  echo "$(date +%H:%M:%S) pushed $(git log --oneline -1)"
}
case "${1:-status}" in
  start) [ "$now" = "5" ] || { echo "threshold is already $now GB: run stop first"; exit 1; }
         sed -i "s/vsan_host_cache_backlog_gb) > 5\$/vsan_host_cache_backlog_gb) > $GB/" $F
         push "Drill: LabVsanCacheBacklogHigh threshold 5 GB -> $GB GB (demo, to be reverted)"
         echo "the alert should reach the phone in about 12 minutes; run '$0 stop' afterwards" ;;
  stop)  [ "$now" != "5" ] || { echo "threshold is 5 GB: no drill running"; exit 0; }
         sed -i "s/vsan_host_cache_backlog_gb) > $now\$/vsan_host_cache_backlog_gb) > 5/" $F
         push "Drill over: LabVsanCacheBacklogHigh threshold back to 5 GB" ;;
  status) echo "LabVsanCacheBacklogHigh threshold: $now GB $([ "$now" = "5" ] && echo '(normal)' || echo '(DRILL RUNNING)')" ;;
  *) echo "usage: $0 start|stop|status"; exit 2 ;;
esac
