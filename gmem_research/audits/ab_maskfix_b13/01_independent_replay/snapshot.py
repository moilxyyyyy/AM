import hashlib, json, os, subprocess, sys
ROOT = "/data/lxy/agent_memory"
TREES = ["gmem_research/runs/ab_maskfix_b13", "experiment_artifacts/ab_maskfix_b13", "gmem_research/src/gmem/ab_b13", "gmem_research/configs/ab", "gmem_research/prompts"]
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""): h.update(c)
    return h.hexdigest()
files = {}
for t in TREES:
    for d, _, names in os.walk(os.path.join(ROOT, t)):
        for n in names:
            p = os.path.join(d, n); s = os.stat(p)
            files[os.path.relpath(p, ROOT)] = [sha(p), s.st_size, s.st_mtime_ns]
git = lambda *a: subprocess.check_output(["git", "-C", ROOT, "--no-optional-locks", *a], text=True)
json.dump({"files": files, "head": git("rev-parse", "HEAD").strip(), "status": git("status", "--porcelain=v1", "-uall")}, open(sys.argv[1], "w"))
print("files", len(files), "head", git("rev-parse", "HEAD").strip())
