#include "air_transport.h"
#include <string.h>

namespace {
#if defined(RA01H_WB26_AIR_CODEC) && RA01H_WB26_AIR_CODEC
constexpr size_t wb26_address_size = 8;
constexpr size_t wb26_prefix_size = 1 + wb26_address_size;
constexpr size_t wb26_overhead = wb26_prefix_size + 1;
constexpr size_t wb26_max_body = 242;
constexpr uint8_t wb26_start = 0x68;
constexpr uint8_t wb26_end = 0xFF;

/* Captured and checked in the local WB26/SX1262 RF bench:
 * 68 + destination[8] + user body + FF. The gateway sends broadcast user
 * packets, so this adapter deliberately accepts and emits only FF*8 addresses.
 * This is an outer vendor frame; LMv2 CRC/authentication stays in the mesh core. */
#else
bool copy_frame(const uint8_t *input, size_t input_len,
                uint8_t *output, size_t *output_len) {
    if (!input || !output || !output_len || !input_len || input_len > *output_len)
        return false;
    memcpy(output, input, input_len);
    *output_len = input_len;
    return true;
}
#endif
}

bool air_encode(const uint8_t *mesh, size_t mesh_len,
                uint8_t *output, size_t *output_len) {
#if defined(RA01H_WB26_AIR_CODEC) && RA01H_WB26_AIR_CODEC
    if (!mesh || !output || !output_len || !mesh_len || mesh_len > wb26_max_body ||
        *output_len < mesh_len + wb26_overhead)
        return false;
    /* Move the body first, so an in-place caller is also supported. */
    memmove(output + wb26_prefix_size, mesh, mesh_len);
    output[0] = wb26_start;
    memset(output + 1, 0xFF, wb26_address_size);
    output[wb26_prefix_size + mesh_len] = wb26_end;
    *output_len = mesh_len + wb26_overhead;
    return true;
#else
    return copy_frame(mesh, mesh_len, output, output_len);
#endif
}

bool air_decode(const uint8_t *rf, size_t rf_len,
                uint8_t *output, size_t *output_len) {
#if defined(RA01H_WB26_AIR_CODEC) && RA01H_WB26_AIR_CODEC
    if (!rf || !output || !output_len || rf_len <= wb26_overhead ||
        rf_len > wb26_max_body + wb26_overhead || rf[0] != wb26_start ||
        rf[rf_len - 1] != wb26_end)
        return false;
    for (size_t i = 1; i < wb26_prefix_size; ++i)
        if (rf[i] != 0xFF) return false;
    const size_t body_len = rf_len - wb26_overhead;
    if (*output_len < body_len) return false;
    memmove(output, rf + wb26_prefix_size, body_len);
    *output_len = body_len;
    return true;
#else
    return copy_frame(rf, rf_len, output, output_len);
#endif
}
