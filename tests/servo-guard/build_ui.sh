# build_ui.sh <firmware folder> <out.exe> <folder with LVGL objects *.o (made by ../show/ui/build.sh, "lvo")>
FW=$(cygpath -m "$1"); H=$(cygpath -m "$(cd "$(dirname "$0")" && pwd)"); Z=/path/to/zig.exe
LV=$FW/.pio/libdeps/nucleo_h753zi/lvgl; O=$(cygpath -m "$TEMP/uiguard_o"); mkdir -p $O
export ZIG_GLOBAL_CACHE_DIR=$(cygpath -m "$TEMP/zc") ZIG_LOCAL_CACHE_DIR=$(cygpath -m "$TEMP/zc")
C="-target x86-windows-gnu -O1 -w -fno-sanitize=all -DFACE_TEST -DLV_CONF_INCLUDE_SIMPLE -DLV_LVGL_H_INCLUDE_SIMPLE -I$H/../beat/stub_f -I$FW/include -I$LV"
for f in $FW/src/*.c $FW/src/face.cpp $FW/src/beat.cpp $FW/src/stage.cpp $FW/src/lights.cpp $FW/src/ui.cpp $FW/src/poses.cpp $H/uiguard.cpp $H/../beat/stub_f/stubs.cpp; do
  case $f in *.cpp) S=-std=gnu++17;; *) S=;; esac; $Z ${S:+c++} ${S:-cc} $C -c $f -o $O/$(basename $f).o & done; wait
ls $(cygpath -m "$3")/*.o $O/*.o > $O/rsp
$Z c++ $C @$O/rsp -o "$2"
