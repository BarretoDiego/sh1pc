#!/usr/bin/env python3
"""
sh_disc - read files straight out of a Silent Hill raw .bin (MODE2/2352) disc image.

Pure stdlib. Reuses the release table + 12-byte file-table entry parser of
tools/silentassets/extract.py (imported by path, not copied), so it finds the same
files `make extract` does, without needing dumpsxiso or the Windows launcher.

Only what the asset tools need is implemented: ISO9660 root lookup of the executable
and SILENT., then the executable's embedded file table. 1ST/ overlay decryption, .CMP
and XA are NOT handled (extract.py / the launcher do that); BG/, ITEM/, CHARA/, TIM/
files are plain bytes and come out exactly as on disc.

    python3 -I sh_disc.py list    DISC.bin [--dir BG] [--glob 'THR*.IPD']
    python3 -I sh_disc.py extract DISC.bin OUTDIR [--dir BG] [--glob 'THR*.IPD']

`extract` refuses to write into a non-empty OUTDIR: extracted data is untrusted input
for other tools, so each extraction gets its own fresh directory.
"""

import argparse
import fnmatch
import importlib.util
import os
import struct
import sys
import zlib

SECTOR_RAW = 2352
SECTOR_USER = 2048
FORM1_OFFSET = 24          # 12 sync + 4 header + 8 subheader (MODE2 Form 1)

_EXTRACT_PY = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "..", "..", "tools", "silentassets", "extract.py")


def _load_extract():
    path = os.path.normpath(_EXTRACT_PY)
    spec = importlib.util.spec_from_file_location("sh_silentassets_extract", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class DiscError(Exception):
    pass


class Disc:
    def __init__(self, bin_path):
        if bin_path.lower().endswith(".cue"):
            bin_path = self._bin_from_cue(bin_path)
        self.path = bin_path
        self.f = open(bin_path, "rb")
        self.f.seek(0, 2)
        size = self.f.tell()
        self.sector_raw = SECTOR_RAW
        if size % SECTOR_RAW:
            raise DiscError("%s: size %d is not a multiple of 2352 (need a raw MODE2/2352 .bin)"
                            % (bin_path, size))
        self.sectors = size // SECTOR_RAW
        self._ex = _load_extract()
        self._find_files()
        self._load_table()

    @staticmethod
    def _bin_from_cue(cue):
        with open(cue, "r", errors="replace") as f:
            for line in f:
                line = line.strip()
                if line.upper().startswith("FILE"):
                    name = line.split('"')[1]
                    return os.path.join(os.path.dirname(os.path.abspath(cue)), name)
        raise DiscError("no FILE line in " + cue)

    def read_sectors(self, lba, count):
        out = bytearray()
        for i in range(count):
            self.f.seek((lba + i) * SECTOR_RAW + FORM1_OFFSET)
            out += self.f.read(SECTOR_USER)
        return bytes(out)

    def read_extent(self, lba, size):
        n = (size + SECTOR_USER - 1) // SECTOR_USER
        return self.read_sectors(lba, n)[:size]

    def _dir_records(self, lba, size):
        data = self.read_extent(lba, size)
        p = 0
        while p < len(data):
            ln = data[p]
            if ln == 0:
                p = (p // SECTOR_USER + 1) * SECTOR_USER
                continue
            rec = data[p:p + ln]
            ext_lba = struct.unpack_from("<I", rec, 2)[0]
            ext_size = struct.unpack_from("<I", rec, 10)[0]
            nlen = rec[32]
            name = rec[33:33 + nlen].decode("ascii", "replace")
            yield name, ext_lba, ext_size
            p += ln

    def _find_files(self):
        pvd = self.read_sectors(16, 1)
        if pvd[1:6] != b"CD001":
            raise DiscError("no ISO9660 primary volume descriptor")
        root_lba = struct.unpack_from("<I", pvd, 156 + 2)[0]
        root_size = struct.unpack_from("<I", pvd, 156 + 10)[0]
        self.iso = {}
        for name, lba, size in self._dir_records(root_lba, root_size):
            self.iso[name.split(";")[0].upper()] = (lba, size)
        exe_name = next((n for n in self.iso if n.startswith("SLUS_") or n.startswith("SLPM_")
                         or n.startswith("SLES_") or n.startswith("SCUS_")), None)
        if exe_name is None or "SILENT." not in self.iso:
            raise DiscError("not a Silent Hill disc (no SLUS_xxx.xx / SILENT.): %s"
                            % sorted(self.iso))
        self.exe_name = exe_name

    def _load_table(self):
        ex = self._ex
        elba, esize = self.iso[self.exe_name]
        exe = self.read_extent(elba, esize)
        crc = zlib.crc32(exe[:4096]) & 0xFFFFFFFF
        release = None
        for r in ex.RELEASES:
            if r.checksum == crc:
                release = r
                break
        if release is None:
            raise DiscError("unrecognised executable CRC32 %08X" % crc)
        self.release = release
        self.silent_lba = self.iso["SILENT."][0]
        entries = []
        for i in range(release.fileCount):
            raw = exe[release.tocOffset + i * 12: release.tocOffset + (i + 1) * 12]
            size, lba, name, directory, ftype = ex._parseEntry(raw, release)
            if directory == "XA":
                continue
            path = "%s/%s.%s" % (directory, name, ftype) if ftype else "%s/%s" % (directory, name)
            entries.append(dict(path=path, size=size, lba=lba, type=ftype))
        # same size rule as extract.py::_extract
        self.entries = {}
        base = entries[0]["lba"]
        for idx, e in enumerate(entries):
            if e["size"] != 0 and e["type"] != "":
                nbytes = e["size"] * ex.FILESIZE_STEP
            elif idx + 1 < len(entries):
                nbytes = (entries[idx + 1]["lba"] - e["lba"]) * SECTOR_USER
            else:
                nbytes = SECTOR_USER
            e["bytes"] = nbytes
            e["disc_lba"] = self.silent_lba + (e["lba"] - base)
            self.entries[e["path"].upper()] = e

    def names(self, directory=None, glob=None):
        out = []
        for key, e in self.entries.items():
            if directory and not key.startswith(directory.upper() + "/"):
                continue
            if glob and not fnmatch.fnmatch(key.split("/")[-1], glob.upper()):
                continue
            out.append(e["path"])
        return sorted(out)

    def read(self, path):
        e = self.entries.get(path.upper())
        if e is None:
            raise KeyError(path)
        return self.read_extent(e["disc_lba"], e["bytes"])


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("list", "extract"):
        p = sub.add_parser(name)
        p.add_argument("disc")
        if name == "extract":
            p.add_argument("outdir")
        p.add_argument("--dir")
        p.add_argument("--glob")
    a = ap.parse_args(argv)
    d = Disc(a.disc)
    names = d.names(a.dir, a.glob)
    if a.cmd == "list":
        for n in names:
            print(n, d.entries[n.upper()]["bytes"])
        return 0
    if os.path.exists(a.outdir) and os.listdir(a.outdir):
        sys.exit("refusing to extract into non-empty %s" % a.outdir)
    for n in names:
        dst = os.path.join(a.outdir, n)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as f:
            f.write(d.read(n))
    print("extracted %d file(s) from %s to %s" % (len(names), d.release.id, a.outdir))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
