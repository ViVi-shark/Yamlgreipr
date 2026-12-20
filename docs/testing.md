# テスト方針

M3 では [パッケージ](../tests/test_package.py)、[共通データ型](../tests/unit) と
[テストランナー](../tests/conformance/test_runner.py) を検証する。
M4 は [Reader の単体テスト](../tests/unit/test_reader.py) と
[入力形式の比較テスト](../tests/conformance/test_reader.py) を追加した。
M5 では [字句解析](../tests/unit/test_scanner.py)、[構文解析](../tests/unit/test_parser.py)、
[イベント列と異常系の比較](../tests/conformance/test_parser.py) を追加した。
M6 では [Composer の単体テスト](../tests/unit/test_composer.py) と
[グラフとイベントの照合](../tests/conformance/test_composer.py) を追加した。
M7 で [タグ解決](../tests/unit/test_resolver.py)、[キーの等価性](../tests/unit/test_keys.py)、
[Core スキーマでの検査](../tests/conformance/test_resolution.py) を追加した。
M8 で [Python の値の構築](../tests/unit/test_constructor.py)、
[公開 API](../tests/integration/test_api.py)、[値の比較](../tests/conformance/test_values.py) を追加した。
M9 の [検証報告](validation.md) には公式 HTML の照合手順、実測値、既知の制限を記載した。

## 実行方法と配置

標準ライブラリの `unittest` を使う。リポジトリのルートで実行する。

```sh
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
```

通常のテスト中に外部サービスへの接続を要求しない。テスト用の各サブディレクトリに
`__init__.py` を置き、全対応 Python で同じテストが検出されるようにする。
静的検査と配布物の確認は [開発ガイド](../CONTRIBUTING.md) を参照。

| 配置（予定を含む） | 主な検証対象 | 判定方法 |
|---|---|---|
| `tests/unit/` | Reader、Scanner、Parser、Composer、Resolver、Constructor | 次段階から独立して、位置、トークン、イベント、参照、タグ、値を比較する |
| `tests/integration/` | [読み込み API](api.md) | 文字列・バイト列・ファイルの同値性、例外、警告、イテレータの寿命を確認する |
| `tests/conformance/` | 仕様書の例と YAML Test Suite | 規則番号・例番号とケース ID を記録し、解析段階ごとに集計する |
| `tests/fixtures/` | 入力と期待結果 | 改行、末尾空白、BOM を維持する。バイト位置の試験ではバイナリで読み込む |

## Reader の検証

```sh
uv run --locked python -m unittest tests.unit.test_reader tests.conformance.test_reader
```

BOM 付き・なしの入力、短い入力、不完全な符号単位、引用内外の文字の境界、
混在する改行、先読みと末尾、エラー位置、ファイルの所有権を検査する。
さらに固定データの 402 件を BOM 付きの UTF-8、UTF-16LE・BE、UTF-32LE・BE に変換し、
正規化後の内容と原文末尾の文字位置・バイト位置を照合する。
この 2,010 通りの検査は入力処理に限定し、構文の正否は判定しない。

## Composer の検証

```sh
uv run --locked python -m unittest tests.unit.test_composer tests.conformance.test_composer
```

単体テストでは同じ名前の再定義、自己参照、複数のコレクションを経由する循環、
未定義・前方・文書間の参照を検査する。テスト用のタグ解決関数を渡し、参照のたびに
タグを解決し直さないことも確認する。

固定データの正常系 308 件（334 文書）について、合成したグラフを入力順にたどり、
Parser のイベント列と照合する。ノードの種類、スカラーの内容、明示タグ、出現位置、
キーと値の順序を比較する。エイリアスでは同じノードを指すことを確認し、参照先には
再び入らない。これらは通常のテストに含め、下記の Python の値の合格数には加えない。

## スキーマとキーの検証

```sh
uv run --locked python -m unittest tests.unit.test_resolver tests.unit.test_keys tests.conformance.test_resolution
```

3 スキーマでの平文と空ノードの解決、単独の `!`、明示タグとノードの組み合わせを検査する。
キーについては基数・指数・精度・特殊値に加え、複合キーの順序、エイリアス、循環、
深さ 1,100 の入れ子、共有部分グラフを繰り返し参照する場合を確認する。

固定データの構文上有効な 308 件には、Core で受理する 290 件、未対応タグを含む 16 件、
キーが重複する 2 件がある。未対応タグには `unknown_tag` を期待する。
空のキーが重複する `2JQS`、同じシーケンスを再びキーとして参照する `X38W` では
`duplicate_key` と両方のキーの位置を検査する。この検査は構文と Python の値の集計から独立している。

## Python の値と公開 API の検証

```sh
uv run --locked python -m unittest tests.unit.test_constructor tests.integration.test_api tests.conformance.test_values
```

