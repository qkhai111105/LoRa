#pragma once
#include <stddef.h>
#include <stdint.h>

/* *output_len is the available output capacity on entry and written length on
 * success. Return false for malformed/unsupported frames or insufficient space.
 * Unset/zero RA01H_WB26_AIR_CODEC preserves the original identity transport.
 * RA01H_WB26_AIR_CODEC=1 wraps 1..242 body bytes as 68 FF*8 body FF and
 * decodes only frames addressed to broadcast. Failed calls leave *output_len
 * unchanged. The LMv2 layer validates its own body CRC/authentication.
 * USB bench mode carries raw LMv2 packets and bypasses this RF-only adapter. */
bool air_encode(const uint8_t *mesh, size_t mesh_len,
                uint8_t *output, size_t *output_len);
bool air_decode(const uint8_t *rf, size_t rf_len,
                uint8_t *output, size_t *output_len);
