#!/usr/bin/env python3
"""PreToolUse Hook: 危険な操作を実行前に止める。

標準ライブラリだけで動く（Hook は uv の環境の外で動くため）。
止めるもの（CLAUDE.md「してはいけないこと」と設計書「ハーネスの設定」に対応）:

- rm -rf
- git push --force / -f / --force-with-lease / +refspec
- git reset --hard
- curl・wget の結果をシェルに渡す操作
- 環境変数ファイル（.env 系）の読み取り・編集（Bash 経由も含む）

これは「事故を防ぐ安全網」で、意図的な回避までは防ぎきれない。
同じ内容を .claude/settings.json の permissions.deny でも二重に止めている。

既知の制限:
- クォートされた文字列は 1 語として扱うので、メッセージ中の文字列は誤検知しない。
  一方、シングルクォート内の `$(...)` やバッククォートも実行されるものとして検査する（安全側）。
- heredoc の本文は、bash や python などに渡されるときだけ検査し、cat などに渡すときは検査しない。
- `.*` のような広いグロブは、環境変数ファイルに一致しうるので止める。

使い方: 標準入力に Claude Code の Hook 入力（JSON）を受け取る。
止めるときは理由を標準エラーに出して終了コード 2、通すときは 0。
"""

from __future__ import annotations

import fnmatch
import json
import re
import shlex
import sys
from pathlib import PurePath

SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "eval", "source", "."}
INTERPRETERS = SHELLS | {"python", "python3", "perl", "ruby", "node"}
SCRIPT_RUNNERS = {"python", "python3", "perl", "ruby", "node"}
FETCHERS = {"curl", "wget"}
# 先頭に付いて、後ろのコマンドを実行するもの。オプションを飛ばして次の語を見る
PREFIXES = {"sudo", "command", "env", "exec", "nohup", "nice"}
PREFIX_OPTIONS_WITH_VALUE = {"-u", "-g", "-n", "-C", "-h", "-p", "-U", "-s", "-t"}
# 制御構文のキーワード。直後にコマンドが続く
KEYWORDS = {"do", "then", "else", "elif", "{", "}", "!", "if", "while", "until", "time"}
WRAPPERS = {"xargs", "find", "timeout", "watch"}
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
SEPARATOR_CHARS = set(";&|()\n")
FILE_TOOLS = {"Read", "Edit", "MultiEdit", "Write", "NotebookEdit", "Grep"}
PATH_KEYS = ("file_path", "notebook_path", "path", "glob")
MAX_DEPTH = 4

ENV_FILE = re.compile(r"^\.env(\*|\.[^/]*)?$")
ENV_NAMES = (".env", ".env.local", ".env.production", ".env.development", ".env.test")
ENV_SAMPLE_SUFFIXES = (".example", ".sample", ".template")
ENV_MENTION = re.compile(r"(?<![\w])\.env(?:\.[\w.-]+)?(?![\w])", re.IGNORECASE)
FETCH_SUBSTITUTION = re.compile(r"(\$\(|`|<\()\s*(curl|wget)\b")
SHELL_PROCESS_SUBSTITUTION = re.compile(
    r"(^|[\s;&|(])(sh|bash|zsh|dash|ksh|source|\.)\s+<\(\s*(curl|wget)\b"
)
SUBSTITUTION = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
HEREDOC = re.compile(r"(?<!<)<<-?\s*(?:'([^']+)'|\"([^\"]+)\"|\\?(\w+))")
EXECUTES_STDIN = re.compile(
    r"(?:^|[\s;&|(])(?:sh|bash|zsh|dash|ksh|python3?|perl|ruby|node)(?:\s+-\S+)*\s*$"
)

