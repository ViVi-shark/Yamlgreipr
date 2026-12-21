# 読み込み API

**当面は後方互換性を保証しない。** 公開 API の引数、戻り値の型、例外の種類などを、
既存のコードに影響する形で変更することがある。

`yamlgreipr` は次の 14 の名前を公開する。`_` で始まるモジュールは内部実装である。

| 種類 | 名前 | 用途 |
|---|---|---|
| 単一文書 | `load`、`loads` | ちょうど 1 文書を読み込む |
| 複数文書 | `load_all`、`loads_all` | 0 件以上の文書を順に返す |
| デコーダー | `YAMLDecoder` | `decode`、`decode_all` で設定を再利用する |
| [例外](error-handling.md) | `YAMLError`、`YAMLDecodeError` | YAML 処理全般の例外と読み込み時の例外を捕捉する |
| [シンタックスハイライト](#シンタックスハイライト) | `highlight`、`HighlightSpan`、`HighlightSession` | 原文の構文範囲とタグを取得する |
| 解析結果 | `analyze`、`Analysis` | 単一文書の値と構文範囲を同時に取得する |
| エディター連携 | `highlight_json`、`convert_offsets` | 構文範囲を JSON に出力する、座標を変換する |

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

`highlight` と `highlight_json` は、複数文書を含む原文の構文範囲をタプルまたは JSON で返す。
構文エラーがあるときは認識できた部分を返し、後続行から解析の再開を試みる。
`HighlightSession(*, schema="core", max_depth=256)` は直前の原文と範囲を保持する。
`session.highlight(source, *, start=0, end=None)` に編集後の全文を渡すと、
変更のない部分を再利用できる。`session.clear()` で保持した内容を破棄する。
`analyze` は `loads` と同じ規則で単一文書を読み込み、Python の値とハイライト範囲を返す。
読み込みに失敗すると `YAMLDecodeError` が発生する。
いずれも入力は `str` で、`start` と `end` は原文のコードポイント単位で指定する。
エディターの座標に変換するには `convert_offsets` を使う。

[ハイライトの利用ガイド](highlight.md)にシグネチャ、タグ一覧、エラーの扱い、使用例を掲載している。
JSON の形式は [JSON Schema](highlight_schema.json) を参照。
