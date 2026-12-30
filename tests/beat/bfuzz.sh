W=$(cygpath -u "$LOCALAPPDATA")/Temp/htfmort-tests; FW=/path/to/repo/firmware; cd $W/sim
Z=/path/to/zig.exe; LV=$FW/.pio/libdeps/nucleo_h753zi/lvgl; export ZIG_GLOBAL_CACHE_DIR=$(cygpath -m $W/zc) ZIG_LOCAL_CACHE_DIR=$(cygpath -m $W/zc)
$Z c++ -target x86-windows-gnu -std=gnu++17 -O2 -w -DFACE_TEST -DLV_CONF_INCLUDE_SIMPLE -DLV_LVGL_H_INCLUDE_SIMPLE -Istub_f -I$FW/include -I$LV fuzz2.cpp stub_f/stubs.cpp $FW/src/face.cpp $FW/src/beat.cpp $FW/src/stage.cpp $FW/src/lights.cpp $FW/src/poses.cpp $FW/src/ui.cpp lib32.a -o fuzz.exe 2>&1 | grep error; echo fuzz built
