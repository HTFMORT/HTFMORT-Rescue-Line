# build.sh <firmware folder> <out.exe>: channels of the servos on simulated chips
FW=$(cygpath -m "$1"); H=$(cygpath -m "$(cd "$(dirname "$0")" && pwd)"); Z=/path/to/zig.exe
export ZIG_GLOBAL_CACHE_DIR=$(cygpath -m "$TEMP/zc") ZIG_LOCAL_CACHE_DIR=$(cygpath -m "$TEMP/zc"); S=$FW/src
$Z c++ -target x86-windows-gnu -std=gnu++17 -O1 -w -I$H/../servo-guard/stub -I$FW/include $H/t_channels.cpp $S/servomap.cpp $S/guard.cpp $S/servos.cpp $S/power.cpp $S/show.cpp $S/poses.cpp -o "$2"
