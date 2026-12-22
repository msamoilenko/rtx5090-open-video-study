#!/bin/bash
cd /root/bench || exit 1
runone() {
  local name="$1" timeout="$2"
  /venv/main/bin/python /root/run_one.py "/root/${name}.json" "$name" "$timeout" > "/root/bench/results/run_${name}.log" 2>&1
  echo "$(date -u +%T) done $name rc=$?"
}
runone v2_ltx25_s1234 1200
runone v2_wan5b_s42 1200
runone v2_wan5b_s1234 1200
runone v2_wan14b_lightning_s42 1200
runone v2_wan14b_lightning_s1234 1200
# wait for the Hunyuan weights (started earlier) before the two slow runs
for i in $(seq 1 120); do [ -f /root/bench/dl_hunyuan_DONE ] && break; sleep 10; done
ls /root/bench/dl_hunyuan_DONE >/dev/null 2>&1 || echo "HUNYUAN DOWNLOAD NOT DONE" > /root/bench/v2_hunyuan_dl_missing
runone v2_hunyuan15_s42 2400
runone v2_hunyuan15_s1234 2400
echo "$(date -u +%T) ALL_DONE" > /root/bench/v2_all_done
