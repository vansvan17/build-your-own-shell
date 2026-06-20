import sys


def main():
    while True:
        sys.stdout.write("$ ")
        sys.stdout.flush()
        try:
            command = input()
        except EOFError:
            break
        sys.stdout.write(f"{command}: command not found\n")


if __name__ == "__main__":
    main()
