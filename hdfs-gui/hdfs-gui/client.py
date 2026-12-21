#!/usr/bin/env python3
"""HDFS web console - backend.
Run:  pip install flask   then   python3 client.py   then open http://127.0.0.1:5000
"""
import os
import shutil
import subprocess
import tempfile

from flask import Flask, Response, jsonify, request, send_from_directory
from werkzeug.utils import secure_filename

# ---- edit these if your paths are different -------------------------------
HDFS = "hdfs"                                   # hdfs binary (must be in PATH)
HADOOP_HOME = os.environ.get("HADOOP_HOME", "/usr/local/hadoop")
SBIN = os.path.join(HADOOP_HOME, "sbin")        # where start-dfs.sh lives
# ---------------------------------------------------------------------------

HERE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)


def run(argv, timeout=120):
    """Run a command WITHOUT a shell (safe from injection) and return a dict."""
    shown = " ".join(argv)
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return {"ok": p.returncode == 0, "code": p.returncode,
                "out": p.stdout, "err": p.stderr, "cmd": shown}
    except FileNotFoundError:
        return {"ok": False, "code": 127, "out": "", "cmd": shown,
                "err": f"command not found: {argv[0]} (check HDFS / SBIN at the top of client.py)"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "code": -1, "out": "", "cmd": shown,
                "err": f"timed out after {timeout}s"}


def P(name, label, placeholder="", options=None):
    return {"name": name, "label": label, "placeholder": placeholder, "options": options}


def dfs(*args):
    return [HDFS, "dfs", *args]


def sbin(script):
    return os.path.join(SBIN, script)


COMMANDS = [
    # id, group, label, params, builder(a) -> argv, timeout
    ("ls", "Files", "List a folder", [P("path", "HDFS path", "/user")],
     lambda a: dfs("-ls", a["path"]), 60),
    ("mkdir", "Files", "Create folder", [P("path", "New folder path", "/user/data/new")],
     lambda a: dfs("-mkdir", "-p", a["path"]), 60),
    ("cat", "Files", "Show file content", [P("path", "HDFS file", "/user/data/file.txt")],
     lambda a: dfs("-cat", a["path"]), 60),
    ("tail", "Files", "Show end of file", [P("path", "HDFS file", "/user/data/file.txt")],
     lambda a: dfs("-tail", a["path"]), 60),
    ("du", "Files", "Disk usage", [P("path", "HDFS path", "/user")],
     lambda a: dfs("-du", "-s", "-h", a["path"]), 60),
    ("cp", "Files", "Copy", [P("src", "From", "/a/file"), P("dst", "To", "/b/")],
     lambda a: dfs("-cp", a["src"], a["dst"]), 120),
    ("mv", "Files", "Move / rename", [P("src", "From", "/a/file"), P("dst", "To", "/b/file")],
     lambda a: dfs("-mv", a["src"], a["dst"]), 60),
    ("rm", "Files", "Delete", [P("path", "Path to delete", "/user/data/old")],
     lambda a: dfs("-rm", "-r", a["path"]), 60),
    ("chmod", "Files", "Change permissions",
     [P("mode", "Mode", "755"), P("path", "HDFS path", "/user/data")],
     lambda a: dfs("-chmod", "-R", a["mode"], a["path"]), 60),
    ("setrep", "Files", "Set replication",
     [P("n", "Replicas", "2"), P("path", "HDFS path", "/user/data/file")],
     lambda a: dfs("-setrep", "-w", a["n"], a["path"]), 180),

    ("put", "Transfer", "Upload from this machine",
     [P("src", "Local path", "/home/user/file.csv"), P("dst", "HDFS folder", "/user/data")],
     lambda a: dfs("-put", a["src"], a["dst"]), 600),
    ("get", "Transfer", "Download to this machine",
     [P("src", "HDFS path", "/user/data/file.csv"), P("dst", "Local folder", "/tmp")],
     lambda a: dfs("-get", a["src"], a["dst"]), 600),
    ("getmerge", "Transfer", "Merge HDFS folder into one local file",
     [P("src", "HDFS folder", "/output-MR"), P("dst", "Local file", "/tmp/merged.txt")],
     lambda a: dfs("-getmerge", a["src"], a["dst"]), 600),
    ("append", "Transfer", "Append local file to HDFS file",
     [P("src", "Local file", "/tmp/more.txt"), P("dst", "HDFS file", "/user/data/all.txt")],
     lambda a: dfs("-appendToFile", a["src"], a["dst"]), 300),

    ("report", "Cluster", "Cluster report", [],
     lambda a: [HDFS, "dfsadmin", "-report"], 60),
    ("safemode", "Cluster", "Safe mode",
     [P("action", "Action", options=["get", "enter", "leave"])],
     lambda a: [HDFS, "dfsadmin", "-safemode", a["action"]], 60),
    ("fsck", "Cluster", "Check file system health", [P("path", "HDFS path", "/")],
     lambda a: [HDFS, "fsck", a["path"]], 180),

    ("start-dfs", "Services", "Start HDFS", [], lambda a: [sbin("start-dfs.sh")], 180),
    ("stop-dfs", "Services", "Stop HDFS", [], lambda a: [sbin("stop-dfs.sh")], 180),
    ("start-yarn", "Services", "Start YARN", [], lambda a: [sbin("start-yarn.sh")], 180),
    ("stop-yarn", "Services", "Stop YARN", [], lambda a: [sbin("stop-yarn.sh")], 180),
    ("jps", "Services", "Running Java processes (jps)", [], lambda a: ["jps"], 30),
]
BY_ID = {c[0]: c for c in COMMANDS}


