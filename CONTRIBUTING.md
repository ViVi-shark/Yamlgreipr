# 開発ガイド

## 環境を用意する

[uv](https://docs.astral.sh/uv/getting-started/installation/) をインストールし、
次の手順で作業用の仮想環境を作ります。既定の開発用 Python は 3.12 です。

```sh
git clone https://github.com/ViVi-shark/Yamlgreipr.git
cd Yamlgreipr
uv sync --locked
```

ライブラリ本体は Python 3.10 以上の標準ライブラリだけを使用します。
開発ツールは `pyproject.toml` の `dev` グループで管理します。
開発ツールを追加するときは `uv add --dev` を使い、`uv.lock` も一緒にコミットしてください。

## 変更を検証する

リポジトリのルートで実行してください。仮想環境の有効化は不要です。

```sh
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
uv run --locked python -m unittest discover -s tests -v
```

フォーマットを修正するには `uv run ruff format .` を実行します。
カバレッジを確認するときは、テストを次のように実行します。

```sh
uv run --locked coverage run -m unittest discover -s tests -v
uv run --locked coverage report
```

CI では Python 3.10 から 3.15 までの各バージョンでテストします。
ローカルで別のバージョンを試す場合は、例えば次のように指定します。

```sh
uv run --locked --python 3.10 python -m unittest discover -s tests -v
```

## 配布物を確認する

`uv build --no-sources` を実行すると、`dist/` にソース配布物（sdist）と wheel が生成されます。
CI ではそれぞれを新しい仮想環境にインストールし、開発環境のソースに頼らずに
テストが通ることを確認します。README の Python 使用例は各コードブロックを独立して実行します。
配布前の検査、タグとバージョンの照合、公開先の設定は[リリース手順](docs/releasing.md)を参照してください。

## 変更を提出する

- 実装は `src/yamlgreipr/`、テストは `tests/` に置いてください。
- テストファイルには `test_*.py` という名前を付けます。テスト用のサブディレクトリには
  `__init__.py` を置き、unittest が検出できるようにします。
- ドキュメントは日本語、コメント、docstring、例外メッセージは英語で記述します。
- 公開 API や読み込み結果を変更する場合は、[README](README.md)、[読み込み API](docs/api.md)、関連するテストを実装に合わせてください。
- コミットは変更目的ごとに分け、`test: check package metadata` のように英語で要約します。
- プルリクエストには変更の目的、検証手順、結果を記載してください。
