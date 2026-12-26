# STM32 firmware

PlatformIO project for the Nucleo-H753ZI, written with the Arduino framework (STM32duino).

```bash
pio run                  # build
pio run -t upload        # build and load, ST-LINK USB
pio device monitor       # type HELP
```

- Everything that depends on wiring is in [`include/config.h`](include/config.h).
- Keep `set DUAL_BANK 1` in `platformio.ini`, or the upload stops with "Verify Failed".
- After a change to `face.cpp`, `stage.cpp`, `beat.cpp` or `lights.cpp`, build `show.wasm` again ([`tests/show`](../tests/show)). The web page uses the same code for its preview.
- `ui_art.c` and `ui_font_cp*.c` are generated files.

Modules and serial protocol: [`docs/software.md`](../docs/software.md)
