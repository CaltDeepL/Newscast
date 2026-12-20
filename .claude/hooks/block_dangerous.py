#!/usr/bin/env python3
"""PreToolUse Hook: 危険な操作を実行前に止める。

標準ライブラリだけで動く（Hook は uv の環境の外で動くため）。
止めるもの（CLAUDE.md「してはいけないこと」と設計書「ハーネスの設定」に対応）:

- rm -rf
- git push --force / -f / --force-with-lease / +refspec
- git reset --hard
- curl・wget の結果をシェルに渡す操作
- .env の読み取り・編集（Bash 経由も含む）

使い方: 標準入力に Claude Code の Hook 入力（JSON）を受け取る。
止めるときは理由を標準エラーに出して終了コード 2、通すときは 0。
"""

from __future__ import annotations

import json
import re
import shlex
import sys
from pathlib import PurePath

SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "eval", "source", "."}
INTERPRETERS = SHELLS | {"python", "python3", "perl", "ruby", "node"}
FETCHERS = {"curl", "wget"}
PREFIXES = {"sudo", "command", "env", "exec", "time", "nohup", "nice"}
WRAPPERS = {"xargs", "find", "timeout", "watch"}
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
SEPARATOR_CHARS = set(";&|()\n")
FILE_TOOLS = {"Read", "Edit", "MultiEdit", "Write", "NotebookEdit", "Grep"}
PATH_KEYS = ("file_path", "notebook_path", "path")

ENV_FILE = re.compile(r"^\.env(\*|\.[^/]*)?$")
ENV_SAMPLE_SUFFIXES = (".example", ".sample", ".template")
FETCH_SUBSTITUTION = re.compile(r"(\$\(|`|<\()\s*(curl|wget)\b")
SHELL_PROCESS_SUBSTITUTION = re.compile(
    r"(^|[\s;&|(])(sh|bash|zsh|dash|ksh|source|\.)\s+<\(\s*(curl|wget)\b"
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


def _is_env_path(path: str) -> bool:
    name = PurePath(path).name
    return bool(ENV_FILE.match(name)) and not name.endswith(ENV_SAMPLE_SUFFIXES)


def _split(command: str) -> list[tuple[list[str], str]] | None:
    """コマンド文字列を (単語の並び, 後ろの区切り) に分ける。分解できなければ None。

    クォートの中身は 1 語として扱うので、コミットメッセージなどに
    危険なコマンドの文字列が入っていても誤検知しない。
    """
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()<>\n")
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
    """先頭の VAR=値 や sudo などを飛ばして、コマンド名とその引数を返す。"""
    for i, word in enumerate(words):
        if word in PREFIXES or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", word):
            continue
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
        if is_c_option and i + 1 < len(args) and depth < 3:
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


def check_command(command: str, depth: int = 0) -> str | None:
    if SHELL_PROCESS_SUBSTITUTION.search(command):
        return REASON_FETCH
    segments = _split(command)
    if segments is None:
        # クォートが閉じていないなど、分解できないときは空白で区切って安全側に判定する
        segments = [(command.split(), "")]
    for index, (words, operator) in enumerate(segments):
        reason = _check_words(words, depth)
        if reason:
            return reason
        name, args = _command_name(words)
        if any(_is_env_path(arg) for arg in args):
            return REASON_ENV
        is_pipe = "|" in operator and "||" not in operator
        if name in FETCHERS and is_pipe and index + 1 < len(segments):
            next_name, _ = _command_name(segments[index + 1][0])
            if next_name in INTERPRETERS:
                return REASON_FETCH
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
