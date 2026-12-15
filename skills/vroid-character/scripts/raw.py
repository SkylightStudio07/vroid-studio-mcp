"""Raw line protocol client (127.0.0.1:17890) for commands not exposed over MCP."""
import socket, json, sys
def raw(line, timeout=120):
    s = socket.create_connection(("127.0.0.1", 17890), timeout=timeout); s.sendall((line + "\n").encode("utf-8"))
    buf = b""
    while not buf.endswith(b"\n"):
        c = s.recv(65536)
        if not c: break
        buf += c
    s.close(); t = buf.decode("utf-8", "replace").strip()
    try: return json.loads(t)
    except Exception: return t
if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); print(json.dumps(raw(" ".join(sys.argv[1:])), ensure_ascii=False)[:6000])
