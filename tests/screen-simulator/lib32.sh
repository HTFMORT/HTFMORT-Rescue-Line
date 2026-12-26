FW=/path/to/repo/firmware; LV=$FW/.pio/libdeps/nucleo_h753zi/lvgl; cd /tmp/sim
find $LV/src $FW/src -name '*.c' | grep -v "/drivers/" | xargs -P 3 -I{} sh -c 'o=o32/$(echo {} | md5sum | cut -c1-10).o; gcc -m32 -O1 -c -DLV_CONF_INCLUDE_SIMPLE -DLV_LVGL_H_INCLUDE_SIMPLE -I'$FW'/include -I'$LV' {} -o $o 2>/dev/null'
rm -f lib32.a; ar rcs lib32.a o32/*.o; ls o32 | wc -l
