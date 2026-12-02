"""List literal Host aliases declared in a user's OpenSSH config."""

import glob
import os
import re
import stat
import sys
from collections import deque
from fnmatch import fnmatchcase
from pathlib import Path


DIRECTIVE = re.compile(r"^\s*(Host|Include)(?:\s*=\s*|\s+)(.*)$", re.IGNORECASE)
LITERAL_HOST = re.compile(r"(?![!-])[^*?\s\x00-\x1f\x7f]+")
ENV_VAR = re.compile(r"\$\{([^}]*)\}")
MAX_INCLUDE_DEPTH = 16


def config_arguments(text):
    """Split OpenSSH arguments. Only a hash between arguments starts a comment."""
    words = []
    pos = 0
    while pos < len(text):
        if text[pos] in " \t":
            pos += 1
            continue
        if text[pos] == "#":
            break
        word = []
        quote = None
        while pos < len(text):
            char = text[pos]
            pos += 1
            if char == "\\" and pos < len(text):
                following = text[pos]
                if following in ("'", '"', "\\") or (quote is None and following == " "):
                    word.append(following)
                    pos += 1
                    continue
            if char == quote:
                quote = None
            elif quote is None and char in ("'", '"'):
                quote = char
            elif quote is None and char in " \t":
                break
            else:
                word.append(char)
        if quote is not None:
            return []
        words.append("".join(word))
    return words


def directives(path):
    with path.open(encoding="utf-8", errors="replace") as source:
        for line in source:
            match = DIRECTIVE.match(line)
            if match:
                yield match[1].lower(), config_arguments(match[2])


def literal_hosts(patterns):
    # OpenSSH wildcards are * and ?. Brackets are literal even in an exclusion.
    exclusions = [p[1:].replace("[", "[[]") for p in patterns if p.startswith("!")]
    for name in patterns:
        if LITERAL_HOST.fullmatch(name) and not any(fnmatchcase(name, p) for p in exclusions):
            yield name


def included_files(ssh_dir, patterns):
    for pattern in patterns:
        try:
            expanded = ENV_VAR.sub(lambda match: os.environ[match[1]], pattern)
        except KeyError:
            continue
        # Nested user Includes are also relative to ~/.ssh.
        path = ssh_dir / os.path.expanduser(expanded)
        for filename in glob.iglob(str(path)):
            yield Path(filename)


def configured_hosts(config):
    aliases = set()
    visited = set()
    pending = deque([(config, 0)])
    while pending:
        path, depth = pending.popleft()
        try:
            info = path.stat()
            identity = (info.st_dev, info.st_ino)
            if identity in visited or not stat.S_ISREG(info.st_mode):
                continue
            visited.add(identity)
            for keyword, arguments in directives(path):
                if keyword == "host":
                    aliases.update(literal_hosts(arguments))
                elif depth < MAX_INCLUDE_DEPTH:
                    for child in included_files(config.parent, arguments):
                        pending.append((child, depth + 1))
        except OSError:
            continue

    return sorted(aliases, key=lambda name: (name.casefold(), name))


if __name__ == "__main__":
    print("\n".join(configured_hosts(Path(sys.argv[1]))))
