"""Pull symbols out of the stock KiCad libraries so the generated schematic embeds real library parts."""
import re

SYMDIR = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols/"
_cache = {}


def _block(text, start):
    depth = 0
    i = start
    instr = False
    while i < len(text):
        c = text[i]
        if instr:
            if c == "\\":
                i += 1
            elif c == '"':
                instr = False
        elif c == '"':
            instr = True
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
        i += 1
    raise ValueError("unbalanced")


def raw_symbol(lib, name):
    if lib not in _cache:
        _cache[lib] = open(SYMDIR + lib + ".kicad_sym").read()
    text = _cache[lib]
    m = re.search(r'\n\t\(symbol "%s"\n' % re.escape(name), text)
    if not m:
        raise KeyError(f"{lib}:{name}")
    blk = _block(text, m.start() + 2)
    ext = re.search(r'\(extends "([^"]+)"\)', blk)
    if ext:
        parent = raw_symbol(lib, ext.group(1))
        pname = ext.group(1)
        # parent graphics and pins, child properties
        body = parent.replace(f'"{pname}_', f'"{name}_')
        body = re.sub(r'^\(symbol "%s"' % re.escape(pname), f'(symbol "{name}"', body)
        def props(t):
            out = []
            for pm in re.finditer(r'\n\t\t\(property "', t):
                out.append((pm.start(), _block(t, pm.start() + 3)))
            return out
        pp = props(body)
        first = pp[0][0]
        for _, pb in pp:
            body = body.replace("\n\t\t" + pb, "", 1)
        child = "".join("\n\t\t" + pb for _, pb in props(blk))
        body = body[:first] + child + body[first:]
        blk = body
    return blk


def embedded(lib, name):
    """Symbol text as it appears inside a schematic's lib_symbols."""
    blk = raw_symbol(lib, name)
    return re.sub(r'^\(symbol "%s"' % re.escape(name), f'(symbol "{lib}:{name}"', blk)


def pins(blk):
    """{number: (x, y, angle, name)} in library coordinates (Y up)."""
    out = {}
    for m in re.finditer(r"\(pin\s+\S+\s+\S+\s*\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)", blk):
        seg = _block(blk, m.start())
        nm = re.search(r'\(name "([^"]*)"', seg).group(1)
        num = re.search(r'\(number "([^"]*)"', seg).group(1)
        out[num] = (float(m.group(1)), float(m.group(2)), float(m.group(3) or 0), nm)
    return out


if __name__ == "__main__":
    for lib, name in [("Device", "R"), ("Device", "C"), ("Device", "C_Polarized"), ("Device", "D_Schottky"),
                      ("Device", "D_TVS"), ("Transistor_FET", "BSS138"), ("Converter_DCDC", "R-78E5.0-0.5"),
                      ("Connector_Generic", "Conn_01x05"), ("Jumper", "SolderJumper_2_Open"),
                      ("power", "GND"), ("power", "+3V3"), ("power", "+5V"), ("power", "PWR_FLAG")]:
        b = raw_symbol(lib, name)
        print(lib, name, len(b), pins(b))
