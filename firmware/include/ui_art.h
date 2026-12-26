// Pictures for the touch screen (generated, see ui_art.c)
#pragma once
#include <lvgl.h>
#ifdef __cplusplus
extern "C" {
#endif
// the robot on its stage, 48 views all around, palette + PackBits
#define ART_W 172
#define ART_H 146
#define ART_N 48
extern const uint16_t ART_PAL[256];
extern const uint32_t ART_OFF[49];
extern const uint8_t ART_ROBOT[];
// the robot from above at 0.35 px/mm; row 10 = its front edge, column 40 = its middle
#define TOP_W 77
#define TOP_H 112
#define TOP_FRONT 10
#define TOP_MID 40
extern const uint16_t ART_TOP[8624];
extern const uint8_t ART_TOP_A[8624];
extern const lv_image_dsc_t ico_robot, ico_line, ico_rescue, ico_arcade, ico_shop, ico_monitor;
LV_FONT_DECLARE(cp10) LV_FONT_DECLARE(cp12) LV_FONT_DECLARE(cp14) LV_FONT_DECLARE(cp18) LV_FONT_DECLARE(cp26) LV_FONT_DECLARE(cp44)
#ifdef __cplusplus
}
#endif
