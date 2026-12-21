# Yamlgreipr

Yamlgreipr は標準ライブラリだけで動作する、読み込み専用の純 Python 製 YAML パーサーです。
Python 3.10 以上で、`json` に近い API を使って文字列、バイト列、ファイルから YAML を読み込めます。
[YAML 1.2.2 の対応範囲](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/conformance.md)と
[利用上の制限](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/validation.md)を確認できます。

**当面は後方互換性を保証しません。** バージョンを更新すると、既存のコードに修正が必要になったり、
同じ YAML でも読み込み結果が変わったりすることがあります。

## インストールと動作確認

[PyPI](https://pypi.org/project/yamlgreipr/) からインストールするには `python -m pip install yamlgreipr` を実行します。

ローカルのソースからインストールするには、リポジトリのルートで `python -m pip install .` を実行します。
[uv](https://docs.astral.sh/uv/) で開発環境を用意して試す場合は、次のコマンドを使います。

```sh
uv sync --locked
uv run --locked python -c "import yamlgreipr; print(yamlgreipr.loads('port: 8080'))"
```

`{'port': 8080}` が表示されます。以下の例は `uv run --locked python` で試せます。

## 使い方

```python
import yamlgreipr

config = yamlgreipr.loads("enabled: true\nports: [80, 443]\n")
assert config == {"enabled": True, "ports": [80, 443]}

docs = yamlgreipr.loads_all("--- first\n--- second\n")
assert list(docs) == ["first", "second"]
```

開いたファイルには `load(fp)` または `load_all(fp)` を使います。
`load` と `loads` は文書がちょうど 1 件の場合に使えます。
複数文書を扱う `_all` 付きの関数は、最初の反復時に入力全体を読み込み、文書ごとに値を返します。

既定のスキーマは Core です。`schema="json"` や `schema="failsafe"` も選べます。
同じ設定で繰り返し読み込む場合は [`YAMLDecoder`](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/api.md) を使えます。
重複キーや Python の辞書で衝突するキーは [`YAMLDecodeError`](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/error-handling.md) になります。

### ファイルから読み込む

`load` と `load_all` はテキストとバイナリの両方を受け付けます。
以下はファイルの代わりにメモリ上のバイト列を使う例です。

```python
from io import BytesIO

import yamlgreipr

with BytesIO(b"port: 8080") as stream:
    assert yamlgreipr.load(stream) == {"port": 8080}

with BytesIO(b"--- true\n--- 012") as stream:
    assert list(yamlgreipr.load_all(stream, schema="failsafe")) == ["true", "012"]
```

### 入力エラーを扱う

```python
import yamlgreipr

try:
    yamlgreipr.loads("port: 80\nport: 443\n")
except yamlgreipr.YAMLDecodeError as error:
    assert error.code == "duplicate_key"
    assert (error.lineno, error.colno) == (2, 1)
else:
    raise AssertionError("Expected a duplicate key error")
```

### 利用上の注意

- ブロックスカラーでは入力末尾に改行を補いません。YAML Test Suite と結果が異なる [2 件の例](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/validation.md#ブロックスカラーの末尾改行)があります。
- Core スキーマで `yes` や `on` は文字列、`012` は十進数の `12` です。
- 未対応のタグや Python の辞書で表現できないキーは拒否します。`<<` のマージ処理は行いません。
- 入力全体をメモリに保持します。入力サイズは必要に応じて呼び出し側で制限してください。
  `max_depth` の既定値は 256 です。エイリアスによる循環参照もあり得ます。

## シンタックスハイライト

`highlight` は YAML 原文の構文範囲とタグを返します。配色は利用側で指定できます。

```python
from yamlgreipr import analyze

source = "port: 8080 # HTTP"
result = analyze(source)
assert result.document == {"port": 8080}
spans = result.highlights
assert spans[0].tags == ("mapping.key", "string.plain")
assert source[spans[2].start : spans[2].end] == "8080"
assert spans[2].tags == ("number.integer",)
```

`analyze` は1回の解析で単一文書の値と構文範囲を返します。複数文書には `highlight` または
`highlight_json` を使えます。`start` と `end` で表示範囲を指定し、エディターに合わせて
`convert_offsets` で UTF-8・UTF-16 の座標に変換できます。
編集中の YAML に構文エラーがあっても、`highlight` と `highlight_json` は認識できた範囲を返します。
文書を検証する場合は `analyze` または読み込み API を使ってください。
同じ原文を繰り返し編集する場合は、バッファごとに `HighlightSession` を作成すると、
変更のない部分のハイライトを再利用できます。

```python
from yamlgreipr import HighlightSession

session = HighlightSession()
session.highlight("port: 80\nenabled: true")
spans = session.highlight("port: 8080\nenabled: true", start=6, end=10)
assert spans[0].tags == ("number.integer",)
session.clear()
```

[使い方とタグ一覧](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/highlight.md)・[JSON Schema](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/highlight_schema.json)を参照してください。

## 関連資料

| 利用者向け | 内容 |
|---|---|
| [読み込み API](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/api.md) | 入力形式、文書数、スキーマ、深さの上限 |
| [例外と警告](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/error-handling.md) | エラーコード、行・列、例外の捕捉方法 |
| [利用上の制限と仕様の解釈](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/validation.md) | 辞書キー、フロー形式の区切り、末尾改行の扱い |
| [仕様対応表](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/conformance.md) | YAML 1.2.2 の各規則と実装・テストの対応 |

| 開発者向け | 内容 |
|---|---|
| [開発ガイド](https://github.com/ViVi-shark/Yamlgreipr/blob/main/CONTRIBUTING.md) | 環境構築、静的検査、テストの実行 |
| [パーサーの構成](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/architecture.md) | 処理の流れとモジュール間の依存関係 |
| [内部データモデル](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/data-model.md) | ノード、タグ、エイリアス、キーの比較 |
| [テスト方針](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/testing.md) | YAML Test Suite の集計、仕様書との照合、性能測定 |
| [リリース手順](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/releasing.md) | 配布物の検査と GitHub Actions の設定 |

## ライセンス

[ISC License](https://github.com/ViVi-shark/Yamlgreipr/blob/main/LICENSE) © 2026 ViVi

テスト用に同梱した YAML Test Suite のデータには
[MIT License](https://github.com/ViVi-shark/Yamlgreipr/blob/main/tests/fixtures/yaml-test-suite/LICENSE) が適用されます。
