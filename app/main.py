import os
import shlex
import subprocess
import sys

BUILTINS = {"exit", "echo", "type", "pwd", "cd", "jobs"}

JOBS = []
NEXT_JOB_ID = 1


def update_jobs():
    for job in JOBS:
        if job["state"] != "Running":
            continue
        alive = []
        for pid in job["pids"]:
            try:
                done, _ = os.waitpid(pid, os.WNOHANG)
            except ChildProcessError:
                done = pid
            if done == 0:
                alive.append(pid)
        job["pids"] = alive
        if not alive:
            job["state"] = "Done"


def reap_jobs():
    """Checks for Done jobs, prints them to stdout, and removes them."""
    update_jobs()
    to_remove = []
    for index, job in enumerate(JOBS):
        if job["state"] == "Done":
            if index == len(JOBS) - 1:
                marker = "+"
            elif index == len(JOBS) - 2:
                marker = "-"
            else:
                marker = " "
            
            # Print directly to stdout before the prompt appears
            sys.stdout.write(f"[{job['id']}]{marker}  Done                    {job['cmd']}\n")
            to_remove.append(job)
    
    for job in to_remove:
        JOBS.remove(job)


def jobs_text():
    """Formats all jobs (Running and recently Done) for the `jobs` command."""
    update_jobs()
    lines = []
    for index, job in enumerate(JOBS):
        if index == len(JOBS) - 1:
            marker = "+"
        elif index == len(JOBS) - 2:
            marker = "-"
        else:
            marker = " "
            
        status = job["state"]
        if status == "Running":
            suffix = f"{job['cmd']} &"
            spacing = " " * 17  # 7 chars + 17 = 24
        else:
            suffix = job["cmd"]
            spacing = " " * 20  # 4 chars + 20 = 24
            
        lines.append(f"[{job['id']}]{marker}  {status}{spacing}{suffix}\n")
        
    JOBS[:] = [job for job in JOBS if job["state"] == "Running"]
    return "".join(lines)


