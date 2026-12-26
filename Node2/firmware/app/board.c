#include "board.h"
#include "stm32c5xx_ll_usart.h"
#include "stm32c5xx_ll_adc.h"
#include <string.h>
#include <stdio.h>
#include <stdarg.h>
#include <ctype.h>

#ifndef LORA_ENABLE_SERVO
#define LORA_ENABLE_SERVO 1
#endif

/* Keep the existing 868 MHz build as the default; the WB26/SX1262 lab can
 * select 922 MHz through the CMake LORA_RF_FREQUENCY_HZ cache variable. */
#ifndef LORA_RF_FREQUENCY_HZ
#define LORA_RF_FREQUENCY_HZ 868000000
#endif
#if LORA_RF_FREQUENCY_HZ < 850000000 || LORA_RF_FREQUENCY_HZ > 960000000
#error "LORA_RF_FREQUENCY_HZ is outside the documented WB26 private-LoRa range"
#endif
#define LORA_STRINGIFY_INNER(value) #value
#define LORA_STRINGIFY(value) LORA_STRINGIFY_INNER(value)
#define LORA_RX_COMMAND "AT+LORA=RX," LORA_STRINGIFY(LORA_RF_FREQUENCY_HZ) ",7,2\r\n"
#define LORA_SLEEP_COMMAND "AT+LORA=SLEEP," LORA_STRINGIFY(LORA_RF_FREQUENCY_HZ) ",7,2\r\n"

#define RB_SIZE 4096u
static volatile uint16_t rx_head,rx_tail,dbg_head,dbg_tail;
static uint8_t rx_ring[RB_SIZE],dbg_ring[256];
uint32_t board_uart_errors,board_uart_overflow,radio_parse_errors;
static hal_uart_handle_t *uart,*debug;
#if LORA_ENABLE_SERVO
static hal_tim_handle_t *tim;
#endif
static hal_rng_handle_t rng;
static hal_adc_handle_t adc;
static int rng_ok,adc_ok,servo_ok;
#if LORA_ENABLE_SERVO
static uint16_t servo_now=1500,servo_target=1500;
static uint32_t servo_tick;
#endif
static char cmd[128];static size_t cmd_len;
#if LORA_ENABLE_SERVO
static uint32_t timer_hz;static uint32_t timer_prescaler;
#endif

