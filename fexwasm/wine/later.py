"""later.py <opengl32's folder>: C++ tables of OpenGL's functions for 32-bit programs. kLater: the size of the arguments of each one that may run later,
0 for the others. Such a function returns nothing, so the guest cannot tell when it ran. kLaterKind: what web/later.mjs has to know about some of them.
kLaterKey: the array that a function sets. kLaterEach and kLaterCount: a function whose last argument points to values takes a copy of them along,
of that many bytes, for each of as many as that argument says. See RUNTIME.md."""
import pathlib
import re
import sys

HERE = pathlib.Path(sys.argv[1])
s = (HERE / "unix_thunks.c").read_text()
table = s[s.index("__wine_unix_call_wow64_funcs[] ="):]
names = re.findall(r"^\s+(\w+),$", table[:table.index("};")], re.M)
bodies = {m[1]: m[2] for m in re.finditer(r"^static NTSTATUS (wow64_\w+)\( void \*args \)\n\{\n(.*?)^\}\n", s, re.M | re.S)}
types = {m[1]: [f.strip() for f in m[2].strip().split("\n")]
         for m in re.finditer(r"^struct (\w+)_params\n\{\n(.*?)^\};", (HERE / "unixlib.h").read_text(), re.M | re.S)}
# These wait for the GPU or for other threads, or need memory as it is now.
now = re.compile(r"wgl|ArrayElement|Flush$|Finish|Sync|Wait|Semaphore|Fence|Debug|Buffer(Storage|Data)|Delete")
(DRAW, POINTER, OWN, BIND, UNKNOWN, DELETE, SELECT, SELECT2, ENABLE, DISABLE, UNIT, OBJECT, INDEXED, MAP, UNMAP, FLUSH, REMAP, END) = range(1, 19)
arrays = {"Vertex": 0x8074, "Normal": 0x8075, "Color": 0x8076, "Index": 0x8077, "TexCoord": 0x8078, "EdgeFlag": 0x8079, "SecondaryColor": 0x845E, "FogCoord": 0x8457}
special = [  # those that do not run later themselves
    (UNKNOWN, r"glPopClientAttrib|glDeleteVertexArrays(APPLE)?"),
    (DELETE, r"glDeleteBuffers(ARB)?"),
    (SELECT, r"wglMakeCurrent"),
    (SELECT2, r"wglMakeContextCurrentARB"),
    (END, r"wglDeleteContext"),
    (MAP, r"glMapBufferRange"),
    (UNMAP, r"glUnmapBuffer(ARB)?"),
    (REMAP, r"glMap(Named)?Buffer\w*|gl(Named)?BufferStorage\w*"),
    (OWN, r"glInterleavedArrays|gl\w*ClientAttribDefaultEXT|glEnableClientState(i|Indexed)EXT|glEnableVertexArray\w*"),
]


def values(gl, fields):
    """The bytes for one, and the argument with their number"""
    if any(re.match(r"(GLdouble|GLint64|GLuint64)\w* \w+;", f) for f in fields[1:]):
        return 0, 0
    if re.fullmatch(r"gl(Named)?BufferSubData(ARB|EXT)?", gl):
        return 1, next(i for i, f in enumerate(fields) if re.fullmatch(r"GLsizeiptr(ARB)? size;", f))
    if m := re.fullmatch(r"gl(?:Program)?UniformMatrix(\d)(?:x(\d))?fv(ARB|EXT)?", gl):
        each = 4 * int(m[1]) * int(m[2] or m[1])
    elif m := re.fullmatch(r"gl(?:Program)?Uniform(\d)(?:f|i|ui)v(ARB|EXT)?", gl):
        each = 4 * int(m[1])
    elif re.fullmatch(r"glProgram(Env|Local)Parameters4fvEXT", gl):
        each = 16
    elif re.fullmatch(r"gl(Load|Mult)(Transpose)?Matrixf(ARB)?", gl):
        return 64, 0
    elif re.fullmatch(r"glProgram(Env|Local)Parameter4fvARB|gl(Light|LightModel|Material|TexEnv|TexGen|Fog|TexParameter|ClearBuffer)[fi]v", gl):
        return 16, 0
    elif re.fullmatch(r"gl(VertexAttribI?|Color|SecondaryColor|Normal|Vertex|TexCoord|MultiTexCoord|FogCoord)\d?N?(b|s|i|f|d|ub|us|ui)v(ARB|EXT)?|glClipPlane", gl):
        return 32, 0
    else:
        return 0, 0
    return each, fields.index("GLsizei count;")


