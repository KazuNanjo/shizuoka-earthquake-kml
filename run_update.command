#!/bin/bash
cd "$(dirname "$0")"
python3 generate_eq_kml.py
echo "-----------------------------------"
echo "KMLファイルの更新が完了しました！"
echo "出力ファイル: 'shizuoka-earthquake-kml.kml' をGoogle Earthで開いてください。"
echo "-----------------------------------"
read -p "何かキーを押すと終了します..."
