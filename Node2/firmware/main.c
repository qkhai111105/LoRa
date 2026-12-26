/* Task3 v2: the MCU implements mesh; WB26 uses its existing AT modem. */
#include "main.h"
#include "app/board.h"
#include "app/mesh.h"
#include "app/app_crypto.h"
#include "app/mesh_config.h"
#ifndef LORA_PROVISIONING_FILE
#define LORA_PROVISIONING_FILE "profiles/node2_relay.h"
#endif
#include LORA_PROVISIONING_FILE
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
extern int mesh_selftest(void);
static mesh_t mesh;
static const uint8_t network_key[16]=LORA_DEMO_KEY,node_key[16]=LORA_NODE_KEY;
static uint64_t epoch,challenge,join_nonce;
static uint8_t joined,radio_ok,sleeping,pending,attempts,join_stage,join_attempts;
static uint32_t interval_ms=30000,next_sample,ack_deadline,sleep_at,wake_at;
static uint32_t join_deadline,join_started,hello_at,heartbeat_at,tx_after;
static uint32_t data_acked,data_failed,controls_applied,controls_rejected,radio_errors,app_auth_errors;
static mesh_msg_t pending_msg,join_msg;
typedef struct {uint8_t raw[MESH_MTU];uint16_t len;} tx_item_t;
static tx_item_t queue[12];static unsigned qhead,qtail;
static sensor_sample_t last_sample;
typedef struct {uint64_t boot;uint32_t seq;uint8_t status;} control_cache_t;
static control_cache_t executed[16];static unsigned executed_index;
static uint32_t control_high;static uint64_t control_bitmap;
static uint32_t jitter(uint32_t range){return range?(uint32_t)board_random()%range:0;}
static int due(uint32_t now,uint32_t at){return (int32_t)(now-at)>=0;}
static int enqueue(void *u,const uint8_t *raw,size_t n){
    (void)u;unsigned h=(qhead+1)%12;if(h==qtail||n>MESH_MTU)return -1;
    if(qhead==qtail)tx_after=HAL_GetTick()+120+jitter(350);
    memcpy(queue[qhead].raw,raw,n);queue[qhead].len=n;qhead=h;return 0;
}
static void reset_join(void){joined=pending=join_stage=0;challenge=join_nonce=0;join_deadline=HAL_GetTick()+jitter(1000);}
static void ack(const mesh_msg_t *m,uint8_t status){
    uint8_t p[22];put64(p,epoch);put64(p+8,m->boot);put24(p+16,m->seq);p[19]=status;put16(p+20,0);
    (void)app_send(&mesh,node_key,m->src,PK_ACK,0,p,sizeof p,0);
}
static void receive(void *u,const mesh_msg_t *wire,int duplicate){
    (void)u;
    if(wire->kind==PK_HELLO){board_log("NEIGHBOR id=%u role=%u link=1 group_auth=1",wire->src,wire->data[0]);return;}
    mesh_msg_t decoded=*wire;int length=app_open(node_key,wire,decoded.data);
    if(length<0){app_auth_errors++;board_log("DROP_APP_AUTH src=%u seq=%lu",wire->src,(unsigned long)wire->seq);return;}
    decoded.len=(uint8_t)length;const mesh_msg_t *m=&decoded;
    if(m->kind==PK_CHALLENGE&&m->src==1&&m->len==32&&!joined&&join_stage&&join_nonce&&
       get64(m->data)==mesh.boot&&get64(m->data+8)==join_nonce&&m->boot==get64(m->data+24)){
        if(epoch!=get64(m->data+24)){control_high=0;control_bitmap=0;memset(executed,0,sizeof executed);}
        challenge=get64(m->data+16);epoch=get64(m->data+24);uint8_t p[24];put64(p,epoch);put64(p+8,join_nonce);put64(p+16,challenge);
        if(!app_send(&mesh,node_key,1,PK_CONFIRM,0,p,sizeof p,&join_msg)){
            join_stage=2;join_attempts=1;join_deadline=HAL_GetTick()+TASK3_JOIN_RETRY_MS+jitter(1000);
        }
        board_log("JOIN_CHALLENGE src=1 hops=%u",m->hops+1);return;
    }
    if(m->kind==PK_ACCEPT&&m->src==1&&m->boot==epoch&&m->len==28&&!joined&&join_stage==2&&challenge&&
       get64(m->data)==epoch&&get64(m->data+8)==join_nonce&&get64(m->data+16)==challenge){
        uint32_t period=get32(m->data+24);if(period>=5000&&period<=3600000)interval_ms=period;
        joined=1;join_stage=0;next_sample=HAL_GetTick()+1800+mesh.id*250;heartbeat_at=HAL_GetTick()+TASK3_HEARTBEAT_MS;
        board_log("JOINED id=%u net=%u epoch=%08lX%08lX interval_ms=%lu hops=%u",mesh.id,mesh.net,(unsigned long)(epoch>>32),(unsigned long)epoch,(unsigned long)interval_ms,m->hops+1);return;
    }
    if(!joined||m->len<8||get64(m->data)!=epoch||m->boot!=epoch)return;
    if(m->kind==PK_ACK&&m->src==1&&m->len==22&&pending&&get64(m->data+8)==pending_msg.boot&&get24(m->data+16)==pending_msg.seq){
        pending=0;if(!m->data[19])data_acked++;else data_failed++;
        board_log("DATA_ACK seq=%lu kind=%u status=%u attempts=%u hops=%u",(unsigned long)pending_msg.seq,pending_msg.kind,m->data[19],attempts,m->hops+1);return;
    }
    if(m->kind!=PK_CONTROL||m->src!=1||m->len!=21||get64(m->data+8)!=mesh.boot)return;
    for(unsigned i=0;i<16;i++)if(executed[i].boot==m->boot&&executed[i].seq==m->seq){ack(m,executed[i].status);board_log("CONTROL_DUPLICATE seq=%lu",(unsigned long)m->seq);return;}
    int old=0;
    if(m->seq>control_high){uint32_t shift=m->seq-control_high;control_bitmap=shift>=64?1:(control_bitmap<<shift)|1;control_high=m->seq;}
    else{uint32_t age=control_high-m->seq;if(age>=64||(control_bitmap&((uint64_t)1<<age)))old=1;else control_bitmap|=(uint64_t)1<<age;}
    uint8_t status=(duplicate||old)?4:0,op=m->data[16];uint32_t arg=get32(m->data+17);
    if(!status)switch(op){
        case CTRL_PULSE:status=2;break;
        case CTRL_INTERVAL:if(arg<5000||arg>3600000)status=2;else{interval_ms=arg;next_sample=HAL_GetTick()+arg;}break;
        case CTRL_SAMPLE:case CTRL_STATUS:next_sample=HAL_GetTick();break;
        case CTRL_SLEEP:if(arg<1000||arg>60000||mesh.role!=ROLE_END)status=2;else{sleep_at=HAL_GetTick()+3000;wake_at=sleep_at+arg;}break;
        case 6:if(arg>ROLE_RELAY||sleeping||sleep_at)status=2;else{mesh.role=(uint8_t)arg;hello_at=HAL_GetTick()+500;}break;
        default:status=3;break;
    }
    executed[executed_index++%16]=(control_cache_t){.boot=m->boot,.seq=m->seq,.status=status};
    if(status)controls_rejected++;else controls_applied++;
    ack(m,status);board_log("CONTROL op=%u arg=%lu status=%u seq=%lu applied=%lu",op,(unsigned long)arg,status,(unsigned long)m->seq,(unsigned long)controls_applied);
}
static void print_status(void){
    board_log("STATUS version=TASK3_V2 id=%u net=%u role=%u eui=%s boot=%08lX%08lX joined=%u sleeping=%u interval=%lu acked=%lu failed=%lu controls=%lu rejected=%lu rx=%lu tx=%lu crc=%lu auth=%lu replay=%lu dup=%lu forwarded=%lu uart_errors=%lu overflow=%lu parse=%lu radio_errors=%lu app_auth=%lu retry_flood=%lu ttl_drop=%lu queue_error=%lu",
      mesh.id,mesh.net,mesh.role,radio_eui(),(unsigned long)(mesh.boot>>32),(unsigned long)mesh.boot,joined,sleeping,(unsigned long)interval_ms,
      (unsigned long)data_acked,(unsigned long)data_failed,(unsigned long)controls_applied,(unsigned long)controls_rejected,
      (unsigned long)mesh.stats.rx,(unsigned long)mesh.stats.tx,(unsigned long)mesh.stats.crc_error,(unsigned long)mesh.stats.auth_error,
      (unsigned long)mesh.stats.replay,(unsigned long)mesh.stats.duplicate,(unsigned long)mesh.stats.forwarded,
      (unsigned long)board_uart_errors,(unsigned long)board_uart_overflow,(unsigned long)radio_parse_errors,(unsigned long)radio_errors,(unsigned long)app_auth_errors,
      (unsigned long)mesh.stats.retry_flood,(unsigned long)mesh.stats.ttl_drop,(unsigned long)mesh.stats.queue_error);
    board_hardware_status();
}
static void initialise_mesh(uint16_t id,uint16_t net,uint8_t role){
    mesh_init(&mesh,id,net,role,board_random(),network_key,TASK3_ALLOWED_MASK,enqueue,receive,0);
    qhead=qtail=0;epoch=0;reset_join();hello_at=HAL_GetTick()+1500+mesh.id*200+jitter(1000);
    memset(executed,0,sizeof executed);executed_index=0;control_high=0;control_bitmap=0;
    board_log("MESH_INIT version=2 id=%u net=%u role=%u nonce_ok=%u ack_ms=%u",id,net,role,mesh.ready,TASK3_ACK_MS);
}
static void debug_commands(void){
    char c[128];if(!board_command(c,sizeof c))return;
    if(!strcmp(c,"STATUS"))print_status();
    else if(!strcmp(c,"SAMPLE"))next_sample=HAL_GetTick();
    else if(!strcmp(c,"JOIN"))reset_join();
    else if(!strcmp(c,"SELFTEST")){int failed=mesh_selftest();board_log("TEST_DONE failed=%d",failed);next_sample=HAL_GetTick()+interval_ms;}
    else if(!strcmp(c,"ROUTES")){for(unsigned i=1;i<MESH_MEMBERS;i++)if(mesh.routes[i].next)board_log("ROUTE dst=%u next=%u cost=%u fixed=%u age_ms=%lu",i,mesh.routes[i].next,mesh.routes[i].cost,mesh.routes[i].fixed,(unsigned long)(HAL_GetTick()-mesh.routes[i].seen));}
    else if(!strcmp(c,"NEIGHBORS")){for(unsigned i=1;i<MESH_MEMBERS;i++)if(mesh.neighbors[i].active)board_log("NEIGHBOR id=%u role=%u age_ms=%lu",i,mesh.neighbors[i].role,(unsigned long)(HAL_GetTick()-mesh.neighbors[i].seen));}
    else if(!strncmp(c,"ROUTE=",6)){unsigned dst,next,cost;if(sscanf(c+6,"%u,%u,%u",&dst,&next,&cost)==3&&dst<MESH_MEMBERS&&next<MESH_MEMBERS&&cost<=MESH_MAX_TTL)board_log("ROUTE_SET rc=%d",mesh_static_route(&mesh,dst,next,cost));else board_log("ERROR route");}
    else if(!strcmp(c,"CLEAR_ROUTES")){memset(mesh.routes,0,sizeof mesh.routes);board_log("ROUTES_CLEARED");}
    else if(!strncmp(c,"ROLE=",5)&&(!strcmp(c+5,"END")||!strcmp(c+5,"RELAY"))){mesh.role=!strcmp(c+5,"RELAY")?ROLE_RELAY:ROLE_END;hello_at=HAL_GetTick();board_log("ROLE %u",mesh.role);}
    else if(!strncmp(c,"NET=",4)){unsigned long v=strtoul(c+4,0,0);if(v&&v<=65535)initialise_mesh(mesh.id,v,mesh.role);else board_log("ERROR NET");}
    else if(!strncmp(c,"INTERVAL=",9)){unsigned long v=strtoul(c+9,0,0);if(v>=5000&&v<=3600000){interval_ms=v;next_sample=HAL_GetTick()+v;board_log("INTERVAL %lu",v);}else board_log("ERROR interval");}
    else board_log("HELP STATUS SAMPLE JOIN SELFTEST ROUTES NEIGHBORS ROLE=END|RELAY NET=n INTERVAL=ms ROUTE=dst,next,cost CLEAR_ROUTES; RAM configuration");
}
static void start_pending(uint8_t kind,const uint8_t *data,uint8_t len){
    if(!app_send(&mesh,node_key,1,kind,1,data,len,&pending_msg)){pending=1;attempts=1;ack_deadline=HAL_GetTick()+TASK3_ACK_MS;heartbeat_at=HAL_GetTick()+TASK3_HEARTBEAT_MS;}
}
static void join_tick(uint32_t now){
    if(!due(now,join_deadline))return;
    if(join_stage&&((uint32_t)(now-join_started)>TASK3_JOIN_TRANSACTION_MS||join_attempts>=3)){join_stage=0;challenge=join_nonce=0;}
    if(!join_stage){
        join_nonce=board_random();if(!join_nonce)return;
        uint8_t p[18];put64(p,mesh.boot);put64(p+8,join_nonce);p[16]=mesh.role;p[17]=2;
        if(app_send(&mesh,node_key,1,PK_JOIN,0,p,sizeof p,&join_msg))return;
        join_stage=1;join_attempts=1;join_started=now;board_log("JOIN_REQUEST id=%u",mesh.id);
    }else{mesh_invalidate(&mesh,1);if(mesh_resend(&mesh,&join_msg))join_stage=0;join_attempts++;board_log("JOIN_RETRY stage=%u attempt=%u",join_stage,join_attempts);}
    join_deadline=now+TASK3_JOIN_RETRY_MS+jitter(1000);
}
int main(void){
    if(mx_system_init()!=SYSTEM_OK)while(1){}
    board_init();initialise_mesh(LORA_NODE_ID,TASK3_NET_ID,LORA_NODE_ROLE);radio_ok=radio_init()==0;board_log("RADIO_READY ok=%u eui=%s",radio_ok,radio_eui());
    uint32_t last_radio_retry=HAL_GetTick();
    while(1){
        uint32_t now=HAL_GetTick();board_service();radio_poll();debug_commands();mesh_tick(&mesh,now);
        radio_packet_t packet;while(radio_get(&packet)){int rc=mesh_receive(&mesh,packet.raw,packet.len);if(rc<0)board_log("DROP rc=%d bytes=%u",rc,packet.len);}
        if(!radio_ok&&(uint32_t)(now-last_radio_retry)>10000){last_radio_retry=now;radio_ok=radio_init()==0;}
        if(sleeping){if(due(now,wake_at)){sleeping=0;int rc=radio_sleep(0);if(rc)radio_errors++;next_sample=HAL_GetTick()+1500;hello_at=HAL_GetTick()+500;board_log("WAKE rc=%d",rc);}else{__WFI();continue;}}
        if(sleep_at&&due(now,sleep_at)&&qhead==qtail&&!pending){
            uint32_t duration=wake_at-sleep_at;int rc=radio_sleep(1);sleep_at=0;if(!rc){sleeping=1;wake_at=HAL_GetTick()+duration;board_log("SLEEP duration_ms=%lu",(unsigned long)duration);}else radio_errors++;continue;
        }
        if(radio_ok&&mesh.ready){
            if(!joined)join_tick(now);
            if(due(now,hello_at)){mesh_hello(&mesh,now);hello_at=now+TASK3_HELLO_MS+jitter(1500);}
        }
        if(joined&&pending&&due(now,ack_deadline)){
            if(attempts>=3){data_failed++;mesh_invalidate(&mesh,1);board_log("DATA_TIMEOUT seq=%lu attempts=%u",(unsigned long)pending_msg.seq,attempts);reset_join();}
            else{attempts++;mesh_invalidate(&mesh,1);int rc=mesh_resend(&mesh,&pending_msg);ack_deadline=now+TASK3_ACK_MS+jitter(1000);board_log("DATA_RETRY seq=%lu attempt=%u rc=%d",(unsigned long)pending_msg.seq,attempts,rc);}
        }
        if(joined&&!pending&&!sleep_at&&due(now,next_sample)){
            int rc=board_sensor(&last_sample);uint8_t p[27];put64(p,epoch);put32(p+8,now);put32(p+12,(uint32_t)last_sample.temperature_centi);
            put16(p+16,last_sample.vdda_mv);put16(p+18,0);put16(p+20,last_sample.raw_temp);put16(p+22,last_sample.raw_vref);
            p[24]=last_sample.valid;p[25]=mesh.role;p[26]=rc?1:0;start_pending(PK_DATA,p,sizeof p);
            next_sample=now+interval_ms;board_log("SENSOR seq=%lu valid=%u die_temp_centi=%ld vdda_mv=%u role=%u rc=%d",(unsigned long)pending_msg.seq,last_sample.valid,(long)last_sample.temperature_centi,last_sample.vdda_mv,mesh.role,rc);
        }
        if(joined&&!pending&&!sleep_at&&due(now,heartbeat_at)){
            uint8_t p[74];put64(p,epoch);put32(p+8,now);p[12]=mesh.role;p[13]=0;
            for(unsigned i=1;i<MESH_MEMBERS;i++)if(mesh.neighbors[i].active){unsigned off=14+4*p[13];put16(p+off,i);put16(p+off+2,(uint16_t)((now-mesh.neighbors[i].seen)/1000));p[13]++;}
            start_pending(PK_HEARTBEAT,p,(uint8_t)(14+4*p[13]));board_log("HEARTBEAT seq=%lu neighbors=%u",(unsigned long)pending_msg.seq,p[13]);
        }
        if(radio_ok&&qtail!=qhead&&due(HAL_GetTick(),tx_after)){
            tx_item_t *t=&queue[qtail];mesh_msg_t info;if(!mesh_decode(network_key,mesh.net,t->raw,t->len,&info))board_log("MESH_TX src=%u dst=%u next=%u hop=%u ttl=%u attempt=%u seq=%lu kind=%u",info.src,info.dst,info.next,info.hops,info.ttl,info.attempt,(unsigned long)info.seq,info.kind);
            int rc=radio_send(t->raw,t->len);if(rc){radio_errors++;board_log("RADIO_TX_ERROR rc=%d",rc);}qtail=(qtail+1)%12;tx_after=HAL_GetTick()+350+jitter(350);
        }
        __WFI();
    }
}
