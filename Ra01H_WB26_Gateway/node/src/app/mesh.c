#include "mesh.h"
#include "mbedtls/ccm.h"
#include <string.h>

void put16(uint8_t *p,uint16_t v){p[0]=(uint8_t)(v>>8);p[1]=(uint8_t)v;}
void put24(uint8_t *p,uint32_t v){p[0]=(uint8_t)(v>>16);p[1]=(uint8_t)(v>>8);p[2]=(uint8_t)v;}
void put32(uint8_t *p,uint32_t v){put16(p,(uint16_t)(v>>16));put16(p+2,(uint16_t)v);}
void put64(uint8_t *p,uint64_t v){put32(p,(uint32_t)(v>>32));put32(p+4,(uint32_t)v);}
uint16_t get16(const uint8_t *p){return (uint16_t)((p[0]<<8)|p[1]);}
uint32_t get24(const uint8_t *p){return ((uint32_t)p[0]<<16)|((uint32_t)p[1]<<8)|p[2];}
uint32_t get32(const uint8_t *p){return ((uint32_t)get16(p)<<16)|get16(p+2);}
uint64_t get64(const uint8_t *p){return ((uint64_t)get32(p)<<32)|get32(p+4);}

/* CRC-16/CCITT-FALSE, poly 0x1021, init FFFF, no xor/reflection. */
uint16_t mesh_crc16(const uint8_t *p,size_t n){
    uint16_t crc=0xffff;
    while(n--){crc^=(uint16_t)*p++<<8;for(unsigned i=0;i<8;i++)crc=(crc&0x8000)?(uint16_t)((crc<<1)^0x1021):(uint16_t)(crc<<1);}
    return crc;
}
static int header_valid(const mesh_msg_t *m){
    return m->tx>0 && m->tx<MESH_MEMBERS && m->src>0 && m->src<MESH_MEMBERS &&
      ((m->dst>0 && m->dst<MESH_MEMBERS)||m->dst==MESH_BROADCAST) &&
      ((m->next>0 && m->next<MESH_MEMBERS)||m->next==MESH_BROADCAST) &&
      m->boot && m->tx_boot && m->seq && m->seq<=MESH_SEQ_MAX && m->tx_seq &&
      m->tx_seq<=MESH_SEQ_MAX && m->ttl && m->ttl<=MESH_MAX_TTL &&
      m->hops<MESH_MAX_TTL && (unsigned)m->hops+m->ttl<=MESH_MAX_TTL &&
      m->kind>=PK_JOIN && m->kind<=PK_HELLO && m->flags<=1 && m->attempt<=MESH_RETRY_MAX && m->len<=MESH_PAYLOAD;
}
int mesh_encode(const uint8_t key[16],const mesh_msg_t *m,uint8_t out[MESH_MTU]){
    if(!header_valid(m))return MESH_BAD_HEADER;
    out[0]='L';out[1]='M';out[2]=2;put16(out+3,m->net);out[5]=1;
    put16(out+6,m->tx);put64(out+8,m->tx_boot);put24(out+16,m->tx_seq);
    put16(out+19,m->src);put16(out+21,m->dst);put64(out+23,m->boot);
    put24(out+31,m->seq);out[34]=m->kind;out[35]=m->flags;out[36]=m->ttl;
    out[37]=m->hops;put16(out+38,m->next);out[40]=m->attempt;out[41]=m->len;
    mbedtls_ccm_context c;mbedtls_ccm_init(&c);
    int rc=mbedtls_ccm_setkey(&c,MBEDTLS_CIPHER_ID_AES,key,128);
    /* Nonce: transmitter ID(2) + cryptographic boot nonce(8) + TX counter(3). */
    if(!rc)rc=mbedtls_ccm_encrypt_and_tag(&c,m->len,out+6,13,out,MESH_HEADER,
                    m->data,out+MESH_HEADER,out+MESH_HEADER+m->len,MESH_TAG);
    mbedtls_ccm_free(&c);
    if(rc)return MESH_BAD_AUTH;
    size_t n=MESH_HEADER+m->len+MESH_TAG;put16(out+n,mesh_crc16(out,n));return (int)n+2;
}
int mesh_decode(const uint8_t key[16],uint16_t net,const uint8_t *in,size_t n,mesh_msg_t *m){
    if(n<MESH_OVERHEAD||n>MESH_MTU)return MESH_BAD_SIZE;
    if(mesh_crc16(in,n-2)!=get16(in+n-2))return MESH_BAD_CRC;
    if(in[0]!='L'||in[1]!='M'||in[2]!=2||in[5]!=1||n!=MESH_OVERHEAD+in[41])return MESH_BAD_HEADER;
    if(get16(in+3)!=net)return MESH_BAD_NET;
    memset(m,0,sizeof *m);m->net=net;m->tx=get16(in+6);m->tx_boot=get64(in+8);m->tx_seq=get24(in+16);
    m->src=get16(in+19);m->dst=get16(in+21);m->boot=get64(in+23);m->seq=get24(in+31);
    m->kind=in[34];m->flags=in[35];m->ttl=in[36];m->hops=in[37];m->next=get16(in+38);m->attempt=in[40];m->len=in[41];
    if(!header_valid(m))return MESH_BAD_HEADER;
    mbedtls_ccm_context c;mbedtls_ccm_init(&c);
    int rc=mbedtls_ccm_setkey(&c,MBEDTLS_CIPHER_ID_AES,key,128);
    if(!rc)rc=mbedtls_ccm_auth_decrypt(&c,m->len,in+6,13,in,MESH_HEADER,
                         in+MESH_HEADER,m->data,in+MESH_HEADER+m->len,MESH_TAG);
    mbedtls_ccm_free(&c);if(rc){memset(m->data,0,sizeof m->data);return MESH_BAD_AUTH;}return MESH_OK;
}
void mesh_init(mesh_t *m,uint16_t id,uint16_t net,uint8_t role,uint64_t boot,
               const uint8_t key[16],uint16_t allowed,mesh_send_fn send,mesh_deliver_fn deliver,void *user){
    memset(m,0,sizeof *m);m->id=id;m->net=net;m->role=role;m->boot=boot;m->allowed=allowed;
    memcpy(m->key,key,16);m->send=send;m->deliver=deliver;m->user=user;
    m->ready=(id>0&&id<MESH_MEMBERS&&boot&&send&&deliver&&role<=ROLE_GATEWAY);
}
void mesh_tick(mesh_t *m,uint32_t now){
    m->now=now;for(unsigned i=1;i<MESH_MEMBERS;i++)if(m->routes[i].next&&!m->routes[i].fixed&&
      (uint32_t)(now-m->routes[i].seen)>=MESH_ROUTE_MS)memset(&m->routes[i],0,sizeof m->routes[i]);
    for(unsigned i=1;i<MESH_MEMBERS;i++)if(m->neighbors[i].active&&
      (uint32_t)(now-m->neighbors[i].seen)>=MESH_ROUTE_MS){
        m->neighbors[i].active=0;m->stats.neighbor_lost++;
        for(unsigned j=1;j<MESH_MEMBERS;j++)if(m->routes[j].next==i)memset(&m->routes[j],0,sizeof m->routes[j]);
    }
}
int mesh_static_route(mesh_t *m,uint16_t dst,uint16_t next,uint8_t cost){
    if(!dst||dst>=MESH_MEMBERS||!next||next>=MESH_MEMBERS||next==m->id||!cost||cost>MESH_MAX_TTL)return -1;
    m->routes[dst]=(mesh_route_t){.next=next,.cost=cost,.fixed=1,.seen=m->now};return 0;
}
void mesh_invalidate(mesh_t *m,uint16_t dst){
    if(dst>=MESH_MEMBERS)return;
    uint16_t via=m->routes[dst].next;
    for(unsigned i=1;i<MESH_MEMBERS;i++)if(i==dst||(via&&m->routes[i].next==via))memset(&m->routes[i],0,sizeof m->routes[i]);
}
static uint16_t next_hop(mesh_t *m,uint16_t dst,uint16_t previous){
    if(dst<MESH_MEMBERS&&m->routes[dst].next&&m->routes[dst].next!=previous)return m->routes[dst].next;
    m->stats.fallback++;return MESH_BROADCAST;
}
static int transmit(mesh_t *m,mesh_msg_t *msg){
    if(!m->ready||m->seq>=MESH_SEQ_MAX){m->ready=0;return MESH_NO_NONCE;}
    msg->tx=m->id;msg->tx_boot=m->boot;msg->tx_seq=++m->seq;
    uint8_t raw[MESH_MTU];int n=mesh_encode(m->key,msg,raw);if(n<0)return n;
    if(m->send(m->user,raw,(size_t)n)){m->stats.queue_error++;return -7;}
    m->stats.tx++;return 0;
}
int mesh_send(mesh_t *m,uint16_t dst,uint8_t kind,uint8_t flags,const void *p,uint8_t len,mesh_msg_t *saved){
    if(len>MESH_PAYLOAD||(!p&&len)||!m->ready||m->seq>=MESH_SEQ_MAX)return MESH_BAD_SIZE;
    mesh_msg_t msg={.net=m->net,.src=m->id,.dst=dst,.boot=m->boot,.seq=m->seq+1,
      .kind=kind,.flags=flags,.ttl=MESH_MAX_TTL,.len=len,.next=next_hop(m,dst,0)};
    if(len)memcpy(msg.data,p,len);
    int rc=transmit(m,&msg);if(!rc&&saved)*saved=msg;return rc;
}
int mesh_resend(mesh_t *m,mesh_msg_t *saved){
    if(saved->attempt>=MESH_RETRY_MAX)return MESH_BAD_HEADER;
    saved->attempt++;
    mesh_msg_t msg=*saved;msg.hops=0;msg.ttl=MESH_MAX_TTL;msg.next=MESH_BROADCAST;
    m->stats.retry_flood++;
    return transmit(m,&msg); /* Fresh link nonce, same end-to-end packet identity. */
}
int mesh_hello(mesh_t *m,uint32_t uptime){
    mesh_msg_t msg={.net=m->net,.src=m->id,.dst=MESH_BROADCAST,.boot=m->boot,.seq=m->seq+1,
      .kind=PK_HELLO,.ttl=1,.next=MESH_BROADCAST,.len=5};
    msg.data[0]=m->role;put32(msg.data+1,uptime);return transmit(m,&msg);
}
static int replay(mesh_replay_t *r,uint64_t boot,uint32_t seq){
    if(!r->valid||r->boot!=boot){
        for(unsigned i=0;i<4;i++)if(r->retired[i]==boot)return 2;
        if(r->valid)r->retired[r->retired_index++%4]=r->boot;
        r->boot=boot;r->high=seq;r->bitmap=1;r->valid=1;return 0;
    }
    if(seq>r->high){uint32_t shift=seq-r->high;r->bitmap=(shift>=64)?1:(r->bitmap<<shift)|1;r->high=seq;return 0;}
    uint32_t age=r->high-seq;if(age>=64||(r->bitmap&((uint64_t)1<<age)))return 1;
    r->bitmap|=(uint64_t)1<<age;return 0;
}
int mesh_receive(mesh_t *m,const uint8_t *raw,size_t n){
    mesh_msg_t msg;int rc=mesh_decode(m->key,m->net,raw,n,&msg);
    if(rc){if(rc==MESH_BAD_CRC)m->stats.crc_error++;else if(rc==MESH_BAD_AUTH)m->stats.auth_error++;
      else if(rc==MESH_BAD_NET)m->stats.wrong_net++;else m->stats.invalid++;
      return rc;}
    if(!(m->allowed&(1u<<msg.src))||!(m->allowed&(1u<<msg.tx))||msg.src==m->id||msg.tx==m->id){m->stats.invalid++;return -8;}
    if(msg.next!=MESH_BROADCAST&&msg.next!=m->id)return 0;
    if(msg.kind==PK_HELLO&&(msg.src!=msg.tx||msg.ttl!=1||msg.hops||msg.len!=5||msg.data[0]>ROLE_GATEWAY)){m->stats.invalid++;return MESH_BAD_HEADER;}
    int rep=replay(&m->replay[msg.tx],msg.tx_boot,msg.tx_seq);
    if(rep){m->stats.replay++;if(rep==2)m->stats.retired_replay++;return -9;}
    m->stats.rx++;
    mesh_neighbor_t *neighbor=&m->neighbors[msg.tx];neighbor->active=1;neighbor->boot=msg.tx_boot;neighbor->seen=m->now;
    if(msg.kind==PK_HELLO)neighbor->role=msg.data[0];
    int duplicate=0,forward_new=1;mesh_seen_t *seen=0;
    for(unsigned i=0;i<MESH_CACHE;i++)if(m->seen[i].src==msg.src&&m->seen[i].boot==msg.boot&&m->seen[i].seq==msg.seq){seen=&m->seen[i];break;}
    if(seen){duplicate=1;m->stats.duplicate++;forward_new=msg.attempt>seen->attempt;if(forward_new)seen->attempt=msg.attempt;}
    else{m->seen[m->seen_index++%MESH_CACHE]=(mesh_seen_t){.src=msg.src,.boot=msg.boot,.seq=msg.seq,.attempt=msg.attempt};}
    mesh_route_t *r=&m->routes[msg.src];uint8_t cost=msg.hops+1;
    if(forward_new&&!r->fixed&&(!r->next||cost<r->cost||r->next==msg.tx||msg.attempt))*r=(mesh_route_t){.next=msg.tx,.cost=cost,.seen=m->now};
    /* A verified direct transmitter is also a usable one-hop neighbour. */
    r=&m->routes[msg.tx];if(!r->fixed)*r=(mesh_route_t){.next=msg.tx,.cost=1,.seen=m->now};
    int local=msg.dst==m->id||msg.dst==MESH_BROADCAST;
    if(local){m->stats.delivered++;m->deliver(m->user,&msg,duplicate);}
    if(!forward_new||msg.dst==m->id||m->role==ROLE_END||msg.kind==PK_HELLO)return 0;
    if(msg.ttl<=1||msg.hops>=MESH_MAX_TTL-1){m->stats.ttl_drop++;return 0;}
    msg.ttl--;msg.hops++;msg.next=msg.attempt?MESH_BROADCAST:next_hop(m,msg.dst,msg.tx);
    rc=transmit(m,&msg);if(!rc)m->stats.forwarded++;return rc;
}
