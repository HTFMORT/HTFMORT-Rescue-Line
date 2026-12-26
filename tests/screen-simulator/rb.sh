FW=/path/to/repo/firmware; LV=$FW/.pio/libdeps/nucleo_h753zi/lvgl; cd /tmp/sim
g++ -m32 -std=gnu++17 -O2 -g -Wall -Wno-missing-field-initializers -Wno-unused-function ${X:-} -DLV_CONF_INCLUDE_SIMPLE -DLV_LVGL_H_INCLUDE_SIMPLE -Istub_f -I$FW/include -I$LV reel.cpp stub_f/stubs.cpp $FW/src/face.cpp lib32.a -o reel${S:-} 2>&1 | grep -E "error|warning|undefined" | head -30
