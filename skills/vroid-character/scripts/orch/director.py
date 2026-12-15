"""Run Neon (agy) as art director: reads the reference and the round's captures, writes a critique file."""
import argparse, json, pathlib, shutil, subprocess
p = argparse.ArgumentParser(); p.add_argument("--brief", required=True); p.add_argument("--out", required=True)
p.add_argument("--timeout", type=int, default=900); a = p.parse_args()
out = pathlib.Path(a.out).resolve(); target = out / "director.md"
task = pathlib.Path(a.brief).read_text(encoding="utf-8") + f"\n\nWrite your critique to this file and nothing else: {target}\nDo not generate images, do not run commands, do not edit any other file."
r = subprocess.run([shutil.which("agy"), "-p", task, "--mode", "accept-edits", "--settings",
                    json.dumps({"permissions": {"allow": ["read_file(*)"]}}), "--print-timeout", f"{a.timeout}s"],
                   cwd=out, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=a.timeout + 60)
(out / "director.log").write_text(r.stdout + "\n--- stderr ---\n" + r.stderr, encoding="utf-8")
print("exit", r.returncode, "critique", target.exists())
