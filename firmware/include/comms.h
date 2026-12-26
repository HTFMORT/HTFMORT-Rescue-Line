// Text command protocol, shared by the Pi UART and the ST-LINK USB serial.
//
//  Request : [@seq ]COMMAND args...[*CS]\n      CS = XOR of all chars before '*', 2 hex digits
//  Reply   : OK[ @seq][ data]   or   ERR[ @seq] reason
//  Pushed  : TEL {json}   (telemetry, see TELEM)   EVT {json}   (events)
//
// Type HELP in the PlatformIO serial monitor for the command list.
#pragma once
#include <Arduino.h>

extern Uart PiSerial;

namespace Comms {
void begin();
void poll();               // read both ports, run complete commands
void service();            // periodic telemetry
bool piAlive();            // command from the Pi in the last PI_LINK_TIMEOUT_MS
void event(const char *json);   // send "EVT {json}" to both ports
uint32_t crcErrors();
uint32_t badLines();       // lines from the Pi that arrived damaged (nobody knows the command)
int chipTemp10();          // temperature of the STM32 chip, 0.1 degC
}  // namespace Comms
