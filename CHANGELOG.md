# 変更履歴

## 0.2.0

YAML のシンタックスハイライトを追加しました。色やテーマはエディター側で指定できます。

- `highlight()` は原文の範囲と構文タグを `HighlightSpan` のタプルで返します。入力途中の YAML では、構文エラーからの復帰を試みます。
- `analyze()` は単一文書を一度解析して、読み込んだ値とハイライトを `Analysis` にまとめます。読み込みエラーは `loads()` と同じ扱いです。
- `highlight_json()` はバージョン 1 の JSON を返します。`convert_offsets()` で Unicode コードポイント単位の位置を UTF-8 バイトまたは UTF-16 コード単位に変換できます。
- `HighlightSession` はバッファごとに直前の原文と範囲を保持し、編集やスクロール時に結果を再利用します。構文の境界を確認できない場合は再解析します。

既存の読み込み API の呼び出し方に変更はありません。Python 3.10 以上で動作し、実行時の外部依存はありません。

[使い方と制限事項](https://github.com/ViVi-shark/Yamlgreipr/blob/v0.2.0/docs/highlight.md) · [JSON Schema](https://github.com/ViVi-shark/Yamlgreipr/blob/v0.2.0/docs/highlight_schema.json)
