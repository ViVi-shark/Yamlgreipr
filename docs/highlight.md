# シンタックスハイライト

Yamlgreipr は配色を利用側で選べるように、YAML 原文のどこに何が書かれているかを返す。
設定の読み込みとハイライトを同時に行う場合は `analyze` を使う。

| 関数 | 戻り値 | 文書数 |
|---|---|---|
| `highlight(source, *, schema="core", max_depth=256, start=0, end=None)` | `HighlightSpan` のタプル | 0 件以上 |
| `analyze(source, *, schema="core", max_depth=256, start=0, end=None)` | `Analysis` | 1 件 |
| `highlight_json(source, *, schema="core", max_depth=256, indent=None, start=0, end=None)` | JSON 文字列 | 0 件以上 |
| `convert_offsets(source, spans, *, unit)` | 変換後の `HighlightSpan` のタプル | 原文の範囲を変換 |

## 値とハイライトを一度に取得する

```python
from yamlgreipr import analyze, highlight

source = "enabled: true\nport: 8080"
result = analyze(source, start=20)
assert result.document == {"enabled": True, "port": 8080}
assert result.highlights == highlight(source, start=20)
assert result.highlights[0].tags == ("number.integer",)
```

`Analysis.document` には [`loads`](api.md) と同じ Python の値が入る。アンカーとエイリアスによる共有や
循環も維持する。`Analysis.highlights` は同じ引数で `highlight` を呼んだ結果に等しい。
範囲指定はハイライトだけに適用され、空の範囲でも文書全体の読み込みと検証を行う。

文書が 0 件または複数なら `document_count`、重複キーなら `duplicate_key` など、
`loads` と同じ [`YAMLDecodeError`](error-handling.md) が発生する。
`highlight` と `highlight_json` は値を構築せず、重複キー、未定義のエイリアス、
Python の辞書で表現できないキーも表示できる。
空でない範囲を指定したときは、範囲外の構文エラーや `max_depth` の超過も報告する。

## 原文の範囲を取得する

`highlight(source, *, schema="core", max_depth=256, start=0, end=None)` は
`str` の原文を受け取り、`HighlightSpan(start, end, tags)` のタプルを返す。
文書が複数ある場合も原文の先頭から位置を数える。配色は利用側で決める。

```python
from yamlgreipr import HighlightSpan, highlight

source = '"猫🐈": true\r\n'
assert highlight(source, start=2, end=3) == (
    HighlightSpan(2, 3, ("mapping.key", "string.double")),
)
assert highlight(source)[-1].tags == ("boolean",)
assert highlight(source, schema="failsafe")[-1].tags == ("string.plain",)
```

- 位置は改行の正規化前の Unicode コードポイント単位で、0 始まりの半開区間 `[start, end)`。
  原文は `source[span.start : span.end]` で取得できる。文書接頭部の BOM、CR、LF も位置に含め、装飾しない。
- `0 <= start <= end <= len(source)` を満たす整数を指定する。`end=None` は末尾を表す。
  空の範囲は `()` を返す。それ以外では原文全体を解析し、境界をまたぐ範囲を切り取る。座標の基準は変わらない。
- 各範囲は不変で、長さが正、原文順で互いに重ならない。複数行の本文は行ごとに分ける。
  隣り合う範囲のタグ列が同じなら結合する。装飾のない部分は省略する。
- `tags` は重複のない文字列のタプルで、外側から内側の順に並ぶ。
  例えば二重引用されたキー内のエスケープには `("mapping.key", "string.double", "escape")` が付く。

## タグ一覧

| 対象 | タグ |
|---|---|
| コメント、ディレクティブ | `comment`、`directive` |
| キーの構文 | `mapping.key` |
| 平文、単一引用、二重引用 | `string.plain`、`string.single`、`string.double` |
| リテラル形式、折り畳み形式の本文 | `string.literal`、`string.folded` |
| エスケープ、単一引用内の `''` | `escape` |
| 整数、浮動小数点数、真偽値、null | `number.integer`、`number.float`、`boolean`、`null` |
| アンカー、エイリアス、明示タグ | `anchor`、`alias`、`tag` |
| 文書境界、ブロック形式の `-` | `punctuation.document`、`punctuation.sequence` |
| `?` と `:`、フロー形式の括弧、コンマ | `punctuation.mapping`、`punctuation.bracket`、`punctuation.separator` |
| 引用符、ブロックスカラーのヘッダー | `punctuation.string`、`punctuation.block` |

スカラーの判定には読み込みと同じ `schema` と明示タグを使う。例えば `!!str 42` の本文は
`string.plain`、`!!int "42"` の本文は `("string.double", "number.integer")` となる。
未対応のタグ、タグと内容の不一致、JSON スキーマで解決できない平文では、元の表記に応じたタグを残す。

## エディターの座標に変換する

`convert_offsets` には解析時と同じ原文と、コードポイント単位の範囲を渡す。
`unit="utf-8"` はバイト数、`unit="utf-16"` は JavaScript の文字列と同じ 16 ビット符号単位で数える。
変換のために BOM を追加しない。原文に含まれる BOM と改行は位置の計算に含める。

```python
from yamlgreipr import convert_offsets, highlight

source = "猫🐈: true"
spans = highlight(source, start=4)
utf8 = convert_offsets(source, spans, unit="utf-8")
utf16 = convert_offsets(source, spans, unit="utf-16")
assert (spans[0].start, spans[0].end) == (4, 8)
assert (utf8[0].start, utf8[0].end) == (9, 13)
assert (utf16[0].start, utf16[0].end) == (5, 9)
assert spans[0].tags == utf8[0].tags == utf16[0].tags
```

`spans` は `HighlightSpan` の反復可能な列。範囲は原文内に収まり、重なりがなく、
原文順に並んでいる必要がある。条件を満たさない範囲や未対応の単位は `ValueError` になる。

## JSON で受け渡す

```python
import json

from yamlgreipr import highlight_json

text = highlight_json("port: 8080", indent=2)
payload = json.loads(text)
assert payload["spec"] == "core"
assert payload["spans"][-1] == {"start": 6, "end": 10, "tags": ["number.integer"]}
```

```json
{
  "version": 1,
  "spec": "core",
  "offset_unit": "codepoint",
  "spans": [
    {"start": 0, "end": 4, "tags": ["mapping.key", "string.plain"]},
    {"start": 4, "end": 5, "tags": ["punctuation.mapping"]},
    {"start": 6, "end": 10, "tags": ["number.integer"]}
  ]
}
```

[JSON Schema](highlight_schema.json) の `version` は出力形式のバージョンを表す。
[Mal Markdown](https://github.com/ViVi-shark/Mal-Markdown/blob/main/docs/highlight.md) と同じ項目を使い、
`spec` には YAML の `schema` 設定（`core`、`json`、`failsafe`）を格納する。
`offset_unit` は `codepoint` に固定している。`indent=None` は空白を省いた出力、
0 以上の整数は指定した幅での整形出力となる。末尾に改行は付かない。