def find_executable(name):
    if "/" in name:
        return name if os.path.isfile(name) and os.access(name, os.X_OK) else None
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        if not directory:
            continue
        candidate = os.path.join(directory, name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def parse_redirections(parts):
    args = []
    stdout_target = None
    stdout_append = False
    stderr_target = None
    stderr_append = False
    i = 0
    while i < len(parts):
        token = parts[i]
        if token in (">", "1>"):
            stdout_target = parts[i + 1]
            stdout_append = False
            i += 2
        elif token in (">>", "1>>"):
            stdout_target = parts[i + 1]
            stdout_append = True
            i += 2
        elif token == "2>":
            stderr_target = parts[i + 1]
            stderr_append = False
            i += 2
        elif token == "2>>":
            stderr_target = parts[i + 1]
            stderr_append = True
            i += 2
        else:
            args.append(token)
            i += 1
    return args, stdout_target, stdout_append, stderr_target, stderr_append


def split_pipeline(parts):
    stages = []
    current = []
    for token in parts:
        if token == "|":
            stages.append(current)
            current = []
        else:
            current.append(token)
    stages.append(current)
    return stages


def builtin_to_text(command, cmd_args):
    if command == "echo":
        return " ".join(cmd_args) + "\n"
    if command == "pwd":
        return os.getcwd() + "\n"
    if command == "type":
        name = cmd_args[0] if cmd_args else ""
        if name in BUILTINS:
            return f"{name} is a shell builtin\n"
        path = find_executable(name)
        if path:
            return f"{name} is {path}\n"
        return f"{name}: not found\n"
    return ""


def apply_redirections(stdout_target, stdout_append, stderr_target, stderr_append):
    if stdout_target is not None:
        flags = os.O_WRONLY | os.O_CREAT | (os.O_APPEND if stdout_append else os.O_TRUNC)
        fd = os.open(stdout_target, flags, 0o644)
        os.dup2(fd, 1)
        os.close(fd)
    if stderr_target is not None:
        flags = os.O_WRONLY | os.O_CREAT | (os.O_APPEND if stderr_append else os.O_TRUNC)
        fd = os.open(stderr_target, flags, 0o644)
        os.dup2(fd, 2)
        os.close(fd)


def run_pipeline(stages, background):
    n = len(stages)
    pipes = [os.pipe() for _ in range(n - 1)]
    pids = []
    for idx, stage in enumerate(stages):
        args, so, soa, se, sea = parse_redirections(stage)
        if not args:
            continue
        pid = os.fork()
        if pid == 0:
            if idx > 0:
                os.dup2(pipes[idx - 1][0], 0)
            if idx < n - 1:
                os.dup2(pipes[idx][1], 1)
            for r, w in pipes:
                os.close(r)
                os.close(w)
            apply_redirections(so, soa, se, sea)
            command = args[0]
            cmd_args = args[1:]
            if command in BUILTINS:
                text = builtin_to_text(command, cmd_args)
                if text:
                    os.write(1, text.encode())
                os._exit(0)
            path = find_executable(command)
            if path is None:
                os.write(2, f"{command}: command not found\n".encode())
                os._exit(127)
            try:
                os.execv(path, [command, *cmd_args])
            except Exception:
                os._exit(127)
        else:
            pids.append(pid)
    for r, w in pipes:
        os.close(r)
        os.close(w)
    if background:
        return pids
    for pid in pids:
        os.waitpid(pid, 0)
    return pids


def run_single(parts):
    args, stdout_target, stdout_append, stderr_target, stderr_append = parse_redirections(parts)
    if not args:
        return
    command = args[0]
    cmd_args = args[1:]

    out = sys.stdout
    err = sys.stderr
    opened = []
    if stdout_target is not None:
        out = open(stdout_target, "a" if stdout_append else "w")
        opened.append(out)
    if stderr_target is not None:
        err = open(stderr_target, "a" if stderr_append else "w")
        opened.append(err)

    try:
        if command == "exit":
            code = int(cmd_args[0]) if cmd_args else 0
            sys.exit(code)
        elif command == "echo":
            out.write(" ".join(cmd_args) + "\n")
        elif command == "pwd":
            out.write(os.getcwd() + "\n")
        elif command == "cd":
            target = cmd_args[0] if cmd_args else os.environ.get("HOME", "")
            if target == "~":
                target = os.environ.get("HOME", "")
            elif target.startswith("~/"):
                target = os.path.join(os.environ.get("HOME", ""), target[2:])
            try:
                os.chdir(target)
            except (FileNotFoundError, NotADirectoryError):
                err.write(f"cd: {cmd_args[0]}: No such file or directory\n")
        elif command == "type":
            out.write(builtin_to_text("type", cmd_args))
        elif command == "jobs":
            out.write(jobs_text())
        else:
            path = find_executable(command)
            if path:
                subprocess.run([command, *cmd_args], stdout=out, stderr=err)
            else:
                err.write(f"{command}: command not found\n")
    finally:
        for f in opened:
            f.close()


def main():
    global NEXT_JOB_ID
    while True:
        reap_jobs()
        sys.stdout.write("$ ")
        sys.stdout.flush()
        try:
            line = input()
        except EOFError:
            break

        if not line.strip():
            continue

        parts = shlex.split(line)

        background = False
        if parts and parts[-1] == "&":
            background = True
            parts = parts[:-1]

        if not parts:
            continue

        stages = split_pipeline(parts)

        if len(stages) == 1 and not background:
            run_single(stages[0])
        else:
            pids = run_pipeline(stages, background)
            if background and pids:
                cmd = " ".join(parts)
                
                if not JOBS:
                    next_id = 1
                else:
                    next_id = max(job["id"] for job in JOBS) + 1
                
                JOBS.append({"id": next_id, "pids": pids, "cmd": cmd, "state": "Running"})
                sys.stdout.write(f"[{next_id}] {pids[-1]}\n")
                sys.stdout.flush()


if __name__ == "__main__":
    main()
