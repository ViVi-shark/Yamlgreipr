# Yamlgreipr

Yamlgreipr は、標準ライブラリだけで動作する純 Python の YAML パーサーです。
[YAML 1.2.2](https://yaml.org/spec/1.2.2/) への準拠と、Python の
`json` に近い読み込み API の提供を目指しています。

**開発状況**　現在はパッケージの初期設定と開発環境の整備まで完了しています。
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

## ライセンス

[ISC License](LICENSE) © 2026 ViVi
