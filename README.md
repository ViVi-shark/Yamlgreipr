# Yamlgreipr

Yamlgreipr は、標準ライブラリだけで動作する純 Python の YAML パーサーです。
[YAML 1.2.2](https://yaml.org/spec/1.2.2/) への準拠と、Python の
`json` に近い読み込み API の提供を目指しています。

**開発状況**　Milestone 4 で文字コード判定、改行処理、原文位置の追跡を行う内部の Reader を実装しました。
YAML の読み込み機能（`load`、`loads` など）はまだ利用できません。

## 開発版を確認する

Python 3.10 以上を対象としています。[uv](https://docs.astral.sh/uv/) を
インストールし、リポジトリのルートで次のコマンドを実行してください。

```sh
uv sync --locked
uv run python -c "import yamlgreipr; print(yamlgreipr.__file__)"
```

`src/yamlgreipr/__init__.py` のパスが表示されれば、開発版を読み込めています。
テストとビルドの手順は[開発ガイド](CONTRIBUTING.md)を参照してください。

## テストの実行

```sh
uv run --locked python -m unittest discover -s tests
uv run --locked python -m tests.conformance
```

1 つ目は実装済みの機能を検証します。2 つ目は、リポジトリに同梱した YAML Test Suite
402 件の判定状況を表示します。入力処理の検証は単体テスト側で行います。パーサーを接続するまでは構文テストの全件が
`pending`（未実装）です。集計の見方は[テスト方針](docs/testing.md)を参照してください。

## 設計資料

設計資料には実装予定の機能も含みます。現在の進捗は仕様対応表で確認できます。

| 資料 | 内容 |
|---|---|
| [読み込み API](docs/api.md) | 入力、文書数、スキーマ、深さの上限 |
| [パーサーの構成](docs/architecture.md) | 処理の流れと将来のシリアライザとの依存関係 |
| [内部データモデル](docs/data-model.md) | ノード、タグ、エイリアス、キーの比較 |
| [例外と警告](docs/error-handling.md) | エラーの種類、位置、通知のタイミング |
| [仕様対応表](docs/conformance.md) | YAML 1.2.2 の各節と生成規則ごとの進捗 |
| [テスト方針](docs/testing.md) | 受け入れケースと仕様適合性の判定方法 |

## ライセンス

[ISC License](LICENSE) © 2026 ViVi

テスト用に同梱した YAML Test Suite のデータには
[MIT License](tests/fixtures/yaml-test-suite/LICENSE) が適用されます。
