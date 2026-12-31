"""Cut one state's districts out of the pinned NWDP national shapefile WITHOUT re-encoding geometry.

Usage: python3 -I state_district_subset.py <dir with district_nwic.{shp,dbf,prj}> <stcode> <out_stem>
Copies each matching .shp record byte-for-byte (only the record number is renumbered), rebuilds .shx and the
headers, copies the .dbf rows and the .prj, then verifies every subset geometry record is byte-identical to its
national record. Exit 1 on any mismatch. Used for Maharashtra (27) and Karnataka (29); see web/geo-source/*-evidence.md.
"""
import struct
import sys


def main(src: str, stcode: str, out: str) -> int:
    shp = open(f"{src}/district_nwic.shp", "rb").read()
    dbf = open(f"{src}/district_nwic.dbf", "rb").read()
    n = struct.unpack("<I", dbf[4:8])[0]
    hl, rl = struct.unpack("<H", dbf[8:10])[0], struct.unpack("<H", dbf[10:12])[0]
    off, o, p = {}, 0, 32
    while dbf[p] != 0x0D:
        name, ln = dbf[p:p + 11].split(b"\0")[0].decode(), dbf[p + 16]
        off[name], o, p = (o, ln), o + ln, p + 32

    def field(i: int, nm: str) -> str:
        a, ln = off[nm]
        return dbf[hl + i * rl + 1 + a:hl + i * rl + 1 + a + ln].decode("latin1").strip()

    recs, p = [], 100
    while p < len(shp):
        _, ln = struct.unpack(">ii", shp[p:p + 8])
        recs.append(shp[p + 8:p + 8 + ln * 2])
        p += 8 + ln * 2
    keep = [i for i in range(n) if field(i, "stcode") == stcode]
    body, shx, pos, xs, ys = b"", b"", 50, [], []
    for k, i in enumerate(keep):
        c = recs[i]
        body += struct.pack(">ii", k + 1, len(c) // 2) + c
        shx += struct.pack(">ii", pos, len(c) // 2)
        pos += 4 + len(c) // 2
        x0, y0, x1, y1 = struct.unpack("<4d", c[4:36])
        xs += [x0, x1]
        ys += [y0, y1]
    hdr = bytearray(shp[:100])
    hdr[24:28] = struct.pack(">i", 50 + len(body) // 2)
    hdr[36:68] = struct.pack("<4d", min(xs), min(ys), max(xs), max(ys))
    open(f"{out}.shp", "wb").write(bytes(hdr) + body)
    xh = bytearray(hdr)
    xh[24:28] = struct.pack(">i", 50 + len(shx) // 2)
    open(f"{out}.shx", "wb").write(bytes(xh) + shx)
    dh = bytearray(dbf[:hl])
    dh[4:8] = struct.pack("<I", len(keep))
    open(f"{out}.dbf", "wb").write(bytes(dh) + b"".join(dbf[hl + i * rl:hl + (i + 1) * rl] for i in keep) + b"\x1a")
    open(f"{out}.prj", "wb").write(open(f"{src}/district_nwic.prj", "rb").read())
    sub, q, same = open(f"{out}.shp", "rb").read(), 100, 0
    for i in keep:
        _, ln = struct.unpack(">ii", sub[q:q + 8])
        same += sub[q + 8:q + 8 + ln * 2] == recs[i]
        q += 8 + ln * 2
    print(f"stcode {stcode}: {len(keep)} features; geometry byte-identical to the national file: {same}/{len(keep)}")
    return 0 if keep and same == len(keep) else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