ASK_HUMAN = "必要なら人に相談してください。"
REASON_RM = f"rm -rf は禁止です。消す対象を 1 つずつ指定してください。{ASK_HUMAN}"
REASON_FORCE_PUSH = "force push は禁止です。履歴の書き換えが必要なら、人に相談してください。"
REASON_RESET = (
    "git reset --hard は禁止です。変更を戻すときは git restore か git revert を使ってください。"
    f"{ASK_HUMAN}"
)
REASON_FETCH = (
    "curl・wget の結果をシェルに渡す操作は禁止です。"
    f"ファイルに保存して中身を読んでから実行してください。{ASK_HUMAN}"
)
REASON_ENV = f".env は読み書きしません。キーは環境変数かシークレットで渡してください。{ASK_HUMAN}"
REASON_DEEP = f"コマンドの入れ子が深すぎるため、安全側で止めました。{ASK_HUMAN}"


def _is_sample(name: str) -> bool:
    return name.endswith(ENV_SAMPLE_SUFFIXES)


def _is_env_path(path: str) -> bool:
    """環境変数ファイル、または一致しうるグロブ（大文字小文字は区別しない）。"""
    name = PurePath(path.lower()).name
    if _is_sample(name):
        return False
    if ENV_FILE.match(name):
        return True
    has_glob = any(ch in name for ch in "*?[")
    # シェルのグロブは、パターンが . で始まるときだけ隠しファイルに一致する
    return (
        has_glob and name.startswith(".") and any(fnmatch.fnmatchcase(n, name) for n in ENV_NAMES)
    )


def _mentions_env(text: str) -> bool:
    """python -c "open('.env')" のように、文字列の中で環境変数ファイルを指しているか。"""
    return any(not _is_sample(m.group(0).lower()) for m in ENV_MENTION.finditer(text))


def _strip_heredocs(command: str) -> tuple[str, list[str]]:
    """heredoc の本文を取り除く。bash などに渡される本文は、別に返して検査させる。"""
    kept: list[str] = []
    executed: list[str] = []
    pending: list[tuple[str, bool, list[str]]] = []
    for line in command.split("\n"):
        if pending:
            delimiter, runs, body = pending[0]
            if line.strip() == delimiter:
                if runs:
                    executed.append("\n".join(body))
                pending.pop(0)
                kept.append(line)
            else:
                body.append(line)
            continue
        kept.append(line)
        for match in HEREDOC.finditer(line):
            delimiter = next(g for g in match.groups() if g)
            runs = bool(EXECUTES_STDIN.search(line[: match.start()]))
            pending.append((delimiter, runs, []))
    return "\n".join(kept), executed


