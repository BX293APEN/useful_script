"""
# md2csv.py

マークダウンの表を、Excel向けのCSVに変換する。
このファイル単体で動作する。

## 必要なもの

| 対象 | 内容 |
|---|---|
| `beautifulsoup4` | `pip install beautifulsoup4` |

## 使い方

| コマンド | 入力 | 出力 |
|---|---|---|
| `python md2csv.py` | `crypt_normalized.md` | `crypt.csv` |
| `python md2csv.py in.md out.csv` | `in.md` | `out.csv` |

## CSVへの出力規則

| 対象 | 出力 |
|---|---|
| セル内改行 | `="前"&CHAR(10)&"後"` の数式 |
| `breaks`で指定した文字(初期値は半角カンマ) | セル内改行 |
| 改行のないセル | 文字列のまま |
"""
import csv
import re
import sys
from dataclasses import dataclass

from bs4 import BeautifulSoup
from bs4.element import NavigableString, PreformattedString, Tag


class Field2Excel:
    """
    ## セルをExcel用の値に変換するクラス

    ネストした`<table>`や`<ul>` `<ol>` `<p>`などの変換と、
    `CHAR(10)`区切りの数式化を担当する。

    | メンバ | 型 | 内容 |
    |---|---|---|
    | `one_line` | `bool` | `True`=改行を数式にする / `False`=セル内改行のまま |
    | `breaks` | `tuple[str]` | 改行に置き換える文字列 |
    """

    # ## 定数定義
    #
    # | 定数名 | 値 | 内容 |
    # |---|---|---|
    # | `SOFT` | `\x01` | ブロック要素の境界(連続しても改行は1つ) |
    # | `HARD` | `\x02` | `<br>`による改行(指定した数だけ改行) |
    # | `BULLET` | `・` | `<ul>`の行頭記号 |
    # | `EXCEL_LIMIT` | `32767` | Excelの1セルの最大文字数 |
    # | `FORMULA_LIMIT` | `8192` | Excelの数式の最大文字数 |
    # | `LITERAL_LIMIT` | `255` | 数式内の1つの文字列の最大文字数 |
    # | `BLOCK_TAGS` | タグ名の集合 | 前後で改行するタグ |
    # | `HTML_TAGS` | タグ名の集合 | HTMLとして扱うタグ(これ以外の`<`は文字として残す) |
    # | `NOT_TAG` | 正規表現 | タグではない`<` |
    # | `PIPE` | 正規表現 | 列の区切りの`|`(`\|`は除く) |
    SOFT = "\x01"
    HARD = "\x02"
    BULLET = "・"
    EXCEL_LIMIT = 32767
    FORMULA_LIMIT = 8192
    LITERAL_LIMIT = 255
    BLOCK_TAGS = {"p", "div", "ul", "ol", "li", "dl", "dt", "dd", "table", "tr",
                  "blockquote", "pre", "h1", "h2", "h3", "h4", "h5", "h6", "hr", "caption"}
    HTML_TAGS = BLOCK_TAGS | {
        "a", "abbr", "b", "br", "code", "col", "colgroup", "del", "em", "font", "i",
        "img", "ins", "kbd", "mark", "s", "small", "span", "strong", "sub", "sup",
        "tbody", "td", "tfoot", "th", "thead", "u", "wbr"}
    NOT_TAG = re.compile(
        r"<(?!!--|/?(?:%s)(?=[\s/>]))" % "|".join(sorted(HTML_TAGS)), re.IGNORECASE)
    PIPE = re.compile(r"(?<!\\)\|")

    @dataclass
    class Cell:
        """
        ## 展開後の1マス

        | メンバ | 型 | 内容 |
        |---|---|---|
        | `text` | `str` | セルの文字列 |
        | `origin` | `bool` | 結合範囲の左上なら`True` |
        | `is_th` | `bool` | `<th>`なら`True` |
        | `source` | `int` | 元のセルの識別番号(結合範囲内は同じ値) |
        """
        text: str = ""
        origin: bool = True
        is_th: bool = False
        source: int = 0

    def __init__(self, breaks=(",",), one_line=True):
        """
        ## 変換方法を設定する

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `breaks` | `str`の並び | 改行に置き換える文字列(空なら置き換えない) |
        | `one_line` | `bool` | 改行を数式にするか |
        """
        self.one_line = one_line
        self.breaks = tuple(breaks)

    def split_row(self, line):
        """
        ## 表の1行をセルに分割する

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `line` | `str` | `|`で始まる1行 |

        | 戻り値の型 | 内容 |
        |---|---|
        | `list[str]` | HTMLを変換したセルの並び |
        """
        cells = self.PIPE.split(line)[1:]
        if cells and not cells[-1].strip():
            cells.pop()
        return [self.clean(c.replace("\\|", "|").strip()) for c in cells]

    def clean(self, cell):
        """
        ## セル内のHTMLを改行付きテキストに変換する

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `cell` | `str` | 変換前のセル文字列 |

        | 戻り値の型 | 内容 |
        |---|---|
        | `str` | 変換後のセル文字列 |
        """
        html = self.NOT_TAG.sub("&lt;", cell)
        return self.cell_text(BeautifulSoup(html, "html.parser"))

    def break_lines(self, text):
        """
        ## 指定した文字列を改行に置き換える

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `text` | `str` | 変換後のセル文字列 |

        | 戻り値の型 | 内容 |
        |---|---|
        | `str` | 改行に置き換えた文字列 |
        """
        for mark in self.breaks:
            text = re.sub(r"[ \t]*%s[ \t]*" % re.escape(mark), "\n", text)
        return text

    def cell_text(self, cell):
        """
        ## セル内のHTMLを改行付きテキストに変換する

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `cell` | `Tag` | `<td>`または`<th>` |

        | 戻り値の型 | 内容 |
        |---|---|
        | `str` | 改行を`\\n`(ExcelのCHAR(10))にした文字列 |
        """
        tokens = []

        def walk(node, depth=0, pre=False):
            if isinstance(node, NavigableString):
                # コメントやCDATAなどは除外
                if isinstance(node, PreformattedString):
                    return
                text = str(node)
                if pre:
                    tokens.append(text.replace("\n", self.HARD))
                    return
                # 日本語の途中のソース改行は、空白を入れずに連結
                text = re.sub(r"(?<=[^\x00-\x7f])[ \t]*[\r\n]\s*(?=[^\x00-\x7f])", "", text)
                tokens.append(re.sub(r"[ \t\r\n\f]+", " ", text))
                return

            name = node.name
            if name in ("script", "style", "template"):
                return
            if name == "br":
                tokens.append(self.HARD)
                return
            if name == "img":
                tokens.append(node.get("alt", ""))
                return

            # ネストした表は、セルを空白、行を改行で区切る(見出し行も同じ)
            if name == "table":
                rows, _ = self.parse_table(node)
                lines = (" ".join(c.text for c in row if c.origin and c.text) for row in rows)
                tokens.extend([self.SOFT, "\n".join(line for line in lines if line), self.SOFT])
                return

            if name in self.BLOCK_TAGS:
                tokens.append(self.SOFT)

            if name in ("ul", "ol"):
                start = str(node.get("start", "1"))
                number = int(start) if start.isdigit() else 1
                for child in node.children:
                    if isinstance(child, Tag) and child.name == "li":
                        mark = f"{number}. " if name == "ol" else self.BULLET
                        number += 1
                        # 入れ子は全角空白で字下げ
                        tokens.extend([self.SOFT, "　" * depth + mark])
                        for i, sub in enumerate(c for c in child.children
                                                if not (isinstance(c, str) and not c.strip())):
                            # 先頭の<p>や<div>で行頭記号だけが孤立するのを防ぐ
                            if i == 0 and isinstance(sub, Tag) and sub.name in ("p", "div"):
                                for s in sub.children:
                                    walk(s, depth + 1, pre)
                            else:
                                walk(sub, depth + 1, pre)
                        tokens.append(self.SOFT)
                    else:
                        walk(child, depth, pre)
            else:
                for child in node.children:
                    walk(child, depth, pre or name == "pre")
            if name in self.BLOCK_TAGS:
                tokens.append(self.SOFT)

        for child in cell.children:
            walk(child)

        out = ""
        for token in tokens:
            if token == self.SOFT:
                out = out.rstrip(" ")
                if out and not out.endswith("\n"):
                    out += "\n"
            else:
                out += token.replace(self.HARD, "\n")

        out = out.replace("\xa0", " ")
        return "\n".join(line.strip(" \t") for line in out.split("\n")).strip("\n")

    @staticmethod
    def span(cell, attr):
        """
        ## `rowspan` / `colspan` の値を取得する

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `cell` | `Tag` | セル |
        | `attr` | `str` | 属性名 |

        | 戻り値の型 | 内容 |
        |---|---|
        | `int` | 結合数(不正な値は`1`) |
        """
        try:
            return max(int(cell.get(attr, 1)), 0)
        except ValueError:
            return 1

    def parse_table(self, table):
        """
        ## 結合セルを展開して2次元配列にする

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `table` | `Tag` | `<table>` |

        | 戻り値 | 型 | 内容 |
        |---|---|---|
        | `rows` | `list[list[Cell]]` | 展開後の表 |
        | `thead_count` | `int` | `<thead>`内の行数 |
        """
        # 入れ子の表の行は含めない。順番はthead→本体→tfoot
        groups = {"thead": [], "tbody": [], "tfoot": []}
        loose = []
        for child in table.find_all(["thead", "tbody", "tfoot", "tr"], recursive=False):
            if child.name == "tr":
                loose.append(child)
            else:
                groups[child.name].append(child.find_all("tr", recursive=False))
        sections = groups["thead"] + ([loose] if loose else []) + groups["tbody"] + groups["tfoot"]

        grid = {}
        top = 0
        width = 0
        for trs in sections:
            for r, tr in enumerate(trs):
                col = 0
                for cell in tr.find_all(["td", "th"], recursive=False):
                    while (top + r, col) in grid:
                        col += 1
                    text = self.cell_text(cell)
                    # rowspan="0"はセクションの最後まで。セクションは越えない
                    rs = min(self.span(cell, "rowspan") or len(trs), len(trs) - r)
                    cs = self.span(cell, "colspan") or 1
                    for dr in range(rs):
                        for dc in range(cs):
                            origin = dr == 0 and dc == 0
                            grid[(top + r + dr, col + dc)] = self.Cell(text, origin, cell.name == "th", id(cell))
                    col += cs
                    width = max(width, col)
            top += len(trs)

        rows = [[grid.get((r, c), self.Cell()) for c in range(width)] for r in range(top)]
        return rows, sum(len(t) for t in groups["thead"])

    def to_formula(self, text):
        """
        ## 改行を含む文字列を1行の数式に変換する

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `text` | `str` | セルの文字列 |

        | 戻り値の型 | 内容 |
        |---|---|
        | `str` | `="a"&CHAR(10)&"b"`形式(改行がない、または`one_line=False`ならそのまま) |
        """
        if not self.one_line or "\n" not in text:
            return text
        lines = []
        for line in text.split("\n"):
            # 長い行は分割して`&`で連結する
            chunks = [line[i:i + self.LITERAL_LIMIT]
                      for i in range(0, len(line), self.LITERAL_LIMIT)] or [""]
            lines.append("&".join('"' + c.replace('"', '""') + '"' for c in chunks))
        formula = "=" + "&CHAR(10)&".join(lines)
        if len(formula) > self.FORMULA_LIMIT:
            raise ValueError(f"数式が{self.FORMULA_LIMIT}文字を超えます。ONE_LINEをFalseにしてください")
        return formula


