import random
import datetime
import xml.etree.ElementTree as ET
import xml.dom.minidom
import os
import csv
import math
from typing import List, Dict, Tuple, Optional, Any

# =========================================================
# 1. 設定管理 (Configuration)
# =========================================================
class Config:
    """ アプリケーション全体の動作設定を管理するクラス """
    
    # --- ファイルパス設定 ---
    FILENAME_KML: str = "shizuoka-earthquake-kml.kml"
    DATA_DIR: str = "Data"
    # データファイルパス (Dataフォルダ内)
    DATA_FILE_CUSTOM: str = os.path.join(DATA_DIR, "cat_202502.dat")
    DATA_FILE_CSV: str = os.path.join(DATA_DIR, "earthquake_data.csv")
    # ポリゴンファイル (ルートディレクトリ)
    DATA_FILE_POLYGON: str = "polcor_osz_sarea.dat"
    
    # --- 領域範囲 (デフォルト) ---
    LON_MIN: float = 138.6
    LON_MAX: float = 138.9
    LAT_MIN: float = 35.3
    LAT_MAX: float = 35.45
    
    # --- ダミーデータ生成用 ---
    DEPTH_MIN: float = 4.0
    DEPTH_MAX: float = 35.0
    MAG_MIN: float = 2.0
    MAG_MAX: float = 5.0
    START_DATE: datetime.datetime = datetime.datetime(2024, 1, 1, tzinfo=datetime.timezone.utc)
    END_DATE: datetime.datetime = datetime.datetime(2024, 5, 31, tzinfo=datetime.timezone.utc)
    NUM_POINTS: int = 30 
    
    # --- 可視化設定 (KML) ---
    BASE_ALTITUDE: float = 40000.0         # 天井面 (Layer C) の基準高度 [m]
    DEPTH_SCALE_HEIGHT: float = 250.0      # 深さ方向の描画スケール [m/km] (1/4縮尺: 1km=250m)
    FLOAT_ALTITUDE_A: float = 400.0        # Layer A (円) を地表から浮かせる高さ [m]
    
    # 円の大きさ計算係数: 半径 = (1.5 ^ M) * CIRCLE_BASE_SIZE
    CIRCLE_BASE_SIZE: float = 500.0


# =========================================================
# 2. ユーティリティ関数 (Helpers)
# =========================================================

def get_depth_style_info(depth: float) -> Tuple[str, str, str]:
    """ 深さに応じたスタイルIDとカラーコードを返します """
    # 戻り値: (style_id, line_color_bgr, poly_color_bgr)
    
    if depth < 10.0:
        return "D1", "ff00a5ff", "7f00a5ff"  # 0-10km: オレンジ
    elif depth < 20.0:
        return "D2", "ff00ffff", "7f00ffff"  # 10-20km: 黄色
    elif depth < 30.0:
        return "D3", "ff00ff00", "7f00ff00"  # 20-30km: 緑
    else:
        return "D4", "ffffff00", "7fffffff"  # 30km-: シアン

def get_depth_colors(depth: float) -> Tuple[str, str]:
    """ 深さに応じた色コード（線、面）のみを取得します """
    _, line_color, _ = get_depth_style_info(depth)
    
    # 簡易化のため、共通のカラーコードをベースに生成
    # オレンジ: 00a5ff, 黄: 00ffff, 緑: 00ff00, シアン: ffff00 (BGR)
    if depth < 10.0:   bgr = "00a5ff"
    elif depth < 20.0: bgr = "00ffff"
    elif depth < 30.0: bgr = "00ff00"
    else:              bgr = "ffff00"

    return f"ff{bgr}", f"c0{bgr}"

def generate_circle_coords(center_lon: float, center_lat: float, radius_m: float, num_points: int = 36, altitude: float = 0) -> str:
    """ 中心座標と半径から円を描くための座標列を生成します """
    coords = []
    R = 6378137.0 # 地球半径 (m)
    
    for i in range(num_points + 1):
        angle = math.radians(i * (360 / num_points))
        dx = radius_m * math.cos(angle)
        dy = radius_m * math.sin(angle)
        
        dlat = dy / R
        dlon = dx / (R * math.cos(math.radians(center_lat)))
        
        new_lat = center_lat + math.degrees(dlat)
        new_lon = center_lon + math.degrees(dlon)
        coords.append(f"{new_lon},{new_lat},{altitude}")
    return " ".join(coords)

