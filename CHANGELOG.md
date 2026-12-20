# 変更履歴

## 未リリース

### 追加

- Python 3.10 以上を対象に、uv で管理するパッケージの雛形を作成しました。
- Ruff、mypy、unittest、coverage.py による検証環境を整備しました。
- GitHub Actions にテストと配布物の検証を追加しました。
- [読み込み API](docs/api.md) と内部設計、[仕様対応表](docs/conformance.md)、テスト方針を文書化しました。
- 例外 `YAMLError`、`YAMLDecodeError` を公開し、位置情報と内部データ型を実装しました。
- YAML Test Suite 402 件を固定し、オフラインで実行できる適合テストの集計基盤を追加しました。
- 文字列、バイト列、ファイルから入力を受け取る Reader を実装しました。UTF-8・16・32 の判定、改行の正規化、先読み、元の文字位置・バイト位置の追跡に対応しています。