def look(name):
    """Size, kind, key, each and count"""
    gl = re.sub(r"^wow64_(gl|ext|wgl)_", "", name)
    body, fields = bodies.get(name), types.get(gl)
    for kind, what in special:
        if re.fullmatch(what, gl):
            return 0, kind, 0, 0, 0
    if not body or not fields:
        return 0, 0, 0, 0, 0
    size = 8 * len(fields)  # at least what they take, whatever the types
    if gl == "glFlushMappedBufferRange":
        return size, FLUSH, 0, 0, 0
    plain = re.search(r"^    funcs->p_\w+\(", body, re.M) and "params->ret" not in body
    if "Pointer" in gl and "Get" not in gl:
        if not plain or any("*" in f for f in fields[1:-1]) or not re.fullmatch(r"const void \*\w+;", fields[-1]):
            return 0, OWN, 0, 0, 0
        if re.fullmatch(r"glVertexAttribI?Pointer(ARB|EXT)?", gl):
            return size, POINTER, 0, 0, 0
        key = arrays.get(re.sub(r"^gl|Pointer(EXT)?$", "", gl))
        return (size, POINTER, key, 0, 0) if key else (0, OWN, 0, 0, 0)
    if not plain or now.search(gl):
        return 0, 0, 0, 0, 0
    if re.fullmatch(r"glBindBuffer(ARB|Base|Range|\w*EXT)?", gl):
        return size, BIND, 0, 0, next(i for i, f in enumerate(fields) if re.fullmatch(r"GLuint buffer;", f))
    for kind, what in ((ENABLE, r"glEnable(ClientState|VertexAttribArray(ARB)?)"), (DISABLE, r"glDisable(ClientState|VertexAttribArray(ARB)?)"),
                       (UNIT, r"glClientActiveTexture(ARB)?"), (OBJECT, r"glBindVertexArray(APPLE)?")):
        if re.fullmatch(what, gl):
            return size, kind, 0, 0, 0
    pointers = [f for f in fields[1:] if "*" in f or "[" in f]
    if not pointers:
        return size, DRAW if "Draw" in gl else 0, 0, 0, 0
    if pointers == ["const void *indices;"] and re.match(r"glDraw(Range)?Elements", gl):
        return size, INDEXED, 0, 0, 0
    each, count = values(gl, fields)
    if each and pointers == fields[-1:] and fields[-1].startswith("const ") and f"ios_wow_host_ptr(params->{fields[-1].split('*')[1][:-1]})" in body:
        return size, 0, 0, each, count
    return 0, 0, 0, 0, 0


all = [look(n) for n in names]
of = dict(zip(names, all))
known = {"wow64_ext_glUniformMatrix4fv": (0, 0, 64, 2), "wow64_ext_glUniform4fv": (0, 0, 16, 2), "wow64_ext_glBindBuffer": (BIND, 0, 0, 2),
         "wow64_ext_glBufferSubData": (0, 0, 1, 3), "wow64_gl_glDrawElements": (INDEXED, 0, 0, 0), "wow64_ext_glSecondaryColorPointerEXT": (POINTER, 0x845E, 0, 0)}
for name, want in known.items():
    if len(all) < 1000 or of[name][1:] != want or not of[name][0]:
        raise SystemExit(f"later.py: the thunks look different: {name} {of.get(name)}")
print(f"// {sum(a[0] > 0 for a in all)} of {len(all)} may run later")
for i, (kind, name) in enumerate((("uint8_t", "kLater"), ("uint8_t", "kLaterKind"), ("uint16_t", "kLaterKey"), ("uint8_t", "kLaterEach"), ("uint8_t", "kLaterCount"))):
    print(f"static const {kind} {name}[] = {{" + ",".join(str(a[i]) for a in all) + "};")
print(f"enum : uint32_t {{ kMapBufferRange = {names.index('wow64_ext_glMapBufferRange')}, kUnmapBuffer = {names.index('wow64_ext_glUnmapBuffer')} }};")
