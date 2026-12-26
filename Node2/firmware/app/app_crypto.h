#ifndef LORA_APP_CRYPTO_H
#define LORA_APP_CRYPTO_H
#include "mesh.h"
/* Separate per-node key: relays hold the group transport key, not other nodes' application keys. */
int app_seal(const uint8_t key[16],uint16_t net,uint16_t src,uint16_t dst,uint64_t boot,
             uint32_t seq,uint8_t kind,uint8_t flags,const uint8_t *plain,uint8_t len,uint8_t *out);
int app_open(const uint8_t key[16],const mesh_msg_t *msg,uint8_t *out);
int app_send(mesh_t *mesh,const uint8_t key[16],uint16_t dst,uint8_t kind,uint8_t flags,
             const void *plain,uint8_t len,mesh_msg_t *saved);
#endif
