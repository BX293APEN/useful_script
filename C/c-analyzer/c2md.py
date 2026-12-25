#!/usr/bin/env python3
"""
# c2md

C言語のソースコードを解析し、関数・構造体・列挙型・共用体の一覧をマークダウン表にする。

## 準備

```
pip install tree-sitter tree-sitter-c
```

## 使い方

変換したい `.c` / `.h` と同じフォルダに置いて実行する。

```
python c2md.py
```

## タグ列

`タグ` 列は空で出力する。`tagadd_sample.py` で追加するか、コンマ区切りで手で書く。

## 公開範囲の判定

| 対象 | 条件 | 表示 |
|---|---|---|
| 関数 | `static` なし | public |
| 関数 | `static` あり | private |
| 構造体・列挙型・共用体 | `.h` で定義 | public |
| 構造体・列挙型・共用体 | `.h` 以外で定義 | private |

## 出力する章

| 章 | 対象 | 「戻り値」列の表示 | 該当がないとき |
|---|---|---|---|
| `## 関数` | 関数 | 戻り値の型 | 見出し行だけ出力する |
| `## 構造体` | `struct` | `struct` | 章を出力しない |
| `## 列挙型` | `enum` | `enum` | 章を出力しない |
| `## 共用体` | `union` | `union` | 章を出力しない |
"""
import sys
from pathlib import Path

import tree_sitter_c
from tree_sitter import Language, Parser

