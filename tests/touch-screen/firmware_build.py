# build.py <firmware folder> <out folder>: the same compiler (gcc 12.3.1), core 3.1.0 and flags as PlatformIO ststm32@20.1.0, without its package server
import sys,os,glob,subprocess,hashlib,concurrent.futures as cf
fw,out=map(os.path.abspath,sys.argv[1:3]); H=os.path.expanduser('~'); D=H+'/dl'; F=D+'/core'; G=D+'/gcc/bin/arm-none-eabi-'; C=D+'/cmsis/CMSIS'; S='STM32H7xx'
V=glob.glob(F+'/variants/STM32H7xx/H742Z*')[0]
mach='-mcpu=cortex-m7 -mthumb -mfpu=fpv4-sp-d16 -mfloat-abi=hard'.split()
defs=['STM32H7xx','ARDUINO=10808','ARDUINO_ARCH_STM32','NDEBUG','ARDUINO_NUCLEO_H753ZI','BOARD_NAME="NUCLEO_H753ZI"','HAL_UART_MODULE_ENABLED','USE_HAL_DRIVER','USE_FULL_LL_DRIVER','EXTENDED_PIN_MODE','VARIANT_H="variant_NUCLEO_H753ZI.h"','VECT_TAB_OFFSET=0x0','STM32H7','STM32H753xx','F_CPU=400000000L','PLATFORMIO=60200']
if not os.path.exists(V+'/variant_NUCLEO_H753ZI.h'): defs=[d if 'VARIANT_H' not in d else 'VARIANT_H="%s"'%os.path.basename(glob.glob(V+'/variant_NUCLEO_H7*')[0]) for d in defs]
inc=[F+x for x in ['/cores/arduino/avr','/cores/arduino/stm32','/cores/arduino/api/deprecated','/cores/arduino/api/deprecated-avr-comp','/libraries/SrcWrapper/inc','/libraries/SrcWrapper/inc/LL','/libraries/USBDevice/inc','/libraries/VirtIO/inc',f'/system/Drivers/{S}_HAL_Driver/Inc',f'/system/Drivers/{S}_HAL_Driver/Src',f'/system/{S}','/system/Middlewares/OpenAMP',f'/system/Drivers/CMSIS/Device/ST/{S}/Include',f'/system/Drivers/CMSIS/Device/ST/{S}/Source/Templates/gcc','/cores/arduino','/libraries/Wire/src','/libraries/SPI/src']]+[D+'/cm5/CMSIS/Core/Include',C+'/DSP/Include',C+'/DSP/PrivateInclude',V]
own=['-DSERIAL_RX_BUFFER_SIZE=16384','-DSERIAL_TX_BUFFER_SIZE=2048','-DI2C_TIMEOUT_TICK=25','-DLV_CONF_INCLUDE_SIMPLE','-DLV_LVGL_H_INCLUDE_SIMPLE',f'-I{fw}/include','-O2',f'-I{D}/neo',f'-I{D}/lvgl']
base=mach+['-Os','-ffunction-sections','-fdata-sections','-nostdlib','--param','max-inline-insns-single=500']+['-D'+d for d in defs]+['-I'+i for i in inc]+own
cc=['-std=gnu17']; cx='-std=gnu++17 -fno-threadsafe-statics -fno-rtti -fno-exceptions -fno-use-cxa-atexit'.split()
def walk(d,skip=()): return [os.path.join(r,f) for r,_,fs in os.walk(d) for f in fs if f.endswith(('.c','.cpp','.S','.s')) and not any(s in r for s in skip)]
libs=walk(V)+walk(F+'/cores/arduino')+walk(F+'/libraries/SrcWrapper')+walk(F+'/libraries/Wire/src')+walk(F+'/libraries/SPI/src')+glob.glob(D+'/neo/*.c*')+walk(D+'/lvgl/src')
os.makedirs(D+'/obj',exist_ok=True); os.makedirs(out,exist_ok=True)
conf=hashlib.md5(open(fw+'/include/lv_conf.h','rb').read()).hexdigest()[:6]
def comp(a):
    f,o,w=a
    if w is None and os.path.exists(o): return ''
    c=[G+('g++' if f.endswith('.cpp') else 'gcc')]+(cx if f.endswith('.cpp') else cc if f.endswith('.c') else ['-x','assembler-with-cpp'])+(['-w'] if w is None else ['-Wall'])+base+['-c',f,'-o',o]
    r=subprocess.run(c,capture_output=True,text=True); return (f+' FAILED error: ' if r.returncode else '')+r.stderr if r.returncode or w else ''
jobs=[(f,D+'/obj/'+hashlib.md5((f+(conf if 'lvgl' in f else '')).encode()).hexdigest()[:14]+'.o',None) for f in libs]
src=[f for f in sorted(glob.glob(fw+'/src/*')) if f.endswith(('.c','.cpp'))]; mine=[(f,out+'/'+os.path.basename(f)+'.o',True) for f in src]
with cf.ThreadPoolExecutor(4) as ex: r=list(ex.map(comp,jobs+mine))
for (f,_,w),t in zip(jobs+mine,r):
    if ('error:' in t) or (w and fw in t and 'warning' in t): print('\n'.join(l for l in t.splitlines() if 'error' in l or (fw in l and 'warning' in l))[:1500])
if any('error:' in t for t in r): sys.exit('compile failed')
os.path.exists(out+'/libf.a') and os.remove(out+'/libf.a')
keep=[j[1] for j in jobs if '/lvgl/' in j[0] or '/neo/' in j[0]]; core=[j[1] for j in jobs if j[1] not in keep]
subprocess.run([G+'ar','rcs',out+'/libf.a']+keep,check=True)
l=[G+'g++']+mach+['-Os','--specs=nano.specs','-Wl,--gc-sections,--relax','-Wl,--check-sections','-Wl,--entry=Reset_Handler','-Wl,--unresolved-symbols=report-all','-Wl,--warn-common','-Wl,--defsym=LD_MAX_SIZE=2097152','-Wl,--defsym=LD_MAX_DATA_SIZE=524288','-Wl,--defsym=LD_FLASH_OFFSET=0x0',f'-Wl,-Map={out}/fw.map','-Wl,--default-script',V+'/ldscript.ld']+[m[1] for m in mine]+core+['-Wl,--start-group',out+'/libf.a','-lc','-lm','-lgcc','-lstdc++','-Wl,--end-group','-o',out+'/fw.elf']
r=subprocess.run(l,capture_output=True,text=True)
if r.returncode: sys.exit(r.stderr[-3000:])
t,d,b=map(int,subprocess.run([G+'size',out+'/fw.elf'],capture_output=True,text=True).stdout.splitlines()[1].split()[:3])
print(f'OK  RAM {d+b} of 524288 = {(d+b)/5242.88:.1f} %   Flash {t+d} of 2097152 = {(t+d)/20971.52:.1f} %')
