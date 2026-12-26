// a small model of the chip: TIM2 asks, DMA1 stream 0 copies the table to PE15, the processor's clock counts
#pragma once
#include "../../../sim/stub/Arduino.h"
#include <vector>
extern double ns; extern uint32_t ram[32768]; extern int broken; extern bool irqOff; double rnd01();
uint32_t dmaPos(); bool pinNow(); void tick(double);
extern "C" volatile uint32_t uwTick;
#define __IO volatile
#define __DSB()
#define noInterrupts() (irqOff = true)
#define interrupts() (irqOff = false)
struct Cyc { operator uint32_t() const { tick(14); return (uint32_t)(ns * .48); } };
struct Idr { operator uint32_t() const { tick(30 + 25 * rnd01()); return pinNow() ? 1u << 15 : 0; } };
struct Lisr { operator uint32_t() const; };
struct DWT_ { Cyc CYCCNT; uint32_t LAR, CTRL; }; extern DWT_ *DWT;
struct GPIO_ { Idr IDR; uint32_t BSRR; }; extern GPIO_ *GPIOE;
struct Cr1 { uint32_t v; void operator=(uint32_t x); }; struct TIM_ { Cr1 CR1; uint32_t DIER, CNT, SR, PSC, ARR, EGR; }; extern TIM_ *TIM2;
struct ST_ { uint32_t CR, NDTR, PAR, M0AR, FCR; }; extern ST_ *DMA1_Stream0; struct DMA_ { Lisr LISR; uint32_t LIFCR; }; extern DMA_ *DMA1;
struct MUX_ { uint32_t CCR; }; extern MUX_ *DMAMUX1_Channel0; struct CD_ { uint32_t DEMCR; }; extern CD_ *CoreDebug; struct RCC_ { uint32_t D2CFGR; }; extern RCC_ *RCC;
#define D2_AHBSRAM_BASE ((uintptr_t)ram)
#define DMA_SxCR_EN 1u
#define DMA_LIFCR_CTCIF0 0x20
#define DMA_LIFCR_CHTIF0 0x10
#define DMA_LIFCR_CTEIF0 8
#define DMA_LIFCR_CDMEIF0 4
#define DMA_LIFCR_CFEIF0 1
#define DMA_LISR_TCIF0 0x20
#define DMA_LISR_TEIF0 8
#define DMA_SxFCR_DMDIS 4
#define DMA_SxFCR_FTH 3
#define DMA_SxCR_PL 0x30000
#define DMA_SxCR_MSIZE_1 0x4000
#define DMA_SxCR_PSIZE_1 0x1000
#define DMA_SxCR_MINC 0x400
#define DMA_SxCR_DIR_0 0x40
#define TIM_DIER_UDE 0x100
#define TIM_CR1_CEN 1
#define TIM_EGR_UG 1
#define CoreDebug_DEMCR_TRCENA_Msk 1
#define DWT_CTRL_CYCCNTENA_Msk 1
#define RCC_D2CFGR_D2PPRE1_2 0x40
#define DMA_REQUEST_TIM2_UP 22
#define __HAL_RCC_D2SRAM1_CLK_ENABLE()
#define __HAL_RCC_DMA1_CLK_ENABLE()
#define __HAL_RCC_TIM2_CLK_ENABLE()
#define SCB_CleanDCache_by_Addr(a, n)
inline uint32_t HAL_RCC_GetPCLK1Freq() { return 120000000; }
#define SystemCoreClock 480000000u
#define PI 3.14159265f
#define delay(x) tick((x) * 1e6)