def find_latest_data_file(directory: str, extension: str = ".dat", exclude_files: Optional[List[str]] = None) -> Optional[str]:
    """ 指定フォルダ内で最も新しい .dat ファイルを探します """
    if exclude_files is None: exclude_files = []
    
    if not os.path.exists(directory):
        return None
        
    candidates = []
    try:
        for f in os.listdir(directory):
            if f.lower().endswith(extension) and f not in exclude_files:
                candidates.append(f)
    except OSError:
        return None
    
    if not candidates:
        return None
    
    # 更新日時順にソート (新しい順)
    candidates.sort(key=lambda x: os.path.getmtime(os.path.join(directory, x)), reverse=True)
    return candidates[0]


# =========================================================
# 3. データ読み込みクラス (DataLoader)
# =========================================================

class DataLoader:
    """ ファイルからのデータ読み込みを担当するクラス """
    
    @staticmethod
    def load_earthquake_data() -> List[Dict[str, Any]]:
        """ 優先順位に従って地震データを読み込みます """
        
        # 1. 自動検出 (Dataフォルダ内の最新 .dat)
        if not os.path.exists(Config.DATA_DIR):
            os.makedirs(Config.DATA_DIR)
            print(f"フォルダ作成: {Config.DATA_DIR} を作成しました。")

        latest_file = find_latest_data_file(Config.DATA_DIR, exclude_files=["cat_dummy.dat"])
        if latest_file:
            path = os.path.join(Config.DATA_DIR, latest_file)
            print(f"ファイル検索: 最新データ [{path}] を検出。")
            return DataLoader._parse_custom_dat(path)
            
        # 2. 自動検出失敗 -> デフォルト名で試行
        if os.path.exists(Config.DATA_FILE_CUSTOM):
            print(f"ファイル検索: デフォルト [{Config.DATA_FILE_CUSTOM}] を読み込みます。")
            return DataLoader._parse_custom_dat(Config.DATA_FILE_CUSTOM)

        # 3. CSV形式
        if os.path.exists(Config.DATA_FILE_CSV):
            print(f"ファイル検索: CSV [{Config.DATA_FILE_CSV}] を読み込みます。")
            return DataLoader._parse_csv(Config.DATA_FILE_CSV)
            
        # 4. データなし -> ダミー生成
        print("情報: 有効なデータが見つかりません。ダミーデータを生成します。")
        return DataLoader._generate_dummy_data()

    @staticmethod
    def _parse_custom_dat(filename: str) -> List[Dict[str, Any]]:
        """ スペース区切りデータのパース """
        data = []
        print(f"[{filename}] を読み込んでいます...")
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                for i, line in enumerate(f):
                    parts = line.split()
                    if len(parts) < 10: continue
                    try:
                        # 0:lon, 1:lat, 2:year, 3:month, 4:day, 5:mag, 6:depth, 7:h, 8:m, 9:s
                        sec_val = float(parts[9])
                        second = int(sec_val)
                        micro = int((sec_val - second) * 1000000)
                        
                        dt = datetime.datetime(
                            int(float(parts[2])), int(float(parts[3])), int(float(parts[4])),
                            int(float(parts[7])), int(float(parts[8])), second, micro,
                            tzinfo=datetime.timezone.utc
                        )
                        data.append({
                            "id": f"EQ{i+1:03d}",
                            "lat": float(parts[1]),
                            "lon": float(parts[0]),
                            "depth": float(parts[6]),
                            "mag": float(parts[5]),
                            "time": dt
                        })
                    except ValueError:
                        continue
            print(f"成功: {len(data)} 件読み込みました。")
            return data
        except Exception as e:
            print(f"エラー: {e}")
            return []

    @staticmethod
    def _parse_csv(filename: str) -> List[Dict[str, Any]]:
        """ CSVデータのパース """
        data = []
        try:
            with open(filename, 'r', encoding='utf-8-sig') as f:
                reader = csv.DictReader(f)
                for i, row in enumerate(reader):
                    try:
                        time_str = row['Timestamp'].strip()
                        # 簡易的な日時パース
                        dt = datetime.datetime.fromisoformat(time_str.replace('/', '-'))
                        if dt.tzinfo is None: dt = dt.replace(tzinfo=datetime.timezone.utc)
                        
                        data.append({
                            "id": f"CSV{i+1:02d}",
                            "lat": float(row['Latitude']),
                            "lon": float(row['Longitude']),
                            "depth": float(row['Depth']),
                            "mag": float(row['Magnitude']),
                            "time": dt
                        })
                    except: continue
            return data
        except: return []

    @staticmethod
    def _generate_dummy_data() -> List[Dict[str, Any]]:
        """ ダミーデータの生成 """
        data = []
        def r_date(s: datetime.datetime, e: datetime.datetime) -> datetime.datetime:
            d = e - s
            return s + datetime.timedelta(seconds=random.randrange(int(d.total_seconds())))

        for i in range(Config.NUM_POINTS):
            data.append({
                "id": f"RND{i+1:02d}",
                "lon": round(random.uniform(Config.LON_MIN, Config.LON_MAX), 4),
                "lat": round(random.uniform(Config.LAT_MIN, Config.LAT_MAX), 4),
                "depth": round(random.uniform(Config.DEPTH_MIN, Config.DEPTH_MAX), 1),
                "mag": round(random.uniform(Config.MAG_MIN, Config.MAG_MAX), 1),
                "time": r_date(Config.START_DATE, Config.END_DATE)
            })
        return data

    @staticmethod
    def load_polygon() -> List[Tuple[str, str]]:
        """ 領域ポリゴンの読み込み """
        path = Config.DATA_FILE_POLYGON
        if not os.path.exists(path):
            print("領域ポリゴンなし: デフォルト矩形を使用します。")
            m = 0.05
            # 数値を文字列化して返す
            return [
                (str(Config.LON_MIN - m), str(Config.LAT_MIN - m)),
                (str(Config.LON_MAX + m), str(Config.LAT_MIN - m)),
                (str(Config.LON_MAX + m), str(Config.LAT_MAX + m)),
                (str(Config.LON_MIN - m), str(Config.LAT_MAX + m)),
                (str(Config.LON_MIN - m), str(Config.LAT_MIN - m))
            ]
            
        print(f"[{path}] を読み込んでいます...")
        coords = []
        try:
            with open(path, 'r', encoding='utf-8') as f:
                for line in f:
                    p = line.split()
                    if len(p) >= 2: coords.append((p[0], p[1]))
            if coords and coords[0] != coords[-1]:
                coords.append(coords[0]) # Loopを閉じる
            return coords
        except: return []


