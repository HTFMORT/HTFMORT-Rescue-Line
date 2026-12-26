run(){ timeout 150 python3 harness.py "$@" 2>&1 | grep -E "RESULT" | python3 -c "import json,sys; r=json.loads(sys.stdin.read()[7:]); print(r['course'], r['state'], 'off', r['max_off'], r['p95_off'], 'goal_d', r['goal_d'], 'hits', r['hits'], 'v', r['speed_mm_s'], r['counts'], r['msg'][:40])"; }
echo "== pitch 55"; for c in f_curves f_cross_L f_cross_R f_cross_S f_dead f_gap f_obst f_tour; do run $c 55 55 70; done
echo "== silver stop"; run f_silver 55 55 40 '{"evac":"stop"}'
echo "== cfg 50 / 60 (camera 55)"; run f_cross_R 55 50 50; run f_dead 55 60 50; run f_tour 55 60 70; run f_tour 55 50 70
echo "== speed 55"; run f_curves 55 55 50 '{"speed":55}'; run f_tour 55 55 70 '{"speed":55}'; run f_cross_L 55 55 50 '{"speed":55}'