def _split(command: str) -> list[tuple[list[str], str]] | None:
    """コマンド文字列を (単語の並び, 後ろの区切り) に分ける。分解できなければ None。

    クォートの中身は 1 語として扱うので、コミットメッセージなどに
    危険なコマンドの文字列が入っていても誤検知しない。
    """
    lexer = shlex.shlex(command.replace("`", " ; "), posix=True, punctuation_chars=";&|()<>\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    result: list[tuple[list[str], str]] = []
    words: list[str] = []
    try:
        for token in lexer:
            if set(token) <= SEPARATOR_CHARS:
                if words:
                    result.append((words, token))
                words = []
            else:
                words.append(token)
    except ValueError:
        return None
    if words:
        result.append((words, ""))
    return result


def _command_name(words: list[str]) -> tuple[str, list[str]]:
    """先頭の VAR=値・制御構文のキーワード・sudo などを飛ばして、コマンド名と引数を返す。"""
    i = 0
    after_prefix = False
    while i < len(words):
        word = words[i]
        if word in PREFIXES:
            after_prefix = True
            i += 1
        elif word in KEYWORDS or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", word):
            i += 1
        elif after_prefix and word.startswith("-"):
            i += 2 if word in PREFIX_OPTIONS_WITH_VALUE else 1
        else:
            return PurePath(word).name, words[i + 1 :]
    return "", []


def _check_rm(args: list[str]) -> str | None:
    recursive = force = False
    for arg in args:
        if arg == "--recursive":
            recursive = True
        elif arg == "--force":
            force = True
        elif arg.startswith("-") and not arg.startswith("--"):
            recursive = recursive or "r" in arg or "R" in arg
            force = force or "f" in arg
    return REASON_RM if recursive and force else None


def _git_subcommand(args: list[str]) -> tuple[str, list[str]]:
    i = 0
    while i < len(args):
        if args[i] in GIT_OPTIONS_WITH_VALUE:
            i += 2
        elif args[i].startswith("-"):
            i += 1
        else:
            return args[i], args[i + 1 :]
    return "", []


def _is_force_option(arg: str) -> bool:
    if arg.startswith("--"):
        return arg.startswith("--force")
    if arg.startswith("-"):
        return "f" in arg
    return arg.startswith("+")


def _check_git(args: list[str]) -> str | None:
    sub, rest = _git_subcommand(args)
    if sub == "push" and any(_is_force_option(arg) for arg in rest):
        return REASON_FORCE_PUSH
    if sub == "reset" and "--hard" in rest:
        return REASON_RESET
    return None


def _check_shell_args(args: list[str], depth: int) -> str | None:
    for arg in args:
        if FETCH_SUBSTITUTION.search(arg):
            return REASON_FETCH
    for i, arg in enumerate(args):
        is_c_option = arg.startswith("-") and not arg.startswith("--") and "c" in arg
        if is_c_option and i + 1 < len(args):
            return check_command(args[i + 1], depth + 1)
    return None


def _check_words(words: list[str], depth: int) -> str | None:
    name, args = _command_name(words)
    if name == "rm":
        return _check_rm(args)
    if name == "git":
        return _check_git(args)
    if name in SHELLS:
        return _check_shell_args(args, depth)
    if name in WRAPPERS:
        for i, arg in enumerate(args):
            if PurePath(arg).name in {"rm", "git"} | SHELLS:
                return _check_words(args[i:], depth)
    return None


def _check_segment(
    words: list[str], operator: str, following: list[str] | None, depth: int
) -> str | None:
    reason = _check_words(words, depth)
    if reason:
        return reason
    name, args = _command_name(words)
    if any(_is_env_path(arg) for arg in args):
        return REASON_ENV
    if name in SCRIPT_RUNNERS and any(_mentions_env(arg) for arg in args):
        return REASON_ENV
    next_name = _command_name(following)[0] if following else ""
    is_pipe = "|" in operator and "||" not in operator
    if name in FETCHERS and is_pipe and next_name in INTERPRETERS:
        return REASON_FETCH  # curl ... | sh
    if name in SHELLS and words[-1].endswith("$") and operator == "(" and next_name in FETCHERS:
        return REASON_FETCH  # eval $(curl ...)
    return None


def check_command(command: str, depth: int = 0) -> str | None:
    if depth > MAX_DEPTH:
        return REASON_DEEP
    stripped, executed_bodies = _strip_heredocs(command)
    for body in executed_bodies:
        reason = check_command(body, depth + 1)
        if reason:
            return reason
    if SHELL_PROCESS_SUBSTITUTION.search(stripped):
        return REASON_FETCH
    for match in SUBSTITUTION.finditer(stripped):
        reason = check_command(match.group(1) or match.group(2) or "", depth + 1)
        if reason:
            return reason
    segments = _split(stripped)
    if segments is None:
        # クォートが閉じていないなど、分解できないときは空白で区切って安全側に判定する
        segments = [(stripped.split(), "")]
    for index, (words, operator) in enumerate(segments):
        following = segments[index + 1][0] if index + 1 < len(segments) else None
        reason = _check_segment(words, operator, following, depth)
        if reason:
            return reason
    return None


def check(payload: dict[str, object]) -> str | None:
    """止めるべきなら理由（日本語）を、通してよいなら None を返す。"""
    tool_name = payload.get("tool_name")
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    if tool_name == "Bash":
        command = tool_input.get("command")
        return check_command(command) if isinstance(command, str) else None
    if tool_name in FILE_TOOLS:
        for key in PATH_KEYS:
            value = tool_input.get(key)
            if isinstance(value, str) and _is_env_path(value):
                return REASON_ENV
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            raise ValueError
    except ValueError:
        print("Hook の入力を読めなかったため、安全側で止めました。", file=sys.stderr)
        return 2
    reason = check(payload)
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
