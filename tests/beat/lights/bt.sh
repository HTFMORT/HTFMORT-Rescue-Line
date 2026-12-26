# builds the test programs of the lights
W=$(cygpath -u "$LOCALAPPDATA")/Temp/htfmort-tests; cd $W/v3/t; FW=${FW:-../firmware}
Z=/path/to/zig.exe; export ZIG_GLOBAL_CACHE_DIR=$(cygpath -m $W/zc) ZIG_LOCAL_CACHE_DIR=$(cygpath -m $W/zc)
FL="-target x86-windows-gnu -std=gnu++17 -O2 -w -I../../sim/stub"
$Z c++ $FL -I../base/fw_inc serial.cpp ../base/fw_src/beat.cpp -o ser_old.exe & $Z c++ $FL -I$FW/include serial.cpp $FW/src/beat.cpp -o ser_new.exe & 
[ -f show.cpp ] && ( $Z c++ $FL -DTEST_SHOW -Istub_led -I$FW/include show.cpp $FW/src/beat.cpp $FW/src/lights.cpp $FW/src/leds.cpp -o show.exe ) &
[ -f strip_t.cpp ] && ( $Z c++ -Istub_strip $FL -I$FW/include strip_t.cpp $FW/src/strip.cpp -o strip_t.exe ) &
wait