void USART1_IRQHandler(void){
    while(LL_USART_IsActiveFlag_RXNE_RXFNE(USART1)){
        uint8_t b=LL_USART_ReceiveData8(USART1);uint16_t h=(rx_head+1u)%RB_SIZE;
        if(h!=rx_tail){rx_ring[rx_head]=b;rx_head=h;}else board_uart_overflow++;
    }
    if(LL_USART_IsActiveFlag_ORE(USART1)){LL_USART_ClearFlag_ORE(USART1);board_uart_errors++;}
    if(LL_USART_IsActiveFlag_FE(USART1)){LL_USART_ClearFlag_FE(USART1);board_uart_errors++;}
    if(LL_USART_IsActiveFlag_NE(USART1)){LL_USART_ClearFlag_NE(USART1);board_uart_errors++;}
}
void USART2_IRQHandler(void){
    while(LL_USART_IsActiveFlag_RXNE_RXFNE(USART2)){
        uint8_t b=LL_USART_ReceiveData8(USART2);uint16_t h=(dbg_head+1u)%256u;
        if(h!=dbg_tail){dbg_ring[dbg_head]=b;dbg_head=h;}
    }
    if(LL_USART_IsActiveFlag_ORE(USART2))LL_USART_ClearFlag_ORE(USART2);
}
void board_log(const char *fmt,...){
    char b[640];va_list ap;va_start(ap,fmt);int n=vsnprintf(b,sizeof b-3,fmt,ap);va_end(ap);
    if(n<0)return;
    if(n>(int)sizeof b-3)n=sizeof b-3;
    b[n++]='\r';b[n++]='\n';
    (void)HAL_UART_Transmit(debug,(uint8_t *)b,(uint32_t)n,150);
}
static int adc_single(hal_adc_channel_t channel,uint16_t *result){
    hal_adc_channel_config_t c={.group=HAL_ADC_GROUP_REGULAR,.sequencer_rank=1,
      .sampling_time=HAL_ADC_SAMPLING_TIME_289CYCLES,.input_mode=HAL_ADC_IN_SINGLE_ENDED};
    if(HAL_ADC_SetConfigChannel(&adc,channel,&c)!=HAL_OK)return -1;
    if(HAL_ADC_REG_StartConv(&adc)!=HAL_OK)return -2;
    int rc=HAL_ADC_REG_PollForConv(&adc,20);
    if(rc==HAL_OK)*result=(uint16_t)HAL_ADC_REG_ReadConversionData(&adc);
    (void)HAL_ADC_REG_StopConv(&adc);return rc==HAL_OK?0:-3;
}
int board_sensor(sensor_sample_t *s){
    memset(s,0,sizeof *s);s->temperature_centi=INT32_MIN;
    if(!adc_ok)return -1;
    if(HAL_ADC_Start(&adc)!=HAL_OK)return -2;
    uint32_t tsum=0,vsum=0;uint16_t t,v;int rc=0;
    for(unsigned i=0;i<16;i++){
        if(adc_single(HAL_ADC_CHANNEL_VREFINT,&v)||adc_single(HAL_ADC_CHANNEL_TEMPSENSOR,&t)){rc=-3;break;}
        tsum+=t;vsum+=v;
    }
    (void)HAL_ADC_Stop(&adc);if(rc)return rc;
    s->raw_temp=(uint16_t)(tsum/16);s->raw_vref=(uint16_t)(vsum/16);
    uint16_t vc=*LL_ADC_VREFINT_CAL_ADDR,t1=*LL_ADC_TEMPSENSOR_CAL1_ADDR,t2=*LL_ADC_TEMPSENSOR_CAL2_ADDR;
    if(!s->raw_vref||!vc||vc==0xffff||t1==t2||t1==0xffff||t2==0xffff)return -4;
    uint32_t mv=(uint32_t)vc*3300u/s->raw_vref;
    if(mv<2700||mv>3700)return -5;
    s->vdda_mv=(uint16_t)mv;
    int64_t corrected=(int64_t)s->raw_temp*mv;
    s->temperature_centi=3000+(int32_t)((corrected-(int64_t)t1*3300)*11000/((int64_t)(t2-t1)*3300));
    s->valid=s->temperature_centi>=-4000&&s->temperature_centi<=14000;
    return s->valid?0:-6;
}
uint64_t board_random(void){
    uint32_t words[2];if(!rng_ok||HAL_RNG_GenerateRandomNumber(&rng,words,2,100)!=HAL_OK)return 0;
    return ((uint64_t)words[0]<<32)|words[1];
}
#if LORA_ENABLE_SERVO
static void servo_write(uint16_t us){
    uint64_t count=(uint64_t)us*timer_hz/((timer_prescaler+1u)*1000000ull);
    (void)HAL_TIM_OC_SetCompareUnitPulse(tim,HAL_TIM_OC_COMPARE_UNIT_1,(uint32_t)count);
}
int board_servo(uint16_t pulse){if(!servo_ok||pulse<1250||pulse>1750)return -1;servo_target=pulse;return 0;}
uint16_t board_servo_current(void){return servo_now;}
void board_service(void){
    uint32_t now=HAL_GetTick();if(servo_ok&&(uint32_t)(now-servo_tick)>=50){
        servo_tick=now;int delta=(int)servo_target-servo_now;if(delta>25)delta=25;if(delta< -25)delta=-25;
        if(delta){servo_now=(uint16_t)((int)servo_now+delta);servo_write(servo_now);}
    }
}
#else
int board_servo(uint16_t pulse){(void)pulse;return -1;}
uint16_t board_servo_current(void){return 0;}
void board_service(void){}
#endif
void board_hardware_status(void){
    board_log("HARDWARE servo_enabled=%u timer_running=%u pwm_channel=%u pa8_mode=%lu adc_ready=%u",
      (unsigned)LORA_ENABLE_SERVO,(unsigned)((TIM1->CR1&TIM_CR1_CEN)!=0),
      (unsigned)((TIM1->CCER&TIM_CCER_CC1E)!=0),(unsigned long)((GPIOA->MODER>>16)&3u),(unsigned)adc_ok);
}
int board_command(char *out,size_t n){
    while(dbg_tail!=dbg_head){uint8_t b=dbg_ring[dbg_tail];dbg_tail=(dbg_tail+1u)%256u;
        if(b=='\r'||b=='\n'){if(!cmd_len)continue;cmd[cmd_len]=0;snprintf(out,n,"%s",cmd);cmd_len=0;return 1;}
        if(b>=32&&b<127){if(cmd_len<sizeof cmd-1)cmd[cmd_len++]=(char)b;else cmd_len=0;}
    }return 0;
}
void board_init(void){
    uart=mx_usart1_uart_gethandle();debug=mx_usart2_uart_gethandle();
#if LORA_ENABLE_SERVO
    tim=mx_tim1_gethandle();
#endif
    NVIC_SetPriority(USART1_IRQn,3);NVIC_EnableIRQ(USART1_IRQn);LL_USART_EnableIT_RXNE_RXFNE(USART1);
    NVIC_SetPriority(USART2_IRQn,4);NVIC_EnableIRQ(USART2_IRQn);LL_USART_EnableIT_RXNE_RXFNE(USART2);
    /* RNG needs CK48 as well as its AHB interface clock; original CubeMX config only enabled PSIS. */
    (void)HAL_RCC_PSIDIV3_Enable();
    (void)HAL_RCC_CK48_SetKernelClkSource(HAL_RCC_CK48_CLK_SRC_PSIDIV3);
    HAL_RCC_RNG_EnableClock();HAL_RCC_RNG_Reset();
    int rng_init=HAL_RNG_Init(&rng,HAL_RNG),rng_config=-1;
    if(rng_init==HAL_OK)rng_config=HAL_RNG_SetCandidateNISTConfig(&rng);
    rng_ok=rng_init==HAL_OK&&rng_config==HAL_OK;
    HAL_RCC_ADC12_EnableClock();
    (void)HAL_RCC_ADCDAC_SetConfigKernelClk(HAL_RCC_ADCDAC_CLK_SRC_HCLK,HAL_RCC_ADCDAC_PRESCALER16);
    adc_ok=HAL_ADC_Init(&adc,HAL_ADC1)==HAL_OK;
    hal_adc_config_t ac={.resolution=HAL_ADC_RESOLUTION_12_BIT,.sampling_mode=HAL_ADC_SAMPLING_MODE_NORMAL};
    hal_adc_reg_config_t ar={.trigger_src=HAL_ADC_REG_TRIG_SOFTWARE,.trigger_edge=HAL_ADC_REG_TRIG_EDGE_NONE,
      .sequencer_length=1,.sequencer_discont=HAL_ADC_REG_SEQ_DISCONT_DISABLE,
      .continuous=HAL_ADC_REG_CONV_SINGLE,.overrun=HAL_ADC_REG_OVR_DATA_PRESERVED};
    if(adc_ok)adc_ok=HAL_ADC_SetConfig(&adc,&ac)==HAL_OK&&HAL_ADC_REG_SetConfig(&adc,&ar)==HAL_OK;
    LL_ADC_SetCommonPathInternalCh(ADC12_COMMON,LL_ADC_PATH_INTERNAL_VREFINT|LL_ADC_PATH_INTERNAL_TEMPSENSOR);
    HAL_Delay(2);
    if(adc_ok){adc_ok=HAL_ADC_Start(&adc)==HAL_OK;if(adc_ok)adc_ok=HAL_ADC_Calibrate(&adc)==HAL_OK;(void)HAL_ADC_Stop(&adc);}
#if LORA_ENABLE_SERVO
    hal_tim_config_t tc;HAL_TIM_GetConfig(tim,&tc);timer_hz=HAL_TIM_GetClockFreq(tim);timer_prescaler=tc.prescaler;
    uint64_t frame=(uint64_t)(tc.period+1u)*(tc.prescaler+1u)*1000000ull/(timer_hz?timer_hz:1);
    if(frame>=19000&&frame<=21000){servo_write(1500);servo_ok=HAL_TIM_OC_StartChannel(tim,HAL_TIM_CHANNEL_1)==HAL_OK&&HAL_TIM_Start(tim)==HAL_OK;}
    board_log("BOOT LoRaPlatform T2T3 v1 | STM32C562RE | PB14/PB15 UART9600 | PA8 PWM | RNG=%d ADC=%d SERVO=%d frame_us=%lu",rng_ok,adc_ok,servo_ok,(unsigned long)frame);
#else
    /* The CubeMX timer is configured but never started. Disconnect its PA8 output. */
    hal_gpio_config_t gpio={0};gpio.mode=HAL_GPIO_MODE_ANALOG;gpio.pull=HAL_GPIO_PULL_NO;
    HAL_GPIO_Init(HAL_GPIOA,HAL_GPIO_PIN_8,&gpio);servo_ok=0;
    board_log("BOOT WB26 TEMPERATURE ONLY | STM32C562RE | RNG=%d ADC=%d | servo disabled",rng_ok,adc_ok);
#endif
    board_log("RNG_DIAG init_ok=%u config_ok=%u",(unsigned)(rng_init==HAL_OK),(unsigned)(rng_config==HAL_OK));
    board_hardware_status();
}