型と値、共有参照、循環、キーの衝突、数値の変換上限を確認する。
公開 API は文字列と各符号化方式のバイト列、テキストとバイナリのファイルで照合する。
複数文書では入力を読む時点、途中で反復をやめたときの挙動、後続文書での失敗、
同じデコーダーでの複数の反復が互いに影響しないことを検査する。

## M10 の公開 API とパッケージ構成の確認

[読み込み API](api.md) の公開名 7 件、4 関数と `YAMLDecoder` の引数・既定値、
`decode` と `decode_all` の呼び出し方、戻り値の型、例外の継承関係を
[公開 API のテスト](../tests/integration/test_api.py) で確認する。
`read()` だけを持つオブジェクトの例も含め、実行時のテストと mypy の両方を通す。

[パッケージのテスト](../tests/test_package.py) は配布名、対象 Python、著者、ISC ライセンス、
依存パッケージの有無、型情報を示す `py.typed` を確認する。
また、インストールした各モジュールの import 文を調べ、外部パッケージへの依存と
[内部の依存関係](architecture.md#依存関係)の違反を検出する。
共通の `_model`、`_schema`、`errors.py` から読み込み処理への参照は許可しない。

```sh
uv run --locked python -m unittest tests.integration.test_api tests.test_package
uv run --locked mypy
uv build
```

[CI](../.github/workflows/ci.yml) では wheel とソース配布物（sdist）をそれぞれ新しい環境に
`--no-deps` でインストールし、`python -I` で全テストを実行する。
これにより、開発用の依存パッケージや作業ツリーのソースに頼らずに読み込めることを確認する。

## 初期の受け入れケース

表中の入力は Python の式として示す。テスト名には確認する挙動を英語で書く。

| 段階 | 入力または操作 | 期待結果 |
|---|---|---|
| Reader | `"あ\r\nx".encode("utf-8")` | x の位置は 2 行 1 列、pos 3、bytepos 5 |
| Reader | `b"a: \xff"` | 復号失敗の bytepos は 3 |
| Scanner | `"k: a#b # c\n"` | 値は `a#b`、末尾のコメントを含めない |
| Scanner | `">-\n  a\n  b\n"` | 内容は `"a b"`、末尾改行なし |
| Parser | `"k" * n + ": v"` | 暗黙キーの n が 1024 なら受理、1025 なら構文エラー |
| Parser | `"[a, {b: c}]"` | 配列の中にスカラーと 1 対のマッピング。各開始と終了が対応する |
| Composer | `"&a [*a]"` | 根と第 1 要素の同一性を `assertIs` で確認 |
| Composer | `"--- &a x\n--- *a\n"` | 2 文書目で `undefined_alias` |
| Resolver | `"012"` を 3 スキーマで比較 | Core は `!!int`、JSON は失敗、Failsafe は `!!str` |
| キー検査 | `"{0xB: a, 11: b}"` と `"{true: a, 1: b}"` | 前者は `duplicate_key`、後者はタグが異なるため受理 |
| Constructor | `"{true: a, 1: b}"` | Python の辞書で衝突するため `key_collision` |
| Constructor | `"{[a, b]: c}"` | イベントとグラフは完成し、変換で `unsupported_key` |
| 公開 API | `loads_all("--- ok\n--- [")` | 最初の反復は `"ok"`、次で構文エラー |
| 公開 API | `loads("[{}]", max_depth=1)` | 内側のマッピングで `depth_limit`。上限 2 なら成功 |

型は値と別に検査する。特に `True == 1`、NaN、負のゼロ、循環値は単純な
`assertEqual` だけで判定しない。警告は `assertWarns`、エラーは型・コード・位置で確認する。
ファイルの所有権、反復の途中終了、同一デコーダーでの再試行も検査する。

## YAML Test Suite の実行

```sh
uv run --locked python -m tests.conformance
uv run --locked python -m tests.conformance --json
uv run --locked python -m tests.conformance --strict
```

通常は集計を表示する。`--json` は各 ID の段階・状態・理由を含む配列を出力する。
失敗があれば終了コードは 1。通常モードは未実装を許容し、`--strict` では未実装が
1 件でもあれば 1 を返す。`--stage events` はイベント・構文エラー、`--stage values` は値の
比較だけを集計する。CI では両段階を厳格モードで実行する。
データが欠落・破損している場合はどちらのモードも失敗する。

| 判定段階 | 合格 pass | 既知の差異 known_difference | 失敗 fail | 未実装 pending | 対象外 excluded |
|---|---:|---:|---:|---:|---:|
| イベント・構文エラー | 400 | 2 | 0 | 0 | 0 |
| Python の値 | 261 | 2 | 0 | 0 | 139 |

両段階の既知の差異は同じ 2 件（`JEF9/02`、`L24T/01`）である。
[末尾改行の方針](validation.md#ブロックスカラーの末尾改行)に従い、同梱データはそのまま使う。
上流と異なる結果のうち、[登録したイベント列または文書の値](../tests/conformance/expectations.py)に
その段階の出力全体が一致した場合だけ `known_difference` とし、厳格モードでも失敗に数えない。
別の差異が出た場合は失敗とする。上流と一致するようになった場合も、通常の単体テストで
判定の変化を検出する。更新時は [Issue #118](https://github.com/yaml/yaml-test-suite/issues/118)
と公式正誤表を確認し、登録の要否を再検討する。

各行の母数は同じ 402 件。正常系は 308 件、異常系は 94 件。
JSON との値の比較対象外は異常系 94 件、JSON のない正常系 29 件、Core で未対応のタグを含む
16 件である。未対応タグの 16 件は `unknown_tag` が発生した場合だけ対象外とする。
JSON のない 29 件は [別のテスト](../tests/conformance/test_values.py) で、13 件の Python の値、
14 件の `unsupported_key`、2 件の `duplicate_key` を照合する。
異常系のうち `9MQT/01`、`DK95/01`、`DK95/06` には JSON があるが、エラー指定を優先する。

### パーサーとの接続

[ランナー](../tests/conformance/runner.py) の `run` に次の引数を渡す。

- M5 から `parse` は [実装したパーサー](../src/yamlgreipr/_decoder/parser.py) を既定で呼び出す。
  正常系は [比較用の表記](../tests/conformance/notation.py) と `test.event` を全文比較する。
  異常系は構文・文字・復号のエラーだけを合格とし、未対応タグや変換失敗は合格にしない。
  異常系での診断位置は単体テストで別に検証する。未知の指示や新しいマイナーバージョンに対する
  `UserWarning` は仕様どおりの通知で、構文エラーには含めない。
  ケース `6CK3` などの表記に合わせ、比較用の文字列に限ってタグのパーセント符号化を展開する。
  実際のイベントに含まれるタグは [§5.6](https://yaml.org/spec/1.2.2/#56-miscellaneous-characters)
  に従い、`%21` などの表記をそのまま保持する。
- `load_all` の既定値は文字列を受け取る公開関数 `yamlgreipr.loads_all` で、Core を使用する。
  比較範囲を限定する場合は `value_ids` に ID の集合を渡し、未確認のものは未実装に残す。
  空の JSON は 0 文書、複数の JSON 値は各 1 文書として比較する。
  JSON で表せない同一性や循環は別途単体テストを行う。

### 取得元と更新手順

[YAML Test Suite の data ブランチの固定コミット](https://github.com/yaml/yaml-test-suite/tree/6ad3d2c62885d82fc349026c136ef560838fdf3d)
から入力、名称、イベント、異常系フラグ、比較用 JSON を [JSON Lines 形式](../tests/fixtures/yaml-test-suite/cases.jsonl)
で同梱する。元のディレクトリ名をサブケース番号込みで ID とし、入力中の改行と末尾空白を保つ。
出力用データは含めない。データの著作権表示は [同梱の MIT ライセンス](../tests/fixtures/yaml-test-suite/LICENSE)
を参照。テスト資材はライブラリの配布物には含めない。

固定したアーカイブを再取得する場合だけネットワークが必要になる。
以下はリポジトリのルートで実行する。再生成すると同梱データを上書きする。

```sh
revision=6ad3d2c62885d82fc349026c136ef560838fdf3d
curl -fL "https://codeload.github.com/yaml/yaml-test-suite/tar.gz/$revision" -o yaml-suite.tar.gz
uv run --locked python -m tests.conformance.import_suite yaml-suite.tar.gz
uv run --locked python -m tests.conformance
```

アーカイブと生成物の SHA-256 は [fixtures.py](../tests/conformance/fixtures.py) に固定する。
更新時は上流の変更とライセンスを確認してからコミットとアーカイブのハッシュを更新し、
[取り込み処理](../tests/conformance/import_suite.py) を実行する。ID の増減、期待値の変更、
生成物のハッシュを確認してから検証値・件数・この文書を更新する。
仕様との不一致は [仕様対応表](conformance.md) に根拠とともに記録する。

## 回帰と堅牢性

不具合は再現する最小入力を先に追加してから修正する。深い入れ子、広いコレクション、
多数の同一参照、切れたエスケープ、空ノード列を試す。停止性の確認には時間制限付きの
別プロセスを使い、循環グラフは参照をたどる回数を制限して検査する。
[入力を生成するテスト](../tests/integration/test_robustness.py) は固定シードと 60 秒の上限を使う。
[境界テスト](../tests/conformance/test_boundaries.py) では暗黙キー、Unicode エスケープ、
ブロックスカラー、JSON との相互運用などを確認する。これらは通常のテストに含める。
公式 HTML との照合と性能測定は [検証報告](validation.md) の手順で別途実施する。
