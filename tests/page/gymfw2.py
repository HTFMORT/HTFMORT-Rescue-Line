def edit(p,pairs):
    s=open(p,encoding='utf-8').read()
    for a,b in pairs:
        assert s.count(a)==1,(p,s.count(a),a[:140]); s=s.replace(a,b)
    open(p,'w',encoding='utf-8').write(s)
F='/path/to/repo/firmware/'
edit(F+'src/face.cpp',[
('''// (heights left and right), or two flexed arms (y = how pumped, a = how far they are in the picture, both 0..1)
enum GymK : uint8_t { GY_NONE, GY_BAR, GY_DUMB, GY_ARMS };''','''// (heights left and right), two flexed arms (y = how pumped, a = how far they are in the picture, both 0..1), or two arms
// planted on the floor (y = how far down the push-up is, a = as above). h = the bar is in its hands, 0..1
enum GymK : uint8_t { GY_NONE, GY_BAR, GY_DUMB, GY_ARMS, GY_PUSH };'''),
('''struct Gym { GymK k; float y, a, l, r; };''','''struct Gym { GymK k; float y, a, l, r, h; };'''),
('''static Gym gym = {GY_NONE, 0, 0, 0, 0};''','''static Gym gym = {GY_NONE, 0, 0, 0, 0, 0};'''),
('''      if (n > .99f) { float u = 113 + 18 * (floorf(n) - 1) + 12; rowSlab(y, x0, x1, 160 + s * u, g.y + s * k * u, 3, 10, 1.5f, STEELL, STEEL, STEELD); }
    }''','''      if (n > .99f) { float u = 113 + 18 * (floorf(n) - 1) + 12; rowSlab(y, x0, x1, 160 + s * u, g.y + s * k * u, 3, 10, 1.5f, STEELL, STEEL, STEELD); }
      if (g.h > .01f) {                   // its hands, close to the plates
        float hx = 160 + s * 86.0f, hy = g.y + s * k * 86 + (1 - ease(g.h)) * (262 - g.y);
        rowLimb(y, x0, x1, 160 + s * 122.0f, max(262.0f, hy + 20), hx + s * 3, hy + 21, 7.5f, LIMB, LIMBL);
        rowLimb(y, x0, x1, hx + s * 2, hy + 17, hx + s * 2, hy + 16, 9, JOINT, JOINTL);
        for (int f = -1; f <= 1; f += 2) rowLimb(y, x0, x1, hx + f * 6.0f, hy + 10, hx + f * 4.0f, hy - 7, 3, LIMB, LIMBL);
      }
    }'''),
('''      float x = 160 + s * 126.0f, yy = s < 0 ? g.y : g.a;''','''      float x = 160 + s * 130.0f, yy = s < 0 ? g.y : g.a;'''),
('''      rowLimb(y, x0, x1, X(98), 256 + dy, X(27), 216 + dy, 9.5f, LIMB, LIMBL);
      rowLimb(y, x0, x1, X(64), 229 + dy - p * 5, X(56), 225 + dy - p * 5, 12 + p * 9, LIMB, LIMBL);                           // the biceps''','''      rowLimb(y, x0, x1, X(84), 260 + dy, X(27), 216 + dy, 9.5f, LIMB, LIMBL);
      rowLimb(y, x0, x1, X(56), 231 + dy - p * 7, X(49), 226 + dy - p * 7, 11 + p * 10, LIMB, LIMBL);                          // the biceps'''),
('''static void rowBat(int y, int x0, int x1) {                       // small battery, only when it is low''','''static void rowPush(int y, int x0, int x1) {                      // two arms on the floor, the face goes down between them
  const Gym &g = F.gym;
  float dy = (1 - ease(g.a)) * 130, sx = 52, sy = 126 + g.y * 82, hx = 34, hy = 226, L = 53;
  float vx = sx - hx, vy = sy - hy, n = len(vx, vy), o = sqrtf(max(0.0f, L * L - n * n * .25f)), ex = (hx + sx) * .5f + vy / n * o, ey = (hy + sy) * .5f - vx / n * o;
  for (int s = -1; s <= 1; s += 2) {
    if (s < 0 ? x0 > 72 : x1 < 248) continue;
    auto X = [&](float x) { return s < 0 ? x : 320 - x; };
    rowLimb(y, x0, x1, X(sx), sy + dy, X(ex), ey + dy, 9.5f, LIMB, LIMBL);
    rowLimb(y, x0, x1, X(ex), ey + dy, X(hx), hy + dy - 6, 8, LIMB, LIMBL);
    rowLimb(y, x0, x1, X(ex), ey + dy, X(ex + 1), ey + dy, 10, JOINT, JOINTL);
    rowLimb(y, x0, x1, X(sx), sy + dy, X(sx + 1), sy + dy, 11, JOINT, JOINTL);
    for (int f = -1; f <= 1; f++) rowLimb(y, x0, x1, X(hx + f * 3), hy + dy - 2, X(hx + f * 11), hy + dy + 9, 3.6f, LIMB, LIMBL);
  }
}
static void rowBat(int y, int x0, int x1) {                       // small battery, only when it is low'''),
('''I_GYM0, I_GYM1, I_GYM2, I_PART,''','''I_GYM0, I_GYM1, I_GYM2, I_GYM3, I_GYM4, I_PART,'''),
('''  if (hit(I_GYM0) || hit(I_GYM1) || hit(I_GYM2)) rowGym(y, x0, x1);''','''  if (F.gym.k == GY_PUSH ? hit(I_GYM0) || hit(I_GYM1) : false) rowPush(y, x0, x1);
  else if (hit(I_GYM0) || hit(I_GYM1) || hit(I_GYM2) || hit(I_GYM3) || hit(I_GYM4)) rowGym(y, x0, x1);'''),
('''      if (first) { fail = !ri(0, 4); static const char *I[]''','''      if (first) { fail = benchFail < 0 ? !ri(0, 4) : benchFail; static const char *I[]'''),
('''      if (on && t < RACK) idleT = T;
      gym = {GY_BAR, y, tilt, l, r};''','''      if (on && t < RACK) idleT = T;
      gym = {GY_BAR, y, tilt, l, r, clamp01((t - 2.9f) / .5f) * (1 - clamp01((t - (fail ? 13.0f : 11.2f)) / .4f))};'''),
('''static bool acting() {
  if (act == A_NONE) return false;''','''static int benchFail = -1;                // (only the simulator sets it)
static bool acting() {
  if (act == A_NONE) return false;'''),
('''      if (t < 1) { wear(SMUG); gym = {GY_DUMB, lerp(300, 178, ease(t)), lerp(300, 178, ease(t)), 0, 0}; break; }''','''      if (t < 1) { wear(SMUG); gym = {GY_DUMB, lerp(300, 178, ease(t)), lerp(300, 178, ease(t)), 0, 0, 0}; break; }'''),
('''        gym = {GY_DUMB, 88 + k * k * 210, 178 + k * k * 210, 0, 0};''','''        gym = {GY_DUMB, 100 + k * k * 200, 178 + k * k * 200, 0, 0, 0};'''),
('''      gym = {GY_DUMB, lerp(178, 88, a), lerp(178, 88, 1 - a), 0, 0};''','''      gym = {GY_DUMB, lerp(178, 100, a), lerp(178, 100, 1 - a), 0, 0, 0};'''),
('''      if (t < .9f) { wear(BRAVE); break; }
      float u = (t - .9f) / REP;''','''      if (t < .9f) { wear(BRAVE); gym = {GY_PUSH, 0, clamp01(t / .5f), 0, 0, 0}; break; }
      float u = (t - .9f) / REP;'''),
('''        goal[FY] = d * 96; goal[PY] = .7f; goal[FX] = k > 2 ? sinf(t * 50) * 3 : 0;''','''        goal[FY] = d * 96; goal[PY] = .7f; goal[FX] = k > 2 ? sinf(t * 50) * 3 : 0;
        gym = {GY_PUSH, d, 1, 0, 0, 0};'''),
('''        if (w < 1.7f) { wear(DEAD); goal[FY] = 52; if (w < dT * 1.5f) kick(FY, 300); }''','''        if (w < 1.7f) { wear(DEAD); goal[FY] = 52; if (w < dT * 1.5f) kick(FY, 300); gym = {GY_PUSH, ease(w / .25f), 1 - clamp01((w - 1.2f) / .4f), 0, 0, 0}; }'''),
('''      gym = {GY_ARMS, clamp01(pump), t < 6 ? ease(t / .7f) : 1 - ease((t - 6) / .6f), 0, 0};
      if (first) say(ri(0, 1) ? "Checking the pump." : "Do you see this?", 1.8f);''','''      gym = {GY_ARMS, clamp01(pump), t < 6 ? ease(t / .7f) : 1 - ease((t - 6) / .6f), 0, 0, 0};
      if (first) say(ri(0, 1) ? "The pump." : "See this?", 1.8f);'''),
('''static const char *I[] = {"The left one is bigger.", "All natural. All plastic.", "Rest day is tomorrow."};''','''static const char *I[] = {"All natural.", "All plastic.", "No rest day.", "Both huge."};'''),
('''say(I[ri(0, 2)], 2.4f); }
      if (every(.9f)) sparks(ri(0, 1) ? 56 : 264, 200, 3, GOLD, 80);''','''say(I[ri(0, 3)], 2.4f); }
      if (every(.9f)) sparks(ri(0, 1) ? 50 : 270, 204, 3, GOLD, 80);'''),
('''gym = {GY_ARMS, .5f + .45f * sinf(t * 5), t < 7 ? ease((t - 1.2f) / .6f) : 1 - ease((t - 7) / .6f), 0, 0};''','''gym = {GY_ARMS, .5f + .45f * sinf(t * 5), t < 7 ? ease((t - 1.2f) / .6f) : 1 - ease((t - 7) / .6f), 0, 0, 0};'''),
('''gym = {GY_DUMB, lerp(170, 92, a), lerp(170, 92, 1 - a), 0, 0};''','''gym = {GY_DUMB, lerp(174, 100, a), lerp(174, 100, 1 - a), 0, 0, 0};'''),
('''    setBox(I_GYM2, 0, y - tl - 10, 319, y + tl + 10, h);
  } else if (gym.k == GY_DUMB) {
    setBox(I_GYM0, 2, gym.y - 22, 68, 239, q(23, gym.y, .2f));
    setBox(I_GYM1, 252, gym.a - 22, 318, 239, q(29, gym.a, .2f));''','''    setBox(I_GYM2, 0, y - tl - 10, 319, y + tl + 10, h);
    if (gym.h > .01f) {
      float d = (1 - ease(gym.h)) * (262 - y);
      if (y - tl + d - 12 < 239) { setBox(I_GYM3, 28, y - tl + d - 12, 88, 239, q(h, gym.h, .005f)); setBox(I_GYM4, 232, y - tl + d - 12, 292, 239, q(h, gym.h, .005f)); }
    }
  } else if (gym.k == GY_DUMB) {
    setBox(I_GYM0, 0, gym.y - 22, 62, 239, q(23, gym.y, .2f));
    setBox(I_GYM1, 258, gym.a - 22, 319, 239, q(29, gym.a, .2f));
  } else if (gym.k == GY_PUSH) {
    uint32_t h = q(q(37, gym.y, .004f), gym.a, .005f);
    float top = 112 + gym.y * 30 + (1 - ease(gym.a)) * 130;
    setBox(I_GYM0, 0, top, 68, 239, h);
    setBox(I_GYM1, 252, top, 319, 239, h);'''),
('''    setBox(I_GYM0, 12, top, 106, 239, h);
    setBox(I_GYM1, 214, top, 308, 239, h);''','''    setBox(I_GYM0, 12, top, 96, 239, h);
    setBox(I_GYM1, 224, top, 308, 239, h);'''),
('''  bool arms = gym.k == GY_ARMS;
  snprintf(b, n, "%d,%d,%d,%d,%d", gym.k, (int)lroundf(gym.y * (arms ? 100 : 1)), (int)lroundf(gym.a * (arms ? 100 : 1)), (int)lroundf(gym.l * 10), (int)lroundf(gym.r * 10));''','''  bool arms = gym.k >= GY_ARMS;
  snprintf(b, n, "%d,%d,%d,%d,%d,%d", gym.k, (int)lroundf(gym.y * (arms ? 100 : 1)), (int)lroundf(gym.a * (arms ? 100 : 1)), (int)lroundf(gym.l * 10), (int)lroundf(gym.r * 10), (int)lroundf(gym.h * 100));'''),
('''// the gym, for the page ("gy"): 0 = nothing; barbell, dumbbells, arms with their numbers''','''// the gym, for the page ("gy"): 0 = nothing; barbell, dumbbells, arms, push-ups with their numbers'''),
])
print('ok')
