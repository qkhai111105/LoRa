#ifndef LORA_MESH_H
#define LORA_MESH_H
#include <stdint.h>
#include <stddef.h>

/* Private LoRa application protocol. No LoRaWAN gateway/concentrator emulation. */
#define MESH_MTU 242
#define MESH_HEADER 42
#define MESH_TAG 8
#define MESH_OVERHEAD (MESH_HEADER + MESH_TAG + 2)
#define MESH_PAYLOAD (MESH_MTU - MESH_OVERHEAD)
#define MESH_BROADCAST 0xffffu
#define MESH_MAX_TTL 6u
#define MESH_ROUTE_MS 45000u
#define MESH_RETRY_MAX 2u
#define MESH_SEQ_MAX 0xffffffu
#define MESH_MEMBERS 16
#define MESH_CACHE 64
enum { ROLE_END=0, ROLE_RELAY=1, ROLE_GATEWAY=2 };
enum { PK_JOIN=1, PK_CHALLENGE, PK_CONFIRM, PK_ACCEPT, PK_DATA, PK_ACK,
       PK_CONTROL, PK_HEARTBEAT, PK_LEAVE, PK_HELLO };
enum { CTRL_PULSE=1, CTRL_INTERVAL=2, CTRL_SAMPLE=3, CTRL_SLEEP=4, CTRL_STATUS=5 };
enum { MESH_OK=0, MESH_BAD_SIZE=-1, MESH_BAD_CRC=-2, MESH_BAD_AUTH=-3,
       MESH_BAD_NET=-4, MESH_BAD_HEADER=-5, MESH_NO_NONCE=-6 };

typedef struct {
    uint16_t net, tx, src, dst, next;
    uint64_t tx_boot, boot;
    uint32_t tx_seq, seq;
    uint8_t kind, flags, ttl, hops, attempt, len;
    uint8_t data[MESH_PAYLOAD];
} mesh_msg_t;
typedef struct {
    uint16_t next;
    uint8_t cost, fixed;
    uint32_t seen;
} mesh_route_t;
typedef struct {
    uint16_t src;
    uint64_t boot;
    uint32_t seq;
    uint8_t attempt;
} mesh_seen_t;
typedef struct {
    uint64_t boot, bitmap;
    uint32_t high;
    uint8_t valid;
    uint64_t retired[4];
    uint8_t retired_index;
} mesh_replay_t;

typedef struct { uint64_t boot; uint32_t seen; uint8_t active,role; } mesh_neighbor_t;
typedef struct {
    uint32_t rx, tx, crc_error, auth_error, invalid, wrong_net, replay,
             duplicate, forwarded, delivered, ttl_drop, fallback, queue_error,
             retry_flood, retired_replay, neighbor_lost;
} mesh_stats_t;
struct mesh;
typedef int (*mesh_send_fn)(void *, const uint8_t *, size_t);
typedef void (*mesh_deliver_fn)(void *, const mesh_msg_t *, int duplicate);
typedef struct mesh {
    uint16_t id, net, allowed;
    uint8_t role, key[16], ready;
    uint64_t boot;
    uint32_t seq, now;
    mesh_route_t routes[MESH_MEMBERS];
    mesh_replay_t replay[MESH_MEMBERS];
    mesh_neighbor_t neighbors[MESH_MEMBERS];
    mesh_seen_t seen[MESH_CACHE];
    unsigned seen_index;
    mesh_stats_t stats;
    mesh_send_fn send;
    mesh_deliver_fn deliver;
    void *user;
} mesh_t;

uint16_t mesh_crc16(const uint8_t *p, size_t n);
int mesh_encode(const uint8_t key[16], const mesh_msg_t *, uint8_t out[MESH_MTU]);
int mesh_decode(const uint8_t key[16], uint16_t net, const uint8_t *, size_t, mesh_msg_t *);
void mesh_init(mesh_t *, uint16_t id, uint16_t net, uint8_t role,
               uint64_t boot, const uint8_t key[16], uint16_t allowed,
               mesh_send_fn, mesh_deliver_fn, void *);
void mesh_tick(mesh_t *, uint32_t now);
int mesh_send(mesh_t *, uint16_t dst, uint8_t kind, uint8_t flags,
              const void *, uint8_t len, mesh_msg_t *saved);
int mesh_resend(mesh_t *, mesh_msg_t *);
int mesh_hello(mesh_t *, uint32_t uptime);
int mesh_receive(mesh_t *, const uint8_t *, size_t);
int mesh_static_route(mesh_t *, uint16_t dst, uint16_t next, uint8_t cost);
void mesh_invalidate(mesh_t *, uint16_t dst);
void put16(uint8_t *, uint16_t);
void put24(uint8_t *, uint32_t);
void put32(uint8_t *, uint32_t);
void put64(uint8_t *, uint64_t);
uint16_t get16(const uint8_t *);
uint32_t get24(const uint8_t *);
uint32_t get32(const uint8_t *);
uint64_t get64(const uint8_t *);
#endif
