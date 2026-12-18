"""Who a run is for. Every per-user path (memory, sessions, runs) is built from a Principal,
so isolation between users is a property of the paths, not of the prompts.

Single-user projects never notice: the default principal is default/default.
"""
from __future__ import annotations

import glob
import re
from dataclasses import dataclass
from pathlib import Path

SLUG = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
RUN_DIR = re.compile(r"(run|chat|dream)-\d{8}-\d{6}-[0-9a-f]{4}")  # a run folder, never a principal
_PLACEHOLDER = re.compile(r"\{(org|user)\}")


@dataclass(frozen=True, order=True)
class Principal:
    org: str = "default"
    user: str = "default"

    def __post_init__(self) -> None:
        for name, value in (("org", self.org), ("user", self.user)):
            if not isinstance(value, str) or not SLUG.fullmatch(value):
                raise ValueError(f"Invalid {name} id {value!r}: use 1-64 chars of a-z, 0-9, '_' or '-'.")

    def __str__(self) -> str:
        return f"{self.org}/{self.user}"


def scoped(template: str, principal: Principal) -> Path:
    """Fill {org}/{user} in a configured path template."""
    return Path(template.format(org=principal.org, user=principal.user))


def for_principal(cfg, principal: Principal):
    """A copy of the config with every {org}/{user} path template filled in."""
    c = cfg.model_copy(deep=True)
    fill = lambda t: str(scoped(t, principal))  # noqa: E731
    c.memory.path = fill(c.memory.path)
    c.memory.shared_paths = [fill(p) for p in c.memory.shared_paths]
    c.paths.workspace, c.paths.output, c.paths.runs = fill(c.paths.workspace), fill(c.paths.output), fill(c.paths.runs)
    c.sessions.path = fill(c.sessions.path)
    return c


def discover_principals(template: str) -> list[Principal]:
    """Principals that have a directory matching the template (e.g. runs/{org}/{user})."""
    if not _PLACEHOLDER.search(template):
        return [Principal()]
    pattern = _PLACEHOLDER.sub("*", template)
    regex = re.compile("^" + "".join(
        f"(?P<{m.group(1)}>[^/]+)" if (m := _PLACEHOLDER.fullmatch(part)) else re.escape(part)
        for part in re.split(r"(\{org\}|\{user\})", template)
    ) + "$")
    found = set()
    for path in glob.glob(pattern):
        m = regex.match(path)
        if not m or not Path(path).is_dir() or any(RUN_DIR.fullmatch(v) for v in m.groupdict().values()):
            continue
        try:
            found.add(Principal(org=m.groupdict().get("org", "default"), user=m.groupdict().get("user", "default")))
        except ValueError:
            continue
    return sorted(found)
