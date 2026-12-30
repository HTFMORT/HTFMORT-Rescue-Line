#include <stm32h7xx_ll_adc.h>
#include "comms.h"
#include "beat.h"
#include "display.h"
#include "face.h"
#include "ui_config.h"
#include "bus.h"
#include "config.h"
#include "guard.h"
#include "imu.h"
#include "leds.h"
#include "motors.h"
#include "poses.h"
#include "power.h"
#include "servomap.h"
#include "servos.h"
#include "show.h"
#include "stage.h"
#include "strip.h"
#include "turn.h"
#include "ui.h"

Uart PiSerial(PI_UART_RX, PI_UART_TX);   // STM32duino 3.x: "Uart" is the hardware serial class

namespace Comms {

struct Port {
  Stream *s;
  const char *name;
  char *buf;
  uint16_t cap;
  uint16_t len;
  bool overflow;
  uint16_t telMs;      // telemetry period for this port, 0 = off
  uint32_t lastTel;
};

static char piBuf[1600];      // big enough for one camera-preview part (IMG line)
static char usbBuf[256];
static Port ports[2] = {
    {&PiSerial, "pi", piBuf, sizeof(piBuf), 0, false, 0, 0},
    {&Serial, "usb", usbBuf, sizeof(usbBuf), 0, false, 0, 0},
};
static uint32_t lastPiRx = 0;
static uint32_t crcErr = 0, badErr = 0;

// ------------------------------------------------------------ helpers ---
static uint8_t hexVal(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  c = toupper(c);
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return 0xFF;
}

static void reply(Port &p, const char *seq, bool ok, const char *data = nullptr) {
  Stream &s = *p.s;
  s.print(ok ? "OK" : "ERR");
  if (seq && *seq) { s.print(" @"); s.print(seq); }
  if (data && *data) { s.print(' '); s.print(data); }
  s.print('\n');
}

static bool parseInt(const char *t, long &v) {
  if (!t || !*t) return false;
  char *end;
  v = strtol(t, &end, 0);
  return *end == 0;
}

// Temperature of the STM32 chip itself (sensor inside the chip, factory calibrated), in 0.1 degC.
// Read at most twice a second; the supply is measured too, so a low 3.3 V doesn't shift it.
int chipTemp10() {
  static uint32_t last = 0;
  static float t = 0;
  if (!last || millis() - last >= 500) {
    // Own maths on purpose: ST's __LL_ADC_CALC_VREFANALOG_VOLTAGE compares a 12-bit reading with the
    // 16-bit factory value on the H7, so everything after it is 16 times too big (it showed 4785 degC).
    float vref = analogRead(AVREF);                                        // 12 bit
    float now = -1000;
    if (vref > 0) {
      const float c1 = *TEMPSENSOR_CAL1_ADDR, c2 = *TEMPSENSOR_CAL2_ADDR;  // 16 bit, measured at 3.3 V
      float ts = analogRead(ATEMP) * (float)*VREFINT_CAL_ADDR / vref;      // 16 bit, as if at 3.3 V
      if (c2 > c1) now = (ts - c1) * (TEMPSENSOR_CAL2_TEMP - TEMPSENSOR_CAL1_TEMP) / (c2 - c1) + TEMPSENSOR_CAL1_TEMP;
    }
    if (now > -40 && now < 150) t = t ? t + 0.2f * (now - t) : now;        // the chip can't be outside this: skip a bad reading
    last = millis() | 1;
  }
  return (int)lroundf(t * 10);
}

static void sendTelemetry(Port &p) {
  static char j[1750];
  int k = 0;
  auto add = [&](const char *fmt, auto... args) {
    if (k < (int)sizeof(j)) k += snprintf(j + k, sizeof(j) - k, fmt, args...);
  };
  const Power::Rail &m = Power::motor();
  const Power::Rail &sv = Power::servo();
  add("TEL {\"ms\":%lu,\"vb\":%ld,\"src\":\"%s\",\"rl\":[%d,%d]", (unsigned long)millis(),
      (long)Power::vbatMv(), Power::onBuck() ? "buck" : "usb", Power::relay(1), Power::relay(2));
  add(",\"mot\":{\"ok\":%d,\"mv\":%ld,\"ma\":%ld}", m.present, (long)m.mv, (long)m.ma);
  add(",\"srv\":{\"ok\":%d,\"mv\":%ld,\"ma\":%ld}", sv.present, (long)sv.mv, (long)sv.ma);
  add(",\"yb\":%d,\"out\":[%d,%d,%d,%d]", Motors::online(), Motors::outputPct(1),
      Motors::outputPct(2), Motors::outputPct(3), Motors::outputPct(4));
  add(",\"enc\":[%ld,%ld,%ld,%ld]", (long)Motors::encoder(1), (long)Motors::encoder(2),
      (long)Motors::encoder(3), (long)Motors::encoder(4));
  add(",\"imu\":{\"ok\":%d,\"yaw\":%d,\"pit\":%d,\"rol\":%d,\"gz\":%d}", Imu::present(),
      (int)lroundf(Imu::yaw() * 10), (int)lroundf(Imu::pitch() * 10),
      (int)lroundf(Imu::roll() * 10), (int)lroundf(Imu::gz() * 10));
  add(",\"pca\":%d,\"sv\":[", Servos::present());
  for (uint8_t i = 0; i < NUM_SERVO_CH; i++) add(i ? ",%d" : "%d", Servos::angle(i));
  add("],\"sc\":[%d,%d,%d,%d,%d]", ServoMap::ch(0), ServoMap::ch(1), ServoMap::ch(2), ServoMap::ch(3), ServoMap::state());
  static char g[300];
  Guard::json(g, sizeof g, &p == &ports[0]);
  add(",\"sg\":%s", g);
  Guard::limitsJson(g, sizeof g);
  add(",\"sl\":%s", g);
  Guard::motorJson(g, sizeof g);
  add(",\"mg\":%s", g);
  add(",\"led\":{\"m\":\"%s\",\"n\":%u,\"b\":%u,\"c\":\"%06lx\",\"ma\":%u", Leds::modeName(),
      Leds::count(), Leds::brightness(), (unsigned long)Leds::color(), Leds::estimatedMa());
  if (Leds::beat()) add(",\"mus\":\"%06lx\"", (unsigned long)Leds::shown());      // m and c stay the chosen mode: a run saves and restores them
  add("}");
  add(",\"sled\":%u,\"dip\":[", Leds::sledBits());
  for (uint8_t i = 0; i < NUM_DIP; i++) add(i ? ",%d" : "%d", digitalRead(DIP_PINS[i]) == LOW);
  add("],\"btn\":%d,\"err\":{\"i2c1\":%lu,\"i2c2\":%lu,\"fix1\":%lu,\"fix2\":%lu,\"crc\":%lu,\"bad\":%lu},\"pi\":%d,\"tc\":%d,\"scr\":10",
      digitalRead(BUTTON_A_PIN) == LOW, (unsigned long)Bus::err1, (unsigned long)Bus::err2,
      (unsigned long)Bus::recov1, (unsigned long)Bus::recov2, (unsigned long)crcErr, (unsigned long)badErr, piAlive(), chipTemp10());
  char f[64];
  Face::state(f, sizeof f);
  add(",\"pty\":%d,\"fc\":[%s]", Show::partyOn() || Show::spinning(), f);
  Face::gymState(f, sizeof f);
  add(",\"gy\":[%s]", f);
  add(",\"mr\":%d,\"po\":%d", Ui::musicRev(), Poses::hash());
  const Display::Settings &S = Display::settings();
  add(",\"sk\":[%d,%d,%d]", S.winChance, S.spins, S.spinPower);              // the slot machine: one set of values for page and screen
  if (Face::danceState(f, sizeof f)) add(",\"dn\":[%s]", f);
  if (Stage::on()) add(",\"st\":[%d,%d]", Stage::scene(), Stage::number());      // the song show
  add("}\n");
  p.s->write(j, strlen(j));
}

static void scan(char *out, size_t n) {
  int k = snprintf(out, n, "I2C1:");
  bool first = true;
  for (uint8_t a = 1; a < 127; a++) {
    if (Bus::probe(Wire, a)) { k += snprintf(out + k, n - k, first ? "0x%02X" : ",0x%02X", a); first = false; }
  }
  if (first) k += snprintf(out + k, n - k, "none");
  // I2C2 only has pull-ups when the Yahboom is powered (relay 1 on)
  if (!Power::motorPowered()) { snprintf(out + k, n - k, " I2C2:no_motor_power"); return; }
  k += snprintf(out + k, n - k, " I2C2:");
  first = true;
  for (uint8_t a = 1; a < 127; a++) {
    if (Bus::probe(Wire2, a)) { k += snprintf(out + k, n - k, first ? "0x%02X" : ",0x%02X", a); first = false; }
  }
  if (first) snprintf(out + k, n - k, "none");
}

static const char HELP[] =
    "PING | INFO | STATUS | TELEM <ms> | SCAN | HELP\n"
    "ARM <0|1> | RELAY <1|2> <0|1> | STOP | ESTOP\n"
    "DRIVE <l%> <r%> | PISTON <%> | MOTOR <1-4> <%>   (repeat every <400 ms)\n"
    "SERVO <ch> <deg> | SERVOUS <ch> <us> | RELAX <ch|ALL>\n"
    "GUARD [LIMIT <mA> | RESET | ZERO | MOTOR <mA, 0 = off> | MZERO]   (current limits of servos and motors)\n"
    "SVLIM <0 shoulder|1 claw L|2 claw R|3 camera> [<min> <max> | CLEAR] | SHLIM ... = SVLIM 0 ...\n"
    "SVCH [<shoulder> <claw L> <claw R> <camera>]   (channels of the servos, only with the servo power off)\n"
    "POSES [<arm up> <arm down> <claw L open> <closed> <claw R open> <closed> <camera>]   (positions of the web page, sent by the Pi)\n"
    "LED <r> <g> <b> | LEDMODE <off|solid|breathe|rainbow|chase|police|scanner|\n"
    "  confetti|strobe|fire|ocean|heart|disco|sparkle>\n"
    "PARTY <chill|disco|rave|fire|ocean|love|rainbow|police|mix|off> | JACKPOT [spins] [power%]\n"
    "SLOT [<win %> <360s> <spin power %>]   (slot machine of the page and the screen)\n"
    "TURN <deg> [max%] [min%]   (on the spot with the IMU, + = right; EVT turn when done)\n"
    "TOUCHCAL   (calibrate the touch screen: tap the 3 crosses)\n"
    "TOUCH      (touch diagnosis: raw readings now)\n"
    "TOUCHMIN [<100-2000>]   (lowest pressure that counts as a touch, also in Tools > Screen)\n"
    "SONG [n|next|auto] | SONGS   (party music)\n"
    "LEDBRI <0-255> | LEDN <count> | SLED <0-5> <0|1|A> | BEEP <hz> <ms> | IMUZERO\n"
    "YBTYPE <0-5> (4 = plain DC, no encoder) | YBDZ <deadzone> | TRKMIN [0-90]\n";

// Everything off. The Pi repeats ESTOP until it gets the OK, so it can come several times.
static void estop() {
  static uint32_t last = 0;
  Show::stopSpin();
  Turn::cancel();
  Motors::stop();
  Power::setArmed(false);
  if (!last || millis() - last > 700) {
    Comms::event("{\"estop\":1}");
    Ui::faceOops("STOP! Motors off");
  }
  last = millis() | 1;
}

// ---------------------------------------------------------- dispatch ---
static void handle(Port &p, char *line) {
  // trim
  size_t L = strlen(line);
  while (L && (line[L - 1] == ' ' || line[L - 1] == '\t')) line[--L] = 0;
  if (!L) return;

  // STOP counts even if the rest of the line is damaged. (No other line can contain "ESTOP*": '*' is only in front of a checksum.)
  if (strstr(line, "ESTOP*")) estop();

  // camera preview from the Pi: no reply, no checksum (see server.py send_preview)
  if (!strncmp(line, "IMG ", 4)) { if (&p == &ports[0]) lastPiRx = millis(); Ui::onImagePart(line + 4); return; }
  if (!strncmp(line, "VIS ", 4)) { if (&p == &ports[0]) lastPiRx = millis(); Ui::onVision(line + 4); return; }
  if (!strncmp(line, "NET ", 4)) { if (&p == &ports[0]) lastPiRx = millis(); Ui::onNet(line + 4); return; }
  if (!strncmp(line, "PI ", 3)) { if (&p == &ports[0]) lastPiRx = millis(); Ui::onPi(line + 3); return; }
  if (line[0] == 'F' && line[1] && strchr("CBSHGXLWAMKVPYZIJ", line[1]) && (line[2] == ' ' || !line[2])) {      // for the face on the screen
    if (&p == &ports[0]) lastPiRx = millis();
    Ui::onFace(line);
    return;
  }
  if (!strncmp(line, "MU ", 3)) { if (&p == &ports[0]) lastPiRx = millis(); Ui::onMusic(line + 3); return; }
  if (!strncmp(line, "CL ", 3)) { if (&p == &ports[0]) lastPiRx = millis(); Ui::onCal(line + 3); return; }
  if (!strncmp(line, "LN ", 3)) { if (&p == &ports[0]) lastPiRx = millis(); Ui::onLine(line + 3); return; }

  // optional checksum
  char *star = strrchr(line, '*');
  if (star && strlen(star) == 3) {
    uint8_t h = hexVal(star[1]), l = hexVal(star[2]);
    if (h != 0xFF && l != 0xFF) {
      uint8_t want = (h << 4) | l, cs = 0;
      for (char *c = line; c < star; c++) cs ^= (uint8_t)*c;
      if (cs != want) { crcErr++; reply(p, nullptr, false, "CRC"); return; }
      *star = 0;
    }
  }

  // optional sequence number
  char *seq = nullptr;
  char *cmd = line;
  if (*cmd == '@') {
    seq = cmd + 1;
    char *sp = strchr(cmd, ' ');
    if (!sp) return;
    *sp = 0;
    cmd = sp + 1;
  }

  // tokenize
  char *tok[8] = {0};
  int nt = 0;
  for (char *t = strtok(cmd, " \t"); t && nt < 8; t = strtok(nullptr, " \t")) tok[nt++] = t;
  if (!nt) return;
  for (char *c = tok[0]; *c; c++) *c = toupper(*c);
  const char *c0 = tok[0];
  long a = 0, b = 0, c = 0;
  char out[320];

  if (&p == &ports[0]) lastPiRx = millis();

  if (!strcmp(c0, "PING")) { reply(p, seq, true, "PONG"); }
  else if (!strcmp(c0, "HELP")) { p.s->print(HELP); reply(p, seq, true); }
  else if (!strcmp(c0, "TOUCHCAL")) { Ui::requestCalibration(); reply(p, seq, true); }
  else if (!strcmp(c0, "INFO")) {
    char st[40];
    Strip::state(st, sizeof st);
    snprintf(out, sizeof(out),
             "{\"fw\":\"%s\",\"ver\":\"%s\",\"pca\":%d,\"ina\":[%d,%d],\"imu\":%d,\"yb\":%d,"
             "\"leds\":%u,\"servos\":%d,\"ch\":{\"left\":%d,\"right\":%d,\"piston\":%d},\"strip\":%s}",
             FW_NAME, FW_VERSION, Servos::present(), Power::motor().present,
             Power::servo().present, Imu::present(), Motors::online(), Leds::count(),
             NUM_SERVO_CH, MOTOR_LEFT_CH, MOTOR_RIGHT_CH, PISTON_CH, st);
    reply(p, seq, true, out);
  }
  else if (!strcmp(c0, "STATUS")) { sendTelemetry(p); reply(p, seq, true); }
  else if (!strcmp(c0, "TELEM") && nt >= 2 && parseInt(tok[1], a)) {
    p.telMs = (a <= 0) ? 0 : (a < 50 ? 50 : (a > 10000 ? 10000 : a));
    reply(p, seq, true);
  }
  else if (!strcmp(c0, "SCAN")) { scan(out, sizeof(out)); reply(p, seq, true, out); }
  else if (!strcmp(c0, "ARM") && nt >= 2 && parseInt(tok[1], a)) {
    if (!a) { Show::stopSpin(); Turn::cancel(); Motors::stop(); }
    Power::setArmed(a != 0);
    reply(p, seq, true);
  }
  else if (!strcmp(c0, "RELAY") && nt >= 3 && parseInt(tok[1], a) && parseInt(tok[2], b) && a >= 1 && a <= 2) {
    if (a == 1 && !b) { Turn::cancel(); Motors::stop(); }
    Power::setRelay(a, b != 0);
    reply(p, seq, true);
  }
  else if (!strcmp(c0, "STOP")) { Show::stopSpin(); Turn::cancel(); Motors::stop(); reply(p, seq, true); }
  else if (!strcmp(c0, "ESTOP")) {
    estop();
    reply(p, seq, true);
  }
  else if (!strcmp(c0, "DRIVE") && nt >= 3 && parseInt(tok[1], a) && parseInt(tok[2], b)) {
    if (Show::spinning() && (a || b)) Show::stopSpin();   // manual driving wins
    Turn::cancel();
    Motors::drive(a, b);
    reply(p, seq, true);
  }
  else if (!strcmp(c0, "PISTON") && nt >= 2 && parseInt(tok[1], a)) { Motors::piston(a); reply(p, seq, true); }
  else if (!strcmp(c0, "MOTOR") && nt >= 3 && parseInt(tok[1], a) && parseInt(tok[2], b) && a >= 1 && a <= 4) {
    Motors::raw(a, b);
    reply(p, seq, true);
  }
  else if (!strcmp(c0, "SERVO") && nt >= 3 && parseInt(tok[1], a)) {
    float deg = atof(tok[2]);
    reply(p, seq, Servos::setAngle(a, deg), !Servos::present() ? "NO_PCA9685" : Servos::blocked() ? "RELAXED_BY_THE_PROTECTION" : nullptr);
  }
  else if (!strcmp(c0, "SERVOUS") && nt >= 3 && parseInt(tok[1], a) && parseInt(tok[2], b)) {
    reply(p, seq, Servos::setMicros(a, b), Servos::blocked() ? "RELAXED_BY_THE_PROTECTION" : nullptr);
  }
  else if (!strcmp(c0, "GUARD")) {          // servo protection (guard.h)
    bool ok = true;
    if (nt >= 2 && !strcasecmp(tok[1], "RESET")) Guard::reset();
    else if (nt >= 2 && !strcasecmp(tok[1], "ZERO")) Guard::zeroPeaks();
    else if (nt >= 3 && !strcasecmp(tok[1], "LIMIT") && parseInt(tok[2], a) && a >= GUARD_LIMIT_MIN && a <= GUARD_LIMIT_MAX) ok = Guard::setLimit(a);
    else if (nt >= 2 && !strcasecmp(tok[1], "MZERO")) Guard::zeroMotorPeaks();
    else if (nt >= 3 && !strcasecmp(tok[1], "MOTOR") && parseInt(tok[2], a) && (!a || (a >= GUARD_MOT_MIN && a <= GUARD_MOT_MAX))) ok = Guard::setMotorLimit(a);
    else if (nt >= 2) { reply(p, seq, false, "GUARD LIMIT 500..10000 | RESET | ZERO | MOTOR 0, 1000..15000 | MZERO"); return; }
    if (!ok) { reply(p, seq, false, "IN_USE_BUT_NOT_SAVED (EEPROM)"); return; }
    if (nt >= 2 && toupper(tok[1][0]) == 'M') Guard::motorJson(out, sizeof out);
    else Guard::json(out, sizeof out, false);
    reply(p, seq, true, out);
  }
  else if (!strcmp(c0, "SVLIM") || !strcmp(c0, "SHLIM")) {          // min / max angle of a servo (SHLIM = of the shoulder); moves nothing
    const uint8_t at = c0[1] == 'V' ? 2 : 1;                          // here the angles start
    bool ok = at == 1 || (nt >= 2 && parseInt(tok[1], c) && c >= 0 && c < ServoMap::COUNT);
    if (ok && nt > at && !strcasecmp(tok[at], "CLEAR")) ok = Guard::clearServo(c);
    else if (ok && nt > at + 1 && parseInt(tok[at], a) && parseInt(tok[at + 1], b) && a >= 0 && b <= 180 && b - a >= 5) ok = Guard::setServo(c, a, b);
    else if (!ok || nt > at) { reply(p, seq, false, at == 1 ? "SHLIM <min> <max> (0..180, at least 5 apart) | CLEAR" : "SVLIM <0..3> <min> <max> (0..180, at least 5 apart) | CLEAR"); return; }
    if (!ok) { reply(p, seq, false, "IN_USE_BUT_NOT_SAVED (EEPROM)"); return; }
    snprintf(out, sizeof out, "%d %d%s", Guard::servoMin(c), Guard::servoMax(c), Guard::servoSet(c) ? "" : " not measured");
    reply(p, seq, true, out);
  }
  else if (!strcmp(c0, "SVCH")) {           // channels of the servos (servomap.h); moves nothing
    if (nt >= 2) {
      uint8_t ch[ServoMap::COUNT];
      bool ok = nt == 1 + ServoMap::COUNT;
      for (uint8_t i = 0; i < ServoMap::COUNT && ok; i++) { ok = parseInt(tok[1 + i], a) && a >= 0 && a < NUM_SERVO_CH; ch[i] = a; }
      const char *why = ok ? ServoMap::set(ch) : "SVCH <shoulder> <claw L> <claw R> <camera> (0..15)";
      if (why) { reply(p, seq, false, why); return; }
    }
    static const char *const HOW[3] = {"not known (EEPROM)", "start values", "saved"};
    snprintf(out, sizeof out, "%d %d %d %d %s", ServoMap::ch(0), ServoMap::ch(1), ServoMap::ch(2), ServoMap::ch(3), HOW[ServoMap::state()]);
    reply(p, seq, true, out);
  }
  else if (!strcmp(c0, "POSES")) {          // positions of the web page (poses.h); moves nothing
    if (nt >= 2) {
      int16_t v[Poses::COUNT];
      for (uint8_t i = 0; i < Poses::COUNT; i++) v[i] = 1 + i < nt && parseInt(tok[1 + i], a) && a >= -1 && a <= 180 ? a : -2;      // -2 = refused
      const char *why = Poses::set(v);
      if (why) { reply(p, seq, false, why); return; }
    }
    size_t k = 0;
    for (uint8_t i = 0; i < Poses::COUNT; i++) k += snprintf(out + k, sizeof(out) - k, "%s%d%s", i ? " " : "", Poses::deg(i), Poses::saved(i) ? "" : "?");      // ? = start value
    reply(p, seq, true, out);
  }
  else if (!strcmp(c0, "SLOT")) {           // settings of the slot machine
    if (nt >= 4 && parseInt(tok[1], a) && parseInt(tok[2], b) && parseInt(tok[3], c)) Ui::setSlot(a, b, c);
    else if (nt >= 2) { reply(p, seq, false, "SLOT <win 0-100> <360s 0-5> <spin power 30-90>"); return; }
    const Display::Settings &S = Display::settings();
    snprintf(out, sizeof out, "%d %d %d", S.winChance, S.spins, S.spinPower);
    reply(p, seq, true, out);
  }
  else if (!strcmp(c0, "TOUCHMIN")) {       // lowest pressure of a touch: the way back if the screen should ever not react any more
    if (nt >= 2 && parseInt(tok[1], a) && a >= 100 && a <= 2000) Ui::setTouchMin(a);
    else if (nt >= 2) { reply(p, seq, false, "TOUCHMIN 100..2000"); return; }
    snprintf(out, sizeof out, "%d", Display::touchMin());
    reply(p, seq, true, out);
  }
  else if (!strcmp(c0, "RELAX") && nt >= 2) {
    if (!strcasecmp(tok[1], "ALL")) Servos::relaxAll();
    else if (parseInt(tok[1], a)) Servos::relax(a);
    reply(p, seq, true);
  }
  else if (!strcmp(c0, "LED") && nt >= 4 && parseInt(tok[1], a) && parseInt(tok[2], b) && parseInt(tok[3], c)) {
    Leds::setColor(constrain(a, 0, 255), constrain(b, 0, 255), constrain(c, 0, 255));
    reply(p, seq, true);
  }
  else if (!strcmp(c0, "LEDMODE") && nt >= 2) { reply(p, seq, Leds::setModeByName(tok[1]), nullptr); }
  else if (!strcmp(c0, "LEDBRI") && nt >= 2 && parseInt(tok[1], a)) {
    Leds::setBrightness(constrain(a, 0, 255));
    reply(p, seq, true);
  }
  else if (!strcmp(c0, "LEDN") && nt >= 2 && parseInt(tok[1], a)) { reply(p, seq, Leds::setCount(a)); }
  else if (!strcmp(c0, "SLED") && nt >= 3 && parseInt(tok[1], a) && a >= 0 && a < NUM_SLED) {
    if (toupper(tok[2][0]) == 'A') Leds::sledAuto(a);
    else Leds::sledSet(a, atoi(tok[2]) != 0);
    reply(p, seq, true);
  }
  else if (!strcmp(c0, "BEEP")) {
    long hz = 2000, ms = 120;
    if (nt >= 2) parseInt(tok[1], hz);
    if (nt >= 3) parseInt(tok[2], ms);
    Leds::beep(hz, ms);
    reply(p, seq, true);
  }
  else if (!strcmp(c0, "YBTYPE") && nt >= 2 && parseInt(tok[1], a)) { reply(p, seq, Motors::setType(a)); }
  else if (!strcmp(c0, "YBDZ") && nt >= 2 && parseInt(tok[1], a) && a >= 0) { reply(p, seq, Motors::setDeadzone(a)); }
  else if (!strcmp(c0, "TRKMIN")) {
    if (nt >= 2 && parseInt(tok[1], a)) reply(p, seq, Motors::setTrackMin(a));
    else { char b2[16]; snprintf(b2, sizeof b2, "%d", Motors::trackMin()); reply(p, seq, true, b2); }
  }
  else if (!strcmp(c0, "IMUZERO")) { Imu::zero(); reply(p, seq, Imu::present()); }
  else if (!strcmp(c0, "PARTY") && nt >= 2) {
    bool ok = false;
    if (!strcasecmp(tok[1], "OFF")) { Show::stopParty(); ok = true; }
    for (uint8_t i = 0; i < Show::MOOD_COUNT && !ok; i++)
      if (!strcasecmp(tok[1], Show::moodName((Show::Mood)i))) { Show::setMood((Show::Mood)i); ok = true; }
    reply(p, seq, ok);
  }
  else if (!strcmp(c0, "JACKPOT")) {
    long sp = 2, pw = 55;                   // (the music is chosen on the page or the screen; older pages still send a tune, it is ignored)
    if (nt >= 2) parseInt(tok[1], sp);
    if (nt >= 3) parseInt(tok[2], pw);
    Show::jackpot(sp, pw);
    reply(p, seq, true, Power::motorPowered() ? "SPINNING" : "LIGHTS_ONLY_NOT_ARMED");
  }
  else if (!strcmp(c0, "SONG")) {           // SONG [n|next|auto]: party music (n from SONGS)
    if (nt >= 2) {
      if (!strcasecmp(tok[1], "NEXT")) Show::nextSong();
      else if (!strcasecmp(tok[1], "AUTO")) Show::setSong(-1);
      else if (parseInt(tok[1], a)) Show::setSong(a);
      else { reply(p, seq, false, "SONG n|next|auto"); return; }
    }
    char t[48];
    snprintf(t, sizeof t, "%d %s", Show::song(), Show::songName(Show::song()));
    reply(p, seq, true, t);
  }
  else if (!strcmp(c0, "SONGS")) {
    size_t k = 0;
    for (int i = 0; i < Show::songCount() && k < sizeof(out) - 40; i++)
      k += snprintf(out + k, sizeof(out) - k, "%s%d %s", i ? "|" : "", i, Show::songName(i));
    reply(p, seq, true, out);
  }
  else if (!strcmp(c0, "TOUCH")) {           // touch diagnosis: hold the screen while sending
    bool pen, seen;
    int z;
    int16_t a, b;
    Display::touchProbe(pen, z, a, b, seen);
    char t[96];
    snprintf(t, sizeof t, "pen=%s pen_ever=%d pressure=%d (pressed>=%d) x=%d y=%d", pen ? "down" : "up",
             seen ? 1 : 0, z, Display::touchMin(), a, b);
    reply(p, seq, true, t);
  }
  else if (!strcmp(c0, "TURN") && nt >= 2) {
    float deg = atof(tok[1]);
    long mx = 60, mn = 30;
    if (nt >= 3) parseInt(tok[2], mx);
    if (nt >= 4) parseInt(tok[3], mn);
    if (!Imu::present()) reply(p, seq, false, "NO_IMU");
    else if (!Power::motorPowered()) reply(p, seq, false, "NOT_ARMED");
    else reply(p, seq, Turn::start(deg, mx, mn), "TURNING");
  }
  else { badErr++; reply(p, seq, false, "UNKNOWN_OR_BAD_ARGS"); }
}

// -------------------------------------------------------------- API ---
void begin() {
  Serial.begin(DEBUG_BAUD);
  PiSerial.begin(PI_BAUD);
  // 16 bytes of room in the chip itself instead of 1: up to 0.17 ms may pass before a byte has to be read (was 0.01 ms).
  // The bit can only be set while the USART is off.
  noInterrupts();
  USART2->CR1 &= ~USART_CR1_UE;
  USART2->CR1 |= USART_CR1_FIFOEN;
  USART2->CR1 |= USART_CR1_UE;
  interrupts();
}

void poll() {
  for (Port &p : ports) {
    int budget = 6000;  // the Pi may send camera preview parts: read them all
    while (p.s->available() && budget--) {
      char ch = (char)p.s->read();
      if (ch == '\n' || ch == '\r') {
        if (p.len && !p.overflow) { p.buf[p.len] = 0; handle(p, p.buf); }
        p.len = 0;
        p.overflow = false;
      } else if (p.len < p.cap - 1) {
        p.buf[p.len++] = ch;
      } else {
        p.overflow = true;
      }
    }
  }
}

void service() {
  uint32_t now = millis();
  for (Port &p : ports) {
    if (p.telMs && now - p.lastTel >= p.telMs) {
      p.lastTel = now;
      sendTelemetry(p);
    }
  }
}

bool piAlive() { return lastPiRx && millis() - lastPiRx < PI_LINK_TIMEOUT_MS; }

void event(const char *json) {
  for (Port &p : ports) {
    p.s->print("EVT ");
    p.s->print(json);
    p.s->print('\n');
  }
}

uint32_t crcErrors() { return crcErr; }
uint32_t badLines() { return badErr; }
}  // namespace Comms
