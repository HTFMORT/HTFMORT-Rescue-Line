FW=/path/to/repo/firmware; LV=$FW/.pio/libdeps/nucleo_h753zi/lvgl; cd /tmp/sim
g++ -m32 -msse2 -mfpmath=sse -std=gnu++17 -O1 -g ${X:-} -DFACE_TEST -DLV_CONF_INCLUDE_SIMPLE -DLV_LVGL_H_INCLUDE_SIMPLE -Istub_f -I$FW/include -I$LV usim.cpp stub_f/stubs.cpp $FW/src/face.cpp $FW/src/ui.cpp lib32.a -o ${O:-usim} 2>&1 | grep -E "error|undefined" | head
