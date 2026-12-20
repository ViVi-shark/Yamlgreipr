# リリース手順

Yamlgreipr は `yamlgreipr` という名前で wheel とソース配布物（sdist）を提供する。
バージョンは [pyproject.toml](../pyproject.toml) の `project.version` を基準とする。
以下は初版 `0.1.0` の例である。検証には PyPI のアカウントも公開権限も必要ない。

## 0.1.0 の準備状況

2026 年 12 月 21 日に Milestone 10 のリリース準備として以下を確認した。
この記録には外部サービスへのアップロードやアカウント設定は含まない。

| 項目 | 確認結果 |
|---|---|
| [公開 API](api.md)・日本語資料 | 公開名 7 件と呼び出し方を照合。README の使用例 3 件を両形式のインストール後に実行 |
| 型情報 | 両形式に `py.typed` を同梱し、それぞれの環境を参照した mypy の検査に合格 |
| ライセンス・依存関係 | ISC（ViVi）の原文と両形式のライセンスが一致。実行時の外部依存は 0 件 |
| 配布物 | wheel と sdist のソースと型マーカーが一致。同一環境での再ビルドで両形式の SHA-256 が一致 |
| インストール | Python 3.12 のクリーンな仮想環境 2 つで、それぞれ 159 テストに合格 |
| リリース設定 | GitHub Actions の設定と[変更履歴](../CHANGELOG.md)を整備。PyPI と TestPyPI の送信前検査に合格 |

YAML Test Suite との差異 2 件は[末尾改行の方針](validation.md#ブロックスカラーの末尾改行)に従って別に集計する。

## 公開前の確認

1. [読み込み API](api.md)、[README](../README.md)、[変更履歴](../CHANGELOG.md) を見直す。
   既知の差異や制限が変わった場合は[検証報告](validation.md)も更新する。
2. `uv version --short` で対象のバージョンを確認する。次版では `uv version` で変更して
   `uv.lock` と合わせてコミットする。
3. リポジトリのルートで次の検査を行う。ビルド先には今回の配布物だけを置く。

```sh
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
uv run --locked python -m unittest discover -s tests
uv run --locked python -m tests.conformance --strict
out=$(mktemp -d)
uv build --no-sources --out-dir "$out"
uv publish --dry-run --trusted-publishing never --no-attestations "$out"/*.whl "$out"/*.tar.gz
```

`--dry-run` はアップロードしない。アカウントの権限やプロジェクト名の取得可否は確認できない。
上の `out` を使い、各配布物を別々の仮想環境にインストールする。以下は Linux の例である。

```sh
for file in "$out"/*.whl "$out"/*.tar.gz; do
    envdir=$(mktemp -d)
    uv venv "$envdir/venv"
    python="$envdir/venv/bin/python"
    uv pip install --python "$python" --no-deps "$file"
    uv pip check --python "$python"
    uv run --locked mypy --no-incremental --python-executable "$python" tests/integration/test_api.py
    "$python" -I -m unittest discover -s tests
done
```

[CI](../.github/workflows/ci.yml) は Python 3.10〜3.15 のテストに加え、配布物の検査を行う。
両形式に原本と同じ ISC ライセンスと `py.typed` が含まれること、外部依存がないこと、
インストールしたライブラリで README の例が動くことを確認する。
`main` への反映後は Actions の実行結果から `distributions` を取得できる。
展開したディレクトリで `sha256sum --check SHA256SUMS` を実行すると、両ファイルを照合できる。

## GitHub Actions の設定

[Release](../.github/workflows/release.yml) は手動実行専用である。
ブランチへの push、タグの作成、GitHub Release の作成ではパッケージを公開しない。

| `target` | 対象 | 処理 |
|---|---|---|
| `verify`（既定） | ブランチまたは対象タグ | CI を実行して配布物を保存 |
| `testpypi` | 対象タグ | CI 成功後に TestPyPI へ送信 |
| `pypi` | 対象タグ | CI 成功後に PyPI へ送信 |

タグは `v` とパッケージのバージョンを連結した名前にする。違うタグでは検査が失敗する。
ブランチを選んだ場合、公開ジョブはスキップされる。
検証だけを実行するには GitHub Actions の「Release」で `verify` を選ぶか、GitHub CLI で次を実行する。

```sh
gh workflow run release.yml --ref main -f target=verify
```

### 初回公開前の設定

1. リポジトリの [Environments](https://github.com/ViVi-shark/Yamlgreipr/settings/environments) に
   `testpypi` と `pypi` を作る。デプロイ対象はタグ `v*` に絞り、本番の承認者も必要に応じて設定する。
2. [TestPyPI](https://test.pypi.org/manage/account/publishing/) と
   [PyPI](https://pypi.org/manage/account/publishing/) でそれぞれ Trusted Publisher を登録する。
   新規プロジェクトには Pending Publisher を使う。既存の場合はプロジェクトの設定から登録する。

| 設定項目 | 値 |
|---|---|
| PyPI Project Name | `yamlgreipr` |
| Owner | `ViVi-shark` |
| Repository name | `Yamlgreipr` |
| Workflow name | `release.yml` |
| Environment name | TestPyPI は `testpypi`、PyPI は `pypi` |

公開ジョブだけが `id-token: write` を持つ。リポジトリに長期 API トークンを保存しない。
同じ実行で検査した配布物を取得して SHA-256 を照合し、再ビルドせずに送信する。

## 公開する場合の操作

1. 公開日と配布状況を変更履歴と README に反映し、CI が成功したコミットに
   `v0.1.0` タグを作成する。タグの参照先と公開予定のコミットが一致することを確認する。
2. TestPyPI で試すときは `gh workflow run release.yml --ref v0.1.0 -f target=testpypi` を実行する。
   実行結果で公開ジョブの成功を確認し、別の環境でインストールする。

   ```sh
   uv run --isolated --no-project --no-cache --default-index https://test.pypi.org/simple/ \
       --with yamlgreipr==0.1.0 python -I -c 'import yamlgreipr as y; assert y.loads("a: 1") == {"a": 1}'
   ```

3. 本番公開時だけ `gh workflow run release.yml --ref v0.1.0 -f target=pypi` を実行する。
   [PyPI のプロジェクトページ](https://pypi.org/project/yamlgreipr/) で説明、ライセンス、
   2 形式のファイルとハッシュを確認し、上のコマンドの取得先を `https://pypi.org/simple/` に変えて試す。
4. 対象タグの GitHub Release に変更履歴の要点、既知の制限、PyPI へのリンクを記載する。
   公開済みのファイルに修正が必要なら、次のバージョンを作成する。

参考にした公式資料は [uv のビルドと公開](https://docs.astral.sh/uv/guides/package/)、
[PyPI の初回登録](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)、
[GitHub Environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments)。
