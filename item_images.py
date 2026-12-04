"""Item pictures for the xlsx, taken from the game's own resources on the user's disk.

The pictures are not shipped (they belong to the game). The game's official tool
<game>/tools/ResourceExtractor/ResourceExtractor.exe unpacks resources/packed/*.a into
<game>/extracted_resources; we read gfx/items/collectibles/*.png from there.
"""
import glob
import io
import os
import re
import subprocess

GAME_DIR_NAME = 'The Binding of Isaac Rebirth'
SUB = os.path.join('resources', 'gfx', 'items')
PX = 64                                    # stored: 32x32 sprite scaled x2 without smoothing
SHOW = 44                                  # shown in the sheet (px); --image-size


def steam_libraries():
    """Steam library folders (from libraryfolders.vdf), the default Steam folder first."""
    roots = []
    for pf in (os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramFiles')):
        if pf:
            roots.append(os.path.join(pf, 'Steam'))
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as k:
            roots.insert(0, os.path.normpath(winreg.QueryValueEx(k, 'SteamPath')[0]))
    except (OSError, ImportError):
        pass
    libs = []
    for r in roots:
        vdf = os.path.join(r, 'steamapps', 'libraryfolders.vdf')
        cand = [r]
        try:
            with open(vdf, encoding='utf-8', errors='replace') as f:
                cand += [p.replace('\\\\', '\\') for p in re.findall(r'"path"\s+"([^"]+)"', f.read())]
        except OSError:
            pass
        for c in cand:
            c = os.path.normcase(os.path.normpath(c))
            if c not in libs:
                libs.append(c)
    return libs


def game_dirs():
    """Install folders of the game (only those that have isaac-ng.exe)."""
    out = []
    for lib in steam_libraries():
        g = os.path.join(lib, 'steamapps', 'common', GAME_DIR_NAME)
        if os.path.isfile(os.path.join(g, 'isaac-ng.exe')):
            out.append(g)
    return out


def find_images_dir(explicit=None):
    """Folder that has collectibles/ (…/gfx/items). explicit may point at gfx/items, gfx, resources,
    extracted_resources or the game folder."""
    cands = []
    if explicit:
        e = os.path.abspath(explicit)
        cands += [e, os.path.join(e, 'items'), os.path.join(e, 'gfx', 'items'), os.path.join(e, SUB),
                  os.path.join(e, 'extracted_resources', SUB)]
        if os.path.basename(e).lower() == 'collectibles':
            cands.insert(0, os.path.dirname(e))
    else:
        cands += [os.path.join(g, 'extracted_resources', SUB) for g in game_dirs()]
    for c in cands:
        if os.path.isdir(os.path.join(c, 'collectibles')):
            return c
    return None


def extractor_path():
    for g in game_dirs():
        p = os.path.join(g, 'tools', 'ResourceExtractor', 'ResourceExtractor.exe')
        if os.path.isfile(p):
            return p
    return None


def run_extractor():
    """Runs the game's ResourceExtractor with its default paths (output: <game>/extracted_resources, ~1 GB).
    It only reads the game's archives; it asks for ENTER once, we answer it."""
    exe = extractor_path()
    if not exe:
        return False
    print('Running %s\n(unpacks the game resources into %s, about 1 GB; takes a few minutes)...'
          % (exe, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(exe))), 'extracted_resources')))
    p = subprocess.run([exe], cwd=os.path.dirname(exe), input=b'\r\n\r\n', stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
    return p.returncode == 0 or find_images_dir() is not None


class Images:
    """id -> scaled PNG bytes for collectibles and trinkets."""

    def __init__(self, items_dir):
        self.dir = items_dir
        self.files = {'collectibles': self._index('collectibles', r'collectibles_0*(\d+)_'),
                      'trinkets': self._index('trinkets', r'trinket_0*(\d+)_')}
        self._gfx_from_xml()
        self._cache = {}

    def _index(self, sub, pat):
        out = {}
        for p in glob.glob(os.path.join(self.dir, sub, '*.png')):
            m = re.match(pat, os.path.basename(p), re.I)
            if m:
                out.setdefault(int(m.group(1)), p)
        return out

    def _gfx_from_xml(self):
        """items.xml gfx= wins where present (a few items use another file name)."""
        res = os.path.dirname(os.path.dirname(self.dir))          # …/resources
        for sub, fname, tag in (('collectibles', 'items.xml', r'passive|active|familiar'),
                                ('trinkets', 'items.xml', r'trinket')):
            try:
                with open(os.path.join(res, fname), encoding='utf-8', errors='replace') as f:
                    xml = f.read()
            except OSError:
                return
            names = {os.path.basename(p).lower(): p for p in glob.glob(os.path.join(self.dir, sub, '*.png'))}
            for m in re.finditer(r'<(%s)\b([^>]*)>' % tag, xml):
                a = m.group(2)
                i, g = re.search(r'\bid="(\d+)"', a), re.search(r'\bgfx="([^"]+)"', a)
                if i and g and g.group(1).lower() in names:
                    self.files[sub][int(i.group(1))] = names[g.group(1).lower()]

    def png(self, kind, i):
        key = (kind, i)
        if key not in self._cache:
            p = self.files[kind].get(i)
            data = None
            if p:
                from PIL import Image
                im = Image.open(p).convert('RGBA')
                im = im.resize((im.width * PX // 32, im.height * PX // 32), Image.NEAREST)
                b = io.BytesIO()
                im.save(b, 'PNG')
                data = b.getvalue()
            self._cache[key] = data
        return self._cache[key]

    def portrait(self, fname, height):
        """Boss portrait (gfx/ui/boss), cropped to its picture and scaled to the given height."""
        key = ('portrait', fname, height)
        if key not in self._cache:
            data = None
            d = os.path.join(os.path.dirname(self.dir), 'ui', 'boss')
            p = next((os.path.join(d, f) for f in (os.listdir(d) if os.path.isdir(d) else [])
                      if f.lower() == fname.lower()), None)
            if p:
                from PIL import Image
                im = Image.open(p).convert('RGBA')
                im = im.crop(im.getbbox())
                w = max(1, round(im.width * height / im.height))
                im = im.resize((w, height), Image.LANCZOS)
                b = io.BytesIO()
                im.save(b, 'PNG')
                data = b.getvalue()
            self._cache[key] = data
        return self._cache[key]

    def __len__(self):
        return len(self.files['collectibles'])
