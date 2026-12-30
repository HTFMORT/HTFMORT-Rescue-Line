# build.sh <firmware folder> <out.exe>; LVGL is built once into lvo
FW=$(cygpath -m "$1"); Z=/path/to/zig.exe; LV=/path/to/repo/firmware/.pio/libdeps/nucleo_h753zi/lvgl
H=$(cd "$(dirname "$0")" && pwd); export ZIG_GLOBAL_CACHE_DIR=$(cygpath -m $H/zc) ZIG_LOCAL_CACHE_DIR=$(cygpath -m $H/zc); ST=$(cygpath -m "$STUB"); cd $H
C="-target x86-windows-gnu -O1 -w -fno-sanitize=all -DFACE_TEST -DLV_CONF_INCLUDE_SIMPLE -DLV_LVGL_H_INCLUDE_SIMPLE -I$ST -I$FW/include -I$LV"
if [ ! -f lvo/ok ]; then mkdir -p lvo; for f in $(find $LV/src -name '*.c' | grep -v /drivers/); do echo $f; done > lvo/list; export C Z; xargs -P 8 -I{} sh -c '$Z cc $C -c {} -o lvo/$(echo {} | md5sum | cut -c1-12).o' < lvo/list 2>&1 | head; touch lvo/ok; fi
mkdir -p fo; for f in $FW/src/*.c; do $Z cc $C -c $f -o fo/$(basename $f).o & done; wait
ls lvo/*.o fo/*.o > rsp
$Z c++ $C -std=gnu++17 uishow.cpp $ST/stubs.cpp $FW/src/face.cpp $FW/src/beat.cpp $FW/src/stage.cpp $FW/src/lights.cpp $FW/src/ui.cpp $FW/src/poses.cpp @rsp -o $2 2>&1 | grep -E "error:|undefined" | cut -c1-300 | head -20; ls -la $2