class MD2CSV:
    """
    ## マークダウンの表をCSVに変換するクラス

    全ての表を1つにまとめ、先頭に直前の見出し名の列(`大分類`)を追加する。

    | メンバ | 型 | 内容 |
    |---|---|---|
    | `names` | `list[str]` | 全列の名前 |
    | `_rows` | `list[list[str]]` | データ行 |
    | `_field` | `Field2Excel` | セルの変換オブジェクト |
    | `_cols` | `list[int]` | 出力する列番号(0始まり) |
    """

    def __init__(self, markdown, breaks=(",",), ONE_LINE=True):
        """
        ## マークダウンを解析する

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `markdown` | `str` | マークダウンの内容(ファイル名ではない) |
        | `breaks` | `str`の並び | 改行に置き換える文字列 |
        | `ONE_LINE` | `bool` | `True`=改行を`CHAR(10)`の数式にする |
        """
        self._field = Field2Excel(breaks, ONE_LINE)
        names, self._rows = self._parse(markdown)
        self.names = [n.replace("\n", " ") for n in names]
        self._cols = list(range(len(self.names)))

    def _parse(self, markdown):
        """
        ## 見出しと表の行を取り出す

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `markdown` | `str` | マークダウンの内容 |

        | 戻り値 | 型 | 内容 |
        |---|---|---|
        | `header` | `list[str]` | 列名 |
        | `rows` | `list[list[str]]` | データ行 |
        """
        rows, header, section = [], None, ""
        for line in map(str.strip, markdown.split("\n")):
            if line.startswith("#"):
                section = line.lstrip("#").strip()
            elif line.startswith("|") and not re.fullmatch(r"[|\-: ]+", line):
                cells = self._field.split_row(line)
                if cells[0] == "名称":
                    header = header or ["大分類"] + cells
                else:
                    rows.append([section] + cells)
        if header is None or any(len(r) != len(header) for r in rows):
            raise ValueError("見出し行がないか、列数が一致しない行があります")
        return header, rows

    def _index(self, col):
        """
        ## 列の指定を列番号に変換する

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `col` | `str` or `int` | 列名、または列番号(1始まり) |

        | 戻り値の型 | 内容 |
        |---|---|
        | `int` | 0始まりの列番号 |
        """
        if col in self.names:
            return self.names.index(col)
        if str(col).isdecimal() and 1 <= int(col) <= len(self.names):
            return int(col) - 1
        raise ValueError(f"列が見つかりません: {col}")

    def col_select(self, cols=()):
        """
        ## 出力する列と順番を選択する

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `cols` | `list` | 列名か列番号の並び(空は全列) |

        | 戻り値の型 | 内容 |
        |---|---|
        | `MD2CSV` | 自分自身 |
        """
        self._cols = [self._index(c) for c in cols] or list(range(len(self.names)))
        return self

    def save(self, path):
        """
        ## CSVファイルに保存する

        | 引数 | 型 | 内容 |
        |---|---|---|
        | `path` | `str` | 出力先 |

        | 戻り値の型 | 内容 |
        |---|---|
        | `int` | 出力したレコード数 |
        """
        field = self._field
        records = [[field.to_formula(field.break_lines(row[c])) for c in self._cols]
                   for row in self._rows]
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([self.names[c] for c in self._cols])
            writer.writerows(records)
        return len(records)


