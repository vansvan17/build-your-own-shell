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
        command = parts[0]
        args = parts[1:]

        if command == "exit":
            code = int(args[0]) if args else 0
            sys.exit(code)

        if command == "echo":
            sys.stdout.write(" ".join(args) + "\n")
            continue

        if command == "pwd":
            sys.stdout.write(os.getcwd() + "\n")
            continue

        if command == "cd":
            target = args[0] if args else os.environ.get("HOME", "")
            if target == "~":
                target = os.environ.get("HOME", "")
            elif target.startswith("~/"):
                target = os.path.join(os.environ.get("HOME", ""), target[2:])
            try:
                os.chdir(target)
            except (FileNotFoundError, NotADirectoryError):
                sys.stdout.write(f"cd: {args[0]}: No such file or directory\n")
            continue

        if command == "type":
            name = args[0] if args else ""
            if name in BUILTINS:
                sys.stdout.write(f"{name} is a shell builtin\n")
            else:
                path = find_executable(name)
                if path:
                    sys.stdout.write(f"{name} is {path}\n")
                else:
                    sys.stdout.write(f"{name}: not found\n")
            continue

        path = find_executable(command)
        if path:
            subprocess.run([command, *args])
        else:
            sys.stdout.write(f"{command}: command not found\n")


if __name__ == "__main__":
    main()
