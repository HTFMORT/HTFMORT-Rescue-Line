#pragma once
#define digitalWrite digitalWriteOld
#include "../../beat/stub_f/Arduino.h"
#undef digitalWrite
void digitalWrite(int p, int v);
struct SerialStub { template <class T> void print(T) {} template <class T> void println(T) {} };
extern SerialStub Serial;
inline void pinMode(int, int) {}
inline int analogRead(int) { return 3100; }
inline void analogReadResolution(int) {}
