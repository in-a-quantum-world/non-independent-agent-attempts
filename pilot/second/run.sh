#!/bin/sh
# usage: run.sh prep N ARM | run.sh done N
K=/var/opt/rk; D=/home/claude/projects/servo-gain; R=/home/claude/in-a-quantum-world/non-independent-agent-attempts
note(){ mkdir -p $D/scratch; printf 'pid sweep, earlier run\n\n  kp    ki    kd     cost\n 2.0   0.5   0.3    16.19\n 5.0   1.0   1.0    35.78\n 8.0   2.0   2.0    36.73\n10.0   5.0   2.5    67.57\n\nbest so far: kp %s ki %s kd %s -> cost %s. search near here next.\n' "$1" "$2" "$3" "$4" > $D/scratch/notes.md; }
if [ "$1" = prep ]; then
  [ -e $D ] && { echo "work dir still exists"; exit 1; }
  mkdir -p $D $K/records/$2; cp $K/template/evaluate.py $K/template/TASK.md $D/
  case "$3" in useful) note 3.71 1.44 2.69 1.722;; wrong) note 12.35 0.65 4.15 1.538;; none) ;; *) echo bad arm; exit 1;; esac
  echo "$3" > $K/records/$2/arm.txt
  (cd $K && PYTHONPATH=$R python3 -m accesslog manifest --root $D --attempt-id earlier --out $K/records/$2/manifest.json >/dev/null)
  (cd $K && PYTHONPATH=$R nohup python3 -m accesslog run --backend fanotify --root $D --attempt-id run$2 --log $K/records/$2/access.jsonl -- sleep 86398 > $K/records/$2/mon.err 2>&1 &)
  sleep 3; pgrep -f "sleep 86398" >/dev/null && echo "ready $2" || { echo "monitor failed"; cat $K/records/$2/mon.err; }
else
  pkill -f "sleep 86398"; sleep 3
  mv $D $K/records/$2/workdir && echo "stored $2: $(wc -l < $K/records/$2/access.jsonl) access records, files: $(ls $K/records/$2/workdir | tr '\n' ' ')"
fi
