FW=/path/to/repo/firmware; LV=$FW/.pio/libdeps/nucleo_h753zi/lvgl; cd /tmp/sim
g++ -m32 -std=gnu++17 -O1 -g -DLV_CONF_INCLUDE_SIMPLE -DLV_LVGL_H_INCLUDE_SIMPLE -Istub -I$FW/include -I$LV main2.cpp stub/stubs.cpp $FW/src/ui.cpp lib32.a -o ui2 2>&1 | grep -E "error|undefined" | head
rm -f n*.ppm; timeout 100 ./ui2 lines.txt > o2.txt 2>&1; tail -${1:-3} o2.txt; grep -E "ERROR|runtime error" -A6 o2.txt | head -20
python3 - <<'PY'
from PIL import Image
import glob
f=sorted(glob.glob('/tmp/sim/n*.ppm')); W=Image.new('RGB',(4*324*1,((len(f)+3)//4)*244),(70,70,70))
for i,p in enumerate(f): W.paste(Image.open(p),((i%4)*324,i//4*244))
W=W.resize((W.width*3//2,W.height*3//2),Image.LANCZOS); W.save('/tmp/sim/new.png'); print(len(f),W.size)
PY
python3 -c "
from PIL import Image
W=Image.new('RGB',(1300,980))
for k,i in enumerate((2,4,9,12)): W.paste(Image.open(f'/tmp/sim/n{i:02d}.ppm').resize((640,480),Image.NEAREST),((k%2)*650,k//2*490))
W.save('/tmp/sim/big.png')"
