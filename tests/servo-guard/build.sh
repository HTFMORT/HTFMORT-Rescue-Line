# build.sh <firmware folder> <out.exe>
FW=$(cygpath -m "$1"); H=$(cd "$(dirname "$0")" && pwd); Z=/path/to/zig.exe
export ZIG_GLOBAL_CACHE_DIR=$(cygpath -m "$TEMP/zc") ZIG_LOCAL_CACHE_DIR=$(cygpath -m "$TEMP/zc")
$Z c++ -target x86-windows-gnu -std=gnu++17 -O1 -w -I$(cygpath -m $H/stub) -I$FW/include $(cygpath -m $H/t_guard.cpp) $FW/src/guard.cpp $FW/src/servos.cpp $FW/src/power.cpp $FW/src/servomap.cpp -o "$2"
