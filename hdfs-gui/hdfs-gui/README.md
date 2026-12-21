# HDFS Console

A small web GUI for HDFS. Browse folders, upload files (drag and drop), merge files while uploading,
run common `hdfs dfs` commands from a form, and start/stop HDFS and YARN.

- Frontend: HTML, CSS, JavaScript (`index.html`)
- Backend: Python 3.7+ with Flask (`client.py`), which runs the real `hdfs` commands using `subprocess`

## Run (inside the machine where Hadoop is installed)

```
pip install flask
python3 client.py
```

Open `http://127.0.0.1:5000` (or `http://VM-IP:5000` from another machine).

If your Hadoop is not in `/usr/local/hadoop`, set `HADOOP_HOME` first, for example:

```
export HADOOP_HOME=/path/to/hadoop
```

## Features

- Folder browser with upload, download, rename/move, delete, new folder
- Drag and drop files from the computer to upload, or between folders to move
- "Merge into one file" option when uploading several files
- Command panel: ls, mkdir, cat, tail, du, cp, mv, rm, chmod, setrep, put, get, getmerge, appendToFile, dfsadmin report, safemode, fsck
- Services: start/stop HDFS and YARN, jps

## Notes

For lab use only. There is no login, so do not expose it on a public network.
