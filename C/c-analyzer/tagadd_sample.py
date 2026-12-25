#!/usr/bin/env python3
"""
# tagadd_sample

`c2md.py` が作ったマークダウンの `タグ` 列に、`TCP` / `UDP` のタグを追加する。
通信の種類は、同じフォルダの `.c` / `.h` を解析して判定する(コメントは見ない)。

## 使い方

| 順番 | コマンド | 内容 |
|---|---|---|
| 1 | `python c2md.py` | マークダウンを作る |
| 2 | `python tagadd_sample.py` | タグを追加する |
| 3 | `python build.py` | HTML にする |

## 判定の規則

| 対象 | 条件 | 追加するタグ |
|---|---|---|
| 関数 | 関数名に `tcp` / `udp` を含む | 含むもの |
| 関数 | `RULES` の識別子を使っている | 対応するもの |
| 関数 | 呼び出しの引数に `"tcp"` / `"udp"` がある | 対応するもの |
| 関数 | タグの付いた関数を呼んでいる | 呼び先のタグ(`"tcp"` と `"udp"` の両方を扱う関数からは引き継がない) |
| 構造体など | 名前・メンバに `tcp` / `udp` / `RULES` の識別子を含む | 対応するもの |
| 任意 | `MANUAL_TAGS` に名前がある | 指定したもの |

手で書いたタグは残す。何回実行しても同じタグは重複しない。
"""
import html
import re
from pathlib import Path

from c2md import C2MD

# ## タグごとの目印になる識別子
#
# | タグ | 目印 |
# |---|---|
# | `TCP` | ストリーム型の指定と、接続型の API |
# | `UDP` | データグラム型の指定と、宛先を指定する送受信の API |
RULES = {
    "TCP": {"SOCK_STREAM", "IPPROTO_TCP", "connect", "listen", "accept", "send", "recv"},
    "UDP": {"SOCK_DGRAM", "IPPROTO_UDP", "sendto", "recvfrom"},
}

# ## 自動で判定できないものを手で指定する
#
# | キー | 値 | 理由 |
# |---|---|---|
# | `Player` | `UDP` | UDP の送信先アドレスを持つ構造体 |
MANUAL_TAGS = {"Player": {"UDP"}}


def words_tags(words):
    """
    ## 単語の集まりからタグを判定する

    | 引数 | 型 | 内容 |
    |---|---|---|
    | `words` | `Iterable[str]` | 名前や識別子 |

    | 戻り値の型 | 内容 |
    |---|---|
    | `set` | 該当するタグ |
    """
    words = list(words)
    return {tag for tag, marks in RULES.items()
            if any(w in marks or tag.lower() in w.lower() for w in words)}


def scan_body(node, info):
    """
    ## 関数の中の識別子・呼び出し・プロトコル名の文字列を集める

    | 引数 | 型 | 内容 |
    |---|---|---|
    | `node` | `Node` | 走査するノード |
    | `info` | `dict` | 結果の追加先 |

    | `info` のキー | 型 | 内容 |
    |---|---|---|
    | `ids` | `set` | 使っている識別子 |
    | `calls` | `set` | 呼んでいる関数名 |
    | `args` | `set` | 引数に書かれたプロトコル名(タグ名) |
    """
    if node.type == "identifier":
        info["ids"].add(node.text.decode("utf-8", "replace"))
    elif node.type == "call_expression":
        info["calls"].add(node.child_by_field_name("function").text.decode("utf-8", "replace"))
        for arg in node.child_by_field_name("arguments").named_children:
            value = arg.text.decode("utf-8", "replace").strip('"').upper()
            if arg.type == "string_literal" and value in RULES:
                info["args"].add(value)
    for child in node.named_children:
        scan_body(child, info)


def scan_functions(parser, node, found):
    """
    ## 構文木から関数の定義を探して、中身を集める

    | 引数 | 型 | 内容 |
    |---|---|---|
    | `parser` | `C2MD` | 解析済みのオブジェクト |
    | `node` | `Node` | 走査するノード |
    | `found` | `dict` | 関数名 → `info`(`scan_body` を参照) |
    """
    if node.type == "function_definition":
        func = parser.find_function(node.child_by_field_name("declarator"))
        if func:
            name = parser.text(func.child_by_field_name("declarator"))
            info = found.setdefault(name, {"ids": set(), "calls": set(), "args": set()})
            scan_body(node.child_by_field_name("body"), info)
        return
    for child in node.named_children:
        scan_functions(parser, child, found)


