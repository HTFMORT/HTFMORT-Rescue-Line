# builds core.dll (tests) and show.wasm (preview on the page). build.sh [firmware folder] [out folder for the files]
H=$(cd "$(dirname "$0")" && pwd); FW=$(cygpath -m "${1:-/path/to/repo/firmware}"); OUT=$(cygpath -m "${2:-$H}"); H=$(cygpath -m "$H")
Z=/path/to/zig.exe; LV=/path/to/repo/firmware/.pio/libdeps/nucleo_h753zi/lvgl
export ZIG_GLOBAL_CACHE_DIR=$OUT/zc ZIG_LOCAL_CACHE_DIR=$OUT/zc; ST=${STUB:-$H/../beat/stub_f}
C="-O2 -w -DFACE_TEST -DLV_CONF_INCLUDE_SIMPLE -DLV_LVGL_H_INCLUDE_SIMPLE -I$ST -I$FW/include -I$LV"
S="$H/core.cpp $ST/stubs.cpp $FW/src/face.cpp $FW/src/beat.cpp $FW/src/stage.cpp $FW/src/lights.cpp $FW/src/poses.cpp"; F="$FW/src/ui_font_cp18.c $FW/src/ui_font_cp26.c $FW/src/ui_font_cp44.c $LV/src/libs/tjpgd/tjpgd.c"
one() { T=$1; X=$2; N=$3; mkdir -p $OUT/o_$N; k=0; for f in $F; do $Z cc -target $T $C -c $f -o $OUT/o_$N/f$k.o & k=$((k+1)); done; wait; $Z c++ -target $T -std=gnu++17 -fno-exceptions -fno-rtti $C $S $OUT/o_$N/f*.o $X -o $OUT/$N 2>&1 | grep -E "error:|undefined" | head -20; ls -la $OUT/$N; }
[ "$3" = wasm ] || one x86_64-windows-gnu "-shared" core.dll
[ "$3" = dll ] || one wasm32-wasi "-mexec-model=reactor -s -ffast-math -msimd128" show.wasm
# core_f.dll for fuzz.py: every array and shift is checked (adding up damaged numbers may wrap around, that is harmless on the robot)
[ "$3" = fuzz ] && $Z c++ -target x86_64-windows-gnu -std=gnu++17 -O1 -g ${C/-O2/} -fsanitize=undefined -fno-sanitize=signed-integer-overflow -fno-sanitize-trap=undefined $S $OUT/o_core.dll/f*.o -shared -o $OUT/core_f.dll 2>&1 | grep -E "error:|undefined"
true
