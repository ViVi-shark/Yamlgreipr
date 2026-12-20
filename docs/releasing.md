# リリース手順

配布名は `yamlgreipr`。バージョンは [pyproject.toml](../pyproject.toml) の `project.version` を使う。
検証だけなら PyPI のアカウントや公開権限は不要である。

## 公開前の確認

1. [README](../README.md)、[読み込み API](api.md)、[利用上の制限](validation.md) が実装と一致することを確認する。
2. `uv version --short` で対象のバージョンを確認する。
3. リポジトリのルートで次のコマンドを実行し、空のディレクトリに wheel とソース配布物（sdist）を生成する。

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

### 公開先の設定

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

## タグを指定した公開

以下の手順では、CI が成功したコミットに対応するタグを指定する。
対象のコミットをチェックアウトし、`uv version --short` が返すバージョンとタグの対応を確認する。

```sh
version=$(uv version --short)
tag="v$version"
git rev-parse HEAD
git rev-parse "$tag^{commit}"
```

両方のコミット ID が一致し、タグが GitHub 上に存在することを確認する。
次のコマンドはそれぞれ指定したサービスに実際にアップロードする。

| 公開先 | GitHub CLI のコマンド |
|---|---|
| TestPyPI | `gh workflow run release.yml --ref "$tag" -f target=testpypi` |
| PyPI | `gh workflow run release.yml --ref "$tag" -f target=pypi` |

Actions の実行結果で `publish` ジョブの成功を確認する。
TestPyPI からインストールして動作を確かめるには、次のコマンドを使う。

```sh
uv run --isolated --no-project --no-cache --default-index https://test.pypi.org/simple/ \
    --with "yamlgreipr==$version" python -I -c 'import yamlgreipr as y; assert y.loads("a: 1") == {"a": 1}'
```

PyPI の場合は取得先を `https://pypi.org/simple/` に変える。
プロジェクトページで説明、ライセンス、両形式のファイルとハッシュを照合する。

## 公式資料

- [uv のビルドと公開](https://docs.astral.sh/uv/guides/package/)
- [PyPI の Trusted Publisher 登録](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
- [GitHub Environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments)
