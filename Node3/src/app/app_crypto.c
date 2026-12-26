#include "app_crypto.h"
#include "mbedtls/ccm.h"
static void app_header(uint16_t net,uint16_t src,uint16_t dst,uint64_t boot,uint32_t seq,
                       uint8_t kind,uint8_t flags,uint8_t aad[11],uint8_t nonce[13]){
    aad[0]='L';aad[1]='A';aad[2]=2;put16(aad+3,net);put16(aad+5,src);put16(aad+7,dst);aad[9]=kind;aad[10]=flags;
    put16(nonce,src);put64(nonce+2,boot);put24(nonce+10,seq);
}
int app_seal(const uint8_t key[16],uint16_t net,uint16_t src,uint16_t dst,uint64_t boot,uint32_t seq,
             uint8_t kind,uint8_t flags,const uint8_t *plain,uint8_t len,uint8_t *out){
    if(len>MESH_PAYLOAD-8||!seq||seq>MESH_SEQ_MAX)return -1;
    uint8_t aad[11],nonce[13];app_header(net,src,dst,boot,seq,kind,flags,aad,nonce);
    mbedtls_ccm_context c;mbedtls_ccm_init(&c);int rc=mbedtls_ccm_setkey(&c,MBEDTLS_CIPHER_ID_AES,key,128);
    if(!rc)rc=mbedtls_ccm_encrypt_and_tag(&c,len,nonce,13,aad,11,plain,out,out+len,8);
    mbedtls_ccm_free(&c);return rc?-1:len+8;
}
int app_open(const uint8_t key[16],const mesh_msg_t *msg,uint8_t *out){
    if(msg->len<8)return -1;
    uint8_t aad[11],nonce[13];app_header(msg->net,msg->src,msg->dst,msg->boot,msg->seq,msg->kind,msg->flags,aad,nonce);
    uint8_t len=msg->len-8;
    mbedtls_ccm_context c;mbedtls_ccm_init(&c);int rc=mbedtls_ccm_setkey(&c,MBEDTLS_CIPHER_ID_AES,key,128);
    if(!rc)rc=mbedtls_ccm_auth_decrypt(&c,len,nonce,13,aad,11,msg->data,out,msg->data+len,8);
    mbedtls_ccm_free(&c);return rc?-1:len;
}
int app_send(mesh_t *mesh,const uint8_t key[16],uint16_t dst,uint8_t kind,uint8_t flags,
             const void *plain,uint8_t len,mesh_msg_t *saved){
    uint8_t cipher[MESH_PAYLOAD];int n=app_seal(key,mesh->net,mesh->id,dst,mesh->boot,mesh->seq+1,kind,flags,plain,len,cipher);
    if(n<0)return -1;
    return mesh_send(mesh,dst,kind,flags,cipher,(uint8_t)n,saved);
}
