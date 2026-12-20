# YAML 1.2.2 仕様対応表

基準は [YAML 1.2.2](https://yaml.org/spec/1.2.2/) とする。第 1・2 章は用語と例の参照に使い、
第 3〜10 章の読み込みに関する各規則と、実装・テストの対応を示す。

## 表の読み方

規則番号は両端を含む。主担当は[パーサーの構成](architecture.md)にある各処理段階を指す。
実装とテストの欄にはソースへのリンクを示し、括弧内には YAML Test Suite のケース ID を示す。
[対応表のテスト](../tests/conformance/test_audit.py)で規則番号の欠番・重複とケース ID を検査する。

この表は各規則の処理箇所と代表的な検査を示す。すべての入力に対する完全準拠は保証しない。
[利用上の制限と仕様の解釈](validation.md)、[YAML Test Suite の判定方法](testing.md#yaml-test-suite-の実行)も参照。

## 第3・4章　処理モデルと記法

| 節 | 設計への反映 | 実装とテスト |
|---|---|---|
| [3.1](https://yaml.org/spec/1.2.2/#31-processes) | 解析・合成・構築を分離。書き出しは対象外 | [イベント生成](../src/yamlgreipr/_decoder/parser.py) と [参照の接続](../src/yamlgreipr/_decoder/composer.py) を実装。[タグ解決](../src/yamlgreipr/_decoder/resolver.py) と [値の構築](../src/yamlgreipr/_decoder/constructor.py) を [公開 API](../src/yamlgreipr/_decoder/decoder.py) に接続 |
| [3.2](https://yaml.org/spec/1.2.2/#32-information-models) | [グラフと等価性](data-model.md) | [同一性、キー順序、タグ](../tests/unit/test_model.py) と [参照の共有・循環・再定義](../tests/unit/test_composer.py) を確認。[正規形と複合キーの等価性](../tests/unit/test_keys.py) を検査 |
| [3.3](https://yaml.org/spec/1.2.2/#33-loading-failure-points) | [例外設計](error-handling.md) | [位置と例外属性](../tests/unit/test_positions.py) を確認。復号、文字、構文、深さ超過、未定義の参照、タグの誤り、キーの重複・循環を検出。[文書数と変換時のエラー](../tests/integration/test_api.py) も検査 |
| [4.1](https://yaml.org/spec/1.2.2/#41-production-syntax) | 選択・反復・先読みの意味を維持 | [先読みの前後で入力位置が不変](../tests/unit/test_scanner.py) であることを確認 |
| [4.2](https://yaml.org/spec/1.2.2/#42-production-parameters) | インデント n、文脈 c、末尾改行 t | [キーと値の文脈、字下げ幅、末尾改行の組み合わせ](../tests/conformance/test_boundaries.py) を検査 |
| [4.3](https://yaml.org/spec/1.2.2/#43-production-naming-conventions) | 複雑な処理の英語コメントに規則番号を記す | [公式 HTML との照合](../tests/conformance/audit.py) で節と規則番号の対応を確認 |

## 第5章　文字

| 節 | 規則 | 主担当 | 検証する境界・例 | 実装とテスト |
|---|---|---|---|---|
| [5.1](https://yaml.org/spec/1.2.2/#51-character-set) | 1–2 | Reader/Scanner | 文字集合と引用内の許容範囲、制御文字 | [quoted](../src/yamlgreipr/_decoder/scalars.py)・[テスト](../tests/unit/test_scanner.py)（9SHH, 5TRB） |
| [5.2](https://yaml.org/spec/1.2.2/#52-character-encodings) | 3 | Reader | 例 5.1・5.2、UTF-8・16・32、BOM、LE・BE | [判定](../src/yamlgreipr/_decoder/encoding.py)・[BOM の消費](../src/yamlgreipr/_decoder/reader.py)・[単体テスト](../tests/unit/test_reader.py)・[入力比較](../tests/conformance/test_reader.py) |
| [5.3](https://yaml.org/spec/1.2.2/#53-indicator-characters) | 4–23 | Scanner | 指示文字と予約文字、先頭の記号と内容の区別 | [symbol](../src/yamlgreipr/_decoder/scanner.py)・[テスト](../tests/unit/test_scanner.py)（S9E8, UDR7, 5BVJ） |
| [5.4](https://yaml.org/spec/1.2.2/#54-line-break-characters) | 24–28 | Reader | CR・LF・CRLF、NEL・LS・PS、BOM と通常文字の区別 | [改行認識](../src/yamlgreipr/_decoder/encoding.py)・[位置追跡](../src/yamlgreipr/_decoder/reader.py)・[単体テスト](../tests/unit/test_reader.py) |
| [5.4](https://yaml.org/spec/1.2.2/#54-line-break-characters) | 29–30 | Reader/Scanner | 内容に含む改行と区切りの改行 | [block](../src/yamlgreipr/_decoder/scalars.py)・[テスト](../tests/unit/test_scanner.py)（A6F9, K858） |
| [5.5](https://yaml.org/spec/1.2.2/#55-white-space-characters) | 31–34 | Scanner | 空白とタブ、非空白文字の境界 | [separate](../src/yamlgreipr/_decoder/scanner.py)・[テスト](../tests/unit/test_scanner.py)（J3BT, 6BCT） |
| [5.6](https://yaml.org/spec/1.2.2/#56-miscellaneous-characters) | 35–40 | Scanner | ASCII 数字、URI の % エスケープとタグの文字集合 | [expand](../src/yamlgreipr/_decoder/directives.py)・[テスト](../tests/unit/test_parser.py)（6CK3, CC74） |
| [5.7](https://yaml.org/spec/1.2.2/#57-escaped-characters) | 41–62 | Scanner | 二重引用の全エスケープ、桁不足と不正なコードポイント | [_escape](../src/yamlgreipr/_decoder/scalars.py)・[テスト](../tests/unit/test_scanner.py)（G4RS, 55WF） |

## 第6章　構造

| 節 | 規則 | 主担当 | 検証する境界・例 | 実装とテスト |
|---|---|---|---|---|
| [6.1](https://yaml.org/spec/1.2.2/#61-indentation-spaces) | 63–65 | Scanner/Parser | 兄弟の字下げ、インデントのタブを拒否 | [_block](../src/yamlgreipr/_decoder/parser.py)・[テスト](../tests/unit/test_parser.py)（6HB6, 4EJS） |
| [6.2](https://yaml.org/spec/1.2.2/#62-separation-spaces) | 66 | Scanner | 区切りとしてのタブは受理 | [separate](../src/yamlgreipr/_decoder/scanner.py)・[テスト](../tests/unit/test_scanner.py)（6BCT） |
| [6.3](https://yaml.org/spec/1.2.2/#63-line-prefixes) | 67–69 | Scanner | ブロックとフローの行頭空白 | [_continuation](../src/yamlgreipr/_decoder/scalars.py)・[テスト](../tests/unit/test_scanner.py)（4ZYM, DK95/01） |
| [6.4](https://yaml.org/spec/1.2.2/#64-empty-lines) | 70 | Scanner | 字下げされた空行と内容の区別 | [block](../src/yamlgreipr/_decoder/scalars.py)・[テスト](../tests/unit/test_scanner.py)（5GBF, XV9V） |
| [6.5](https://yaml.org/spec/1.2.2/#65-line-folding) | 71–74 | Scanner | 改行 1 個と空行を挟む場合の折り畳み | [_fold](../src/yamlgreipr/_decoder/scalars.py)・[テスト](../tests/unit/test_scanner.py)（K527, TL85） |
| [6.6](https://yaml.org/spec/1.2.2/#66-comments) | 75–79 | Scanner | a#b と a #b、末尾コメント | [separate](../src/yamlgreipr/_decoder/scanner.py)・[テスト](../tests/unit/test_scanner.py)（5NYZ, 8G76, SU5Z） |
| [6.7](https://yaml.org/spec/1.2.2/#67-separation-lines) | 80–81 | Scanner/Parser | 行をまたぐ区切り、暗黙キー内の改行 | [separate](../src/yamlgreipr/_decoder/scanner.py)・[テスト](../tests/unit/test_scanner.py)（P94K, Q9WF） |
| [6.8](https://yaml.org/spec/1.2.2/#68-directives) | 82–85 | Parser | 未知の指示の警告、行頭以外の % | [directive](../src/yamlgreipr/_decoder/scanner.py)・[テスト](../tests/unit/test_scanner.py)（6LVF, 2LFX） |
| [6.8.1](https://yaml.org/spec/1.2.2/#681-yaml-directives) | 86–87 | Parser | 1.1・1.2・1.3・2.0、二重宣言 | [add](../src/yamlgreipr/_decoder/directives.py)・[テスト](../tests/unit/test_parser.py)（BEC7, SF5V） |
| [6.8.2](https://yaml.org/spec/1.2.2/#682-tag-directives) | 88 | Parser | TAG の宣言と文書境界でのリセット | [add](../src/yamlgreipr/_decoder/directives.py)・[テスト](../tests/unit/test_parser.py)（U3C3, QLJ7） |
| [6.8.2.1](https://yaml.org/spec/1.2.2/#6821-tag-handles) | 89–92 | Parser | 既定・名前付きハンドルと未宣言の使用 | [expand](../src/yamlgreipr/_decoder/directives.py)・[テスト](../tests/unit/test_parser.py)（9WXW, P76L, CC74） |
| [6.8.2.2](https://yaml.org/spec/1.2.2/#6822-tag-prefixes) | 93–95 | Parser | ローカルとグローバルの接頭辞 | [add](../src/yamlgreipr/_decoder/directives.py)・[テスト](../tests/unit/test_parser.py)（5TYM, Z9M4） |
| [6.9](https://yaml.org/spec/1.2.2/#69-node-properties) | 96 | Parser | タグとアンカーの両順序、同じ属性の重複 | [_property](../src/yamlgreipr/_decoder/parser.py)・[テスト](../tests/unit/test_parser.py)（HMQ5, 4JVG） |
| [6.9.1](https://yaml.org/spec/1.2.2/#691-node-tags) | 97–100 | Parser/Resolver | 完全表記、短縮表記、単独の ! | [expand](../src/yamlgreipr/_decoder/directives.py)・[テスト](../tests/unit/test_parser.py)（7FWL, 6CK3, S4JQ） |
| [6.9.2](https://yaml.org/spec/1.2.2/#692-node-anchors) | 101–103 | Scanner/Parser | 空のアンカー名、フロー区切りの直前 | [property_token](../src/yamlgreipr/_decoder/scanner.py)・[テスト](../tests/unit/test_scanner.py)（JS2J, Y2GN） |

## 第7章　フロー形式

| 節 | 規則 | 主担当 | 検証する境界・例 | 実装とテスト |
|---|---|---|---|---|
| [7.1](https://yaml.org/spec/1.2.2/#71-alias-nodes) | 104 | Parser/Composer | エイリアスの構文と直近の先行アンカーへの参照 | [_atom](../src/yamlgreipr/_decoder/parser.py)・[Composer](../src/yamlgreipr/_decoder/composer.py)・[グラフの照合](../tests/conformance/test_composer.py)（3GZX, X38W, SR86） |
| [7.2](https://yaml.org/spec/1.2.2/#72-empty-nodes) | 105–106 | Parser/Resolver | 値の省略と引用した空文字列 | [_empty](../src/yamlgreipr/_decoder/parser.py)・[テスト](../tests/unit/test_parser.py)（WZ62, FRK4） |
| [7.3.1](https://yaml.org/spec/1.2.2/#731-double-quoted-style) | 107–116 | Scanner/Parser | 二重引用の行継続と暗黙キーの単一行制約 | [quoted](../src/yamlgreipr/_decoder/scalars.py)・[テスト](../tests/unit/test_scanner.py)（NP9H, 7A4E, 7LBH） |
| [7.3.2](https://yaml.org/spec/1.2.2/#732-single-quoted-style) | 117–125 | Scanner/Parser | 単一引用符の二重化と複数行 | [quoted](../src/yamlgreipr/_decoder/scalars.py)・[テスト](../tests/unit/test_scanner.py)（4GC6, PRH3, D49Q） |
| [7.3.3](https://yaml.org/spec/1.2.2/#733-plain-style) | 126–135 | Scanner/Parser | コロン直後の空白、URL、フロー内のカンマ | [plain](../src/yamlgreipr/_decoder/scalars.py)・[テスト](../tests/unit/test_scanner.py)（DBG4, L9U5, HS5T） |
| [7.4](https://yaml.org/spec/1.2.2/#74-flow-collection-styles) | 136 | Parser | フロー内外とキー文脈の切り替え | [_flow](../src/yamlgreipr/_decoder/parser.py)・[テスト](../tests/unit/test_parser.py)（8UDB, 87E4） |
| [7.4.1](https://yaml.org/spec/1.2.2/#741-flow-sequences) | 137–139 | Parser | 空の配列、末尾カンマ、要素中のキーと値 | [_flow](../src/yamlgreipr/_decoder/parser.py)・[テスト](../tests/unit/test_parser.py)（5KJE, 8UDB, CTN5） |
| [7.4.2](https://yaml.org/spec/1.2.2/#742-flow-mappings) | 140–149 | Parser | 空のキー、明示キー、JSON 形式の隣接した値 | [_pair](../src/yamlgreipr/_decoder/parser.py)・[区切りの回帰テスト](../tests/conformance/test_boundaries.py)（DFF7, C2DT, 5C5M） |
| [7.4.2](https://yaml.org/spec/1.2.2/#742-flow-mappings) | 150–155 | Scanner/Parser | フロー中の対、暗黙キー 1024 文字と 1025 文字 | [implicit_key](../src/yamlgreipr/_decoder/scanner.py)・[長さの境界テスト](../tests/conformance/test_boundaries.py)（QF4Y, CT4Q, DK4H） |
| [7.5](https://yaml.org/spec/1.2.2/#75-flow-nodes) | 156–161 | Parser | 属性付きノード、内容の省略 | [_inline](../src/yamlgreipr/_decoder/parser.py)・[テスト](../tests/unit/test_parser.py)（Q88A, LE5A） |

## 第8章　ブロック形式

| 節 | 規則 | 主担当 | 検証する境界・例 | 実装とテスト |
|---|---|---|---|---|
| [8.1.1](https://yaml.org/spec/1.2.2/#811-block-scalar-headers) | 162 | Scanner | ヘッダーの符号と数字の両順序 | [_header](../src/yamlgreipr/_decoder/scalars.py)・[テスト](../tests/unit/test_scanner.py)（P2AD, X4QW） |
| [8.1.1.1](https://yaml.org/spec/1.2.2/#8111-block-indentation-indicator) | 163 | Scanner | 自動判定、明示幅 1・9、幅 0 の拒否 | [block](../src/yamlgreipr/_decoder/scalars.py)・[テスト](../tests/unit/test_scanner.py)（R4YG, 2G84/00） |
| [8.1.1.2](https://yaml.org/spec/1.2.2/#8112-block-chomping-indicator) | 164–169 | Scanner | strip・clip・keep、全行が空、後続コメント | YAML Test Suite と差異あり。[block](../src/yamlgreipr/_decoder/scalars.py)・[テスト](../tests/unit/test_scanner.py)（A6F9, F8F9, K858）。[末尾改行の扱い](validation.md#ブロックスカラーの末尾改行)（JEF9/02, L24T/01、[Issue #118](https://github.com/yaml/yaml-test-suite/issues/118)） |
| [8.1.2](https://yaml.org/spec/1.2.2/#812-literal-style) | 170–173 | Scanner | リテラルの改行、末尾に改行がない入力 | [block](../src/yamlgreipr/_decoder/scalars.py)・[テスト](../tests/unit/test_scanner.py)（M9B4, DWX9） |
| [8.1.3](https://yaml.org/spec/1.2.2/#813-folded-style) | 174–182 | Scanner | 折り畳み、深く字下げした行、連続空行 | [block](../src/yamlgreipr/_decoder/scalars.py)・[テスト](../tests/unit/test_scanner.py)（G992, 7T8X） |
| [8.2.1](https://yaml.org/spec/1.2.2/#821-block-sequences) | 183–186 | Parser | 空要素、コンパクトな入れ子 | [_sequence](../src/yamlgreipr/_decoder/parser.py)・[テスト](../tests/unit/test_parser.py)（JQ4R, W42U） |
| [8.2.2](https://yaml.org/spec/1.2.2/#822-block-mappings) | 187–195 | Parser | 明示キー、暗黙キー、複雑なキー | [_mapping](../src/yamlgreipr/_decoder/parser.py)・[テスト](../tests/unit/test_parser.py)（5WE3, S3PD, V9D5） |
| [8.2.3](https://yaml.org/spec/1.2.2/#823-block-nodes) | 196–201 | Parser | インデントなしの子シーケンス、フローとの混在 | [_block](../src/yamlgreipr/_decoder/parser.py)・[テスト](../tests/unit/test_parser.py)（735Y, M5C3, 57H4） |

## 第9章　文書とストリーム

| 節 | 規則 | 主担当 | 検証する境界・例 | 実装とテスト |
|---|---|---|---|---|
| [9.1.1](https://yaml.org/spec/1.2.2/#911-document-prefix) | 202 | Reader/Parser | 例 9.1、文書間の BOM とコメント | [_stream](../src/yamlgreipr/_decoder/parser.py)・[テスト](../tests/unit/test_parser.py)（6ZKB, 8G76） |
| [9.1.2](https://yaml.org/spec/1.2.2/#912-document-markers) | 203–206 | Parser | 行頭の文書マーカーと接頭辞が同じ平文 | [marker](../src/yamlgreipr/_decoder/scalars.py)・[テスト](../tests/unit/test_scanner.py)（RTP8, 82AN） |
| [9.1.3](https://yaml.org/spec/1.2.2/#913-bare-documents) | 207 | Parser | 開始記号のない文書と禁止位置 | [_stream](../src/yamlgreipr/_decoder/parser.py)・[テスト](../tests/unit/test_parser.py)（M7A3） |
| [9.1.4](https://yaml.org/spec/1.2.2/#914-explicit-documents) | 208 | Parser | 明示的な空文書と同一行の内容 | [_stream](../src/yamlgreipr/_decoder/parser.py)・[テスト](../tests/unit/test_parser.py)（UT92, 6XDY） |
| [9.1.5](https://yaml.org/spec/1.2.2/#915-directives-documents) | 209 | Parser | 指示に続く開始記号の必須性 | [_stream](../src/yamlgreipr/_decoder/parser.py)・[テスト](../tests/unit/test_parser.py)（W4TN, 9MMA） |
| [9.2](https://yaml.org/spec/1.2.2/#92-streams) | 210–211 | Parser/Decoder | 0・1・複数文書、終端記号、次文書での状態初期化 | [_stream](../src/yamlgreipr/_decoder/parser.py)・[テスト](../tests/unit/test_parser.py)（6ZKB, 9DXL） |

規則 [39]・[40] のパーセント表記は実際のタグに保持する。ケース 6CK3 の期待表記と
比較するときの変換は [テスト方針](testing.md) を参照。
規則 [104] はエイリアスの構文を扱う。参照先の有無は Composer が検証する。

## 第10章　スキーマ

| 節 | 主担当 | 確認項目 | 実装とテスト |
|---|---|---|---|
| [10.1](https://yaml.org/spec/1.2.2/#101-failsafe-schema) | Resolver | 基本 3 タグ、空ノードを文字列にする | [判定規則](../src/yamlgreipr/_schema/failsafe.py)・[テスト](../tests/unit/test_resolver.py) |
| [10.2](https://yaml.org/spec/1.2.2/#102-json-schema) | Resolver | 最初に一致する規則、未一致の拒否、末尾の小数点 | [判定規則](../src/yamlgreipr/_schema/json.py)・[テスト](../tests/unit/test_resolver.py) |
| [10.3](https://yaml.org/spec/1.2.2/#103-core-schema) | Resolver | 既定スキーマ、基数、特殊な浮動小数点、未一致時の文字列 | [判定規則](../src/yamlgreipr/_schema/core.py)・[テスト](../tests/unit/test_resolver.py) |
| [10.4](https://yaml.org/spec/1.2.2/#104-other-schemas) | Resolver/Constructor | 拡張タグの構文受理と未対応タグの報告。任意のクラスを生成しない | 部分対応。[未対応タグの拒否](../tests/conformance/test_resolution.py) を [公開 API でも確認](../tests/conformance/test_values.py)。任意の拡張タグの構築は対象外 |

§10.2.2 は同節の解決表と注記を採用する。例 10.8 の表示とは異なり、未一致の平文は
エラーにし、末尾が小数点だけの `0.` は浮動小数点として受理する。
