#include "mesh.h"
#include "board.h"
#include "app_crypto.h"
#include <string.h>
/* Actual C engine instances. Simulation only: no RF transmission. */
typedef struct {unsigned from,len;uint8_t b[MESH_MTU];} event_t;
static struct {mesh_t n[7];event_t q[64];unsigned head,tail,events,delivered,duplicates,hops,overflow;
    uint8_t link[7][7],online[7],last[MESH_MTU];unsigned last_len;} sim;
static const uint8_t key[16]={0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15};
static int send_sim(void *u,const uint8_t *b,size_t n){
    unsigned h=(sim.head+1)%64;if(h==sim.tail){sim.overflow++;return -1;}
    event_t *e=&sim.q[sim.head];e->from=(unsigned)(uintptr_t)u;e->len=n;memcpy(e->b,b,n);sim.head=h;
    if(e->from==4){memcpy(sim.last,b,n);sim.last_len=n;}return 0;
}
static void deliver_sim(void *u,const mesh_msg_t *m,int dup){
    if((unsigned)(uintptr_t)u==1&&m->kind==PK_DATA){if(dup)sim.duplicates++;else{sim.delivered++;sim.hops=m->hops+1;}}
}
static void edge(unsigned a,unsigned b){sim.link[a][b]=sim.link[b][a]=1;}
static void setup(void){
    memset(&sim,0,sizeof sim);for(unsigned i=1;i<=6;i++){
        sim.online[i]=1;mesh_init(&sim.n[i],i,0x2601,i==1?ROLE_GATEWAY:ROLE_RELAY,0x100+i,key,0x7e,send_sim,deliver_sim,(void *)(uintptr_t)i);
    }edge(1,2);edge(2,3);edge(3,4);edge(1,5);edge(5,3);edge(3,6);
}
static void pump(void){
    unsigned cap=400;while(sim.tail!=sim.head&&cap--){event_t e=sim.q[sim.tail];sim.tail=(sim.tail+1)%64;sim.events++;
        for(unsigned i=1;i<=6;i++)if(sim.online[e.from]&&sim.online[i]&&sim.link[e.from][i])mesh_receive(&sim.n[i],e.b,e.len);
    }
}
static unsigned total,passed;
static void check(const char *name,int ok){total++;if(ok)passed++;board_log("TEST %02u %s %s",total,ok?"PASS":"FAIL",name);}
int mesh_selftest(void){
    total=passed=0;uint8_t raw[MESH_MTU],bad[MESH_MTU];mesh_msg_t m={.net=0x2601,.tx=4,.src=4,.dst=1,.next=MESH_BROADCAST,
      .tx_boot=0x104,.boot=0x104,.tx_seq=1,.seq=1,.kind=PK_DATA,.ttl=6,.len=MESH_PAYLOAD},out;
    for(unsigned i=0;i<MESH_PAYLOAD;i++)m.data[i]=(uint8_t)i;
    check("CRC_known_123456789",mesh_crc16((const uint8_t *)"123456789",9)==0x29b1);
    int len=mesh_encode(key,&m,raw);check("MTU_242_roundtrip",len==242&&!mesh_decode(key,0x2601,raw,len,&out)&&!memcmp(m.data,out.data,MESH_PAYLOAD));
    memcpy(bad,raw,len);bad[45]^=1;check("CRC_corruption_rejected",mesh_decode(key,0x2601,bad,len,&out)==MESH_BAD_CRC);
    put16(bad+len-2,mesh_crc16(bad,len-2));check("CCM_forgery_rejected",mesh_decode(key,0x2601,bad,len,&out)==MESH_BAD_AUTH);
    check("wrong_network_rejected",mesh_decode(key,0x2602,raw,len,&out)==MESH_BAD_NET);
    check("truncated_frame_rejected",mesh_decode(key,0x2601,raw,len-1,&out)!=0);
    uint8_t plain[MESH_PAYLOAD-8],opened[MESH_PAYLOAD];for(unsigned i=0;i<sizeof plain;i++)plain[i]=(uint8_t)i;
    m.len=(uint8_t)app_seal(key,m.net,m.src,m.dst,m.boot,m.seq,m.kind,m.flags,plain,sizeof plain,m.data);
    len=mesh_encode(key,&m,raw);
    check("pairwise_AEAD_maximum_182_bytes",len==242&&app_open(key,&m,opened)==sizeof plain&&!memcmp(plain,opened,sizeof plain));
    uint8_t wrong_key[16]={99};check("pairwise_wrong_key_rejected",app_open(wrong_key,&m,opened)<0);
    m.src=3;check("pairwise_origin_identity_bound",app_open(key,&m,opened)<0);m.src=4;
    setup();mesh_msg_t saved;uint8_t data[]={1,2,3};mesh_send(&sim.n[4],1,PK_DATA,1,data,3,&saved);pump();
    check("six_devices_five_nodes_three_hop_delivery",sim.delivered==1&&sim.hops==3&&!sim.overflow);
    check("controlled_flooding_bounded",sim.events<20&&sim.head==sim.tail);
    mesh_resend(&sim.n[4],&saved);pump();check("origin_duplicate_not_redelivered",sim.delivered==1&&sim.duplicates>=1);
    uint32_t prev=sim.n[3].stats.replay;mesh_receive(&sim.n[3],sim.last,sim.last_len);
    check("identical_link_replay_rejected",sim.n[3].stats.replay==prev+1);
    setup();m.len=3;m.ttl=1;len=mesh_encode(key,&m,raw);mesh_receive(&sim.n[3],raw,len);pump();
    check("TTL_one_not_forwarded",sim.delivered==0&&sim.n[3].stats.ttl_drop==1);
    setup();sim.n[3].role=ROLE_END;mesh_send(&sim.n[4],1,PK_DATA,0,data,3,0);pump();check("end_node_never_relays",sim.delivered==0);
    setup();mesh_send(&sim.n[4],1,PK_DATA,0,data,3,0);pump();sim.online[2]=0;
    for(unsigned i=1;i<=6;i++)mesh_tick(&sim.n[i],MESH_ROUTE_MS+1);
    mesh_send(&sim.n[4],1,PK_DATA,0,data,3,0);pump();check("relay_failure_alternate_route",sim.delivered==2&&sim.hops==3&&!sim.overflow);
    check("static_route_rejects_self",mesh_static_route(&sim.n[4],1,4,3)!=0);
    sim.n[4].seq=MESH_SEQ_MAX;check("nonce_counter_exhaustion_fails_closed",mesh_send(&sim.n[4],1,PK_DATA,0,data,3,0)<0);
    setup();m.ttl=6;m.src=7;m.tx=7;len=mesh_encode(key,&m,raw);check("member_allowlist_rejected",mesh_receive(&sim.n[3],raw,len)==-8);
    check("zero_length_frame_rejected",mesh_decode(key,0x2601,raw,0,&out)==MESH_BAD_SIZE);
    setup();mesh_send(&sim.n[4],1,PK_DATA,1,data,3,&saved);pump();
    unsigned before=sim.n[3].stats.forwarded;mesh_resend(&sim.n[4],&saved);pump();
    check("retry_passes_same_common_relay",sim.n[3].stats.forwarded>before&&sim.duplicates>=1&&sim.delivered==1);
    check("third_retry_round_rejected",!mesh_resend(&sim.n[4],&saved)&&mesh_resend(&sim.n[4],&saved)<0);pump();
    setup();mesh_static_route(&sim.n[4],1,3,3);mesh_static_route(&sim.n[3],1,2,2);sim.online[2]=0;
    mesh_send(&sim.n[4],1,PK_DATA,1,data,3,&saved);pump();unsigned lost=sim.delivered;
    mesh_resend(&sim.n[4],&saved);pump();
    check("retry_flood_recovers_stale_route_before_expiry",lost==0&&sim.delivered==1&&sim.hops==3);
    setup();mesh_hello(&sim.n[4],1234);pump();
    check("hello_discovers_direct_neighbor",sim.n[3].neighbors[4].active&&sim.n[3].neighbors[4].role==ROLE_RELAY);
    check("hello_does_not_forward",sim.n[2].stats.rx==0&&sim.n[1].stats.rx==0);
    mesh_tick(&sim.n[3],MESH_ROUTE_MS+1);
    check("neighbor_loss_expires_routes",!sim.n[3].neighbors[4].active&&!sim.n[3].routes[4].next&&sim.n[3].stats.neighbor_lost==1);
    setup();mesh_send(&sim.n[4],1,PK_DATA,0,data,3,0);pump();
    uint8_t historical[MESH_MTU];unsigned hist_len=sim.last_len;memcpy(historical,sim.last,hist_len);
    sim.n[4].boot=0x999;mesh_send(&sim.n[4],1,PK_DATA,0,data,3,0);pump();
    mesh_receive(&sim.n[3],historical,hist_len);
    check("retired_boot_replay_rejected",sim.n[3].stats.retired_replay==1);
    board_log("SELFTEST_SUMMARY passed=%u total=%u mode=SIMULATION_C_NO_RF",passed,total);return (int)(total-passed);
}
