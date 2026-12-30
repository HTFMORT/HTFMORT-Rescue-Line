# build.sh <firmware folder> <LVGL 9.2 folder> <test.cpp> <out>   (Linux, gcc with 32 bit: apt install g++-multilib)
# <test.cpp> = uinew.cpp, fuzz3.cpp or ../beat/usim.cpp: ui.cpp, face.cpp and the rest, with simulated chips (../beat/stub_f).
# <test.cpp> = both.cpp: also the real comms.cpp and show.cpp, for both.py.   X="-fsanitize=address,undefined" checks every array.
set -e; H=$(cd "$(dirname "$0")" && pwd); FW=$(realpath "$1"); LV=$(realpath "$2"); T=$(realpath "$3"); O=$(mktemp -d); L=${TMPDIR:-/tmp}/touch_lvgl
C="-m32 -msse2 -mfpmath=sse -O1 -g -w -DFACE_TEST -DLV_CONF_INCLUDE_SIMPLE -DLV_LVGL_H_INCLUDE_SIMPLE -I$O -I$H/../beat/stub_f -I$FW/include -I$LV"; M="face beat stage lights ui poses"; export C L O X
[ "$(basename $T)" = both.cpp ] && { C="$C -DREAL_COMMS"; M="$M show"; grep -v stm32h7xx_ll_adc.h $FW/src/comms.cpp > $O/comms_host.h; }
if [ ! -f $L/lib.a ]; then mkdir -p $L; find $LV/src -name '*.c' | grep -v /drivers/ | xargs -P 3 -I{} sh -c 'gcc $C -c {} -o $L/$(echo {} | md5sum | cut -c1-12).o'; ar rcs $L/lib.a $L/*.o; fi      # LVGL only once
ls $FW/src/*.c | xargs -P 3 -I{} sh -c 'gcc $C $X -c {} -o $O/$(basename {}).o'
{ for m in $M; do echo $FW/src/$m.cpp; done; echo $T; echo $H/../beat/stub_f/stubs.cpp; } | xargs -P 3 -I{} sh -c 'g++ -std=gnu++17 $C $X -c {} -o $O/$(basename {}).o'
g++ -m32 $X $O/*.o $L/lib.a -o "$4"; rm -rf $O; ls -la "$4"
