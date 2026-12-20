# 例外と警告の設計

[公開 API](api.md) の利用者が、不正な引数、読み込み元の障害、入力データの問題を区別できるようにする。
M3 で [公開例外](../src/yamlgreipr/errors.py) と
[位置から例外を生成する処理](../src/yamlgreipr/_decoder/positions.py) を実装した。
M4 の Reader は復号エラーと文字種の違反を報告する。M5 の Scanner と Parser は構文違反を
`syntax`、コレクションの深さ超過を `depth_limit` で報告する。ディレクティブに関する警告も M5 で実装した。
M6 の [Composer](../src/yamlgreipr/_decoder/composer.py) は同じ文書内に先行するアンカーが
ない場合に `undefined_alias` を報告する。後で定義される名前や前の文書だけで定義された
名前も対象となる。M7 ではタグ解決とキー検査に関するエラーを追加した。
M8 で文書数、数値の変換上限、辞書のキーの表現可否と衝突を検査するようにした。

## 公開例外

`YAMLError` は `Exception` を継承する。`YAMLDecodeError` は `YAMLError` と
`ValueError` の両方で捕捉できる。各処理段階で入力の位置を添えて例外を生成し、
公開 API までそのまま伝える。原因例外があるときは `raise ... from exc` を使う。

| 発生条件 | 公開する例外 | 発生時点 |
|---|---|---|
| 入力・設定の型が不正、`read` がない | `TypeError` | 呼び出し時 |
| 未知のスキーマ名、負の深さ | `ValueError` | 呼び出し時 |
| ファイル自身の読み込み障害 | 元の `OSError` など | `read()` 実行時 |
| `read()` の戻り値が文字列でもバイト列でもない | `TypeError` | 読み込み直後 |
| 復号、構文、文書数、参照、タグ、キー、変換、深さの失敗 | `YAMLDecodeError` | 該当する処理の時点 |

複数文書 API では読み込みと復号の失敗は最初の反復時、構文以降の失敗は該当文書の反復時に通知する。
失敗したイテレータから次の文書への復旧は試みない。既に返した値は変更しない。
予期しない内部例外や `MemoryError` を利用者の構文エラーに置き換えない。

## 入力に関する失敗

- `invalid_encoding` はバイト列の復号時に発生する。不正な符号単位の先頭のバイト位置と、
  そこまでの正常な文字列から求めた行・列を報告する。元の `UnicodeDecodeError` を原因として保持する。
- `invalid_character` は文字の消費時に発生する。例えば U+0000 は引用の有無にかかわらず拒否する。
  Python の文字列に直接含まれる孤立サロゲートも拒否する。エスケープ表記の解釈は Scanner に委ねる。
- テキストストリームでは `read()` が返した文字列を原文とする。既に改行が変換された場合、
  元ファイルの CRLF は復元できない。ファイルのバイト位置が必要ならバイナリで開く。

## 診断情報

| 属性 | 意味 |
|---|---|
| `msg: str` | 位置を除いた英語の説明 |
| `code: str` | プログラムが判別するための識別子。下表に代表例を示す |
| `pos: int` | 復号後、改行正規化前の入力先頭から数えた 0 始まりの文字位置 |
| `lineno: int`、`colno: int` | 1 始まりの行と列。文書境界でリセットしない |
| `bytepos: Optional[int]` | バイト入力での 0 始まりの原文バイト位置。文字列では `None` |
| `related_pos: Optional[int]` | 重複や衝突で先に現れたキーの文字位置。それ以外は `None` |

文字は Unicode コードポイント単位で数え、タブも 1 文字とする。CRLF は位置を 2 進めて 1 回改行する。
BOM は原文位置に含め、文書接頭部として消費した場合は表示列を進めない。
復号不能なら正常に読めた接頭部の直後を示す。EOF は末尾の次の位置とする。
例外には入力全文を保存せず、`str(e)` に説明と行・列を含める。原文の内容は自動出力しない。

| `code` | 検出箇所と主位置 |
|---|---|
| `invalid_encoding`、`invalid_character` | Reader が検出した不正なバイト列または文字の先頭 |
| `syntax` | Scanner または Parser が続行できない最初の文字、または EOF |
| `document_count` | 0 文書なら EOF、複数なら 2 文書目の開始 |
| `depth_limit` | 上限を超えるコレクションの開始 |
| `undefined_alias` | 対応するアンカーのない `*` |
| `unresolved_tag`、`unknown_tag`、`invalid_tag` | 暗黙解決の失敗、未対応タグ、既知タグと内容の不一致。タグまたは対象ノードの開始 |
| `duplicate_key` | YAML として重複する後続キー |
| `unsupported_key`、`key_collision` | 循環を含むキー、ハッシュ不能なキー、または Python で衝突する後続キー |
| `numeric_limit` | 処理系の整数変換制限超過や有限値から無限大へのオーバーフローを起こすスカラー |

明示タグのエラーでは、`&a !!int abc` のようにアンカーが先に現れても `!!int` の先頭を示す。
重複キーがエイリアスの場合は参照元の `*` の位置を示す。キーに含まれる整数や十進指数を
正規化するときに Python の整数変換上限を超えると、そのキーの先頭で `numeric_limit` を報告する。
値の変換でも整数の桁数制限や、有限の数値が `float` の範囲を超えて無限大となる場合は
`numeric_limit` になる。明示的に無限大を表す `.inf` や `-.inf` は受理する。

例えば `"a: 1\r\na: 2"` は `duplicate_key` で、`pos=6`、`lineno=2`、
`colno=1`、`related_pos=0` となる。捕捉時にはメッセージの解析を避け、属性を利用する。

```python
import yamlgreipr

try:
    yamlgreipr.loads("a: 1\r\na: 2")
except yamlgreipr.YAMLDecodeError as exc:
    print(exc.code, exc.lineno, exc.colno)
```

## ディレクティブ

[仕様 §6.8](https://yaml.org/spec/1.2.2/#68-directives) に沿って `warnings.warn` と
`UserWarning` を使う。警告メッセージも英語とする。

- 省略時と `%YAML 1.2` は 1.2 の規則を適用する。`%YAML 1.1` も受理し、非 ASCII の改行相当文字
  （NEL、LS、PS）の扱いに差が生じる箇所で警告する。
- 1.2 より新しい 1.x は警告して 1.2 として読む。異なるメジャー版と 1.0 は未対応として拒否する。
- 未知のディレクティブは警告して無視する。`%YAML` の重複、同じタグハンドルの二重宣言、
  未宣言の名前付きハンドル、不正な宣言構文は `syntax` とする。
