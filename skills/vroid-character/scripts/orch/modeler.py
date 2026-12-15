"""Run Astra (Codex) as modeler on the app's MCP. Sandbox stays on; approvals go to Codex's reviewer."""
import argparse, glob, os, pathlib, subprocess, sys
p = argparse.ArgumentParser(); p.add_argument("--brief", required=True); p.add_argument("--out", required=True)
p.add_argument("--model"); p.add_argument("--image", action="append", default=[]); p.add_argument("--timeout", type=int, default=3000); p.add_argument("--sandbox")
a = p.parse_args()
cx = sorted(glob.glob(os.path.join(os.environ["LOCALAPPDATA"], "OpenAI", "Codex", "bin", "*", "codex.exe")), key=os.path.getmtime)[-1]
root = pathlib.Path(__file__).resolve().parents[4]
out = pathlib.Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
cmd = [cx, "exec", "-C", str(root), "-c", 'mcp_servers.vroid.url="http://127.0.0.1:17891/mcp"', "--approve-for-me",
       "--color", "never", "-o", str(out / "modeler.md")]
for i in a.image: cmd += ["-i", str(pathlib.Path(i).resolve())]
if a.model: cmd += ["-m", a.model]
if a.sandbox: cmd += ["-s", a.sandbox]
cmd += ["-"]
r = subprocess.run(cmd, input=pathlib.Path(a.brief).read_text(encoding="utf-8"), capture_output=True, text=True,
                   encoding="utf-8", errors="replace", timeout=a.timeout)
(out / "modeler.log").write_text(r.stdout + "\n--- stderr ---\n" + r.stderr, encoding="utf-8")
print("exit", r.returncode, "report", out / "modeler.md", (out / "modeler.md").exists())
