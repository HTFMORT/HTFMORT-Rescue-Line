# builds the simulators (and the firmware with "fw") side by side
W=$LOCALAPPDATA/Temp/htfmort-tests; FW=/path/to/repo/firmware; cd $W/sim
Z=/path/to/zig.exe; LV=$FW/.pio/libdeps/nucleo_h753zi/lvgl; export ZIG_GLOBAL_CACHE_DIR=$(cygpath -m $W/zc) ZIG_LOCAL_CACHE_DIR=$(cygpath -m $W/zc)
FL="-target x86-windows-gnu -std=gnu++17 -O2 -w -DFACE_TEST -DLV_CONF_INCLUDE_SIMPLE -DLV_LVGL_H_INCLUDE_SIMPLE -Istub_f -I$FW/include -I$LV"
( $Z c++ $FL fsim.cpp stub_f/stubs.cpp $FW/src/face.cpp $FW/src/beat.cpp $FW/src/stage.cpp $FW/src/lights.cpp $FW/src/poses.cpp lib32.a -o fsim.exe > f.log 2>&1; echo fsim $?; grep -n "error" f.log | head ) &
( $Z c++ $FL usim.cpp stub_f/stubs.cpp $FW/src/face.cpp $FW/src/beat.cpp $FW/src/stage.cpp $FW/src/lights.cpp $FW/src/poses.cpp $FW/src/ui.cpp lib32.a -o usim.exe > u.log 2>&1; echo usim $?; grep -n "error" u.log | head ) &
[ -f muz.cpp ] && ( $Z c++ $FL muz.cpp stub_f/stubs.cpp $FW/src/face.cpp $FW/src/beat.cpp $FW/src/stage.cpp $FW/src/lights.cpp $FW/src/poses.cpp $FW/src/ui.cpp lib32.a -o muz.exe > m.log 2>&1; echo muz $?; grep -n "error" m.log | head ) &
[ "$1" = fw ] && ( ~/.platformio/penv/Scripts/pio.exe run -d "$(cygpath -w $FW)" > $W/pio.log 2>&1; echo pio $?; grep -n "error\|src.*warning\|RAM:\|Flash:" $W/pio.log | head -20 ) &
wait
