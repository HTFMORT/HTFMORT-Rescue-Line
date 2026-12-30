# b.sh <firmware folder> <suffix> [fsim usim muz]
W=$LOCALAPPDATA/Temp/htfmort-tests; FW=$1; S=$2; shift 2; cd $W/v6/sim
Z=/path/to/zig.exe; LV=/path/to/repo/firmware/.pio/libdeps/nucleo_h753zi/lvgl; export ZIG_GLOBAL_CACHE_DIR=$(cygpath -m $W/zc) ZIG_LOCAL_CACHE_DIR=$(cygpath -m $W/zc)
FL="-target x86-windows-gnu -std=gnu++17 -O2 -w -DFACE_TEST -DLV_CONF_INCLUDE_SIMPLE -DLV_LVGL_H_INCLUDE_SIMPLE -Istub_f -I$FW/include -I$LV"
for p in fsim; do u=; [ $p != fsim ] && u="$FW/src/ui.cpp"; $Z c++ $FL -fsanitize=undefined -fno-sanitize=signed-integer-overflow,float-cast-overflow -fsanitize-trap=undefined $p.cpp stub_f/stubs.cpp $FW/src/{face,beat,stage,lights,poses}.cpp $u lib32.a -o ${p}_$S.exe > $p$S.log 2>&1; echo $p$S $?; grep -n "error\|undefined\|duplicate" $p$S.log | head; done