# =========================================================
# 4. KML生成クラス (KMLBuilder)
# =========================================================

class KMLBuilder:
    """ KML構造の構築を担当するクラス """
    
    def __init__(self):
        self.kml_ns = "http://www.opengis.net/kml/2.2"
        ET.register_namespace('', self.kml_ns)
        self.root = ET.Element(f"{{{self.kml_ns}}}kml")
        self.doc = ET.SubElement(self.root, "Document")
        ET.SubElement(self.doc, "name").text = "南アルプス周辺 地震活動"
        ET.SubElement(self.doc, "open").text = "0"
        
        self._define_styles()
        self.tz_jst = datetime.timezone(datetime.timedelta(hours=9), 'JST')

    def _define_styles(self) -> None:
        """ KMLスタイル定義の共通化 """
        # 深さ別スタイル
        for i in range(1, 5):
            depth_val = (i-1)*10 + 5 # 5, 15, 25, 35
            sid, line_col, poly_col = get_depth_style_info(float(depth_val))
            
            s = ET.SubElement(self.doc, "Style", id=f"StyleDepth_{sid}")
            l = ET.SubElement(s, "LineStyle")
            ET.SubElement(l, "color").text = line_col
            ET.SubElement(l, "width").text = "6"
            p = ET.SubElement(s, "PolyStyle")
            ET.SubElement(p, "color").text = poly_col
            b = ET.SubElement(s, "BalloonStyle")
            ET.SubElement(b, "text").text = "<h3>$[name]</h3>$[description]"

        # 天井面スタイル
        s_plane = ET.SubElement(self.doc, "Style", id="refPlane")
        p_plane = ET.SubElement(s_plane, "PolyStyle")
        ET.SubElement(p_plane, "color").text = "33ffffff"
        l_plane = ET.SubElement(s_plane, "LineStyle")
        ET.SubElement(l_plane, "width").text = "0"

        # 領域枠線スタイル
        s_area = ET.SubElement(self.doc, "Style", id="StyleAreaLine")
        l_area = ET.SubElement(s_area, "LineStyle")
        ET.SubElement(l_area, "color").text = "ff00ffff" # 黄色
        ET.SubElement(l_area, "width").text = "4"


    def _create_placemark_base(self, folder: ET.Element, name: str, eq_data: Dict[str, Any], style_url: Optional[str] = None) -> ET.Element:
        """ Placemark作成の共通処理（DRY） """
        pm = ET.SubElement(folder, "Placemark")
        ET.SubElement(pm, "name").text = name
        if style_url:
            ET.SubElement(pm, "styleUrl").text = style_url
            
        # TimeStamp
        ts = eq_data["time"].astimezone(self.tz_jst)
        ET.SubElement(ET.SubElement(pm, "TimeStamp"), "when").text = ts.isoformat()
        
        # Description
        desc = f"""<b>ID:</b> {eq_data['id']}<br/><b>M:</b> {eq_data['mag']}<br/>
<b>深さ:</b> {eq_data['depth']} km<br/><b>日時:</b> {ts.strftime('%Y/%m/%d %H:%M:%S')}"""
        ET.SubElement(pm, "description").text = desc.replace("\n", "")
        
        return pm

    def add_layer_A(self, earthquakes: List[Dict[str, Any]]) -> None:
        """ レイヤーA構築: 震央分布（円） """
        folder = ET.SubElement(self.doc, "Folder")
        ET.SubElement(folder, "name").text = "A. 震央分布 (円の大きさ=M, 色=深さ)"
        ET.SubElement(folder, "open").text = "0"

        for eq in earthquakes:
            _, poly_color = get_depth_colors(eq['depth'])
            # 半径計算
            radius = (1.5 ** eq['mag']) * Config.CIRCLE_BASE_SIZE
            
            pm = self._create_placemark_base(folder, f"[A] {eq['id']}", eq)
            
            # 個別スタイル定義 (インライン)
            s = ET.SubElement(pm, "Style")
            l = ET.SubElement(s, "LineStyle")
            ET.SubElement(l, "color").text = "ffffffff"
            ET.SubElement(l, "width").text = "2"
            p = ET.SubElement(s, "PolyStyle")
            ET.SubElement(p, "color").text = poly_color
            
            # ポリゴン描画
            poly = ET.SubElement(pm, "Polygon")
            ET.SubElement(poly, "altitudeMode").text = "relativeToGround"
            ring = ET.SubElement(ET.SubElement(poly, "outerBoundaryIs"), "LinearRing")
            
            coords = generate_circle_coords(
                eq['lon'], eq['lat'], radius, altitude=Config.FLOAT_ALTITUDE_A
            )
            ET.SubElement(ring, "coordinates").text = coords

    def add_layer_B(self, earthquakes: List[Dict[str, Any]]) -> None:
        """ レイヤーB構築: 地表からの柱 """
        folder = ET.SubElement(self.doc, "Folder")
        ET.SubElement(folder, "name").text = "B. 震源位置 (地表)"
        ET.SubElement(folder, "open").text = "0"

        for eq in earthquakes:
            sid, _, _ = get_depth_style_info(eq['depth'])
            pm = self._create_placemark_base(folder, f"[B] {eq['id']}", eq, f"#StyleDepth_{sid}")
            
            length_m = eq["depth"] * Config.DEPTH_SCALE_HEIGHT
            
            ls = ET.SubElement(pm, "LineString")
            ET.SubElement(ls, "extrude").text = "1"
            ET.SubElement(ls, "altitudeMode").text = "relativeToGround"
            ET.SubElement(ls, "coordinates").text = f"{eq['lon']},{eq['lat']},0 {eq['lon']},{eq['lat']},{length_m}"

    def add_layer_C(self, earthquakes: List[Dict[str, Any]], polygon_coords: List[Tuple[str, str]]) -> None:
        """ レイヤーC構築: 天井からの柱と基準面 """
        folder = ET.SubElement(self.doc, "Folder")
        ET.SubElement(folder, "name").text = "C. 震源位置 (天井)"
        ET.SubElement(folder, "visibility").text = "0"
        ET.SubElement(folder, "open").text = "0"

        # 1. 天井からの柱
        for eq in earthquakes:
            sid, _, _ = get_depth_style_info(eq['depth'])
            # 強制非表示設定
            pm = self._create_placemark_base(folder, f"[C] {eq['id']}", eq, f"#StyleDepth_{sid}")
            ET.SubElement(pm, "visibility").text = "0"
            
            length_m = eq["depth"] * Config.DEPTH_SCALE_HEIGHT
            top_alt = Config.BASE_ALTITUDE
            btm_alt = Config.BASE_ALTITUDE - length_m
            
            ls = ET.SubElement(pm, "LineString")
            ET.SubElement(ls, "altitudeMode").text = "absolute"
            ET.SubElement(ls, "coordinates").text = \
                f"{eq['lon']},{eq['lat']},{top_alt} {eq['lon']},{eq['lat']},{btm_alt}"

        # 2. 天井面ポリゴン
        pm_plane = ET.SubElement(folder, "Placemark")
        ET.SubElement(pm_plane, "name").text = "天井面 (深さ基準)"
        ET.SubElement(pm_plane, "visibility").text = "0"
        ET.SubElement(pm_plane, "styleUrl").text = "#refPlane"
        
        poly = ET.SubElement(pm_plane, "Polygon")
        ET.SubElement(poly, "altitudeMode").text = "absolute"
        ring = ET.SubElement(ET.SubElement(poly, "outerBoundaryIs"), "LinearRing")
        
        # ポリゴン座標文字列の生成
        coords_str = " ".join([f"{lon},{lat},{Config.BASE_ALTITUDE}" for lon, lat in polygon_coords])
        ET.SubElement(ring, "coordinates").text = coords_str

    def add_layer_Area(self, polygon_coords: List[Tuple[str, str]]) -> None:
        """ レイヤーD構築: 対象領域 (枠線) """
        folder = ET.SubElement(self.doc, "Folder")
        ET.SubElement(folder, "name").text = "D. 対象領域 (枠線)"
        ET.SubElement(folder, "open").text = "1"

        if not polygon_coords:
            return

        pm = ET.SubElement(folder, "Placemark")
        ET.SubElement(pm, "name").text = "対象領域"
        ET.SubElement(pm, "styleUrl").text = "#StyleAreaLine"
        
        ls = ET.SubElement(pm, "LineString")
        ET.SubElement(ls, "tessellate").text = "1"
        ET.SubElement(ls, "altitudeMode").text = "clampToGround"
        
        # 座標文字列の生成
        coords_str = " ".join([f"{lon},{lat},0" for lon, lat in polygon_coords])
        ET.SubElement(ls, "coordinates").text = coords_str


    def save_kml(self, kml_filename: str) -> None:
        """ KMLファイルとして保存 """
        kml_str = ET.tostring(self.root, encoding='utf-8')
        
        # 構文チェック
        try:
            xml.dom.minidom.parseString(kml_str)
            print("チェック: KML構文は正常です。")
        except Exception as e:
            print(f"エラー: KML構文エラー: {e}")
            return # 保存しない
            
        print(f"KMLファイルを作成中: {kml_filename}")
        with open(kml_filename, "wb") as f:
            f.write(kml_str)
        print(f"保存完了: {kml_filename}")


# =========================================================
# 5. メイン実行ブロック
# =========================================================

def main() -> None:
    print("--- 地震活動KML生成ツールを開始します ---")
    
    # 1. データ読み込み
    data = DataLoader.load_earthquake_data()
    data.sort(key=lambda x: x["time"])
    
    polygon_coords = DataLoader.load_polygon()
    
    # 2. KML構築
    builder = KMLBuilder()
    builder.add_layer_A(data)
    builder.add_layer_B(data)

    builder.add_layer_C(data, polygon_coords)
    builder.add_layer_Area(polygon_coords)

    
    # 3. 保存
    builder.save_kml(Config.FILENAME_KML)
    print("-" * 40)

if __name__ == "__main__":
    main()
