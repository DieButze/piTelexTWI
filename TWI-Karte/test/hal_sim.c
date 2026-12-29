/* Test bench: runs core.c on a PC. Bus and serial link are callbacks. */
#include "../firmware/core.h"
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API
#endif
static void (*cb_uart)(int);
static void (*cb_start)(int, int, const uint8_t *, int);
static uint8_t result = BUS_OK, value, listen_addr, leds;

API void sim_setup(void (*u)(int), void (*s)(int, int, const uint8_t *, int))
{ cb_uart = u; cb_start = s; }
API void sim_result(int r, int v) { value = (uint8_t)v; result = (uint8_t)r; }
API int sim_listen(void) { return listen_addr; }
API int sim_leds(void) { return leds; }
API void sim_init(void) { core_init(); }
API void sim_tick(void) { core_tick(); }
API void sim_poll(void) { core_poll(); }
API void sim_key(int down) { core_key(down); }
API void sim_host(int c) { core_host_byte((uint8_t)c); }
API void sim_bus_rx(int b) { core_bus_rx((uint8_t)b); }
API int sim_status(void) { return core_status(); }

void hal_bus_start(uint8_t op, uint8_t addr, const uint8_t *data, uint8_t len)
{ result = BUS_BUSY; cb_start(op, addr, data, len); }
uint8_t hal_bus_result(uint8_t *status) { *status = value; return result; }
void hal_bus_listen(uint8_t addr) { listen_addr = addr; }
void hal_uart_put(uint8_t c) { cb_uart(c); }
void hal_led(uint8_t mask) { leds = mask; }
void hal_lock(void) {}
void hal_unlock(void) {}