def main():
    """
    ## エントリーポイント

    | 引数 | 内容 | 省略時 |
    |---|---|---|
    | `sys.argv[1]` | 入力マークダウンファイル | `DEFAULT_MD` |
    | `sys.argv[2]` | 出力CSVファイル | `DEFAULT_CSV` |
    """
    # ## 出力設定
    #
    # | 定数名 | 内容 |
    # |---|---|
    # | `DEFAULT_MD` | 引数がないときの入力ファイル |
    # | `DEFAULT_CSV` | 引数がないときの出力ファイル |
    # | `COLUMNS` | 出力する列と順番(`[]`は全列) |
    # | `BREAKS` | 改行に置き換える文字列(例: `[",", "、"]`) |
    # | `ONE_LINE` | `True`=改行を`CHAR(10)`の数式にする / `False`=セル内改行のまま |
    DEFAULT_MD = "crypt_normalized.md"
    DEFAULT_CSV = "crypt.csv"
    COLUMNS = ["大分類", "名称", "分類", "CRYPTREC種別", "量子耐性",
               "基盤となる問題", "鍵長・生成ビット数", "仕組みの概要", "備考"]
    BREAKS = [","]
    ONE_LINE = True

    args = sys.argv[1:]
    src = args[0] if len(args) > 0 else DEFAULT_MD
    dst = args[1] if len(args) > 1 else DEFAULT_CSV

    with open(src, encoding="utf-8-sig") as f:
        conv = MD2CSV(f.read(), breaks=BREAKS, ONE_LINE=ONE_LINE)
    conv.col_select(COLUMNS)
    print(f"出力しました: {dst}({conv.save(dst)}件)")


if __name__ == "__main__":
    main()
