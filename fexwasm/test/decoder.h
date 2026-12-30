// The kind of code that picture and sound decoders are made of: small fields, tables, branches and calls.
typedef struct { unsigned range, code, bits, sum; const unsigned char *in; unsigned short chance[64]; unsigned char state[64], out[4096]; } Decoder;
#ifdef _MSC_VER
#define NOINLINE __declspec(noinline)
#else
#define NOINLINE __attribute__((noinline))
#endif
static NOINLINE unsigned bit(Decoder *d, unsigned at) {
    unsigned p = d->chance[at], split = (d->range >> 11) * p, r;
    if (d->code < split) { d->range = split; d->chance[at] = (unsigned short)(p + ((2048 - p) >> 5)); r = 0; }
    else { d->range -= split; d->code -= split; d->chance[at] = (unsigned short)(p - (p >> 5)); d->state[at] ^= 1; r = 1; }
    while (d->range < 1u << 24) { d->range <<= 8; d->code = d->code << 8 | d->in[d->bits++ & 1023]; }
    return r;
}
static NOINLINE unsigned decode(Decoder *d, const unsigned char *in, unsigned rounds) {
    unsigned i, k;
    d->range = ~0u; d->code = 0x12345678; d->bits = 0; d->sum = 0; d->in = in;
    for (i = 0; i < 64; i++) { d->chance[i] = 1024; d->state[i] = 0; }
    for (i = 0; i < rounds; i++) {
        unsigned v = 1;
        for (k = 0; k < 6; k++) v = v << 1 | bit(d, (v & 31) + (d->state[k] & 1) * 32);
        d->out[i & 4095] = (unsigned char)v;
        d->sum = d->sum * 31 + v + d->out[(i * 7) & 4095];
    }
    return d->sum;
}
