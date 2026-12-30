#!/usr/bin/env python3
"""ML-DSA-65 signature verification, written from FIPS 204 (August 2024). Standard library only.

    verify(pk, message, signature, context=b"")  ->  True or False

Verification handles public values only, so nothing here has to run in constant time. Numbers in brackets are the
algorithms of FIPS 204. mldsa65_test.py runs the signature-verification cases that NIST publishes for ACVP."""
import hashlib

Q, N, D = 8380417, 256, 13
K, L, TAU, OMEGA, LAMBDA = 6, 5, 49, 55, 192
GAMMA1, GAMMA2, BETA = 1 << 19, (Q - 1) // 32, 49 * 4
CT = LAMBDA // 4                                   # bytes of the commitment hash
PK_BYTES, SIG_BYTES = 32 + 320 * K, CT + 640 * L + OMEGA + K

ZETAS = [pow(1753, int(format(k, "08b")[::-1], 2), Q) for k in range(N)]


def _ntt(p):                                       # [41]
    w, m, size = list(p), 0, 128
    while size:
        for start in range(0, N, 2 * size):
            m += 1
            z = ZETAS[m]
            for j in range(start, start + size):
                t = z * w[j + size] % Q
                w[j + size] = (w[j] - t) % Q
                w[j] = (w[j] + t) % Q
        size //= 2
    return w


def _intt(p):                                      # [42]
    w, m, size = list(p), N, 1
    while size < N:
        for start in range(0, N, 2 * size):
            m -= 1
            z = -ZETAS[m]
            for j in range(start, start + size):
                t = w[j]
                w[j] = (t + w[j + size]) % Q
                w[j + size] = z * (t - w[j + size]) % Q
        size *= 2
    f = pow(N, -1, Q)
    return [x * f % Q for x in w]


def _bits(data, width):
    """The little-endian integers of `width` bits that fill data."""
    n = int.from_bytes(data, "little")
    return [n >> (i * width) & ((1 << width) - 1) for i in range(len(data) * 8 // width)]


def _expand_a(rho):                                # [32], [30], [14]
    def poly(r, s):
        want, out = 1024, []
        while True:
            stream = hashlib.shake_128(rho + bytes([s, r])).digest(want)
            out = []
            for i in range(0, len(stream) - 2, 3):
                z = stream[i] | stream[i + 1] << 8 | (stream[i + 2] & 0x7F) << 16
                if z < Q:
                    out.append(z)
                    if len(out) == N:
                        return out
            want *= 2
    return [[poly(r, s) for s in range(L)] for r in range(K)]


def _sample_in_ball(seed):                         # [29]
    stream, c = hashlib.shake_256(seed).digest(8 + 1024), [0] * N
    signs, pos = int.from_bytes(stream[:8], "little"), 8
    for i in range(N - TAU, N):
        while stream[pos] > i:
            pos += 1
        j = stream[pos]
        pos += 1
        c[i] = c[j]
        c[j] = -1 if signs >> (i + TAU - N) & 1 else 1
    return c


def _hints(y):                                     # [21]; None for an encoding that is not the only one of its hint
    h, index = [[0] * N for _ in range(K)], 0
    for i in range(K):
        if y[OMEGA + i] < index or y[OMEGA + i] > OMEGA:
            return None
        first = index
        while index < y[OMEGA + i]:
            if index > first and y[index - 1] >= y[index]:
                return None
            h[i][y[index]] = 1
            index += 1
    return None if any(y[index:OMEGA]) else h


def _use_hint(hint, r):                            # [40], [36]
    m, r = (Q - 1) // (2 * GAMMA2), r % Q
    r0 = r % (2 * GAMMA2)
    if r0 > GAMMA2:
        r0 -= 2 * GAMMA2
    if r - r0 == Q - 1:
        r1, r0 = 0, r0 - 1
    else:
        r1 = (r - r0) // (2 * GAMMA2)
    if not hint:
        return r1
    return (r1 + 1) % m if r0 > 0 else (r1 - 1) % m


def verify(pk, message, signature, context=b""):   # [3]
    if len(context) > 255:
        return False
    return verify_mu(pk, message_digest(pk, bytes([0, len(context)]) + context + message), signature)


def message_digest(pk, framed):
    """mu, from the message with the frame of the external interface already in front."""
    return hashlib.shake_256(hashlib.shake_256(pk).digest(64) + framed).digest(64)


def verify_mu(pk, mu, signature):                  # [8]
    if len(pk) != PK_BYTES or len(signature) != SIG_BYTES:
        return False
    rho = pk[:32]
    t1 = [_bits(pk[32 + 320 * i:32 + 320 * (i + 1)], 10) for i in range(K)]
    ct = signature[:CT]
    z = [[GAMMA1 - v for v in _bits(signature[CT + 640 * i:CT + 640 * (i + 1)], 20)] for i in range(L)]
    h = _hints(signature[CT + 640 * L:])
    if h is None or max(abs(v) for p in z for v in p) >= GAMMA1 - BETA:
        return False
    a = _expand_a(rho)
    c, zn = _ntt(_sample_in_ball(ct)), [_ntt(p) for p in z]
    w1 = b""
    for i in range(K):
        t = _ntt([v << D for v in t1[i]])
        acc = [(sum(a[i][j][n] * zn[j][n] for j in range(L)) - c[n] * t[n]) % Q for n in range(N)]
        row = [_use_hint(h[i][n], v) for n, v in enumerate(_intt(acc))]
        w1 += bytes(row[n] | row[n + 1] << 4 for n in range(0, N, 2))
    return ct == hashlib.shake_256(mu + w1).digest(CT)