static char line[640];static size_t line_len;static int line_bad,at_done,at_error;
static uint32_t last_byte;
static char eui[17];
static radio_packet_t packets[8];static unsigned p_head,p_tail;
static int hexval(int c){if(c>='0'&&c<='9')return c-'0';c=toupper(c);return c>='A'&&c<='F'?c-'A'+10:-1;}
static void radio_line(void){
    line[line_len]=0;
    const char *p=strstr(line,"+LORARECV:");
    if(p){
        p+=10;radio_packet_t pkt={0};int hi=-1,bad=0;
        for(;*p;p++){if(isspace((unsigned char)*p))continue;int v=hexval(*p);if(v<0){bad=1;break;}
            if(hi<0)hi=v;else{if(pkt.len>=MESH_MTU){bad=1;break;}pkt.raw[pkt.len++]=(uint8_t)((hi<<4)|v);hi=-1;}}
        if(bad||hi>=0||!pkt.len)radio_parse_errors++;
        else{unsigned h=(p_head+1)%8;if(h==p_tail)radio_parse_errors++;else{packets[p_head]=pkt;p_head=h;}}
    }else{
        if(strstr(line,"ERROR")){at_error=1;at_done=1;}
        if(strstr(line,"OK"))at_done=1;
        const char *dev=strstr(line,"+DEVEUI:");
        if(dev){unsigned k=0;for(dev+=8;*dev&&k<16;dev++)if(hexval(*dev)>=0)eui[k++]=(char)toupper((unsigned char)*dev);if(k==16)eui[16]=0;else eui[0]=0;}
        if(line_len&&line_len<160)board_log("RADIO %s",line);
    }
}
void radio_poll(void){
    uint32_t now=HAL_GetTick();if(line_len&&(uint32_t)(now-last_byte)>1000){line_len=0;line_bad=0;radio_parse_errors++;}
    while(rx_tail!=rx_head){uint8_t b=rx_ring[rx_tail];rx_tail=(rx_tail+1u)%RB_SIZE;last_byte=HAL_GetTick();
        if(b=='\r'||b=='\n'){if(line_len&&!line_bad)radio_line();line_len=0;line_bad=0;}
        else if(!line_bad){if(line_len<sizeof line-1)line[line_len++]=(char)b;else{line_bad=1;radio_parse_errors++;}}
    }
}
int radio_get(radio_packet_t *p){radio_poll();if(p_tail==p_head)return 0;*p=packets[p_tail];p_tail=(p_tail+1)%8;return 1;}
static int at_command(const char *command,uint32_t timeout){
    radio_poll();at_done=0;at_error=0;
    if(HAL_UART_Transmit(uart,(const uint8_t *)command,(uint32_t)strlen(command),1500)!=HAL_OK)return -2;
    uint32_t start=HAL_GetTick();while((uint32_t)(HAL_GetTick()-start)<timeout){radio_poll();board_service();if(at_done)return at_error?-1:0;__WFI();}
    return -3;
}
const char *radio_eui(void){return eui;}
int radio_init(void){
    int rc=at_command("AT+VER?\r\n",1500);if(rc)return rc;
    (void)at_command("AT+DEVEUI?\r\n",1500);
    if((rc=at_command("AT+MODE=LORA\r\n",1500)))return rc;
    if((rc=at_command(LORA_RX_COMMAND,1500)))return rc;
    (void)at_command("AT+LORA?\r\n",1500);return eui[0]?0:-4;
}
int radio_send(const uint8_t *raw,size_t n){
    if(!n||n>MESH_MTU)return -1;
    char b[550];const char hex[]="0123456789ABCDEF";
    int off=snprintf(b,sizeof b,"AT+LORASEND=FFFFFFFFFFFFFFFF,RX,HEX,");
    for(size_t i=0;i<n;i++){b[off++]=hex[raw[i]>>4];b[off++]=hex[raw[i]&15];}
    b[off++]='\r';b[off++]='\n';b[off]=0;return at_command(b,2000);
}
int radio_sleep(int enabled){return at_command(enabled?LORA_SLEEP_COMMAND:LORA_RX_COMMAND,1500);}
