import os
import shlex
import subprocess
import sys

BUILTINS = {"exit", "echo", "type", "pwd", "cd"}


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


def main():
    while True:
        sys.stdout.write("$ ")
        sys.stdout.flush()
        try:
            line = input()
        except EOFError:
            break

        if not line.strip():
            continue

        parts = shlex.split(line)
        args, stdout_target, stdout_append, stderr_target, stderr_append = parse_redirections(parts)

        if not args:
            continue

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
                name = cmd_args[0] if cmd_args else ""
                if name in BUILTINS:
                    out.write(f"{name} is a shell builtin\n")
                else:
                    path = find_executable(name)
                    if path:
                        out.write(f"{name} is {path}\n")
                    else:
                        out.write(f"{name}: not found\n")

            else:
                path = find_executable(command)
                if path:
                    subprocess.run([command, *cmd_args], stdout=out, stderr=err)
                else:
                    err.write(f"{command}: command not found\n")
        finally:
            for f in opened:
                f.close()


if __name__ == "__main__":
    main()