def function_tags(found):
    """
    ## 関数ごとのタグを決める(呼び出し元への引き継ぎを含む)

    | 引数 | 型 | 内容 |
    |---|---|---|
    | `found` | `dict` | 関数名 → `info` |

    | 戻り値の型 | 内容 |
    |---|---|
    | `dict` | 関数名 → タグの `set` |
    """
    tags = {}
    for name, info in found.items():
        own = words_tags([name]) | info["args"]
        own |= {tag for tag, marks in RULES.items() if marks & info["ids"]}
        tags[name] = own | MANUAL_TAGS.get(name, set())

    # 引数で通信の種類を切り替える関数(呼び出し元には引き継がない)
    generic = {name for name, info in found.items() if info["args"] >= set(RULES)}
    changed = True
    while changed:
        changed = False
        for name, info in found.items():
            for callee in info["calls"] - generic:
                new = tags.get(callee, set()) - tags[name]
                if new:
                    tags[name] |= new
                    changed = True
    return tags


def add_tags(md_path, funcs, types):
    """
    ## マークダウンの表の `タグ` 列を書き換える

    | 引数 | 型 | 内容 |
    |---|---|---|
    | `md_path` | `Path` | 書き換えるマークダウン |
    | `funcs` | `dict` | 関数名 → タグの `set` |
    | `types` | `dict` | 型の表示名 → タグの `set` |

    | 戻り値の型 | 内容 |
    |---|---|
    | `int` | タグの付いた行数 |
    """
    lines = md_path.read_bytes().decode("utf-8").splitlines(keepends=True)
    section, col, count = "", None, 0
    for i, line in enumerate(lines):
        body = line.rstrip("\r\n")
        if body.startswith("## "):
            section, col = body[3:].strip(), None
            continue
        if not body.startswith("|") or body.startswith("|---"):
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", body)[1:-1]]
        if cells[0] == "関数名/構造体名等":
            col = cells.index("タグ") if "タグ" in cells else None
            continue
        if col is None:
            continue
        source = funcs if section == "関数" else types
        old = [t.strip() for t in cells[col].split(",") if t.strip() not in ("", "-")]
        new = sorted(source.get(html.unescape(cells[0]), set()))
        merged = list(dict.fromkeys(old + new))
        cells[col] = ", ".join(merged)
        count += bool(merged)
        lines[i] = "| " + " | ".join(cells) + " |" + line[len(body):]
    md_path.write_bytes("".join(lines).encode("utf-8"))
    return count


def main():
    """
    ## このスクリプトのフォルダの全ソースを解析して、対応するマークダウンにタグを追加する

    関数の呼び出しは、ファイルをまたいで引き継ぐ。
    """
    here = Path(__file__).resolve().parent
    sources = sorted(p for p in here.iterdir() if p.is_file() and p.suffix.lower() in (".c", ".h"))
    stems = [p.stem.lower() for p in sources]
    parsed, found = [], {}
    for src in sources:
        parser = C2MD(src)
        tree = parser.PARSER.parse(parser.read_source(src))
        scan_functions(parser, tree.root_node, found)
        parsed.append((src, parser))

    funcs = function_tags(found)
    for src, parser in parsed:
        # 出力ファイル名の決まりは `c2md.py` の `main` と同じ
        suffix = f"_{src.suffix[1:].lower()}" if stems.count(src.stem.lower()) > 1 else ""
        md_path = src.with_name(f"{src.stem}{suffix}.md")
        if not md_path.exists():
            print(f"{md_path.name} がありません。先に c2md.py を実行してください")
            continue
        types = {}
        for name, _, _, members in parser.types:
            words = [name] + [w for member in members for w in re.findall(r"\w+", member[0])]
            types[name] = words_tags(words) | MANUAL_TAGS.get(name, set())
        print(f"{md_path.name}: {add_tags(md_path, funcs, types)} 行にタグ")


if __name__ == "__main__":
    main()
