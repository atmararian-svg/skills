"""Pull the cabinet's base texture out of the GLB: python3 extract-texture.py assets/cab.glb assets/tex-orig.png"""
import json, struct, sys

src, dst = sys.argv[1], sys.argv[2]
b = open(src, "rb").read()
n, _ = struct.unpack("<I4s", b[12:20])
gltf = json.loads(b[20:20 + n])
off = 20 + n
size, _ = struct.unpack("<I4s", b[off:off + 8])
blob = b[off + 8:off + 8 + size]
view = gltf["bufferViews"][gltf["images"][0]["bufferView"]]
start = view.get("byteOffset", 0)
open(dst, "wb").write(blob[start:start + view["byteLength"]])
print("wrote", dst)
