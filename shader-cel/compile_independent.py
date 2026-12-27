from pathlib import Path
from ctypes import POINTER, WINFUNCTYPE, byref, c_char_p, c_size_t, c_uint, c_void_p, string_at, windll

ROOT = Path(__file__).resolve().parent
source = (ROOT / "src/Independent.hlsl").read_bytes()
compile = windll.d3dcompiler_47.D3DCompile
compile.restype = c_uint
compile.argtypes = [c_char_p, c_size_t, c_char_p, c_void_p, c_void_p, c_char_p, c_char_p,
                    c_uint, c_uint, POINTER(c_void_p), POINTER(c_void_p)]

def blob_bytes(blob):
    if not blob:
        return b""
    table = c_void_p.from_address(blob.value).value
    methods = (c_void_p * 5).from_address(table)
    start = WINFUNCTYPE(c_void_p, c_void_p)(methods[3])(blob)
    size = WINFUNCTYPE(c_size_t, c_void_p)(methods[4])(blob)
    result = string_at(start, size)
    WINFUNCTYPE(c_uint, c_void_p)(methods[2])(blob)
    return result

shader, messages = c_void_p(), c_void_p()
status = compile(source, len(source), b"Independent.hlsl", None, None, b"main", b"ps_2_a",
                 1 << 15, 0, byref(shader), byref(messages))
details = blob_bytes(messages).decode(errors="replace").strip("\0")
if status:
    raise RuntimeError(f"D3DCompile 0x{status:08x}: {details}")
program = blob_bytes(shader)
assert program[:4] in (b"\x00\x02\xff\xff", b"\x01\x02\xff\xff") and program[-4:] == b"\xff\xff\x00\x00"
target = ROOT / "independent/FOSE/Plugins/M200Independent.pso"
target.parent.mkdir(parents=True, exist_ok=True)
target.write_bytes(program)
print(f"Compiled independent ps_2_a, {len(program)} bytes")
