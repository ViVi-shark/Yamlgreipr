# Yamlgreipr

Yamlgreipr は、標準ライブラリだけで動作する純 Python の YAML パーサーです。
Python の `json` に近い API で文字列、バイト列、ファイルから YAML を読み込めます。
読み込み専用で、書き出しには対応していません。[YAML 1.2.2](https://yaml.org/spec/1.2.2/) への対応範囲、性能の実測値、
既知の制限は[検証報告](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/validation.md)で確認できます。

## インストール

Python 3.10 以上で利用できます。初版 0.1.0 の公開前は、リポジトリのルートで
`uv sync --locked` を実行し、以下の例を `uv run python` で試せます。

PyPI での公開後は、利用するプロジェクトで次のコマンドを実行してください。

```sh
uv add yamlgreipr
```

pip を使う場合は `python -m pip install yamlgreipr` でインストールできます。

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

- Core スキーマで `yes` や `on` は文字列、`012` は十進数の `12` です。
- 未対応のタグや Python の辞書で表現できないキーは拒否します。`<<` のマージ処理は行いません。
- 入力全体をメモリに保持します。入力サイズは必要に応じて呼び出し側で制限してください。
  `max_depth` の既定値は 256 です。エイリアスによる循環参照もあり得ます。

## 開発版を確認する

[uv](https://docs.astral.sh/uv/) を
インストールし、リポジトリのルートで次のコマンドを実行してください。

```sh
uv sync --locked
uv run python -c "import yamlgreipr; print(yamlgreipr.__file__)"
```

`src/yamlgreipr/__init__.py` のパスが表示されれば、開発版を読み込めています。
テストとビルドの手順は[開発ガイド](https://github.com/ViVi-shark/Yamlgreipr/blob/main/CONTRIBUTING.md)を参照してください。

## テストの実行

```sh
uv run --locked python -m unittest discover -s tests
uv run --locked python -m tests.conformance --strict
```

1 つ目はテスト全体を実行します。2 つ目は同梱の YAML Test Suite 402 件に対して、
イベント列と構文エラーを検証し、比較可能な 263 件で Python の値も照合します。
ブロックスカラーの末尾では PyYAML と同様に、入力にない改行を補いません。
このため両方の集計で同じ 2 件を[既知の差異](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/validation.md#ブロックスカラーの末尾改行)として表示します。
失敗または未実装のケースがあれば終了コードは 1 です。詳しくは[テスト方針](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/testing.md)を参照してください。

## 関連資料

[変更履歴](https://github.com/ViVi-shark/Yamlgreipr/blob/main/CHANGELOG.md)と
[リリース手順](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/releasing.md)を公開しています。

| 資料 | 内容 |
|---|---|
| [読み込み API](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/api.md) | 入力、文書数、スキーマ、深さの上限 |
| [パーサーの構成](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/architecture.md) | 処理の流れと将来のシリアライザとの依存関係 |
| [内部データモデル](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/data-model.md) | ノード、タグ、エイリアス、キーの比較 |
| [例外と警告](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/error-handling.md) | エラーの種類、位置、通知のタイミング |
| [仕様対応表](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/conformance.md) | YAML 1.2.2 の各節と生成規則ごとの進捗 |
| [テスト方針](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/testing.md) | 受け入れケースと仕様適合性の判定方法 |
| [検証報告](https://github.com/ViVi-shark/Yamlgreipr/blob/main/docs/validation.md) | 仕様書の掲載例、異常系の検査、性能とメモリの測定結果 |

## ライセンス

[ISC License](https://github.com/ViVi-shark/Yamlgreipr/blob/main/LICENSE) © 2026 ViVi

テスト用に同梱した YAML Test Suite のデータには
[MIT License](https://github.com/ViVi-shark/Yamlgreipr/blob/main/tests/fixtures/yaml-test-suite/LICENSE) が適用されます。
