"""Eden's start from a seed: wraps D:/Tools/isaac-seed-inspector/tools/eden.py read-only.

The inspector's isaac_rng.py reads the xorshift shift table at the fixed address of v1.9.7.17.
After the game update (v1.9.7.20, 2026-11-26) that address is wrong, so we load our own
isaac_rng module first: it finds the same 81-triplet table in the exe by its contents."""
import os
import struct
import sys
import types

INSPECTOR = r'D:/Tools/isaac-seed-inspector/tools'
EXE = r'D:/SteamLibrary/steamapps/common/The Binding of Isaac Rebirth/isaac-ng.exe'
M = 0xffffffff


def _find_shifts(path=EXE):
    d = open(path, 'rb').read()
    head = struct.pack('<6I', 1, 3, 10, 1, 5, 16)
    i = d.find(head)
    if i < 0 or d.find(head, i + 1) >= 0:
        raise RuntimeError('xorshift table not found (or not unique) in ' + path)
    return [struct.unpack_from('<3I', d, i + 12 * k) for k in range(81)]


def _install_rng():
    mod = types.ModuleType('isaac_rng')
    mod.SHIFTS = _find_shifts()
    mod.M = M

    def nxt(s, idx):
        a, b, c = mod.SHIFTS[idx]
        s ^= (s >> a); s ^= (s << b) & M; s ^= (s >> c)
        return s & M
    mod.nxt = nxt
    sys.modules['isaac_rng'] = mod


_install_rng()
if INSPECTOR not in sys.path:
    sys.path.append(INSPECTOR)
import eden  # noqa: E402
from seedstr import str2seed, seed2str  # noqa: E402,F401
