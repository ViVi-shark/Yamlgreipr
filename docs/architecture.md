# パーサーの構成

Milestone 2 で定めた実装方針。以下のパスは `src/yamlgreipr/` を起点とする予定配置である。
M3 では [読み込み専用の型](../src/yamlgreipr/_decoder) と [共通の型](../src/yamlgreipr/_model)
を分離した。M4 で入力を処理する Reader を追加した。

## データの流れ

[仕様 §3.1.2](https://yaml.org/spec/1.2.2/#312-load) に沿って、入力の表記、
文書内の参照関係、Python の値を別々の段階で扱う。

```mermaid
flowchart TD
    R["Reader"] -->|文字と位置| S["Scanner"]
    S -->|トークン| P["Parser"]
    P -->|イベント| C["Composer"]
    C -->|ノードとタグ情報| T["Resolver"]
    T -->|解決済みタグ| C
    C -->|検証済みグラフ| K["Constructor"]
    K --> O["Python の値"]
```

| モジュール | 入力 → 出力 | 責務と状態の寿命 |
|---|---|---|
| `__init__.py`、`_decoder/decoder.py` | [公開 API](api.md) の引数 → 値またはイテレータ | 名前の公開、設定検査、入力の取得、文書数の検査、例外の変換。解析状態は呼び出し単位 |
| `_decoder/encoding.py`、`_decoder/reader.py` | 文字列・バイト列・ファイル → 先読み可能な文字の列と原文位置 | 復号、改行の認識、位置追跡。ストリーム単位 |
| `_decoder/scanner.py` | 文字と文脈 → `Token` | 空白とコメントの処理、記号の判定、スカラーの復元。先読みを現在の文脈内に限る |
| `_decoder/parser.py` | トークン → `Event` の反復 | 生成規則の選択、入れ子、空ノード、文書境界、ディレクティブの検査 |
| `_decoder/composer.py` | 文書イベント → 根ノードと位置情報 | アンカー登録、参照接続、解決の依頼、キーの一意性検査。文書単位 |
| `_decoder/resolver.py` | 種類・タグ指定・内容・スキーマ → タグと比較用の正規形 | 非特定タグの解決、明示タグの種類と内容の検証 |
| `_decoder/constructor.py` | 根ノード → Python の値 | 変換済みオブジェクトの保持、キーの表現可否と衝突の検査。文書単位 |

## Reader の内部インタフェース

[Reader](../src/yamlgreipr/_decoder/reader.py) はストリームごとに生成する。
`Reader(source)` は `str`、`bytes`、`bytearray` を受け取る。
`Reader.from_stream(stream)` は現在位置から `read()` を 1 回だけ呼ぶ。
読み込み元を閉じたり先頭に戻したりしない。

バイト列は [符号化方式の判定](../src/yamlgreipr/_decoder/encoding.py) を経て、
ストリーム全体を一度に復号する。UTF-32LE と UTF-16LE の BOM は先頭 2 バイトが
共通するため、4 バイトのパターンを先に調べる。選んだ方式は文書境界でも変わらない。
Reader は原文と改行を正規化した文字列の位置をそれぞれ追跡する。

| 操作 | 挙動 |
|---|---|
| `encoding` | バイト入力では使用したコーデック名、テキストでは `None` |
| `mark` | 次の文字の原文位置。末尾では最後の文字の直後を指す |
| `peek(offset=0)` | 正規化後の指定位置を 1 文字先読みする。範囲外は空文字列 |
| `prefix(length)` | 現在位置から指定した文字数までを先読みする |
| `read(quoted=False)` | 文字を検証して 1 文字進む。末尾では空文字列を返し、失敗時は進まない |
| `consume_bom()` | 行頭の BOM だけを消費し、消費したかどうかを返す |
| `eof` | 入力末尾に達すると真になる |

入力先頭の BOM は初期化時に消費する。それ以降は Parser が文書接頭部を許すときだけ
`consume_bom()` を呼ぶ。引用スカラー内の BOM は `read(quoted=True)` で内容として保持する。
先読みは構文上の文脈を確定しないため、文字種の検査は消費時に行う。

以下は原文の CRLF と UTF-8 のバイト数を区別する内部用の例である。

```python
from yamlgreipr._decoder.reader import Reader

reader = Reader("あ\r\nx".encode())
assert reader.prefix(3) == "あ\nx"
assert reader.read() == "あ"
assert reader.read() == "\n"
assert reader.peek() == "x"
assert (reader.mark.pos, reader.mark.bytepos) == (3, 5)
assert (reader.mark.lineno, reader.mark.colno) == (2, 1)
```

## 文脈を持つ構文解析

手書きの再帰下降法に沿って規則を関数に分ける。任意に深くなり得るコレクションと
グラフの走査には明示スタックを使う。Python の再帰上限を変更しない。

1. Parser は現在のインデント `n` と文脈 `c` を Scanner に渡して次のトークンを要求する。
   `c` は block-in、block-out、block-key、flow-in、flow-out、flow-key のいずれか。
   Scanner から Parser は呼び出さない。
2. 例えば `a:b` と `a: b` は、後続文字と文脈から平文と区切りを判別する。
   暗黙キー候補の先読みは規則 [154]・[155] の範囲で行い、改行、文字数、区切りを検査する。
   候補が成立しない場合にスカラーとして読めるかを別に判定する。
3. ブロックスカラーではヘッダーのインデント指定と末尾改行の処理方法 `t` をそのスカラー内だけで使う。
   Reader は行末を識別し、Scanner が文脈に応じて改行の保持・折り畳み・除去を決める。
4. Parser は文書開始時に既定のタグハンドルとその文書の宣言をまとめる。
   省略タグと明示タグを区別したイベントを生成する。文書終了をまたいで宣言を引き継がない。
5. Composer は開始イベントでコレクションを確保し、子を読む前にアンカーを登録する。
   グラフが閉じたらキーを検査し、Constructor に渡す。次の文書を処理する前に文書固有の表を破棄する。

先読みのキャッシュには原文位置と文脈を含める。反復ごとに入力を消費するか、保留イベントを消費するか、
解析フレームを完了させる。空ノードや EOF で同じ状態を繰り返さない。

## 依存関係

- トークン、イベント、`_decoder/positions.py` の位置情報は読み込み専用とする。
  共通の `_model/nodes.py` と `_model/tags.py` にトークンや入力文字列を持ち込まない。
- `_schema/` にタグの定義と `failsafe.py`、`json.py`、`core.py` の判定規則を置く。
  `_schema` は `_model` にのみ依存できる。`errors.py` は標準ライブラリだけに依存する。
- 将来の `_encoder/` と `_decoder/` はそれぞれ共通層を直接参照する。互いのモジュールと、
  両者を再公開するパッケージ直下の名前はインポートしない。初版では書き出し用の枠を作らない。

## 実装の順序

M3 で [データ構造](data-model.md) と [テスト基盤](testing.md)、M4 で Reader、
M5 で Scanner と Parser を構文ごとに実装する。M6 はタグ解決部分をテスト用の代替で切り分けて
参照関係を検証し、M7 で Resolver とキー検査を接続する。M8 で Constructor と公開 API をつなぐ。
各段階の進捗は [仕様対応表](conformance.md) に記録する。
