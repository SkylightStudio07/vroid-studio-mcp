"""Generate one image with agy's image-generator subagent and copy it into --out."""
import argparse, json, pathlib, shutil, subprocess, sys, time

SETTINGS = {"permissions": {"allow": ["command(*)", "read_file(*)"]}}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--prompt-file", required=True)
    p.add_argument("--ref", action="append", default=[], help="reference image (repeatable)")
    p.add_argument("--aspect", default="1:1")
    p.add_argument("--name", required=True, help="output file stem")
    p.add_argument("--out", required=True)
    p.add_argument("--timeout", type=int, default=900)
    a = p.parse_args()

    agy = shutil.which("agy")
    if not agy:
        sys.exit("agy not found on PATH")
    out = pathlib.Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    refs = [str(pathlib.Path(r).resolve()) for r in a.ref]
    for r in refs:
        if not pathlib.Path(r).is_file():
            sys.exit(f"reference not found: {r}")
    prompt = pathlib.Path(a.prompt_file).read_text(encoding="utf-8").strip()
    before = {f.name for f in out.iterdir()}
    task = (
        "Invoke the image-generator subagent exactly once to generate ONE image.\n"
        f"AspectRatio: {a.aspect}\nImageName: {a.name}\n"
        f"ImagePaths (pass all as references): {json.dumps(refs)}\n"
        "Prompt (pass verbatim):\n<<<\n" + prompt + "\n>>>\n"
        f"When it finishes, copy the generated image file into {out} keeping its extension, "
        f"named {a.name}.<ext>. Then print only the copied file's full path. "
        "If generation fails, print the exact error and stop. Do not retry, do not generate "
        "anything else, do not edit any other file."
    )
    started = time.time()
    r = subprocess.run(
        [agy, "-p", task, "--mode", "accept-edits", "--settings", json.dumps(SETTINGS),
         "--print-timeout", f"{a.timeout}s"],
        cwd=out, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=a.timeout + 60)
    (out / f"{a.name}.agy.log").write_text(r.stdout + "\n--- stderr ---\n" + r.stderr, encoding="utf-8")
    new = sorted(f for f in out.iterdir()
                 if f.name not in before and f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))
    print(json.dumps({"ok": bool(new), "files": [str(f) for f in new], "exit": r.returncode,
                      "seconds": round(time.time() - started, 1),
                      "tail": r.stdout.strip()[-600:]}, ensure_ascii=False, indent=1))
    sys.exit(0 if new else 1)


if __name__ == "__main__":
    main()
