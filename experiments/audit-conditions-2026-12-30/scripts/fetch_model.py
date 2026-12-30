"""Fetch one GGUF weight file of a Docker Hub `ai/` model through mirror.gcr.io and check its sha256."""
import hashlib, json, os, subprocess, sys

def main(repo, tag, outdir):
    os.makedirs(outdir, exist_ok=True)
    man = json.load(open(os.path.join(outdir, f"manifest_{repo.replace('/', '_')}_{tag}.json")))
    layer = next(l for l in man["layers"]
                 if l["annotations"]["org.cncf.model.filepath"].lower().endswith(".gguf")
                 and not l["annotations"]["org.cncf.model.filepath"].startswith("mmproj"))
    name, digest, size = layer["annotations"]["org.cncf.model.filepath"], layer["digest"], layer["size"]
    path = os.path.join(outdir, name)
    if not (os.path.exists(path) and os.path.getsize(path) == size):
        url = f"https://mirror.gcr.io/v2/{repo}/blobs/{digest}"
        subprocess.run(["curl", "-sSL", "--fail", "--retry", "5", "-C", "-", "-o", path, url], check=True)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    ok = "sha256:" + h.hexdigest() == digest and os.path.getsize(path) == size
    print(json.dumps({"repo": repo, "tag": tag, "file": name, "bytes": os.path.getsize(path), "digest": digest, "sha256_ok": ok}), flush=True)
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
