# 読み込み API

**当面は後方互換性を保証しない。** 公開 API の引数、戻り値の型、例外の種類などを、
既存のコードに影響する形で変更することがある。

`yamlgreipr` は次の 9 つの名前を公開する。`_decoder`、`_model`、`_schema` は内部実装である。

| 種類 | 名前 | 用途 |
|---|---|---|
| 単一文書 | `load`、`loads` | ちょうど 1 文書を読み込む |
| 複数文書 | `load_all`、`loads_all` | 0 件以上の文書を順に返す |
| デコーダー | `YAMLDecoder` | `decode`、`decode_all` で設定を再利用する |
| [例外](error-handling.md) | `YAMLError`、`YAMLDecodeError` | YAML 処理全般の例外と読み込み時の例外を捕捉する |
| [シンタックスハイライト](#シンタックスハイライト) | `highlight`、`HighlightSpan` | 原文の構文範囲とタグを取得する |

## 呼び出し方

設定ファイルを一つ読む場合は `load`、メモリ上のデータを読む場合は `loads` を使う。
複数文書を許可する場合だけ `_all` を付ける。

```python
import yamlgreipr

config = yamlgreipr.loads("enabled: true\nport: 8080\n")
assert config == {"enabled": True, "port": 8080}

decoder = yamlgreipr.YAMLDecoder(schema="failsafe")
assert decoder.decode("port: 8080") == {"port": "8080"}
assert list(decoder.decode_all("--- true\n--- 012")) == ["true", "012"]
```

ファイルを読むときは、反復が終わるまでファイルを開いておく。

```python
import yamlgreipr

with open("settings.yaml", "rb") as stream:
    for document in yamlgreipr.load_all(stream):
        print(document)
```

## シグネチャ

以下は Python 3.10 で表したシグネチャ。`Source`、`Readable`、`Schema` は説明用で、公開 API には含めない。

```python
from collections.abc import Iterator
from typing import Literal, Protocol

Source = str | bytes | bytearray
Schema = Literal["core", "json", "failsafe"]


class Readable(Protocol):
    def read(self) -> Source: ...


def load(
    fp: Readable, *, schema: Schema = "core", max_depth: int | None = 256
) -> object: ...
def loads(
    s: Source, *, schema: Schema = "core", max_depth: int | None = 256
) -> object: ...
def load_all(
    fp: Readable, *, schema: Schema = "core", max_depth: int | None = 256
) -> Iterator[object]: ...
def loads_all(
    s: Source, *, schema: Schema = "core", max_depth: int | None = 256
) -> Iterator[object]: ...


class YAMLDecoder:
    def __init__(
        self, *, schema: Schema = "core", max_depth: int | None = 256
    ) -> None: ...
    def decode(self, s: Source) -> object: ...
    def decode_all(self, s: Source) -> Iterator[object]: ...
```

`fp` にはテキストファイルやバイナリファイルのほか、引数なしで `read()` を呼べて
`str`、`bytes`、`bytearray` のいずれかを返すオブジェクトも渡せる。
専用クラスの継承や `seek()`、`close()` は不要である。

`YAMLDecoder` は設定を再利用する。各呼び出しに独立した解析状態を作り、同じインスタンスから作った
イテレータを交互に進めてもアンカーや位置が混ざらないようにする。
`loads` と `loads_all` は同じ設定の `decode` と `decode_all` に対応する。
戻り値の型は [データモデル](data-model.md) に示す。JSON 固有のフックやパス名の自動判定は提供しない。

## 文書数と空の入力

単一文書 API はストリーム末尾まで確認する。2 文書目の開始を検出した時点で
`YAMLDecodeError` を送出し、先頭の値だけを返すことはしない。
0 文書と、空の内容を持つ 1 文書は区別する。

| 入力（Python の文字列リテラル） | `loads` の結果 | `list(loads_all(...))` の結果 |
|---|---|---|
| `""`、`" # note\n"` | 文書数エラー | `[]` |
| `"---\n...\n"` | `None` | `[None]` |
| `'""'` | `""` | `[""]` |
| `"null"` | `None` | `[None]` |
| `"--- 1\n--- 2\n"` | 文書数エラー | `[1, 2]` |

表は既定の Core スキーマの場合。明示的な空文書の空ノードは Failsafe では空文字列、
JSON ではタグ解決エラーになる。

## スキーマの選択

`schema` は小文字の名前をキーワードで指定する。ストリーム全体に適用し、文書中の
`%YAML` で切り替えない。JSON スキーマであっても入力の文法は YAML のままとする。

| 入力 | `core`（既定） | `json` | `failsafe` |
|---|---|---|---|
| `true` | `True` | `True` | `"true"` |
| `True` | `True` | 解決エラー | `"True"` |
| `yes` | `"yes"` | 解決エラー | `"yes"` |
| `012` | `12` | 解決エラー | `"012"` |
| `0o12` | `10` | 解決エラー | `"0o12"` |
| `0.` | `0.0` | `0.0` | `"0."` |
| `"true"` | `"true"` | `"true"` | `"true"` |

JSON スキーマはキーにも適用する。`{"port": 80}` は成功し、`{port: 80}` はキーの
タグを解決できない。明示タグの扱いは [タグと型変換](data-model.md) を参照。

## 入力の寿命と上限

- ファイルは現在位置から引数なしの `read()` で読み、閉じたり巻き戻したりしない。
  テキスト入力は復号済みとして扱い、バイト入力は Reader が符号化方式を判定する。
  UTF-8、UTF-16、UTF-32 に対応し、BOM を優先する。BOM がなければ先頭バイトの並びから
  エンディアンと符号化方式を判別し、他に該当しない場合は UTF-8 とする。同一ストリーム内で符号化方式を変更することはできない。
- 引数と設定は呼び出し時に検査し、直接渡された `bytearray` はその時点でコピーする。
  `read()` の戻り値の検査と `bytearray` のコピーは、実際に読み込んだ時点で行う。
  複数文書 API は最初の `next()` で読み込みと全体の復号を行い、その後は文書ごとに解析して返す。
  ファイルは反復が終わるまで開いておく。途中で反復をやめると残りの構文は検証されない。
- 入力全体をメモリに保持する。固定の入力バイト数制限は設けない。
  大きさを信頼できない入力は呼び出し側で読み込み前に制限する。
- `max_depth` は同時に開いたシーケンスとマッピングの合計の上限。根のスカラーは 0、
  `[{}]` は 2。キー内のコレクションも数える。エイリアスの参照先は再加算しない。
  0 以上の整数（`bool` を除く）か、上限を解除する `None` を受け付ける。
  既定の 256 は本ライブラリの資源管理方針で、YAML 文法の制約とは別に扱う。

失敗するタイミングと捕捉方法は [例外設計](error-handling.md) を参照。

## 参照と辞書キー

アンカーとエイリアスが指すリストや辞書は、同じ Python オブジェクトになる。
循環参照を含む入力を扱う場合は、結果を再帰的に処理するときにも循環を考慮する。

```python
import yamlgreipr

obj = yamlgreipr.loads("first: &a [1]\nsecond: *a")
assert isinstance(obj, dict)
assert obj["first"] is obj["second"]
```

同じマッピングに `0xB` と `11` があれば、Core では同じ YAML キーなので
`duplicate_key` になる。`true` と `1` は異なるタグを持つが、Python の辞書では
同じキーになるため `key_collision` を報告する。シーケンスやマッピングをキーにすると
`unsupported_key` になる。いずれも後から現れた値で上書きしない。

## シンタックスハイライト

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

Python の値は構築しない。重複キー、未定義のエイリアス、辞書で表現できないキーも表示できる。
構文エラーや `max_depth` の超過では、表示範囲外でも `YAMLDecodeError` を送出する。
