# YAML 1.2.2 仕様対応表

基準は [YAML 1.2.2](https://yaml.org/spec/1.2.2/) とする。第 1・2 章は用語と例の参照に使い、
第 3〜10 章を以下の単位で追跡する。**M4 で文字と改行の処理を実装した。**
型定義とテスト基盤の実装だけでは生成規則への対応に数えない。
[外部テストの集計](testing.md) は各規則の実装状況と分けて管理する。

## 判定方法

規則番号は両端を含む。主担当は [構成図](architecture.md) のコンポーネントを示す。
実装を始めたら対象範囲を必要に応じて分割し、状態欄に実装関数とテストへの相対リンク、
対応する例番号や外部ケース ID を追記する。規則番号の欠番と重複を作らない。

- **未実装** — 検証可能な実装がない。
- **部分対応** — 一部の文脈が未対応、またはテスト・仕様照合が残っている。
- **検証済み** — 対応する全規則を仕様と照合し、正常系・境界・該当する異常系が CI で成功した。
- **差異あり** — 仕様との差、再現例、理由、追跡先を記載する。合格数には含めない。

## 第3・4章　処理モデルと記法

| 節 | 設計への反映 | 検証方法・状態 |
|---|---|---|
| [3.1](https://yaml.org/spec/1.2.2/#31-processes) | 解析・合成・構築を分離。書き出しは将来の対象 | 段階別の入出力を比較。未実装 |
| [3.2](https://yaml.org/spec/1.2.2/#32-information-models) | [グラフと等価性](data-model.md) | [同一性、キー順序、タグ](../tests/unit/test_model.py) を確認。正規形の比較は未実装 |
| [3.3](https://yaml.org/spec/1.2.2/#33-loading-failure-points) | [例外設計](error-handling.md) | [位置と例外属性](../tests/unit/test_positions.py) を確認。段階ごとの検出は未実装 |
| [4.1](https://yaml.org/spec/1.2.2/#41-production-syntax) | 選択・反復・先読みの意味を維持 | 選択順序と入力消費をレビューする |
| [4.2](https://yaml.org/spec/1.2.2/#42-production-parameters) | インデント n、文脈 c、末尾改行 t | 同一入力を異なる文脈に置いて比較する |
| [4.3](https://yaml.org/spec/1.2.2/#43-production-naming-conventions) | 複雑な処理の英語コメントに規則番号を記す | 関数の責務から規則に戻れるか確認する |

## 第5章　文字

| 節 | 規則 | 主担当 | 検証する境界・例 | 状態 |
|---|---|---|---|---|
| [5.1](https://yaml.org/spec/1.2.2/#51-character-set) | 1–2 | Reader | 文字集合と引用内の許容範囲、制御文字 | 部分対応。[文字検査](../src/yamlgreipr/_decoder/reader.py) と [境界テスト](../tests/unit/test_reader.py) を実装。引用の判別は M5 |
| [5.2](https://yaml.org/spec/1.2.2/#52-character-encodings) | 3 | Reader | 例 5.1・5.2、UTF-8・16・32、BOM、LE・BE | 検証済み。[判定](../src/yamlgreipr/_decoder/encoding.py)・[BOM の消費](../src/yamlgreipr/_decoder/reader.py)・[単体テスト](../tests/unit/test_reader.py)・[入力比較](../tests/conformance/test_reader.py) |
| [5.3](https://yaml.org/spec/1.2.2/#53-indicator-characters) | 4–23 | Scanner | 指示文字と予約文字、先頭の記号と内容の区別 | 未実装 |
| [5.4](https://yaml.org/spec/1.2.2/#54-line-break-characters) | 24–28 | Reader | CR・LF・CRLF、NEL・LS・PS、BOM と通常文字の区別 | 検証済み。[改行認識](../src/yamlgreipr/_decoder/encoding.py)・[位置追跡](../src/yamlgreipr/_decoder/reader.py)・[単体テスト](../tests/unit/test_reader.py) |
| [5.4](https://yaml.org/spec/1.2.2/#54-line-break-characters) | 29–30 | Reader/Scanner | 内容に含む改行と区切りの改行 | 部分対応。[正規化](../src/yamlgreipr/_decoder/encoding.py) と [テスト](../tests/unit/test_reader.py) を実装。内容への反映は M5 |
| [5.5](https://yaml.org/spec/1.2.2/#55-white-space-characters) | 31–34 | Scanner | 空白とタブ、非空白文字の境界 | 未実装 |
| [5.6](https://yaml.org/spec/1.2.2/#56-miscellaneous-characters) | 35–40 | Scanner | ASCII 数字、URI の % エスケープとタグの文字集合 | 未実装 |
| [5.7](https://yaml.org/spec/1.2.2/#57-escaped-characters) | 41–62 | Scanner | 二重引用の全エスケープ、桁不足と不正なコードポイント | 未実装 |

## 第6章　構造

| 節 | 規則 | 主担当 | 検証する境界・例 | 状態 |
|---|---|---|---|---|
| [6.1](https://yaml.org/spec/1.2.2/#61-indentation-spaces) | 63–65 | Scanner/Parser | 兄弟の字下げ、インデントのタブを拒否 | 未実装 |
| [6.2](https://yaml.org/spec/1.2.2/#62-separation-spaces) | 66 | Scanner | 区切りとしてのタブは受理 | 未実装 |
| [6.3](https://yaml.org/spec/1.2.2/#63-line-prefixes) | 67–69 | Scanner | ブロックとフローの行頭空白 | 未実装 |
| [6.4](https://yaml.org/spec/1.2.2/#64-empty-lines) | 70 | Scanner | 字下げされた空行と内容の区別 | 未実装 |
| [6.5](https://yaml.org/spec/1.2.2/#65-line-folding) | 71–74 | Scanner | 改行 1 個と空行を挟む場合の折り畳み | 未実装 |
| [6.6](https://yaml.org/spec/1.2.2/#66-comments) | 75–79 | Scanner | a#b と a #b、末尾コメント | 未実装 |
| [6.7](https://yaml.org/spec/1.2.2/#67-separation-lines) | 80–81 | Scanner/Parser | 行をまたぐ区切り、暗黙キー内の改行 | 未実装 |
| [6.8](https://yaml.org/spec/1.2.2/#68-directives) | 82–85 | Parser | 未知の指示の警告、行頭以外の % | 未実装 |
| [6.8.1](https://yaml.org/spec/1.2.2/#681-yaml-directives) | 86–87 | Parser | 1.1・1.2・1.3・2.0、二重宣言 | 未実装 |
| [6.8.2](https://yaml.org/spec/1.2.2/#682-tag-directives) | 88 | Parser | TAG の宣言と文書境界でのリセット | 未実装 |
| [6.8.2.1](https://yaml.org/spec/1.2.2/#6821-tag-handles) | 89–92 | Parser | 既定・名前付きハンドルと未宣言の使用 | 未実装 |
| [6.8.2.2](https://yaml.org/spec/1.2.2/#6822-tag-prefixes) | 93–95 | Parser | ローカルとグローバルの接頭辞 | 未実装 |
| [6.9](https://yaml.org/spec/1.2.2/#69-node-properties) | 96 | Parser | タグとアンカーの両順序、同じ属性の重複 | 未実装 |
| [6.9.1](https://yaml.org/spec/1.2.2/#691-node-tags) | 97–100 | Parser/Resolver | 完全表記、短縮表記、単独の ! | 未実装 |
| [6.9.2](https://yaml.org/spec/1.2.2/#692-node-anchors) | 101–103 | Scanner/Parser | 空のアンカー名、フロー区切りの直前 | 未実装 |

## 第7章　フロー形式

| 節 | 規則 | 主担当 | 検証する境界・例 | 状態 |
|---|---|---|---|---|
| [7.1](https://yaml.org/spec/1.2.2/#71-alias-nodes) | 104 | Parser/Composer | 後方参照、未定義参照、再定義 | 未実装 |
| [7.2](https://yaml.org/spec/1.2.2/#72-empty-nodes) | 105–106 | Parser/Resolver | 値の省略と引用した空文字列 | 未実装 |
| [7.3.1](https://yaml.org/spec/1.2.2/#731-double-quoted-style) | 107–116 | Scanner/Parser | 二重引用の行継続と暗黙キーの単一行制約 | 未実装 |
| [7.3.2](https://yaml.org/spec/1.2.2/#732-single-quoted-style) | 117–125 | Scanner/Parser | 単一引用符の二重化と複数行 | 未実装 |
| [7.3.3](https://yaml.org/spec/1.2.2/#733-plain-style) | 126–135 | Scanner/Parser | コロン直後の空白、URL、フロー内のカンマ | 未実装 |
| [7.4](https://yaml.org/spec/1.2.2/#74-flow-collection-styles) | 136 | Parser | フロー内外とキー文脈の切り替え | 未実装 |
| [7.4.1](https://yaml.org/spec/1.2.2/#741-flow-sequences) | 137–139 | Parser | 空の配列、末尾カンマ、要素中のキーと値 | 未実装 |
| [7.4.2](https://yaml.org/spec/1.2.2/#742-flow-mappings) | 140–149 | Parser | 空のキー、明示キー、JSON 形式の隣接した値 | 未実装 |
| [7.4.2](https://yaml.org/spec/1.2.2/#742-flow-mappings) | 150–155 | Parser | フロー中の対、暗黙キー 1024 文字と 1025 文字 | 未実装 |
| [7.5](https://yaml.org/spec/1.2.2/#75-flow-nodes) | 156–161 | Parser | 属性付きノード、内容の省略 | 未実装 |

## 第8章　ブロック形式

| 節 | 規則 | 主担当 | 検証する境界・例 | 状態 |
|---|---|---|---|---|
| [8.1.1](https://yaml.org/spec/1.2.2/#811-block-scalar-headers) | 162 | Scanner | ヘッダーの符号と数字の両順序 | 未実装 |
| [8.1.1.1](https://yaml.org/spec/1.2.2/#8111-block-indentation-indicator) | 163 | Scanner | 自動判定、明示幅 1・9、幅 0 の拒否 | 未実装 |
| [8.1.1.2](https://yaml.org/spec/1.2.2/#8112-block-chomping-indicator) | 164–169 | Scanner | strip・clip・keep、全行が空、後続コメント | 未実装 |
| [8.1.2](https://yaml.org/spec/1.2.2/#812-literal-style) | 170–173 | Scanner | リテラルの改行、末尾に改行がない入力 | 未実装 |
| [8.1.3](https://yaml.org/spec/1.2.2/#813-folded-style) | 174–182 | Scanner | 折り畳み、深く字下げした行、連続空行 | 未実装 |
| [8.2.1](https://yaml.org/spec/1.2.2/#821-block-sequences) | 183–186 | Parser | 空要素、コンパクトな入れ子 | 未実装 |
| [8.2.2](https://yaml.org/spec/1.2.2/#822-block-mappings) | 187–195 | Parser | 明示キー、暗黙キー、複雑なキー | 未実装 |
| [8.2.3](https://yaml.org/spec/1.2.2/#823-block-nodes) | 196–201 | Parser | インデントなしの子シーケンス、フローとの混在 | 未実装 |

## 第9章　文書とストリーム

| 節 | 規則 | 主担当 | 検証する境界・例 | 状態 |
|---|---|---|---|---|
| [9.1.1](https://yaml.org/spec/1.2.2/#911-document-prefix) | 202 | Reader/Parser | 例 9.1、文書間の BOM とコメント | 部分対応。[接頭部の BOM](../src/yamlgreipr/_decoder/reader.py) と [テスト](../tests/unit/test_reader.py) を実装。文書境界の認識は M5 |
| [9.1.2](https://yaml.org/spec/1.2.2/#912-document-markers) | 203–206 | Parser | 行頭の文書マーカーと接頭辞が同じ平文 | 未実装 |
| [9.1.3](https://yaml.org/spec/1.2.2/#913-bare-documents) | 207 | Parser | 開始記号のない文書と禁止位置 | 未実装 |
| [9.1.4](https://yaml.org/spec/1.2.2/#914-explicit-documents) | 208 | Parser | 明示的な空文書と同一行の内容 | 未実装 |
| [9.1.5](https://yaml.org/spec/1.2.2/#915-directives-documents) | 209 | Parser | 指示に続く開始記号の必須性 | 未実装 |
| [9.2](https://yaml.org/spec/1.2.2/#92-streams) | 210–211 | Parser/Decoder | 0・1・複数文書、終端記号、次文書での状態初期化 | 未実装 |

## 第10章　スキーマ

| 節 | 主担当 | 確認項目 | 状態 |
|---|---|---|---|
| [10.1](https://yaml.org/spec/1.2.2/#101-failsafe-schema) | Resolver | 基本 3 タグ、空ノードを文字列にする | 未実装 |
| [10.2](https://yaml.org/spec/1.2.2/#102-json-schema) | Resolver | 最初に一致する規則、未一致の拒否、末尾の小数点 | 未実装 |
| [10.3](https://yaml.org/spec/1.2.2/#103-core-schema) | Resolver | 既定スキーマ、基数、特殊な浮動小数点、未一致時の文字列 | 未実装 |
| [10.4](https://yaml.org/spec/1.2.2/#104-other-schemas) | Resolver/Constructor | 拡張タグの構文受理と未対応タグの報告。任意のクラスを生成しない | 未実装 |

§10.2.2 は同節の解決表と注記を採用する。例 10.8 の表示とは異なり、未一致の平文は
エラーにし、末尾が小数点だけの `0.` は浮動小数点として受理する。

## 適合性と利用上の制限

Python の辞書キー制限、入力の保持方法、深さの上限は [API の制約](api.md) として別に記録する。
構文を解析できても値に変換できないケースでは、両段階の結果を [テスト方針](testing.md) に従って残す。