class C2MD:
    """
    ## C言語の1ファイルを、マークダウン表にするクラス

    | メソッド | 役割 |
    |---|---|
    | `__init__` | ファイルを読み込み、関数と型定義を集める |
    | `convert` | マークダウンの文字列を作る |
    | `save` | マークダウンをファイルに書き出す |
    """

    def __init__(self, cFile):
        """
        ## 読み込みと解析

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `cFile` | `str` / `Path` | 解析する `.c` / `.h` ファイル |

        | 属性 | 型 | 内容 |
        |---|---|---|
        | `PARSER` | `Parser` | C言語のパーサー |
        | `NAME_NODES` | `set` | 名前を表すノード種別 |
        | `KINDS` | `dict` | 型定義のノード種別と表示名の対応 |
        | `path` | `Path` | 解析するファイル |
        | `functions` | `dict` | 関数名 → 公開範囲・戻り値・引数 |
        | `types` | `list` | (名前, 公開範囲, 型, メンバ) のリスト |
        """
        self.PARSER = Parser(Language(tree_sitter_c.language()))
        self.NAME_NODES = {"identifier", "field_identifier", "type_identifier", "primitive_type"}
        self.KINDS = {"struct_specifier": "struct", "union_specifier": "union", "enum_specifier": "enum"}

        self.path = Path(cFile)
        self.functions = {}
        self.types = []

        tree = self.PARSER.parse(self.read_source(self.path))
        if tree.root_node.has_error:
            print(f"警告: {self.path} に解析できない箇所があります。出力を確認してください", file=sys.stderr)
        self.walk(tree.root_node)

    def text(self, node):
        """
        ## ノードのソース文字列を、空白を1つにまとめて返す

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `node` | `Node` / `None` | 対象ノード |

        | 戻り値の型 | 内容 |
        |---|---|
        | `str` | ソース文字列(`None` なら空文字列) |
        """
        return " ".join(node.text.decode("utf-8", "replace").split()) if node else ""

    def esc(self, value):
        """
        ## 表のセル内で崩れる文字を実体参照に置き換える

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `value` | `str` | 変換前の文字列 |

        | 戻り値の型 | 内容 |
        |---|---|
        | `str` | 置き換え後の文字列 |
        """
        for old, new in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"),
                         ("|", "&#124;"), ("*", "&#42;")):
            value = value.replace(old, new)
        return value

    def items(self, node):
        """
        ## `#if` などの中身も展開しながら、子ノードを順に返す

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `node` | `Node` | 親ノード |

        | 戻り値の型 | 内容 |
        |---|---|
        | `Iterator[Node]` | 子ノード |
        """
        for child in node.named_children:
            if child.type.startswith("preproc_") or child.type == "ERROR":
                yield from self.items(child)
            else:
                yield child

    def find_name(self, decl):
        """
        ## 宣言子をたどって名前のノードを返す(無ければ `None`)

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `decl` | `Node` / `None` | 宣言子 |

        | 戻り値の型 | 内容 |
        |---|---|
        | `Node` / `None` | 名前のノード |
        """
        if decl is None or decl.type in self.NAME_NODES:
            return decl
        inner = decl.child_by_field_name("declarator")
        if inner:
            return self.find_name(inner)
        for child in decl.named_children:
            found = self.find_name(child) if child.type.endswith("declarator") or child.type in self.NAME_NODES else None
            if found:
                return found
        return None

    def base_type(self, node):
        """
        ## 宣言から基本の型(修飾子を含む)を取り出す

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `node` | `Node` | 宣言のノード |

        | 戻り値の型 | 内容 |
        |---|---|
        | `str` | 基本の型 |
        """
        type_node = node.child_by_field_name("type")
        parts = []
        for child in node.children:
            if child.type == "type_qualifier":
                parts.append(self.text(child))
            elif type_node and child.id == type_node.id:
                if child.type in self.KINDS:
                    tag = self.text(child.child_by_field_name("name"))
                    parts.append(f"{self.KINDS[child.type]} {tag}".strip())
                else:
                    parts.append(self.text(child))
        return " ".join(parts)

    def full_type(self, base, decl, remove):
        """
        ## 基本の型と宣言子から、完全な型名を組み立てる

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `base` | `str` | 基本の型 |
        | `decl` | `Node` / `None` | 宣言子 |
        | `remove` | `Node` / `None` | 宣言子から取り除く部分(名前など) |

        | 戻り値の型 | 内容 |
        |---|---|
        | `str` | `char *` などの型名 |
        """
        if decl is None:
            return base
        raw = decl.text
        if remove:
            start = remove.start_byte - decl.start_byte
            end = remove.end_byte - decl.start_byte
            raw = raw[:start] + raw[end:]
        suffix = " ".join(raw.decode("utf-8", "replace").split())
        return f"{base} {suffix}".strip()

    def find_function(self, decl):
        """
        ## 宣言子の中から、関数そのものを表す `function_declarator` を探す

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `decl` | `Node` / `None` | 宣言子 |

        | 戻り値の型 | 内容 |
        |---|---|
        | `Node` / `None` | `function_declarator` |
        """
        if decl is None:
            return None
        if decl.type == "function_declarator":
            inner = decl.child_by_field_name("declarator")
            if inner.type == "identifier":
                return inner.parent
        for child in decl.named_children:
            if child.type.endswith("declarator"):
                found = self.find_function(child)
                if found:
                    return found
        return None

    def parse_params(self, func):
        """
        ## 引数を `(引数名, 型)` のリストにする

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `func` | `Node` | `function_declarator` |

        | 戻り値の型 | 内容 |
        |---|---|
        | `list` | (引数名, 型) のリスト |
        """
        rows = []
        for param in self.items(func.child_by_field_name("parameters")):
            if param.type == "variadic_parameter":
                rows.append(("...", "可変長"))
            elif param.type == "parameter_declaration":
                decl = param.child_by_field_name("declarator")
                name = self.find_name(decl)
                type_name = self.full_type(self.base_type(param), decl, name)
                if type_name != "void" or name:
                    rows.append((self.text(name) or "-", type_name))
        return rows

    def parse_members(self, body, prefix=""):
        """
        ## メンバを `(メンバ名, 型)` のリストにする(入れ子は `親.子` 形式)

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `body` | `Node` | メンバ一覧のノード |
        | `prefix` | `str` | 入れ子の親の名前 |

        | 戻り値の型 | 内容 |
        |---|---|
        | `list` | (メンバ名, 型) のリスト |
        """
        rows = []
        for member in self.items(body):
            if member.type == "enumerator":
                name = self.text(member.child_by_field_name("name"))
                value = self.text(member.child_by_field_name("value"))
                rows.append((f"{name} = {value}" if value else name, "int"))
            elif member.type == "field_declaration":
                base = self.base_type(member)
                type_node = member.child_by_field_name("type")
                inner = type_node.child_by_field_name("body") if type_node.type in self.KINDS else None
                bits = "".join(" " + self.text(c) for c in member.children if c.type == "bitfield_clause")
                decls = member.children_by_field_name("declarator")
                for decl in decls:
                    name = self.find_name(decl)
                    label = prefix + self.text(name)
                    rows.append((label, self.full_type(base, decl, name) + bits))
                    if inner and type_node.type != "enum_specifier":
                        rows += self.parse_members(inner, label + ".")
                if not decls:
                    if inner:  # 無名の struct / union
                        rows += self.parse_members(inner, prefix)
                    elif bits:  # 無名のビットフィールド
                        rows.append(("-", base + bits))
        return rows

    def type_name_of(self, node):
        """
        ## 構造体などの表示名を決める(`typedef` 名を優先)

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `node` | `Node` | 型定義のノード |

        | 戻り値の型 | 内容 |
        |---|---|
        | `str` | 表示名 |
        """
        tag = self.text(node.child_by_field_name("name"))
        parent = node.parent
        decls = parent.children_by_field_name("declarator") if parent else []
        names = [self.text(self.find_name(d)) for d in decls]
        if parent and parent.type == "type_definition" and names:
            alias = ", ".join(names)
            return f"{alias} (タグ: {tag})" if tag and tag not in names else alias
        if tag:
            return tag
        return f"(無名: {', '.join(names)})" if names else "(無名)"

    def walk(self, node):
        """
        ## 構文木を走査して、関数と型定義を集める(関数の中身は対象外)

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `node` | `Node` | 走査を始めるノード |
        """
        if node.type in ("function_definition", "declaration"):
            is_static = any(c.type == "storage_class_specifier" and self.text(c) == "static"
                            for c in node.children)
            for decl in node.children_by_field_name("declarator"):
                func = self.find_function(decl)
                if not func:
                    continue
                name = self.text(func.child_by_field_name("declarator"))
                old = self.functions.get(name)
                is_def = node.type == "function_definition"
                static = is_static or bool(old and old["static"])
                if old is None or is_def:
                    self.functions[name] = {
                        "static": static,
                        "return": self.full_type(self.base_type(node), decl, func),
                        "params": self.parse_params(func),
                    }
                else:
                    old["static"] = static

        if node.type in self.KINDS:
            body = node.child_by_field_name("body")
            parent = node.parent
            # 親に展開済みの無名 struct / union は、単独では出力しない(enum は展開されないので出力する)
            embedded = (node.type != "enum_specifier"
                        and parent and parent.type == "field_declaration"
                        and not node.child_by_field_name("name"))
            if body and not embedded:
                scope = "public" if self.path.suffix.lower() == ".h" else "private"
                self.types.append((self.type_name_of(node), scope,
                                   self.KINDS[node.type], self.parse_members(body)))

        for child in node.children:
            if child.type != "compound_statement":
                self.walk(child)

    def nested_table(self, head, rows):
        """
        ## セルに入れる `<table>` を1行の文字列で作る

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `head` | `str` | 1列目の見出し |
        | `rows` | `list` | (名前, 型) のリスト |

        | 戻り値の型 | 内容 |
        |---|---|
        | `str` | `<table>`(行がなければ `-`) |
        """
        if not rows:
            return "-"
        html = f"<table><tr><th>{head}</th><th>型</th><th>コメント</th></tr>"
        for name, type_name in rows:
            html += f"<tr><td>{self.esc(name)}</td><td>{self.esc(type_name)}</td><td></td></tr>"
        return html + "</table>"

    def read_source(self, path):
        """
        ## UTF-8 か Shift_JIS(CP932)で読み込み、UTF-8 のバイト列で返す

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `path` | `Path` | 読み込むファイル |

        | 戻り値の型 | 内容 |
        |---|---|
        | `bytes` | UTF-8 のソース |
        """
        data = path.read_bytes()
        for encoding in ("utf-8-sig", "cp932"):
            try:
                return data.decode(encoding).encode("utf-8")
            except UnicodeDecodeError:
                pass
        return data

    def convert(self):
        """
        ## 解析結果をマークダウンにする

        | 戻り値の型 | 内容 |
        |---|---|
        | `str` | 関数・構造体・列挙型・共用体の表 |
        """
        header = ["| 関数名/構造体名等 | 公開範囲 | 戻り値 | 引数/メンバ | コメント | タグ |",
                  "|---|---|---|---|---|---|"]
        out = [f"# {self.path.name}", "", "## 関数", "", *header]
        for name, f in self.functions.items():
            scope = "private" if f["static"] else "public"
            out.append(f"| {self.esc(name)} | {scope} | {self.esc(f['return'])} "
                       f"| {self.nested_table('引数名', f['params'])} | | |")

        for title, target in (("構造体", "struct"), ("列挙型", "enum"), ("共用体", "union")):
            rows = [t for t in self.types if t[2] == target]
            if not rows:
                continue
            out += ["", f"## {title}", "", *header]
            for name, scope, kind, members in rows:
                out.append(f"| {self.esc(name)} | {scope} | {kind} "
                           f"| {self.nested_table('メンバ名', members)} | | |")
        return "\n".join(out) + "\n"

    def save(self, outMD):
        """
        ## マークダウンを書き出す(同名のファイルは上書き)

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `outMD` | `str` / `Path` | 出力先 |
        """
        Path(outMD).write_text(self.convert(), encoding="utf-8")
        print(f"{self.path.name} -> {Path(outMD).name}")


def main():
    """
    ## このスクリプトのフォルダの `.c` / `.h` を、1ファイルずつ変換する

    | 条件 | 出力ファイル名 | 例 |
    |---|---|---|
    | 通常 | 拡張子を `.md` にする | `example.c` → `example.md` |
    | 同じ名前の `.c` と `.h` がある | 名前に拡張子を含める | `net_config.h` → `net_config_h.md` |
    """
    here = Path(__file__).resolve().parent
    cFiles = sorted(p for p in here.iterdir() if p.is_file() and p.suffix.lower() in (".c", ".h"))
    if not cFiles:
        print(f"{here} に .c / .h がありません", file=sys.stderr)
    stems = [f.stem.lower() for f in cFiles]
    for f in cFiles:
        if stems.count(f.stem.lower()) > 1:
            outMD = f.with_name(f"{f.stem}_{f.suffix[1:].lower()}.md")
        else:
            outMD = f.with_suffix(".md")
        C2MD(f).save(outMD)


if __name__ == "__main__":
    main()
