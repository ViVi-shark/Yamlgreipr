# パーサーの構成

以下のパスは `src/yamlgreipr/` を起点とする。
[読み込み処理](../src/yamlgreipr/_decoder) は、[共通のデータ型](../src/yamlgreipr/_model) と
[スキーマ](../src/yamlgreipr/_schema) を使って YAML を Python の値へ変換する。
利用者向けの呼び出し方は[読み込み API](api.md)を参照。

## データの流れ

[仕様 §3.1.2](https://yaml.org/spec/1.2.2/#312-load) に沿って、入力の表記、
文書内の参照関係、Python の値を別々の段階で扱う。

```mermaid
flowchart TD
    R["Reader"] -->|文字と位置| S["Scanner"]
    S -->|トークン| P["Parser"]
    P -->|イベント| C["Composer"]
    C -->|ノード開始イベント| T["Resolver"]
    T -->|解決済みタグ| C
    C -->|検証済みグラフ| K["Constructor"]
    K --> O["Python の値"]
```

| モジュール | 入力 → 出力 | 責務と状態の寿命 |
|---|---|---|
| `__init__.py`、`_decoder/decoder.py` | [公開 API](api.md) の引数 → 値またはイテレータ | 名前の公開、設定検査、入力の取得、文書数の検査。解析状態は呼び出し単位 |
| `_decoder/encoding.py`、`_decoder/reader.py` | 文字列・バイト列・ファイル → 先読み可能な文字の列と原文位置 | 復号、改行の認識、位置追跡。ストリーム単位 |
| `_decoder/scanner.py` | 文字と文脈 → `Token` | 空白とコメントの処理、記号の判定、スカラーの復元。先読みを現在の文脈内に限る |
| `_decoder/parser.py` | トークン → `Event` の反復 | 生成規則の選択、入れ子、空ノード、文書境界、ディレクティブの検査 |
| `_decoder/composer.py` | 文書イベント → 根ノードと位置情報 | アンカー登録、参照接続、解決の依頼、キーの一意性検査。文書単位 |
| `_decoder/resolver.py` | 種類・タグ指定・内容・スキーマ → タグ | 非特定タグの解決、明示タグの種類と内容の検証 |
| `_decoder/keys.py` | 完成したマッピングと出現位置 → 検査結果 | タグと正規化した内容の比較、重複と循環の検出 |
| `_decoder/constructor.py` | 検証済みの文書 → Python の値 | 変換済みオブジェクトの保持、キーの表現可否と衝突の検査。文書単位 |

## 公開 API と文書数の検査

[`YAMLDecoder`](../src/yamlgreipr/_decoder/decoder.py) は Resolver と深さの設定だけを保持する。
入力ごとに Parser と Composer を生成し、各文書に専用の Constructor を割り当てる。
単一文書では Parser のイベント列を監視し、文書がない場合はストリーム末尾、
2 文書目がある場合はその開始位置で `document_count` を報告する。
2 文書目の内容には進まず、文書数の検査が完了してから Python の値を構築する。

複数文書では入力の型と設定を呼び出し時に検査し、可変の `bytearray` はコピーする。
ファイルの `read` は最初の反復時に呼ぶ。復号は入力全体に対して行い、
以降は文書を 1 件ずつ解析・構築して返す。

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

## イベント列の取得

構文解析の入口は内部関数 [`parse`](../src/yamlgreipr/_decoder/parser.py) である。
`str`、`bytes`、`bytearray` を受け付ける。ファイルを読む場合は
`Parser(Scanner(Reader.from_stream(stream)))` を反復する。現在は開発用のインタフェースであり、
パッケージ直下には公開しない。

```python
from yamlgreipr._decoder.events import Scalar
from yamlgreipr._decoder.parser import parse

events = parse("items: [true, 0xB]\n")
assert [e.value for e in events if isinstance(e, Scalar)] == ["items", "true", "0xB"]
```

スカラーの値には引用符の除去、エスケープの復元、改行処理を適用する。数値や真偽値への
変換は行わない。`Alias` は参照名を保持し、名前が定義されているかどうかは Composer が調べる。
`DocumentEnd` まで反復すれば次の文書の構文解析を待たずに現在の文書を受け取れる。

| 実装 | 主な処理 |
|---|---|
| [Scanner](../src/yamlgreipr/_decoder/scanner.py) | 区切り、コメント、指示文字、ノードプロパティ、暗黙キー候補の先読み |
| [スカラー処理](../src/yamlgreipr/_decoder/scalars.py) | 平文、単一・二重引用、リテラル、折り畳み、ブロック末尾改行 |
| [ディレクティブ](../src/yamlgreipr/_decoder/directives.py) | バージョンの確認、文書ごとのタグハンドル管理、明示タグの展開 |
| [Parser](../src/yamlgreipr/_decoder/parser.py) | 文書の境界、入れ子、キーと値の対応、空ノード、イベントの生成 |

## 構文範囲の記録

内部関数 `parse` に入力ごとの [Recorder](../src/yamlgreipr/_decoder/captures.py) を渡すと、
イベントを反復しながら原文の構文範囲も取得できる。通常の読み込みでは記録しない。

```python
from yamlgreipr._decoder.captures import Detail, Recorder
from yamlgreipr._decoder.parser import parse

source = '名前: "猫🐈\\n" # メモ\r\n'
recorder = Recorder()
events = list(parse(source, recorder=recorder))
escapes = [c for c in recorder.captures if c.kind is Detail.ESCAPE]
assert source[escapes[0].start : escapes[0].end] == "\\n"
```

Scanner は記号、プロパティ、コメント、ディレクティブの範囲を記録する。
スカラーの処理では原文の引用符、エスケープ、ブロックヘッダー、各行の本文を区別する。
Parser はブロック形式とフロー形式の両方でマッピングのキーを記録する。
キー全体の範囲は複数行にまたがることがあり、末尾の区切り用の空白やコメントを含まない。

位置は改行の正規化前の Unicode コードポイント単位の半開区間である。
空の範囲や先読みだけの候補は記録しない。範囲は構文を認識した順に格納し、
引用内のエスケープや複合キーなどの重なりを保つ。内部の `Capture` は構文の種類と位置だけを持つ。
表示用の [HighlightSpan](../src/yamlgreipr/_highlight.py) は開始位置、終了位置、
外側から内側に並ぶタグ列を持つ不変の型である。

## ハイライト範囲の生成

[`highlight`](highlight.md) は入力全体を解析し、指定範囲にかかる構文だけを記録する。
スカラーのイベントが届いた時点で Resolver の判定を本文の各行に対応付ける。
プロパティや引用符は別の範囲として扱い、Composer と Constructor は実行しない。

複合キーは内側から順に確定するため、キーの開始位置を並べ替え、重なる範囲のうち最も遠い終端を追跡する。
キー内の各トークンに `mapping.key` を一度だけ付け、空白やコメントには広げない。
引用内のエスケープはその行の本文より先に記録されるため、本文を処理するときに境界で分割する。
最後に指定範囲で切り取り、同じタグ列の隣接範囲を結合する。

`analyze` は `loads` と同じ `decode_document` にイベント列を渡す。Composer から呼ばれた
`_HighlightResolver` がスカラーの型判定を本文の位置に記録し、同じタグを Composer に返す。
原文の再解析も型の再判定も行わない。表示範囲が空なら `loads` で値だけを構築する。

`highlight_json` は `highlight` の範囲だけを標準ライブラリの `json` で出力する。
`convert_offsets` は未装飾の隙間も含めて原文を前から一度走査し、変換後の位置を累積する。

## 編集時のハイライトの再利用

[`HighlightSession`](../src/yamlgreipr/_session.py) は直前の原文、全文の範囲、解析を再開できる位置と
その種類を保持する。Parser は `---` の直前と、深さ 1 かつインデント 0 のブロック形式の
マッピングやシーケンスの各項目の直前で位置を通知する。インデントを省略した子シーケンスは除外する。
ディレクティブがあり得る入力では、この再利用を行わない。

1. 前後の一致する行を求める。直前の値が編集行に続く可能性があるので、
   変更行より前の最後の再開位置に戻る。候補がなければ先頭から読む。
2. `highlight` と同じ Scanner、Parser、Resolver で、変更後の構文を判定する。
   一致する末尾部分に入り、元と同じ種類の境界を認識した時点で解析を止める。
   途中からの解析で再開位置の種類が合わない場合やエラーが生じた場合は、全文を解析し直す。
3. 境界は行頭にあり、どの範囲も改行を含まない。前方の範囲、新しい範囲、後方の範囲を順に連結する。
   後方の範囲と再開位置は原文の長さの差だけ移動させる。
   原文の比較と位置の更新には、変更箇所が小さくても原文の長さや範囲の数に比例する処理が残る。
4. 表示範囲を二分探索で絞り、両端を切り取る。原文が変わらなければこの処理だけを行う。

## ハイライトの構文エラー処理

`highlight` は `syntax` の場合だけ Parser の生成規則と文書固有の設定を破棄し、同じ Reader と
Scanner を使って後続の行から再開する。Reader は前回の解析開始行より後の行だけを再開候補にする。
フロー形式の解析で次の行のインデントを消費した場合や、平文の継続行に次のキーが取り込まれて
`:` で失敗した場合は、その行の先頭に戻る。それ以外は次の改行まで進む。
改行の正規化は入力ごとに一度だけ行い、エラーごとに未処理の原文全体をコピーしない。

再開位置以降の構文範囲と型判定を取り消し、型を対応付けるカーソルを更新する。
これにより、閉じていない引用の本文に後続の数値などの型が付くのを防ぐ。
再開位置は表示範囲の指定に依存しない。読み込み API と `analyze` はこの復帰処理を行わない。

## 文書ごとのグラフ構築

内部関数 [`compose`](../src/yamlgreipr/_decoder/composer.py) は `parse` と同じ入力形式と
`max_depth` に加え、キーワード引数 `schema` を受け付ける。既定は `"core"` で、
`"json"`、`"failsafe"` も選べる。文書ごとにタグの解決とキーの検査を終えた
`Document` を返す。空のストリームでは何も返さず、
明示した空文書には空のスカラーを根として割り当てる。

```python
from yamlgreipr._decoder.composer import compose
from yamlgreipr._model.nodes import SequenceNode

(doc,) = compose("&a [*a]")
assert isinstance(doc.root, SequenceNode)
assert doc.root.value[0] is doc.root
assert doc.span_for(doc.root, 0).start.pos == 4
```

Composer は文書ごとにアンカー表、[出現位置の表](data-model.md)、構築中のコレクションを
管理するスタックを用意する。開始時にコレクションを登録しておくと、その子からも
親を参照できる。終了時に内容を確定し、開始から終了までの範囲を記録する。
エイリアスに出会ったときは参照先のノードをそのまま親に追加する。
文書終了時に根と位置の表、開始・終了イベントを返し、アンカー表は破棄する。

## タグ解決とキー検査

`compose` は [Resolver](../src/yamlgreipr/_decoder/resolver.py) をストリームごとに用意する。
既存のイベント列から始める場合は `Composer(events, resolve=Resolver("core"))` を反復する。
Resolver はスカラーまたはコレクション開始イベントごとに一度だけ呼び出される。
エイリアスは参照先のタグを共有する。スカラーの文字列は解決後も保持する。

```python
from yamlgreipr._decoder.composer import compose
from yamlgreipr._model.nodes import ScalarNode
from yamlgreipr._model.tags import INT, STR

(core,) = compose("012")
(failsafe,) = compose("012", schema="failsafe")
assert isinstance(core.root, ScalarNode)
assert core.root.tag == INT and core.root.value == "012"
assert failsafe.root.tag == STR
```

文書の終了時に [キー検査](../src/yamlgreipr/_decoder/keys.py) を実行する。
この時点では参照先のコレクションも確定しているため、エイリアスを含むキーを比較できる。
解決前の状態を調べる場合は `Composer(events)` を使う。この経路では未対応タグや
重複キーの候補も保持し、参照の接続までを検証できる。

## Python の値の構築

[Constructor](../src/yamlgreipr/_decoder/constructor.py) はノードをキーにして変換結果を記録する。
コレクションでは空のリストまたは辞書を先に登録し、子の値を順に追加する。
同じノードが再び現れたら登録済みのオブジェクトを使うため、循環参照も維持できる。
子の処理中は親のイテレータを明示スタックに保持し、Python の再帰上限に依存しない。

辞書を構築する際は変換後のキーと最初の出現位置を対にして記録する。
別の YAML キーが同じ Python キーになった場合、書き込み前に両方の位置を報告する。
数値の変換上限とキーの制約は [例外と警告](error-handling.md) を参照。

## 文脈を持つ構文解析

各生成規則をジェネレーターで実装し、子の規則を処理する間は親を明示スタックに保持する。
`Parser.__iter__` は子のイテレータをスタックに積み、イベントを呼び出し元に渡す。
コレクション開始時に深さを検査する。既定の上限は 256 で、`max_depth=None` なら解除できる。
Python の再帰上限は変更しない。

1. Parser は現在のインデント `n` と文脈 `c` を Scanner に渡して次のトークンを要求する。
   ブロックの子を同じインデントで開始できるかは Parser が判断する。スカラーではフロー内か、
   暗黙キーかを区別する。Scanner から Parser は呼び出さない。
2. 例えば `a:b` と `a: b` は、後続文字と文脈から平文と区切りを判別する。
   暗黙キー候補の先読みは規則 [154]・[155] の範囲で行い、改行、文字数、区切りを検査する。
   候補が成立しない場合にスカラーとして読めるかを別に判定する。
3. ブロックスカラーではヘッダーのインデント指定と末尾改行の処理方法 `t` をそのスカラー内だけで使う。
   Reader は行末を識別し、Scanner が文脈に応じて改行の保持・折り畳み・除去を決める。
4. Parser は文書開始時に既定のタグハンドルとその文書の宣言をまとめる。
   省略タグと明示タグを区別したイベントを生成する。文書終了をまたいで宣言を引き継がない。
5. Composer は開始イベントでコレクションを確保し、子を読む前にアンカーを登録する。
   グラフが閉じたらキーを検査し、Constructor に渡す。次の文書を処理する前に文書固有の表を破棄する。

暗黙キーの先読みは入力を進めず、候補 1,024 文字と区切りおよびその次の文字までに限定する。
引用や括弧の内側のコロンを区切りと誤認しないようにする。入力位置は Reader の `Mark` を用い、
暗黙のコレクション境界やプロパティのない空ノードには長さ 0 の範囲を使う。

## 依存関係

- トークン、イベント、`_decoder/positions.py` の位置情報は読み込み専用とする。
  共通の `_model/nodes.py` と `_model/tags.py` にトークンや入力文字列を持ち込まない。
- [`_schema/`](../src/yamlgreipr/_schema) にスキーマごとの判定規則とスカラーの正規化処理を置く。
  `_schema` のパッケージ内の依存先はタグとノードを定義する `_model` に限る。
  `errors.py` は標準ライブラリだけに依存する。
- `_decoder/` は `_model/`、`_schema/`、`errors.py` を直接参照する。
  公開 API を再公開する `yamlgreipr/__init__.py` は参照しない。
  [パッケージのテスト](../tests/test_package.py) が各モジュールの依存先を検査する。
