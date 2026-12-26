#ifndef LORA_BOARD_H
#define LORA_BOARD_H
#include "mesh.h"
#include "main.h"
typedef struct { int32_t temperature_centi; uint16_t vdda_mv, raw_temp, raw_vref; uint8_t valid; } sensor_sample_t;
typedef struct { uint16_t len; uint8_t raw[MESH_MTU]; } radio_packet_t;
void board_init(void);
void board_hardware_status(void);
void board_log(const char *, ...);
uint64_t board_random(void);
int board_sensor(sensor_sample_t *);
int board_servo(uint16_t pulse);
uint16_t board_servo_current(void);
void board_service(void);
int board_command(char *out,size_t n);
int radio_init(void);
void radio_poll(void);
int radio_get(radio_packet_t *);
int radio_send(const uint8_t *,size_t);
int radio_sleep(int enabled);
const char *radio_eui(void);
extern uint32_t board_uart_errors,board_uart_overflow,radio_parse_errors;
#endif
