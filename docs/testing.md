# テスト方針

標準ライブラリの `unittest` で各処理段階と公開 API を検査する。
YAML Test Suite の期待値との一致、仕様本文との照合、性能の測定は別々に扱う。
[仕様対応表](conformance.md)には規則ごとの実装とテスト、[利用上の制限](validation.md)には解釈が分かれる入力例を示す。

## 実行方法と配置

リポジトリのルートで実行する。

```sh
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
```

通常のテスト中に外部サービスへの接続を要求しない。テスト用の各サブディレクトリに
`__init__.py` を置き、全対応 Python で同じテストが検出されるようにする。
静的検査と配布物の確認は [開発ガイド](../CONTRIBUTING.md) を参照。

| 配置 | 主な検証対象 | 判定方法 |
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

### 公開名とパッケージ構成

[読み込み API](api.md) の公開名 14 件、読み込み用の 4 関数と `YAMLDecoder` の引数・既定値、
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
uv build --no-sources
```

[CI](../.github/workflows/ci.yml) では wheel とソース配布物（sdist）をそれぞれ新しい環境に
`--no-deps` でインストールし、`python -I` で全テストを実行する。
[README](../README.md) の Python コードブロックは、それぞれ独立した名前空間で実行する。
mypy の `--python-executable` にインストール先の Python を指定し、利用者側から型情報を参照できることも確認する。
配布物の検査と公開先の設定は[リリース手順](releasing.md)を参照。

## ハイライトの検証

```sh
uv run --locked python -m unittest tests.integration.test_highlight tests.integration.test_analysis tests.integration.test_recovery tests.integration.test_session tests.conformance.test_highlight
```

3 スキーマでの型判定、複合キーの入れ子、引用符とエスケープ、原文位置、引数の検査を行う。
固定データの正常系では範囲の順序、重複、改行の除外、隣接範囲の結合を調べ、
表示範囲を指定した結果を全文から切り出した結果と比較する。異常系でも範囲の順序と切り出しを検査し、
94 件それぞれの後に別の文書を追加してキーと値を認識できることを確認する。
編集中の入力は、引用符やエスケープを含む原文を 1 文字ずつ伸ばして検査する。

`analyze` は構文解析の回数とノードごとの型判定回数を検査し、固定データ全件について
`loads` の値または例外、成功時には `highlight` の範囲と照合する。
JSON の項目と整形、UTF-8・UTF-16 の座標、BOM や絵文字を含む原文の変換も検査する。

`HighlightSession` では固定データ全件を 2 文書の間に挿入してから置き換え、
編集ごとに全文と表示範囲の両方で `highlight` の結果と照合する。3 スキーマでのインデント変更、
複数行スカラー、構文エラーの修正、文書境界の変更も検査する。
上位の項目を 1 件編集したときは Scanner が読み取るスカラー数を数え、前後の再利用を確認する。

## 代表的な受け入れケース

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

同梱の 402 件に対する各段階の期待件数は次のとおり。

| 判定段階 | 合格 pass | 既知の差異 known_difference | 失敗 fail | 未実装 pending | 対象外 excluded |
|---|---:|---:|---:|---:|---:|
| イベント・構文エラー | 400 | 2 | 0 | 0 | 0 |
| Python の値 | 261 | 2 | 0 | 0 | 139 |

両段階の既知の差異は同じ 2 件（`JEF9/02`、`L24T/01`）である。
[末尾改行の方針](validation.md#ブロックスカラーの末尾改行)に従い、同梱データはそのまま使う。
上流と異なる結果のうち、[登録したイベント列または文書の値](../tests/conformance/expectations.py)に
その段階の出力全体が一致した場合だけ `known_difference` とし、厳格モードでも失敗に数えない。
別の差異が出た場合は失敗とする。上流と一致するようになった場合も、通常の単体テストで
判定の変化を検出する。

各行の母数は同じ 402 件。正常系は 308 件、異常系は 94 件。
JSON との値の比較対象外は異常系 94 件、JSON のない正常系 29 件、Core で未対応のタグを含む
16 件である。未対応タグの 16 件は `unknown_tag` が発生した場合だけ対象外とする。
JSON のない 29 件は [別のテスト](../tests/conformance/test_values.py) で、13 件の Python の値、
14 件の `unsupported_key`、2 件の `duplicate_key` を照合する。
異常系のうち `9MQT/01`、`DK95/01`、`DK95/06` には JSON があるが、エラー指定を優先する。

### パーサーとの接続

[ランナー](../tests/conformance/runner.py) の `run` に次の引数を渡す。

- `parse` は [パーサー](../src/yamlgreipr/_decoder/parser.py) を既定で呼び出す。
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

## 仕様書との照合

[照合ツール](../tests/conformance/audit.py) は生成規則 211 件の番号・所属節を[仕様対応表](conformance.md)と比較し、
掲載例 132 件（正常例 123 件、異常例 9 件）の構文を検査する。
公式 HTML を取得してリポジトリのルートで実行する。

```sh
curl -fLsS https://yaml.org/spec/1.2.2/ -o .venv/yaml-1.2.2.html
uv run --locked python -m tests.conformance.audit .venv/yaml-1.2.2.html
```

HTML の SHA-256 が固定値と異なる場合は照合を停止する。
例中の可視化記号を空白、タブ、BOM などに戻し、例 6.9 のファイル末尾表記を除去する。
例 7.22 の長いキーの省略部分は 1,025 文字で置き換える。
異常例は 5.2、5.10、5.14、6.15、6.17、6.25、6.27、7.22、8.3 である。
複数の誤りを含む例では最初の構文エラーまでを検査する。掲載例の出力欄は値の比較に使わない。

## 境界条件と堅牢性

[境界テスト](../tests/conformance/test_boundaries.py) では暗黙キー、Unicode エスケープ、
ブロックスカラー、JSON との相互運用などを確認する。
[堅牢性のテスト](../tests/integration/test_robustness.py) は別プロセスで実行し、制限時間を 60 秒とする。
固定シードで生成した文字列とバイト列を各 5,000 件、UTF-8・16・32 の入力を各バイト位置で切ったデータ、
深い入れ子や循環を含む参照を使って、処理が終了し、失敗時の診断位置が入力の範囲に収まることを確認する。

## 処理時間とメモリの測定

```sh
uv run --locked python -m tests.benchmark --size 1000 --repeat 5
```

[測定プログラム](../tests/benchmark.py) は、マッピングの対、シーケンスの要素、リテラルの行、
独立した文書、同一ノードへの参照を、それぞれ指定件数とその 2 倍の件数で生成する。
各入力で予備実行の後、`loads_all` を最後まで反復する時間の中央値をミリ秒で表示する。
文書の値は反復中に蓄積しない。

メモリは別の実行で `tracemalloc` が記録する追加割り当てのピークを KiB で示す。
入力文字列やプロセス全体の常駐メモリは含まない。測定値は環境に依存するため、CI の合否判定には使わない。

### ハイライトと構文エラーからの復帰

```sh
uv run --locked python -m tests.benchmark --highlight --size 2500 --repeat 3
```

全文の範囲を取得する `full` と、末尾 512 コードポイントを指定する `window` を比較する。
`mapping` は正常なマッピング、`flow` は閉じていない配列、`quoted` はエスケープを含む
閉じていない二重引用、`recovery` は閉じていない配列と正常なキー・値を交互に並べた入力である。

CPython 3.12.16、Linux x86_64 での測定例を示す。各行は 5,000 件の結果である。

| 入力 | 文字数 | 全文 ms | 末尾 ms | 全文ピーク KiB | 末尾ピーク KiB |
|---|---:|---:|---:|---:|---:|
| `mapping` | 67,780 | 355.89 | 337.44 | 4,181.5 | 33.6 |
| `flow` | 15,006 | 212.30 | 107.82 | 2,415.0 | 84.7 |
| `quoted` | 20,006 | 47.61 | 28.63 | 1,607.7 | 746.9 |
| `recovery` | 100,000 | 1,210.71 | 1,289.01 | 10,530.1 | 150.1 |

表示範囲を絞ると保存する範囲の数は減る。構文を判断するために入力全体を読むので、
処理時間は必ずしも短くならない。長いスカラーでは本文を復元するためのメモリも必要になる。

### エディターでの反復編集

```sh
uv run --locked python -m tests.benchmark --session --size 2500 --repeat 5
```

マッピング中央の値を 2 通りの文字列で交互に置き換え、毎回全文のハイライトを取得する。
比較用に通常の `highlight`、セッションの初回、原文を変更せず末尾 512 コードポイントを
再表示した場合も測定する。CPython 3.12.16、Linux x86_64 での 5,000 件の測定例を示す。

| 操作 | 中央値 ms | 追加割り当てのピーク KiB |
|---|---:|---:|
| `fresh` 通常の全文解析 | 496.679 | 4,181.1 |
| `cold` セッションの初回 | 685.637 | 4,481.3 |
| `window` 変更なしの再表示 | 0.068 | 3.0 |
| `replace` 同じ文字数の値に置換 | 3.363 | 616.4 |
| `resize` 異なる文字数の値に置換 | 15.955 | 1,224.5 |

初回には全文の範囲と再開位置を記録する。再表示と置換のメモリ測定には、すでに保持している
前回分を含まない。文字数が変わる置換では、後続の範囲の座標の更新にも時間とメモリを使う。