@app.route("/", methods=["GET"])
def index():
    return send_from_directory(HERE, "index.html")


@app.route("/api/commands", methods=["GET"])
def commands():
    return jsonify([{"id": c[0], "group": c[1], "label": c[2], "params": c[3]} for c in COMMANDS])


@app.route("/api/run", methods=["POST"])
def run_command():
    data = request.get_json(force=True)
    spec = BY_ID.get(data.get("id"))
    if not spec:
        return jsonify({"ok": False, "err": "unknown command", "out": "", "cmd": ""}), 400
    params = {p["name"]: str(data.get("params", {}).get(p["name"], "")).strip() for p in spec[3]}
    missing = [p["label"] for p in spec[3] if not params[p["name"]]]
    if missing:
        return jsonify({"ok": False, "err": "Missing: " + ", ".join(missing), "out": "", "cmd": ""})
    return jsonify(run(spec[4](params), spec[5]))


@app.route("/api/ls", methods=["GET"])
def ls():
    path = request.args.get("path", "/")
    r = run(dfs("-ls", path), 60)
    if not r["ok"]:
        return jsonify({"ok": False, "err": r["err"].strip() or "ls failed"})
    items = []
    for line in r["out"].splitlines():
        parts = line.split(None, 7)
        if len(parts) < 8 or not parts[0][0] in "-d":
            continue  # skips the "Found N items" line
        perms, repl, owner, group, size, date, time_, full = parts
        items.append({"name": full.rsplit("/", 1)[-1], "path": full, "dir": perms[0] == "d",
                      "perms": perms, "owner": owner, "group": group,
                      "size": int(size), "modified": f"{date} {time_}"})
    items.sort(key=lambda i: (not i["dir"], i["name"].lower()))
    return jsonify({"ok": True, "items": items})


@app.route("/api/upload", methods=["POST"])
def upload():
    """Browser files -> temp folder -> hdfs dfs -put. Optionally merge into one file."""
    dest = request.form.get("dest", "/")
    merge = request.form.get("merge") == "1"
    files = request.files.getlist("files")
    if not files:
        return jsonify({"ok": False, "err": "no files received", "out": "", "cmd": ""})
    tmp = tempfile.mkdtemp(prefix="hdfsgui_")
    try:
        paths = []
        for f in files:
            p = os.path.join(tmp, secure_filename(f.filename) or "unnamed")
            f.save(p)
            paths.append(p)
        if merge:
            name = secure_filename(request.form.get("mergename", "")) or "merged.txt"
            target = os.path.join(tmp, "__merged__" + name)
            with open(target, "wb") as out:
                for p in paths:
                    with open(p, "rb") as src:
                        shutil.copyfileobj(src, out)
                    out.write(b"\n")
            r = run(dfs("-put", target, dest.rstrip("/") + "/" + name), 900)
            r["out"] = f"merged {len(paths)} files into {name}\n" + r["out"]
            return jsonify(r)
        r = run(dfs("-put", *paths, dest), 900)
        r["out"] = f"uploaded {len(paths)} file(s) to {dest}\n" + r["out"]
        return jsonify(r)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@app.route("/api/download", methods=["GET"])
def download():
    path = request.args.get("path", "")
    p = subprocess.Popen(dfs("-cat", path), stdout=subprocess.PIPE)

    def stream():
        try:
            chunk = p.stdout.read(1 << 16)
            while chunk:
                yield chunk
                chunk = p.stdout.read(1 << 16)
        finally:
            p.stdout.close()
            p.wait()

    name = path.rsplit("/", 1)[-1] or "download"
    return Response(stream(), mimetype="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


if __name__ == "__main__":
    # 0.0.0.0 = reachable from Windows via the VM IP (http://VM-IP:5000).
    # Use  HOST=127.0.0.1 python3 client.py  to allow only this VM.
    app.run(host=os.environ.get("HOST", "0.0.0.0"), port=5000, debug=False)
