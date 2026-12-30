#pragma once
#include <cstdint>
#include <cstddef>
#include <cstring>
#include <cstdio>
#include <cstdlib>
#include <cmath>
#include <algorithm>
using std::min; using std::max;
#define F(x) x
#include <cstdarg>
#include <climits>
#include <cctype>
#define DEG_TO_RAD 0.0174532925f
#define HIGHX 1
enum { LOW = 0, HIGH = 1, INPUT = 0, OUTPUT = 1, INPUT_PULLUP = 2 };
#define P(port) port##0, port##1, port##2, port##3, port##4, port##5, port##6, port##7, port##8, port##9, port##10, port##11, port##12, port##13, port##14, port##15
enum PinNames { P(PA), P(PB), P(PC), P(PD), P(PE), P(PF), P(PG) };
extern uint32_t g_millis;
inline uint32_t millis() { return g_millis; }
inline uint32_t micros() { return g_millis * 1000; }
inline void delay(uint32_t ms) { g_millis += ms; }
inline long random(long a) { return rand() % a; }
inline long map(long x, long a, long b, long c, long d) { return (x - a) * (d - c) / (b - a) + c; }
template <class T, class L, class H> T constrain(T x, L lo, H hi) { return x < lo ? lo : (x > hi ? hi : x); }
inline int digitalRead(int p) { return p == PB12 ? LOW : HIGH; }
inline void digitalWrite(int, int) {}
inline void tone(int, unsigned, unsigned = 0) {}
inline void noTone(int) {}
struct Stream { virtual ~Stream() {} virtual size_t write(const char *, size_t n) { return n; } virtual int available() { return 0; } virtual int read() { return -1; }
  void print(const char *s) { write(s, strlen(s)); } void print(char c) { write(&c, 1); } void begin(long) {} };
struct Uart : Stream { Uart(int = 0, int = 0) {} size_t write(const char *, size_t) override; int available() override; int read() override; };      // only comms.cpp uses it (both.cpp)
inline void delayMicroseconds(int) {}

static inline size_t strlcpyx(char *d, const char *s, size_t n) { size_t l = strlen(s); if (n) { size_t k = l < n - 1 ? l : n - 1; memcpy(d, s, k); d[k] = 0; } return l; }
static inline size_t strlcatx(char *d, const char *s, size_t n) { size_t l = strlen(d); return l < n ? l + strlcpyx(d + l, s, n - l) : l; }
#define strlcpy strlcpyx
#define strlcat strlcatx
