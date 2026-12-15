"""Mã QR (byte mode, mức sửa lỗi M, phiên bản 1–10) không cần thư viện ngoài. Trả về ma trận để trình duyệt/kiosk tự vẽ.
Giới hạn 140 ký tự: link dài hơn làm mã dày, khó quét từ xa trên màn hình công cộng."""

MAX_LEN = 140
_NB = [0, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5]
_EC = [0, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26]


def _mul(x, y):
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _gen(deg):
    r = [0] * (deg - 1) + [1]
    root = 1
    for _ in range(deg):
        for j in range(deg):
            r[j] = _mul(r[j], root)
            if j + 1 < deg:
                r[j] ^= r[j + 1]
        root = _mul(root, 2)
    return r


def _rem(data, gen):
    r = [0] * len(gen)
    for b in data:
        f = b ^ r.pop(0)
        r.append(0)
        for i, c in enumerate(gen):
            r[i] ^= _mul(c, f)
    return r


def _raw_modules(v):
    n = (4 * v + 17) ** 2 - 192 - 2 * (4 * v + 17 - 16) + 0
    # công thức chuẩn: 16v²+128v+64 trừ alignment và version info
    r = (16 * v + 128) * v + 64
    if v >= 2:
        na = v // 7 + 2
        r -= (25 * na - 10) * na - 55
        if v >= 7:
            r -= 36
    return r


def _align(v):
    if v == 1:
        return []
    na = v // 7 + 2
    step = (v * 4 + na * 2 + 1) // (na * 2 - 2) * 2
    res = [6]
    pos = 4 * v + 10
    while len(res) < na:
        res.insert(1, pos)
        pos -= step
    return res


def _penalty(m, size):
    p = 0
    for rows in (m, [list(c) for c in zip(*m)]):
        for row in rows:
            run = 1
            for i in range(1, size):
                if row[i] == row[i - 1]:
                    run += 1
                    if run == 5:
                        p += 3
                    elif run > 5:
                        p += 1
                else:
                    run = 1
    for y in range(size - 1):
        for x in range(size - 1):
            if m[y][x] == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                p += 3
    dark = sum(sum(r) for r in m)
    p += abs(dark * 20 - size * size * 10) // (size * size) * 10
    return p


def encode(text, _force=None, max_len=MAX_LEN):
    """`max_len` lớn hơn 140 chỉ dùng cho mã thanh toán (VNPAY-QR) hiện trên điện thoại / màn máy tính, quét ở gần."""
    data = text.encode("utf-8")
    if not data or len(data) > max_len:
        raise ValueError("Link quá dài cho mã QR (tối đa %d ký tự)" % max_len)
    for v in range(1, 11):
        raw = _raw_modules(v) // 8
        ecn = _EC[v] * _NB[v]
        cap = raw - ecn
        cc = 8 if v < 10 else 16
        if 4 + cc + len(data) * 8 <= cap * 8:
            break
    else:
        raise ValueError("Link quá dài cho mã QR")
    bits = [0, 1, 0, 0] + [(len(data) >> i) & 1 for i in range(cc - 1, -1, -1)]
    for b in data:
        bits += [(b >> i) & 1 for i in range(7, -1, -1)]
    bits += [0] * min(4, cap * 8 - len(bits))
    bits += [0] * (-len(bits) % 8)
    cw = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = 0xEC
    while len(cw) < cap:
        cw.append(pad)
        pad ^= 0xEC ^ 0x11
    nb, eb = _NB[v], _EC[v]
    shorts = nb - raw % nb
    slen = raw // nb
    gen = _gen(eb)
    blocks, k = [], 0
    for i in range(nb):
        dl = slen - eb + (0 if i < shorts else 1)
        d = cw[k:k + dl]
        k += dl
        e = _rem(d, gen)
        blocks.append((d, e))
    out = []
    for i in range(slen - eb + 1):
        for j, (d, _) in enumerate(blocks):
            if i < len(d) and not (i == slen - eb and j < shorts):
                out.append(d[i])
    for i in range(eb):
        for d, e in blocks:
            out.append(e[i])
    size = 4 * v + 17
    mod = [[False] * size for _ in range(size)]
    fn = [[False] * size for _ in range(size)]

    def put(x, y, val):
        mod[y][x] = bool(val)
        fn[y][x] = True
    for i in range(size):
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                x, y = cx + dx, cy + dy
                if 0 <= x < size and 0 <= y < size:
                    put(x, y, max(abs(dx), abs(dy)) not in (2, 4))
    ap = _align(v)
    for i, cy in enumerate(ap):
        for j, cx in enumerate(ap):
            if (i == 0 and j == 0) or (i == 0 and j == len(ap) - 1) or (i == len(ap) - 1 and j == 0):
                continue
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    put(cx + dx, cy + dy, max(abs(dx), abs(dy)) != 1)
    # chỗ dành cho format/version
    for i in range(9):
        fn[8][i] = fn[i][8] = True
    for i in range(8):
        fn[8][size - 1 - i] = fn[size - 1 - i][8] = True
    put(8, size - 8, True)
    if v >= 7:
        for i in range(18):
            fn[size - 11 + i % 3][i // 3] = fn[i // 3][size - 11 + i % 3] = True
    # đặt dữ liệu
    allbits = []
    for b in out:
        allbits += [(b >> i) & 1 for i in range(7, -1, -1)]
    i, right = 0, size - 1
    while right >= 1:
        if right == 6:
            right = 5
        for vert in range(size):
            for j in range(2):
                x = right - j
                y = size - 1 - vert if ((right + 1) & 2) == 0 else vert
                if not fn[y][x] and i < len(allbits):
                    mod[y][x] = bool(allbits[i])
                    i += 1
        right -= 2
    masks = [lambda x, y: (x + y) % 2 == 0, lambda x, y: y % 2 == 0, lambda x, y: x % 3 == 0, lambda x, y: (x + y) % 3 == 0,
             lambda x, y: (x // 3 + y // 2) % 2 == 0, lambda x, y: x * y % 2 + x * y % 3 == 0,
             lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0, lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0]

    def build(mk):
        m = [r[:] for r in mod]
        for y in range(size):
            for x in range(size):
                if not fn[y][x] and masks[mk](x, y):
                    m[y][x] = not m[y][x]
        d = mk
        rem = d
        for _ in range(10):
            rem = (rem << 1) ^ ((rem >> 9) * 0x537)
        fb = ((d << 10) | rem) ^ 0x5412
        g = lambda n: (fb >> n) & 1
        for n in range(6):
            m[n][8] = bool(g(n))
        m[7][8], m[8][8], m[8][7] = bool(g(6)), bool(g(7)), bool(g(8))
        for n in range(9, 15):
            m[8][14 - n] = bool(g(n))
        for n in range(8):
            m[8][size - 1 - n] = bool(g(n))
        for n in range(8, 15):
            m[size - 15 + n][8] = bool(g(n))
        m[size - 8][8] = True
        if v >= 7:
            rem = v
            for _ in range(12):
                rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
            vb = (v << 12) | rem
            for n in range(18):
                bit = bool((vb >> n) & 1)
                a, b = size - 11 + n % 3, n // 3
                m[a][b] = bit
                m[b][a] = bit
        return m
    best = build(_force) if _force is not None else min((build(k) for k in range(8)), key=lambda m: _penalty(m, size))
    return ["".join("1" if c else "0" for c in row) for row in best]
