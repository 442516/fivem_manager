import os
import sys
import shutil
import time
import ctypes
import re
import json
import stat
import hashlib
import traceback
import unicodedata
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RESET   = "\033[0m"
BOLD    = "\033[1m"
DIM     = "\033[2m"
CYAN    = "\033[96m"
BLUE    = "\033[94m"
GREEN   = "\033[92m"
YELLOW  = "\033[93m"
RED     = "\033[91m"
MAGENTA = "\033[95m"
WHITE   = "\033[97m"
GRAY    = "\033[90m"

URL_EN = "https://gta5mods.hk416.org/en"
URL_ZH = "https://gta5mods.hk416.org/"

VEHICLE_DATA_MAP = {
    "handling.meta":       "HANDLING_FILE",
    "vehiclelayouts.meta": "VEHICLE_LAYOUTS_FILE",
    "vehicles.meta":       "VEHICLE_METADATA_FILE",
    "carcols.meta":        "CARCOLS_FILE",
    "carvariations.meta":  "VEHICLE_VARIATION_FILE",
    "vehicleextras.meta":  "EXTRA_TITLE_UPDATE_DATA",
    "contentunlocks.meta": "CONTENT_UNLOCKING_META_FILE",
    "dlctext.meta":        "DLCTEXT_FILE",
    "shop_vehicle.meta":   "VEHICLE_SHOP_DLC_FILE",
}

JUNK_EXTENSIONS = {
    ".txt", ".md", ".pdf", ".rpf", ".docx", ".doc",
    ".zip", ".7z", ".rar", ".tar", ".gz",
    ".exe", ".bat", ".sh", ".py",
    ".jpg", ".jpeg", ".png", ".gif", ".bmp",
    ".url", ".lnk", ".ini", ".log", ".nfo",
}

AUDIO_VALID_SUFFIXES = {
    "_amp.dat10.rel", "_game.dat151.rel", "_sounds.dat54.rel",
    "_amp.dat10.nametable", "_game.dat151.nametable", "_sounds.dat54.nametable",
}

META_EXTENSIONS = {".meta", ".dat"}
STREAM_EXTENSIONS = {".yft", ".ytd", ".ydr", ".ydd", ".ybn", ".ymap", ".awc"}
TUNING_EXTENSIONS = {".yft", ".ytd", ".ydr"}
STREAM_WARN_BYTES = 16 * 1024 * 1024
INVALID_NAME_CHARS = set("!@#$%^&*()=[]{};:<>?, ")

LANG_NAMES = {
    "1":  "English",
    "2":  "简体中文",
    "3":  "繁體中文",
    "4":  "Deutsch",
    "5":  "Русский",
    "6":  "Français",
    "7":  "Español",
    "8":  "Português",
    "9":  "日本語",
    "10": "한국어",
    "11": "Indonesia",
}

LANG_IS_CHINESE = {"2", "3"}

DEDUP_ENABLED = True
CURRENT_LANG_KEY = "1"
USE_UNICODE = True
_LANG_CACHE = {}

_RE_ANSI = re.compile(r"\033\[[0-9;]*m")
_RE_XML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_RE_MODEL_NAME = re.compile(r"<modelName>\s*([^<\s]+)\s*</modelName>", re.IGNORECASE)
_RE_TXD_NAME = re.compile(r"<txdName>\s*([^<\s]+)\s*</txdName>", re.IGNORECASE)
_RE_MENU_PREFIX = re.compile(r"^\[\d+\]\s*")
_RE_KITS_BLOCK = re.compile(r"<Kits>(.*?)</Kits>", re.IGNORECASE | re.DOTALL)
_RE_KIT_ID = re.compile(r"<id\s+value\s*=\s*[\"\'](\d+)[\"\']\s*/?>", re.IGNORECASE)
_RE_AUDIO_AMP = re.compile(r"AUDIO_SYNTHDATA[\'\"]\s+[\'\"]audioconfig/([^\'\"]+)_amp\.dat[\'\"]")
_RE_AUDIO_GAME = re.compile(r"AUDIO_GAMEDATA[\'\"]\s+[\'\"]audioconfig/([^\'\"]+)_game\.dat[\'\"]")
_RE_AUDIO_SOUNDS = re.compile(r"AUDIO_SOUNDDATA[\'\"]\s+[\'\"]audioconfig/([^\'\"]+)_sounds\.dat[\'\"]")
_RE_AUDIO_WAVE = re.compile(r"AUDIO_WAVEPACK[\'\"]\s+[\'\"]sfx/([^\'\"]+)[\'\"]")
_RE_OLD_DATA_FILE = re.compile(r"data_file\s+[\'\"][^\'\"]+[\'\"]\s+[\'\"]([^\'\"]+)[\'\"]")
_RE_OLD_FILES_BLOCK = re.compile(r"files\s*\{([^}]*)\}", re.DOTALL)
_RE_QUOTED = re.compile(r"[\'\"]([^\'\"]+)[\'\"]")

_LANG_TABLE = {'welcome_title': {'1': 'FiveM Resource Manager',
                   '2': 'FiveM 资源管理工具',
                   '3': 'FiveM 資源管理工具',
                   '4': 'FiveM Ressourcen-Manager',
                   '5': 'FiveM Menedzher resursov',
                   '6': 'FiveM Gestionnaire de ressources',
                   '7': 'FiveM Administrador de Recursos',
                   '8': 'FiveM Gerenciador de Recursos',
                   '9': 'FiveM Risousu Kanri Tsuuru',
                   '10': 'FiveM Risoseu Gwanri Dogu',
                   '11': 'FiveM Alat Manajemen Sumber Daya'},
 'welcome_author': {'1': 'Author: Ashveil',
                    '2': '作者：Ashveil',
                    '3': '作者：Ashveil',
                    '4': 'Autor: Ashveil',
                    '5': 'Avtor: Ashveil',
                    '6': 'Auteur : Ashveil',
                    '7': 'Autor: Ashveil',
                    '8': 'Autor: Ashveil',
                    '9': 'Sakusha: Ashveil',
                    '10': 'Jejagja: Ashveil',
                    '11': 'Penulis: Ashveil'},
 'welcome_desc': {'1': 'An all-in-one tool for FiveM server owners.\n'
                       'Supports audio pack merging, vehicle pack merging,\n'
                       'manifest generation, junk file cleanup,\n'
                       'and vehicle tuning part organization.\n'
                       'All packs must already be in FiveM format before use.\n'
                       'Convert .rpf files at: {url}en',
                  '2': '面向 FiveM 服务器管理员的一体化资源管理工具。\n'
                       '支持音频包整合、载具包整合、资源清单生成、\n'
                       '无关文件清理、以及改装件整理功能。\n'
                       '所有资源包在使用前须已转换为 FiveM 格式。\n'
                       '使用 Akkariin 的 ZeroDream Mod 在线转换：{url}',
                  '3': '面向 FiveM 伺服器管理員的一體化資源管理工具。\n'
                       '支援音訊包整合、載具包整合、資源清單產生、\n'
                       '無關檔案清理、以及改裝件整理功能。\n'
                       '所有資源包在使用前須已轉換為 FiveM 格式。\n'
                       '使用 Akkariin 的 ZeroDream Mod 線上轉換：{url}',
                  '4': 'All-in-One-Tool fuer FiveM-Server.\n'
                       'Unterstuetzt Audio-/Fahrzeugpaket-Zusammenfuehrung,\n'
                       'Manifest-Generierung, Junk-Datei-Bereinigung\n'
                       'und Tuning-Teil-Organisation.\n'
                       'Alle Pakete muessen im FiveM-Format vorliegen.\n'
                       'Konvertierung unter: {url}en',
                  '5': 'Universalnyy instrument dlya serverov FiveM.\n'
                       "Podderzhivayet ob'yedineniye audio i transportnykh paketov,\n"
                       'generatsiyu manifesta, ochistku musornych faylov\n'
                       'i organizatsiyu tiuning-zapchastey.\n'
                       "Vse pakety dolzhny byt' v formate FiveM.\n"
                       'Konvertatsiya: {url}en',
                  '6': 'Outil tout-en-un pour serveurs FiveM.\n'
                       'Fusion de packs audio/vehicules, generation de manifeste,\n'
                       'nettoyage de fichiers inutiles et organisation des pieces.\n'
                       'Tous les packs doivent etre au format FiveM.\n'
                       'Conversion sur : {url}en',
                  '7': 'Herramienta todo-en-uno para servidores FiveM.\n'
                       'Fusion de packs de audio/vehiculos, generacion de manifesto,\n'
                       'limpieza de archivos y organizacion de piezas de tuning.\n'
                       'Todos los packs deben estar en formato FiveM.\n'
                       'Conversion en: {url}en',
                  '8': 'Ferramenta completa para servidores FiveM.\n'
                       'Mescla de packs de audio/veiculos, geracao de manifest,\n'
                       'limpeza de arquivos e organizacao de pecas de tuning.\n'
                       'Todos os packs devem estar no formato FiveM.\n'
                       'Conversao em: {url}en',
                  '9': 'FiveM saaba muke no ichikan kanri tsuuru.\n'
                       'Oodio/sharyou pakku no toukei, maniphesuto seisei,\n'
                       'gomi fairu no seiri, chyuuningu buhinn no seiri.\n'
                       'Subete no pakku wa FiveM keishiki de hitsuyou.\n'
                       'Henkan: {url}en',
                  '10': 'FiveM seobeoleul wihan ollein-weon dogu.\n'
                        'Odio/charyangpek byeonghap, maenipaeseuteu saengseong,\n'
                        'jeongnipajil jeongri, tyuning bupum jeongni jiwo.\n'
                        'Modeun peaki FiveM hyeongsige isseoya ham.\n'
                        'Byeonhwan: {url}en',
                  '11': 'Alat lengkap untuk server FiveM.\n'
                        'Mendukung penggabungan paket audio/kendaraan,\n'
                        'pembuatan manifest, pembersihan file sampah,\n'
                        'dan pengorganisasian suku cadang tuning.\n'
                        'Semua paket harus dalam format FiveM.\n'
                        'Konversi di: {url}en'},
 'dedup_notice': {'1': 'NOTE: Duplicate file removal is ON by default.\n'
                       '      Files with the same name will be skipped during merge.\n'
                       '      Press ENTER to keep this on, or type 1 to turn it OFF.',
                  '2': '提示：默认开启去重功能。\n      整合时相同文件名的文件将被自动跳过。\n      直接回车保持开启，输入 1 关闭去重。',
                  '3': '提示：預設開啟去重功能。\n      整合時相同檔案名稱的檔案將被自動略過。\n      直接 ENTER 保持開啟，輸入 1 關閉去重。',
                  '4': 'HINWEIS: Duplikat-Entfernung ist standardmaessig AN.\n'
                       '         Dateien mit gleichem Namen werden beim Zusammenfuehren '
                       'uebersprungen.\n'
                       '         ENTER druecken zum Behalten, 1 eingeben zum Deaktivieren.',
                  '5': 'PRIMECHANIE: Udaleniye dublikatov VKLYUCHENO po umolchaniyu.\n'
                       '             Fayly s odinakovymi imenami budut propushcheny.\n'
                       "             Nazhmite ENTER chtoby ostavit', ili 1 chtoby otklyuchit'.",
                  '6': 'NOTE : La suppression des doublons est activee par defaut.\n'
                       '       Les fichiers ayant le meme nom seront ignores.\n'
                       '       Appuyez sur ENTREE pour conserver, ou tapez 1 pour desactiver.',
                  '7': 'NOTA: La eliminacion de duplicados esta activada por defecto.\n'
                       '      Los archivos con el mismo nombre se omitiran.\n'
                       '      Pulsa ENTER para mantener, o escribe 1 para desactivar.',
                  '8': 'NOTA: Remocao de duplicatas esta ativada por padrao.\n'
                       '      Arquivos com o mesmo nome serao ignorados.\n'
                       '      Pressione ENTER para manter, ou digite 1 para desativar.',
                  '9': 'CHUI: Jufuku sakujo wa deforluto de ON desu.\n'
                       '      Doujou na namae no fairu wa sukippu saremasu.\n'
                       '      ENTER de ON no mama, 1 de OFF ni narimayu.',
                  '10': 'CHAMGO: Jungbok jegeo gineung i gibonjeok euro hwalseonghwa doeo '
                        'issseumnida.\n'
                        '        Gateun ireumui pail eun geonneo-twemnida.\n'
                        '        ENTER ro yuji, 1 ro bihwalseonghwa.',
                  '11': 'CATATAN: Penghapusan duplikat AKTIF secara default.\n'
                        '         File dengan nama sama akan dilewati saat penggabungan.\n'
                        '         Tekan ENTER untuk mempertahankan, atau ketik 1 untuk '
                        'menonaktifkan.'},
 'dedup_off': {'1': 'Duplicate removal is now OFF.',
               '2': '去重功能已关闭。',
               '3': '去重功能已關閉。',
               '4': 'Duplikat-Entfernung ist jetzt AUS.',
               '5': 'Udaleniye dublikatov OTKLYUCHENO.',
               '6': 'Suppression des doublons DESACTIVEE.',
               '7': 'Eliminacion de duplicados DESACTIVADA.',
               '8': 'Remocao de duplicatas DESATIVADA.',
               '9': 'Jufuku sakujo OFF ni narimashita.',
               '10': 'Jungbok jegeo gineung i kkeojyeossseumnida.',
               '11': 'Penghapusan duplikat sekarang NONAKTIF.'},
 'menu_title': {'1': 'MAIN MENU',
                '2': '主菜单',
                '3': '主選單',
                '4': 'HAUPTMENU',
                '5': 'GLAVNOYE MENYU',
                '6': 'MENU PRINCIPAL',
                '7': 'MENU PRINCIPAL',
                '8': 'MENU PRINCIPAL',
                '9': 'MEIN MENYU',
                '10': 'MEIN MENYU',
                '11': 'MENU UTAMA'},
 'menu_1': {'1': '[1]  Merge audio packs',
            '2': '[1]  整合音频包',
            '3': '[1]  整合音訊包',
            '4': '[1]  Audiopakete zusammenfuehren',
            '5': "[1]  Ob'yedinit' audio pakety",
            '6': '[1]  Fusionner les packs audio',
            '7': '[1]  Fusionar paquetes de audio',
            '8': '[1]  Mesclar pacotes de audio',
            '9': '[1]  Oodio pakku wo toukei suru',
            '10': '[1]  Odio paeg byeonghap',
            '11': '[1]  Gabung paket audio'},
 'menu_2': {'1': '[2]  Generate audio manifest',
            '2': '[2]  生成音频资源清单',
            '3': '[2]  產生音訊資源清單',
            '4': '[2]  Audio-Manifest generieren',
            '5': "[2]  Sozdat' audio manifest",
            '6': '[2]  Generer le manifest audio',
            '7': '[2]  Generar manifest de audio',
            '8': '[2]  Gerar manifest de audio',
            '9': '[2]  Oodio maniphesuto seisei',
            '10': '[2]  Odio maenipeoseuteu saengseong',
            '11': '[2]  Buat manifest audio'},
 'menu_3': {'1': '[3]  Merge vehicle packs',
            '2': '[3]  整合载具包',
            '3': '[3]  整合載具包',
            '4': '[3]  Fahrzeugpakete zusammenfuehren',
            '5': "[3]  Ob'yedinit' transportnyye pakety",
            '6': '[3]  Fusionner les packs vehicules',
            '7': '[3]  Fusionar paquetes de vehiculos',
            '8': '[3]  Mesclar pacotes de veiculos',
            '9': '[3]  Sharyou pakku wo toukei suru',
            '10': '[3]  Charyangpek byeonghap',
            '11': '[3]  Gabung paket kendaraan'},
 'menu_4': {'1': '[4]  Generate vehicle manifest',
            '2': '[4]  生成载具资源清单',
            '3': '[4]  產生載具資源清單',
            '4': '[4]  Fahrzeug-Manifest generieren',
            '5': "[4]  Sozdat' transport manifest",
            '6': '[4]  Generer le manifest vehicules',
            '7': '[4]  Generar manifest de vehiculos',
            '8': '[4]  Gerar manifest de veiculos',
            '9': '[4]  Sharyou maniphesuto seisei',
            '10': '[4]  Charyang maenipeoseuteu saengseong',
            '11': '[4]  Buat manifest kendaraan'},
 'menu_5': {'1': '[5]  Organize tuning parts in existing vehicle pack',
            '2': '[5]  整理已有载具包中的改装件',
            '3': '[5]  整理已有載具包中的改裝件',
            '4': '[5]  Tuning-Teile in vorhandenem Fahrzeugpaket organisieren',
            '5': "[5]  Organizovat' tiuning-zapchasti v sushchestvuyushchem pakete",
            '6': '[5]  Organiser les pieces de tuning dans un pack existant',
            '7': '[5]  Organizar piezas de tuning en un paquete existente',
            '8': '[5]  Organizar pecas de tuning em pacote existente',
            '9': '[5]  Kizon sharyou pakku no chyuuningu buhinn wo seiri suru',
            '10': '[5]  Gijeon charyangpek ui tyuning bupum jeongni',
            '11': '[5]  Atur suku cadang tuning di paket kendaraan yang ada'},
 'mg_sub_1': {'1': '[1]  Scan audio pack',
              '2': '[1]  扫描音频包',
              '3': '[1]  掃描音訊包',
              '4': '[1]  Audiopaket scannen',
              '5': '[1]  Сканировать аудио-пакет',
              '6': '[1]  Scanner un pack audio',
              '7': '[1]  Escanear pack de audio',
              '8': '[1]  Escanear pacote de audio',
              '9': '[1]  音声パックをスキャン',
              '10': '[1]  오디오 팩 스캔',
              '11': '[1]  Pindai paket audio'},
 'mg_sub_2': {'1': '[2]  Scan vehicle pack',
              '2': '[2]  扫描载具包',
              '3': '[2]  掃描載具包',
              '4': '[2]  Fahrzeugpaket scannen',
              '5': '[2]  Сканировать транспортный пакет',
              '6': '[2]  Scanner un pack vehicules',
              '7': '[2]  Escanear pack de vehiculos',
              '8': '[2]  Escanear pacote de veiculos',
              '9': '[2]  車両パックをスキャン',
              '10': '[2]  차량 팩 스캔',
              '11': '[2]  Pindai paket kendaraan'},
 'mg_sub_3': {'1': '[3]  Back to main menu',
              '2': '[3]  返回主菜单',
              '3': '[3]  返回主選單',
              '4': '[3]  Zurueck zum Hauptmenue',
              '5': '[3]  Вернуться в главное меню',
              '6': '[3]  Retour au menu principal',
              '7': '[3]  Volver al menu principal',
              '8': '[3]  Voltar ao menu principal',
              '9': '[3]  メインメニューに戻る',
              '10': '[3]  메인 메뉴로 돌아가기',
              '11': '[3]  Kembali ke menu utama'},
 'mg_title_menu': {'1': 'Mark Guard - Select Scan Mode',
                   '2': 'Mark 卫士 - 选择扫描模式',
                   '3': 'Mark 衛士 - 選擇掃描模式',
                   '4': 'Mark Guard - Scanmodus auswaehlen',
                   '5': 'Mark Guard - Выберите режим сканирования',
                   '6': 'Mark Guard - Choisir le mode de scan',
                   '7': 'Mark Guard - Seleccionar modo de escaneo',
                   '8': 'Mark Guard - Selecionar modo de escaneamento',
                   '9': 'Mark Guard - スキャンモードを選択',
                   '10': 'Mark Guard - 스캔 모드 선택',
                   '11': 'Mark Guard - Pilih mode pemindaian'},
 'mg_issue_no_both': {'1': 'No data files or stream files found anywhere in this pack',
                      '2': '此包内未找到任何数据文件或流式文件',
                      '3': '此包內未找到任何資料檔案或串流檔案',
                      '4': 'Keine Datendateien oder Stream-Dateien im Paket gefunden',
                      '5': 'Файлы данных и потоковые файлы не найдены в пакете',
                      '6': 'Aucun fichier de donnees ou de flux trouve dans ce pack',
                      '7': 'No se encontraron archivos de datos o stream en este pack',
                      '8': 'Nenhum arquivo de dados ou stream encontrado neste pack',
                      '9': 'このパックにデータファイルもストリームファイルも見つかりません',
                      '10': '이 팩에서 데이터 파일이나 스트림 파일을 찾을 수 없습니다',
                      '11': 'Tidak ada file data atau stream ditemukan di paket ini'},
 'mg_issue_no_data': {'1': 'No .meta data files found (handling, vehicles, carcols, etc.)',
                      '2': '未找到 .meta 数据文件（handling、vehicles、carcols 等）',
                      '3': '未找到 .meta 資料檔案（handling、vehicles、carcols 等）',
                      '4': 'Keine .meta Datendateien gefunden (handling, vehicles, carcols usw.)',
                      '5': 'Файлы данных .meta не найдены (handling, vehicles, carcols и т.д.)',
                      '6': 'Aucun fichier de donnees .meta trouve (handling, vehicles, carcols, '
                           'etc.)',
                      '7': 'No se encontraron archivos .meta (handling, vehicles, carcols, etc.)',
                      '8': 'Nenhum arquivo .meta encontrado (handling, vehicles, carcols, etc.)',
                      '9': '.meta データファイルが見つかりません（handling、vehicles、carcols など）',
                      '10': '.meta 데이터 파일을 찾을 수 없습니다 (handling, vehicles, carcols 등)',
                      '11': 'Tidak ada file data .meta ditemukan (handling, vehicles, carcols, '
                            'dll.)'},
 'mg_issue_no_stream': {'1': 'No model files found (.yft .ytd .ydr etc.)',
                        '2': '未找到模型文件（.yft .ytd .ydr 等）',
                        '3': '未找到模型檔案（.yft .ytd .ydr 等）',
                        '4': 'Keine Modelldateien gefunden (.yft .ytd .ydr usw.)',
                        '5': 'Файлы моделей не найдены (.yft .ytd .ydr и т.д.)',
                        '6': 'Aucun fichier de modele trouve (.yft .ytd .ydr etc.)',
                        '7': 'No se encontraron archivos de modelo (.yft .ytd .ydr etc.)',
                        '8': 'Nenhum arquivo de modelo encontrado (.yft .ytd .ydr etc.)',
                        '9': 'モデルファイルが見つかりません (.yft .ytd .ydr など)',
                        '10': '모델 파일을 찾을 수 없습니다 (.yft .ytd .ydr 등)',
                        '11': 'Tidak ada file model ditemukan (.yft .ytd .ydr dll.)'},
 'mg_issue_no_manifest': {'1': 'Missing fxmanifest.lua  (can be auto-generated)',
                          '2': '缺少 fxmanifest.lua（可自动生成）',
                          '3': '缺少 fxmanifest.lua（可自動產生）',
                          '4': 'fxmanifest.lua fehlt  (kann automatisch generiert werden)',
                          '5': 'fxmanifest.lua отсутствует  (можно сгенерировать автоматически)',
                          '6': 'fxmanifest.lua manquant  (peut etre genere automatiquement)',
                          '7': 'fxmanifest.lua no encontrado  (se puede generar automaticamente)',
                          '8': 'fxmanifest.lua ausente  (pode ser gerado automaticamente)',
                          '9': 'fxmanifest.lua がありません  (自動生成可能)',
                          '10': 'fxmanifest.lua 없음  (자동 생성 가능)',
                          '11': 'fxmanifest.lua tidak ada  (dapat dibuat otomatis)'},
 'mg_issue_no_manifest_nofix': {'1': 'Missing fxmanifest.lua  (cannot auto-generate due to other '
                                     'issues)',
                                '2': '缺少 fxmanifest.lua（因存在其他问题，无法自动生成）',
                                '3': '缺少 fxmanifest.lua（因存在其他問題，無法自動產生）',
                                '4': 'fxmanifest.lua fehlt  (wegen anderer Probleme nicht '
                                     'automatisch generierbar)',
                                '5': 'fxmanifest.lua отсутствует  (не может быть сгенерирован '
                                     'из-за других проблем)',
                                '6': 'fxmanifest.lua manquant  (impossible a generer '
                                     'automatiquement en raison d autres problemes)',
                                '7': 'fxmanifest.lua no encontrado  (no se puede generar por otros '
                                     'problemas)',
                                '8': 'fxmanifest.lua ausente  (nao pode ser gerado devido a outros '
                                     'problemas)',
                                '9': 'fxmanifest.lua がありません  (他の問題のため自動生成不可)',
                                '10': 'fxmanifest.lua 없음  (다른 문제로 자동 생성 불가)',
                                '11': 'fxmanifest.lua tidak ada  (tidak dapat dibuat otomatis '
                                      'karena masalah lain)'},
 'mg_issue_invalid_char': {'1': 'Invalid character in filename: {f}',
                           '2': '文件名含非法字符：{f}',
                           '3': '檔案名稱含非法字元：{f}',
                           '4': 'Ungueltige Zeichen im Dateinamen: {f}',
                           '5': 'Недопустимые символы в имени файла: {f}',
                           '6': 'Caracteres invalides dans le nom de fichier : {f}',
                           '7': 'Caracteres no validos en el nombre de archivo: {f}',
                           '8': 'Caracteres invalidos no nome do arquivo: {f}',
                           '9': 'ファイル名に無効な文字があります: {f}',
                           '10': '파일 이름에 잘못된 문자가 있습니다: {f}',
                           '11': 'Karakter tidak valid dalam nama file: {f}'},
 'mg_issue_bad_suffix': {'1': 'Incomplete suffix: {f}  ->  should be: {g}',
                         '2': '后缀不完整：{f}  ->  应为：{g}',
                         '3': '副檔名不完整：{f}  ->  應為：{g}',
                         '4': 'Unvollstaendige Endung: {f}  ->  sollte sein: {g}',
                         '5': 'Неполный суффикс: {f}  ->  должен быть: {g}',
                         '6': 'Suffixe incomplet : {f}  ->  devrait etre : {g}',
                         '7': 'Sufijo incompleto: {f}  ->  deberia ser: {g}',
                         '8': 'Sufixo incompleto: {f}  ->  deveria ser: {g}',
                         '9': '不完全なサフィックス: {f}  ->  正しくは: {g}',
                         '10': '불완전한 접미사: {f}  ->  올바른 값: {g}',
                         '11': 'Sufiks tidak lengkap: {f}  ->  seharusnya: {g}'},
 'mg_issue_unexpected': {'1': 'Unexpected file: {f}',
                         '2': '意外文件：{f}',
                         '3': '意外檔案：{f}',
                         '4': 'Unerwartete Datei: {f}',
                         '5': 'Неожиданный файл: {f}',
                         '6': 'Fichier inattendu : {f}',
                         '7': 'Archivo inesperado: {f}',
                         '8': 'Arquivo inesperado: {f}',
                         '9': '予期しないファイル: {f}',
                         '10': '예상치 못한 파일: {f}',
                         '11': 'File tidak terduga: {f}'},
 'mg_issue_no_ac': {'1': 'Missing audioconfig/ folder',
                    '2': '缺少 audioconfig/ 文件夹',
                    '3': '缺少 audioconfig/ 資料夾',
                    '4': 'Fehlender audioconfig/ Ordner',
                    '5': 'Отсутствует папка audioconfig/',
                    '6': 'Dossier audioconfig/ manquant',
                    '7': 'Falta carpeta audioconfig/',
                    '8': 'Pasta audioconfig/ ausente',
                    '9': 'audioconfig/ フォルダがありません',
                    '10': 'audioconfig/ 폴더가 없습니다',
                    '11': 'Folder audioconfig/ tidak ada'},
 'mg_issue_no_sfx': {'1': 'Missing sfx/ folder',
                     '2': '缺少 sfx/ 文件夹',
                     '3': '缺少 sfx/ 資料夾',
                     '4': 'Fehlender sfx/ Ordner',
                     '5': 'Отсутствует папка sfx/',
                     '6': 'Dossier sfx/ manquant',
                     '7': 'Falta carpeta sfx/',
                     '8': 'Pasta sfx/ ausente',
                     '9': 'sfx/ フォルダがありません',
                     '10': 'sfx/ 폴더가 없습니다',
                     '11': 'Folder sfx/ tidak ada'},
 'mg_pack_warn': {'1': 'Mark Guard warning in {p}: {r}',
                  '2': 'Mark 卫士警告 {p}：{r}',
                  '3': 'Mark 衛士警告 {p}：{r}',
                  '4': 'Mark Guard Warnung in {p}: {r}',
                  '5': 'Предупреждение Mark Guard в {p}: {r}',
                  '6': 'Avertissement Mark Guard dans {p} : {r}',
                  '7': 'Advertencia Mark Guard en {p}: {r}',
                  '8': 'Aviso Mark Guard em {p}: {r}',
                  '9': 'Mark Guard 警告 {p}: {r}',
                  '10': 'Mark Guard 경고 {p}: {r}',
                  '11': 'Peringatan Mark Guard di {p}: {r}'},
 'menu_audio': {'1': '[1]  Audio Tools',
                '2': '[1]  音频工具',
                '3': '[1]  音訊工具',
                '4': '[1]  Audio-Werkzeuge',
                '5': '[1]  Аудио инструменты',
                '6': '[1]  Outils audio',
                '7': '[1]  Herramientas de audio',
                '8': '[1]  Ferramentas de audio',
                '9': '[1]  オーディオツール',
                '10': '[1]  오디오 도구',
                '11': '[1]  Alat Audio'},
 'menu_vehicle': {'1': '[2]  Vehicle Tools',
                  '2': '[2]  载具工具',
                  '3': '[2]  載具工具',
                  '4': '[2]  Fahrzeug-Werkzeuge',
                  '5': '[2]  Инструменты для транспорта',
                  '6': '[2]  Outils vehicules',
                  '7': '[2]  Herramientas de vehiculos',
                  '8': '[2]  Ferramentas de veiculos',
                  '9': '[2]  車両ツール',
                  '10': '[2]  차량 도구',
                  '11': '[2]  Alat Kendaraan'},
 'menu_mark_entry': {'1': '[3]  Mark Guard',
                     '2': '[3]  Mark 卫士',
                     '3': '[3]  Mark 衛士',
                     '4': '[3]  Mark Guard',
                     '5': '[3]  Mark Guard',
                     '6': '[3]  Mark Guard',
                     '7': '[3]  Mark Guard',
                     '8': '[3]  Mark Guard',
                     '9': '[3]  Mark Guard',
                     '10': '[3]  Mark Guard',
                     '11': '[3]  Mark Guard'},
 'main_menu_exit': {'1': '[4]  Exit',
                    '2': '[4]  退出',
                    '3': '[4]  離開',
                    '4': '[4]  Beenden',
                    '5': '[4]  Выход',
                    '6': '[4]  Quitter',
                    '7': '[4]  Salir',
                    '8': '[4]  Sair',
                    '9': '[4]  終了',
                    '10': '[4]  종료',
                    '11': '[4]  Keluar'},
 'audio_menu_title': {'1': 'Audio Tools',
                      '2': '音频工具',
                      '3': '音訊工具',
                      '4': 'Audio-Werkzeuge',
                      '5': 'Аудио инструменты',
                      '6': 'Outils audio',
                      '7': 'Herramientas de audio',
                      '8': 'Ferramentas de audio',
                      '9': 'オーディオツール',
                      '10': '오디오 도구',
                      '11': 'Alat Audio'},
 'audio_menu_desc': {'1': 'Manage FiveM audio resource packs.\n'
                          '  Mode 1: Merge multiple small audio packs into one large pack.\n'
                          '  Mode 2: Auto-generate fxmanifest.lua for an existing audio pack.\n'
                          'All packs must already be in FiveM format (audioconfig/ + sfx/).',
                     '2': '管理 FiveM 音频资源包。\n'
                          '  模式 1：将多个小音频包整合为一个大包。\n'
                          '  模式 2：为已有音频包自动生成 fxmanifest.lua。\n'
                          '所有资源包须已转换为 FiveM 格式（含 audioconfig/ 和 sfx/）。',
                     '3': '管理 FiveM 音訊資源包。\n'
                          '  模式 1：將多個小音訊包整合為一個大包。\n'
                          '  模式 2：為已有音訊包自動產生 fxmanifest.lua。\n'
                          '所有資源包須已轉換為 FiveM 格式（含 audioconfig/ 和 sfx/）。',
                     '4': 'FiveM-Audiopakete verwalten.\n'
                          '  Modus 1: Mehrere kleine Pakete zusammenfuehren.\n'
                          '  Modus 2: fxmanifest.lua automatisch generieren.\n'
                          'Alle Pakete muessen im FiveM-Format vorliegen.',
                     '5': 'Управление аудио-пакетами FiveM.\n'
                          '  Режим 1: Объединить несколько пакетов в один.\n'
                          '  Режим 2: Автоматически создать fxmanifest.lua.\n'
                          'Все пакеты должны быть в формате FiveM.',
                     '6': 'Gerer les packs audio FiveM.\n'
                          '  Mode 1 : Fusionner plusieurs petits packs en un seul.\n'
                          '  Mode 2 : Generer fxmanifest.lua automatiquement.\n'
                          'Tous les packs doivent etre au format FiveM.',
                     '7': 'Gestionar packs de audio FiveM.\n'
                          '  Modo 1: Fusionar varios packs en uno grande.\n'
                          '  Modo 2: Generar fxmanifest.lua automaticamente.\n'
                          'Todos los packs deben estar en formato FiveM.',
                     '8': 'Gerenciar packs de audio FiveM.\n'
                          '  Modo 1: Mesclar varios packs em um grande.\n'
                          '  Modo 2: Gerar fxmanifest.lua automaticamente.\n'
                          'Todos os packs devem estar no formato FiveM.',
                     '9': 'FiveM オーディオパックを管理。\n'
                          '  モード 1: 複数の小パックを一つに統合。\n'
                          '  モード 2: fxmanifest.lua を自動生成。\n'
                          'すべてのパックは FiveM 形式である必要があります。',
                     '10': 'FiveM 오디오 팩 관리.\n'
                           '  모드 1: 여러 소형 팩을 하나로 병합.\n'
                           '  모드 2: fxmanifest.lua 자동 생성.\n'
                           '모든 팩은 FiveM 형식이어야 합니다.',
                     '11': 'Kelola paket audio FiveM.\n'
                           '  Mode 1: Gabungkan beberapa paket kecil.\n'
                           '  Mode 2: Buat fxmanifest.lua otomatis.\n'
                           'Semua paket harus dalam format FiveM.'},
 'vehicle_menu_title': {'1': 'Vehicle Tools',
                        '2': '载具工具',
                        '3': '載具工具',
                        '4': 'Fahrzeug-Werkzeuge',
                        '5': 'Инструменты для транспорта',
                        '6': 'Outils vehicules',
                        '7': 'Herramientas de vehiculos',
                        '8': 'Ferramentas de veiculos',
                        '9': '車両ツール',
                        '10': '차량 도구',
                        '11': 'Alat Kendaraan'},
 'vehicle_menu_desc': {'1': 'Manage FiveM vehicle resource packs.\n'
                            '  Mode 1: Merge multiple single-vehicle packs into one large pack.\n'
                            '  Mode 2: Auto-generate fxmanifest.lua for an existing vehicle pack.\n'
                            '  Mode 3: Organize tuning parts into subfolders by model name.\n'
                            '  Mode 4: Add a single vehicle pack to an existing merged pack.\n'
                            'All packs must already be in FiveM format (data/ and/or stream/).',
                       '2': '管理 FiveM 载具资源包。\n'
                            '  模式 1：将多个单车包整合为一个大包。\n'
                            '  模式 2：为已有载具包自动生成 fxmanifest.lua。\n'
                            '  模式 3：按模型名整理改装件至子文件夹。\n'
                            '  模式 4：将单辆载具添加到已有的整合包中。\n'
                            '所有资源包须已转换为 FiveM 格式（含 data/ 和/或 stream/）。',
                       '3': '管理 FiveM 載具資源包。\n'
                            '  模式 1：將多個單車包整合為一個大包。\n'
                            '  模式 2：為已有載具包自動產生 fxmanifest.lua。\n'
                            '  模式 3：按模型名整理改裝件至子資料夾。\n'
                            '  模式 4：將單輛載具加入已有的整合包中。\n'
                            '所有資源包須已轉換為 FiveM 格式（含 data/ 和/或 stream/）。',
                       '4': 'FiveM-Fahrzeugpakete verwalten.\n'
                            '  Modus 1: Mehrere Einzelfahrzeugpakete zusammenfuehren.\n'
                            '  Modus 2: fxmanifest.lua automatisch generieren.\n'
                            '  Modus 3: Tuning-Teile in Unterordner nach Modellname sortieren.\n'
                            '  Modus 4: Einzelfahrzeug zu vorhandenem Paket hinzufuegen.\n'
                            'Alle Pakete muessen im FiveM-Format vorliegen.',
                       '5': 'Управление транспортными пакетами FiveM.\n'
                            '  Режим 1: Объединить несколько пакетов в один.\n'
                            '  Режим 2: Автоматически создать fxmanifest.lua.\n'
                            '  Режим 3: Организовать тюнинг-запчасти по подпапкам.\n'
                            '  Режим 4: Добавить один пакет к существующему.\n'
                            'Все пакеты должны быть в формате FiveM.',
                       '6': 'Gerer les packs vehicules FiveM.\n'
                            '  Mode 1 : Fusionner plusieurs packs en un seul.\n'
                            '  Mode 2 : Generer fxmanifest.lua automatiquement.\n'
                            '  Mode 3 : Organiser les pieces de tuning par nom de modele.\n'
                            '  Mode 4 : Ajouter un vehicule a un pack existant.\n'
                            'Tous les packs doivent etre au format FiveM.',
                       '7': 'Gestionar packs de vehiculos FiveM.\n'
                            '  Modo 1: Fusionar varios packs en uno grande.\n'
                            '  Modo 2: Generar fxmanifest.lua automaticamente.\n'
                            '  Modo 3: Organizar piezas de tuning por nombre de modelo.\n'
                            '  Modo 4: Agregar un vehiculo a un pack existente.\n'
                            'Todos los packs deben estar en formato FiveM.',
                       '8': 'Gerenciar packs de veiculos FiveM.\n'
                            '  Modo 1: Mesclar varios packs em um grande.\n'
                            '  Modo 2: Gerar fxmanifest.lua automaticamente.\n'
                            '  Modo 3: Organizar pecas de tuning por nome do modelo.\n'
                            '  Modo 4: Adicionar um veiculo a um pack existente.\n'
                            'Todos os packs devem estar no formato FiveM.',
                       '9': 'FiveM 車両パックを管理。\n'
                            '  モード 1: 複数の単体パックを一つに統合。\n'
                            '  モード 2: fxmanifest.lua を自動生成。\n'
                            '  モード 3: チューニングパーツをモデル名でサブフォルダに整理。\n'
                            '  モード 4: 単体車両を既存パックに追加。\n'
                            'すべてのパックは FiveM 形式である必要があります。',
                       '10': 'FiveM 차량 팩 관리.\n'
                             '  모드 1: 여러 단일 팩을 하나로 병합.\n'
                             '  모드 2: fxmanifest.lua 자동 생성.\n'
                             '  모드 3: 모델 이름별로 튜닝 부품을 하위 폴더에 정리.\n'
                             '  모드 4: 기존 팩에 단일 차량 추가.\n'
                             '모든 팩은 FiveM 형식이어야 합니다.',
                       '11': 'Kelola paket kendaraan FiveM.\n'
                             '  Mode 1: Gabungkan beberapa paket tunggal.\n'
                             '  Mode 2: Buat fxmanifest.lua otomatis.\n'
                             '  Mode 3: Atur suku cadang tuning per subfolder.\n'
                             '  Mode 4: Tambahkan kendaraan tunggal ke paket yang ada.\n'
                             'Semua paket harus dalam format FiveM.'},
 'am_sub_1': {'1': '[1]  Merge audio packs',
              '2': '[1]  整合音频包',
              '3': '[1]  整合音訊包',
              '4': '[1]  Audiopakete zusammenfuehren',
              '5': '[1]  Объединить аудио-пакеты',
              '6': '[1]  Fusionner les packs audio',
              '7': '[1]  Fusionar paquetes de audio',
              '8': '[1]  Mesclar pacotes de audio',
              '9': '[1]  音声パックを統合',
              '10': '[1]  오디오 팩 통합',
              '11': '[1]  Gabung paket audio'},
 'am_sub_2': {'1': '[2]  Generate audio manifest',
              '2': '[2]  生成音频资源清单',
              '3': '[2]  產生音訊資源清單',
              '4': '[2]  Audio-Manifest generieren',
              '5': '[2]  Создать аудио-манифест',
              '6': '[2]  Generer le manifest audio',
              '7': '[2]  Generar manifest de audio',
              '8': '[2]  Gerar manifest de audio',
              '9': '[2]  音声マニフェスト生成',
              '10': '[2]  오디오 매니페스트 생성',
              '11': '[2]  Buat manifest audio'},
 'am_sub_3': {'1': '[3]  Fill in missing audio (scan for new files)',
              '2': '[3]  补齐缺失音频（扫描新增文件）',
              '3': '[3]  補齊缺失音訊（掃描新增檔案）',
              '4': '[3]  Fehlende Audiodateien ergaenzen (neue Dateien scannen)',
              '5': '[3]  Дополнить недостающее аудио (сканировать новые файлы)',
              '6': "[3]  Completer l'audio manquant (scanner les nouveaux fichiers)",
              '7': '[3]  Completar audio faltante (escanear archivos nuevos)',
              '8': '[3]  Completar audio faltante (escanear novos arquivos)',
              '9': '[3]  不足しているオーディオを補完（新規ファイルをスキャン）',
              '10': '[3]  누락된 오디오 채우기（새 파일 스캔）',
              '11': '[3]  Lengkapi audio yang hilang (pindai file baru)'},
 'fill_audio_prompt': {'1': 'Enter path of the merged audio pack to scan',
                       '2': '请输入要扫描的整合音频包路径',
                       '3': '請輸入要掃描的整合音訊包路徑',
                       '4': 'Pfad des zu scannenden zusammengefuehrten Audiopakets eingeben',
                       '5': 'Введите путь к объединённому аудио-пакету для сканирования',
                       '6': 'Entrez le chemin du pack audio fusionne a scanner',
                       '7': 'Introduce la ruta del pack de audio fusionado a escanear',
                       '8': 'Digite o caminho do pack de audio mesclado a escanear',
                       '9': 'スキャンする統合音声パックのパスを入力してください',
                       '10': '스캔할 통합 오디오 팩의 경로를 입력하세요',
                       '11': 'Masukkan path paket audio gabungan yang akan dipindai'},
 'fill_audio_scanning': {'1': 'Scanning for new audio files...',
                         '2': '正在扫描新增的音频文件...',
                         '3': '正在掃描新增的音訊檔案...',
                         '4': 'Suche nach neuen Audiodateien...',
                         '5': 'Поиск новых аудиофайлов...',
                         '6': 'Recherche de nouveaux fichiers audio...',
                         '7': 'Buscando nuevos archivos de audio...',
                         '8': 'Procurando novos arquivos de audio...',
                         '9': '新しいオーディオファイルをスキャン中...',
                         '10': '새 오디오 파일 스캔 중...',
                         '11': 'Memindai file audio baru...'},
 'fill_audio_found_new': {'1': 'Found {n} new audio item(s) not yet declared:',
                          '2': '发现 {n} 个尚未声明的新音频：',
                          '3': '發現 {n} 個尚未聲明的新音訊：',
                          '4': '{n} neue, noch nicht deklarierte Audio-Eintraege gefunden:',
                          '5': 'Найдено {n} новых незадекларированных аудио:',
                          '6': '{n} nouveaux elements audio non declares trouves :',
                          '7': 'Se encontraron {n} elementos de audio nuevos no declarados:',
                          '8': 'Encontrados {n} itens de audio novos nao declarados:',
                          '9': '未宣言の新しいオーディオが {n} 件見つかりました：',
                          '10': '선언되지 않은 새 오디오 {n}개를 발견했습니다：',
                          '11': 'Ditemukan {n} item audio baru yang belum dideklarasikan:'},
 'fill_audio_none_new': {'1': 'No new audio found. Manifest is already up to date.',
                         '2': '未发现新音频，资源清单已是最新。',
                         '3': '未發現新音訊，資源清單已是最新。',
                         '4': 'Keine neuen Audiodateien gefunden. Manifest ist aktuell.',
                         '5': 'Новых аудиофайлов не найдено. Манифест уже актуален.',
                         '6': 'Aucun nouvel audio trouve. Le manifest est deja a jour.',
                         '7': 'No se encontro audio nuevo. El manifest ya esta actualizado.',
                         '8': 'Nenhum audio novo encontrado. O manifest ja esta atualizado.',
                         '9': '新しいオーディオは見つかりませんでした。マニフェストは最新です。',
                         '10': '새 오디오가 없습니다. 매니페스트가 이미 최신입니다.',
                         '11': 'Tidak ada audio baru ditemukan. Manifest sudah terbaru.'},
 'fill_audio_new_item': {'1': '  [NEW] {t}: {f}',
                         '2': '  [新增] {t}：{f}',
                         '3': '  [新增] {t}：{f}',
                         '4': '  [NEU] {t}: {f}',
                         '5': '  [НОВОЕ] {t}: {f}',
                         '6': '  [NOUVEAU] {t} : {f}',
                         '7': '  [NUEVO] {t}: {f}',
                         '8': '  [NOVO] {t}: {f}',
                         '9': '  [新規] {t}: {f}',
                         '10': '  [신규] {t}: {f}',
                         '11': '  [BARU] {t}: {f}'},
 'fill_audio_writing': {'1': 'Updating fxmanifest.lua with new entries...',
                        '2': '正在将新增内容写入 fxmanifest.lua...',
                        '3': '正在將新增內容寫入 fxmanifest.lua...',
                        '4': 'fxmanifest.lua wird mit neuen Eintraegen aktualisiert...',
                        '5': 'Обновление fxmanifest.lua новыми записями...',
                        '6': 'Mise a jour de fxmanifest.lua avec les nouvelles entrees...',
                        '7': 'Actualizando fxmanifest.lua con nuevas entradas...',
                        '8': 'Atualizando fxmanifest.lua com novas entradas...',
                        '9': '新しいエントリで fxmanifest.lua を更新中...',
                        '10': '새 항목으로 fxmanifest.lua 업데이트 중...',
                        '11': 'Memperbarui fxmanifest.lua dengan entri baru...'},
 'fill_audio_done': {'1': 'Done! fxmanifest.lua updated with {n} new item(s).',
                     '2': '完成！已将 {n} 个新音频写入 fxmanifest.lua。',
                     '3': '完成！已將 {n} 個新音訊寫入 fxmanifest.lua。',
                     '4': 'Fertig! fxmanifest.lua mit {n} neuen Eintraegen aktualisiert.',
                     '5': 'Готово! fxmanifest.lua обновлён {n} новыми записями.',
                     '6': 'Termine ! fxmanifest.lua mis a jour avec {n} nouvelle(s) entree(s).',
                     '7': 'Listo! fxmanifest.lua actualizado con {n} entrada(s) nueva(s).',
                     '8': 'Concluido! fxmanifest.lua atualizado com {n} nova(s) entrada(s).',
                     '9': '完了！{n} 件の新規項目で fxmanifest.lua を更新しました。',
                     '10': '완료！{n}개의 새 항목으로 fxmanifest.lua 가 업데이트되었습니다。',
                     '11': 'Selesai! fxmanifest.lua diperbarui dengan {n} item baru.'},
 'fill_audio_no_manifest': {'1': "No existing fxmanifest.lua found. Use 'Generate audio manifest' "
                                 'first.',
                            '2': '未找到现有的 fxmanifest.lua，请先使用「生成音频资源清单」功能。',
                            '3': '未找到現有的 fxmanifest.lua，請先使用「產生音訊資源清單」功能。',
                            '4': "Keine vorhandene fxmanifest.lua gefunden. Zuerst 'Audio-Manifest "
                                 "generieren' verwenden.",
                            '5': 'Существующий fxmanifest.lua не найден. Сначала используйте '
                                 "'Создать аудио-манифест'.",
                            '6': "Aucun fxmanifest.lua existant trouve. Utilisez d'abord 'Generer "
                                 "le manifest audio'.",
                            '7': "No se encontro fxmanifest.lua existente. Usa primero 'Generar "
                                 "manifest de audio'.",
                            '8': "Nenhum fxmanifest.lua existente encontrado. Use primeiro 'Gerar "
                                 "manifest de audio'.",
                            '9': '既存の fxmanifest.lua が見つかりません。先に「音声マニフェスト生成」を使用してください。',
                            '10': "기존 fxmanifest.lua 를 찾을 수 없습니다. 먼저 '오디오 매니페스트 생성'을 사용하세요.",
                            '11': "Tidak ada fxmanifest.lua yang ada. Gunakan 'Buat manifest "
                                  "audio' terlebih dahulu."},
 'am_sub_4': {'1': '[4]  Back to main menu',
              '2': '[4]  返回主菜单',
              '3': '[4]  返回主選單',
              '4': '[4]  Zurueck zum Hauptmenue',
              '5': '[4]  Вернуться в главное меню',
              '6': '[4]  Retour au menu principal',
              '7': '[4]  Volver al menu principal',
              '8': '[4]  Voltar ao menu principal',
              '9': '[4]  メインメニューに戻る',
              '10': '[4]  메인 메뉴로 돌아가기',
              '11': '[4]  Kembali ke menu utama'},
 'vm_sub_1': {'1': '[1]  Merge vehicle packs',
              '2': '[1]  整合载具包',
              '3': '[1]  整合載具包',
              '4': '[1]  Fahrzeugpakete zusammenfuehren',
              '5': '[1]  Объединить транспортные пакеты',
              '6': '[1]  Fusionner les packs vehicules',
              '7': '[1]  Fusionar paquetes de vehiculos',
              '8': '[1]  Mesclar pacotes de veiculos',
              '9': '[1]  車両パックを統合',
              '10': '[1]  차량 팩 통합',
              '11': '[1]  Gabung paket kendaraan'},
 'vm_sub_2': {'1': '[2]  Generate vehicle manifest',
              '2': '[2]  生成载具资源清单',
              '3': '[2]  產生載具資源清單',
              '4': '[2]  Fahrzeug-Manifest generieren',
              '5': '[2]  Создать транспортный манифест',
              '6': '[2]  Generer le manifest vehicules',
              '7': '[2]  Generar manifest de vehiculos',
              '8': '[2]  Gerar manifest de veiculos',
              '9': '[2]  車両マニフェスト生成',
              '10': '[2]  차량 매니페스트 생성',
              '11': '[2]  Buat manifest kendaraan'},
 'vm_sub_3': {'1': '[3]  Organize tuning parts',
              '2': '[3]  整理改装件',
              '3': '[3]  整理改裝件',
              '4': '[3]  Tuning-Teile organisieren',
              '5': '[3]  Организовать тюнинг-запчасти',
              '6': '[3]  Organiser les pieces de tuning',
              '7': '[3]  Organizar piezas de tuning',
              '8': '[3]  Organizar pecas de tuning',
              '9': '[3]  チューニングパーツ整理',
              '10': '[3]  튜닝 부품 정리',
              '11': '[3]  Atur suku cadang tuning'},
 'vm_sub_4': {'1': '[4]  Add single vehicle to existing pack',
              '2': '[4]  将单辆载具添加到已有整合包',
              '3': '[4]  將單輛載具新增至已有整合包',
              '4': '[4]  Einzelfahrzeug zu vorhandenem Paket hinzufuegen',
              '5': '[4]  Добавить одиночный транспорт в существующий пакет',
              '6': '[4]  Ajouter un vehicule a un pack existant',
              '7': '[4]  Agregar un vehiculo a un pack existente',
              '8': '[4]  Adicionar veiculo a pack existente',
              '9': '[4]  既存パックに単体車両を追加',
              '10': '[4]  기존 팩에 단일 차량 추가',
              '11': '[4]  Tambahkan kendaraan tunggal ke paket yang ada'},
 'vm_sub_5': {'1': '[7]  Back to main menu',
              '2': '[7]  返回主菜单',
              '3': '[7]  返回主選單',
              '4': '[7]  Zurueck zum Hauptmenue',
              '5': '[7]  Вернуться в главное меню',
              '6': '[7]  Retour au menu principal',
              '7': '[7]  Volver al menu principal',
              '8': '[7]  Voltar ao menu principal',
              '9': '[7]  メインメニューに戻る',
              '10': '[7]  메인 메뉴로 돌아가기',
              '11': '[7]  Kembali ke menu utama'},
 'add_vehicle_prompt': {'1': 'Enter path of the single vehicle pack to add',
                        '2': '请输入要添加的单车资源包路径',
                        '3': '請輸入要新增的單車資源包路徑',
                        '4': 'Pfad des hinzuzufuegenden Einzelfahrzeugpakets eingeben',
                        '5': 'Введите путь к пакету одиночного транспортного средства',
                        '6': 'Entrez le chemin du pack vehicule a ajouter',
                        '7': 'Introduce la ruta del pack de vehiculo a agregar',
                        '8': 'Digite o caminho do pack de veiculo a adicionar',
                        '9': '追加する単体車両パックのパスを入力してください',
                        '10': '추가할 단일 차량 팩의 경로를 입력하세요',
                        '11': 'Masukkan path paket kendaraan tunggal yang akan ditambahkan'},
 'add_vehicle_target_prompt': {'1': 'Enter path of the existing merged vehicle pack',
                               '2': '请输入已有的整合载具包路径',
                               '3': '請輸入已有的整合載具包路徑',
                               '4': 'Pfad des vorhandenen zusammengefuehrten Fahrzeugpakets '
                                    'eingeben',
                               '5': 'Введите путь к существующему объединённому пакету',
                               '6': 'Entrez le chemin du pack vehicules fusionne existant',
                               '7': 'Introduce la ruta del pack de vehiculos fusionado existente',
                               '8': 'Digite o caminho do pack de veiculos mesclado existente',
                               '9': '既存の統合車両パックのパスを入力してください',
                               '10': '기존 병합된 차량 팩의 경로를 입력하세요',
                               '11': 'Masukkan path paket kendaraan yang sudah digabung'},
 'add_vehicle_done': {'1': 'Vehicle added successfully: {m}',
                      '2': '载具已成功添加：{m}',
                      '3': '載具已成功新增：{m}',
                      '4': 'Fahrzeug erfolgreich hinzugefuegt: {m}',
                      '5': 'Транспортное средство успешно добавлено: {m}',
                      '6': 'Vehicule ajoute avec succes : {m}',
                      '7': 'Vehiculo agregado correctamente: {m}',
                      '8': 'Veiculo adicionado com sucesso: {m}',
                      '9': '車両を正常に追加しました: {m}',
                      '10': '차량이 성공적으로 추가되었습니다: {m}',
                      '11': 'Kendaraan berhasil ditambahkan: {m}'},
 'mg_issue_old_manifest': {'1': 'Uses legacy __resource.lua  (works fine, but consider converting '
                                'via Vehicle Tools)',
                           '2': '使用了旧版 __resource.lua（可正常运行，建议在载具工具中转换为新格式）',
                           '3': '使用了舊版 __resource.lua（可正常運作，建議在載具工具中轉換為新格式）',
                           '4': 'Verwendet altes __resource.lua  (funktioniert, Konvertierung '
                                'empfohlen)',
                           '5': 'Используется устаревший __resource.lua  (работает, но '
                                'рекомендуется конвертировать)',
                           '6': "Utilise l'ancien __resource.lua  (fonctionne, mais conversion "
                                'recommandee)',
                           '7': 'Usa el antiguo __resource.lua  (funciona, pero se recomienda '
                                'convertir)',
                           '8': 'Usa o antigo __resource.lua  (funciona, mas conversao '
                                'recomendada)',
                           '9': '旧式の __resource.lua を使用中  (動作しますが変換を推奨)',
                           '10': '이전 __resource.lua 사용 중  (작동하지만 변환을 권장합니다)',
                           '11': 'Menggunakan __resource.lua lama  (masih berfungsi, disarankan '
                                 'untuk dikonversi)'},
 'vm_sub_convert': {'1': '[5]  Convert __resource.lua to fxmanifest.lua',
                    '2': '[5]  将 __resource.lua 转换为新版资源清单',
                    '3': '[5]  將 __resource.lua 轉換為新版資源清單',
                    '4': '[5]  __resource.lua zu fxmanifest.lua konvertieren',
                    '5': '[5]  Конвертировать __resource.lua в fxmanifest.lua',
                    '6': '[5]  Convertir __resource.lua en fxmanifest.lua',
                    '7': '[5]  Convertir __resource.lua a fxmanifest.lua',
                    '8': '[5]  Converter __resource.lua para fxmanifest.lua',
                    '9': '[5]  __resource.lua を fxmanifest.lua に変換',
                    '10': '[5]  __resource.lua 를 fxmanifest.lua 로 변환',
                    '11': '[5]  Konversi __resource.lua ke fxmanifest.lua'},
 'vm_sub_list_names': {'1': '[6]  Generate vehicle code list from existing pack',
                       '2': '[6]  从已有整合包生成载具代码列表',
                       '3': '[6]  從已有整合包產生載具代碼列表',
                       '4': '[6]  Fahrzeugcode-Liste aus vorhandenem Paket generieren',
                       '5': '[6]  Создать список кодов транспорта из существующего пакета',
                       '6': "[6]  Generer une liste de codes vehicules a partir d'un pack existant",
                       '7': '[6]  Generar lista de codigos de vehiculos desde un pack existente',
                       '8': '[6]  Gerar lista de codigos de veiculos a partir de um pack existente',
                       '9': '[6]  既存パックから車両コードリストを生成',
                       '10': '[6]  기존 팩에서 차량 코드 목록 생성',
                       '11': '[6]  Buat daftar kode kendaraan dari paket yang ada'},
 'list_names_prompt': {'1': 'Enter path of the merged vehicle pack (contains data/ and/or stream/)',
                       '2': '请输入已整合载具包的路径（应包含 data/ 和/或 stream/）',
                       '3': '請輸入已整合載具包的路徑（應包含 data/ 和/或 stream/）',
                       '4': 'Pfad des zusammengefuehrten Fahrzeugpakets eingeben (data/ und/oder '
                            'stream/)',
                       '5': 'Введите путь к объединённому пакету транспорта (data/ и/или stream/)',
                       '6': 'Entrez le chemin du pack vehicules fusionne (data/ et/ou stream/)',
                       '7': 'Introduce la ruta del pack de vehiculos fusionado (data/ y/o stream/)',
                       '8': 'Digite o caminho do pack de veiculos mesclado (data/ e/ou stream/)',
                       '9': '統合された車両パックのパスを入力してください（data/ と/または stream/）',
                       '10': '병합된 차량 팩의 경로를 입력하세요（data/ 및/또는 stream/）',
                       '11': 'Masukkan path paket kendaraan yang sudah digabung (data/ dan/atau '
                             'stream/)'},
 'list_names_found': {'1': 'Found {n} vehicle model(s):',
                      '2': '发现 {n} 辆载具：',
                      '3': '發現 {n} 輛載具：',
                      '4': '{n} Fahrzeugmodell(e) gefunden:',
                      '5': 'Найдено {n} модели(ей) транспорта:',
                      '6': '{n} modele(s) de vehicule trouve(s) :',
                      '7': 'Se encontraron {n} modelo(s) de vehiculo:',
                      '8': 'Encontrado(s) {n} modelo(s) de veiculo:',
                      '9': '{n} 台の車両モデルが見つかりました：',
                      '10': '차량 모델 {n}개를 발견했습니다：',
                      '11': 'Ditemukan {n} model kendaraan:'},
 'list_names_none': {'1': 'No vehicle subfolders found in data/ or stream/.',
                     '2': '在 data/ 或 stream/ 中未找到任何载具子文件夹。',
                     '3': '在 data/ 或 stream/ 中未找到任何載具子資料夾。',
                     '4': 'Keine Fahrzeug-Unterordner in data/ oder stream/ gefunden.',
                     '5': 'Подпапки транспорта не найдены в data/ или stream/.',
                     '6': 'Aucun sous-dossier vehicule trouve dans data/ ou stream/.',
                     '7': 'No se encontraron subcarpetas de vehiculos en data/ o stream/.',
                     '8': 'Nenhuma subpasta de veiculo encontrada em data/ ou stream/.',
                     '9': 'data/ または stream/ に車両サブフォルダが見つかりません。',
                     '10': 'data/ 또는 stream/ 에서 차량 하위 폴더를 찾을 수 없습니다.',
                     '11': 'Tidak ada subfolder kendaraan ditemukan di data/ atau stream/.'},
 'convert_prompt': {'1': 'Enter path of the folder containing multiple vehicle packs (with '
                         '__resource.lua)',
                    '2': '请输入包含多个载具包（含 __resource.lua）的文件夹路径',
                    '3': '請輸入包含多個載具包（含 __resource.lua）的資料夾路徑',
                    '4': 'Pfad des Ordners mit mehreren Fahrzeugpaketen (mit __resource.lua) '
                         'eingeben',
                    '5': 'Введите путь к папке с несколькими пакетами транспорта (с '
                         '__resource.lua)',
                    '6': 'Entrez le chemin du dossier contenant plusieurs packs vehicules (avec '
                         '__resource.lua)',
                    '7': 'Introduce la ruta de la carpeta con varios packs de vehiculos (con '
                         '__resource.lua)',
                    '8': 'Digite o caminho da pasta com varios packs de veiculos (com '
                         '__resource.lua)',
                    '9': '__resource.lua を含む複数の車両パックが入っているフォルダのパスを入力してください',
                    '10': '__resource.lua 가 포함된 여러 차량 팩이 있는 폴더 경로를 입력하세요',
                    '11': 'Masukkan path folder yang berisi beberapa paket kendaraan (dengan '
                          '__resource.lua)'},
 'convert_no_old': {'1': 'No __resource.lua found in this folder.',
                    '2': '此文件夹内未找到 __resource.lua。',
                    '3': '此資料夾內未找到 __resource.lua。',
                    '4': 'Keine __resource.lua in diesem Ordner gefunden.',
                    '5': '__resource.lua не найден в этой папке.',
                    '6': 'Aucun __resource.lua trouve dans ce dossier.',
                    '7': 'No se encontro __resource.lua en esta carpeta.',
                    '8': 'Nenhum __resource.lua encontrado nesta pasta.',
                    '9': 'このフォルダに __resource.lua が見つかりません。',
                    '10': '이 폴더에서 __resource.lua 를 찾을 수 없습니다.',
                    '11': 'Tidak ada __resource.lua ditemukan di folder ini.'},
 'convert_writing': {'1': 'Generating new fxmanifest.lua from files on disk...',
                     '2': '正在根据实际文件生成新的 fxmanifest.lua...',
                     '3': '正在根據實際檔案產生新的 fxmanifest.lua...',
                     '4': 'Neue fxmanifest.lua wird aus vorhandenen Dateien generiert...',
                     '5': 'Создание нового fxmanifest.lua на основе файлов на диске...',
                     '6': 'Generation du nouveau fxmanifest.lua a partir des fichiers presents...',
                     '7': 'Generando nuevo fxmanifest.lua a partir de los archivos existentes...',
                     '8': 'Gerando novo fxmanifest.lua a partir dos arquivos existentes...',
                     '9': '実際のファイルから新しい fxmanifest.lua を生成中...',
                     '10': '실제 파일을 기반으로 새 fxmanifest.lua 생성 중...',
                     '11': 'Membuat fxmanifest.lua baru berdasarkan file yang ada...'},
 'convert_checking_old': {'1': 'Checking __resource.lua for references to missing files...',
                          '2': '正在检查 __resource.lua 中引用的文件是否缺失...',
                          '3': '正在檢查 __resource.lua 中引用的檔案是否缺失...',
                          '4': 'Ueberpruefe __resource.lua auf fehlende referenzierte Dateien...',
                          '5': 'Проверка __resource.lua на отсутствующие файлы...',
                          '6': 'Verification des fichiers references dans __resource.lua...',
                          '7': 'Verificando archivos referenciados en __resource.lua...',
                          '8': 'Verificando arquivos referenciados em __resource.lua...',
                          '9': '__resource.lua で参照されているファイルの欠落を確認中...',
                          '10': '__resource.lua 에서 참조된 파일 누락 여부 확인 중...',
                          '11': 'Memeriksa file yang direferensikan di __resource.lua...'},
 'convert_missing_ref': {'1': 'Old manifest referenced a missing file: {f}',
                         '2': '旧清单引用了缺失的文件：{f}',
                         '3': '舊清單引用了缺失的檔案：{f}',
                         '4': 'Altes Manifest verweist auf fehlende Datei: {f}',
                         '5': 'Старый манифест ссылается на отсутствующий файл: {f}',
                         '6': "L'ancien manifest referencait un fichier manquant : {f}",
                         '7': 'El manifiesto antiguo referenciaba un archivo faltante: {f}',
                         '8': 'O manifest antigo referenciava um arquivo ausente: {f}',
                         '9': '旧マニフェストが参照していたファイルが見つかりません: {f}',
                         '10': '이전 매니페스트가 참조한 파일이 없습니다: {f}',
                         '11': 'Manifest lama mereferensikan file yang hilang: {f}'},
 'convert_all_refs_ok': {'1': 'All files referenced by the old manifest are present.',
                         '2': '旧清单引用的所有文件均已存在。',
                         '3': '舊清單引用的所有檔案均已存在。',
                         '4': 'Alle vom alten Manifest referenzierten Dateien sind vorhanden.',
                         '5': 'Все файлы, указанные в старом манифесте, присутствуют.',
                         '6': "Tous les fichiers references par l'ancien manifest sont presents.",
                         '7': 'Todos los archivos referenciados por el manifiesto antiguo estan '
                              'presentes.',
                         '8': 'Todos os arquivos referenciados pelo manifest antigo estao '
                              'presentes.',
                         '9': '旧マニフェストが参照するすべてのファイルが存在します。',
                         '10': '이전 매니페스트가 참조하는 모든 파일이 존재합니다.',
                         '11': 'Semua file yang direferensikan manifest lama tersedia.'},
 'convert_delete_ask': {'1': 'New fxmanifest.lua created successfully. Delete old __resource.lua '
                             'now?',
                        '2': '新的 fxmanifest.lua 已成功生成。是否现在删除旧的 __resource.lua？',
                        '3': '新的 fxmanifest.lua 已成功產生。是否現在刪除舊的 __resource.lua？',
                        '4': 'Neue fxmanifest.lua erfolgreich erstellt. Alte __resource.lua jetzt '
                             'loeschen?',
                        '5': 'Новый fxmanifest.lua успешно создан. Удалить старый __resource.lua '
                             'сейчас?',
                        '6': "Nouveau fxmanifest.lua cree avec succes. Supprimer l'ancien "
                             '__resource.lua maintenant ?',
                        '7': 'Nuevo fxmanifest.lua creado correctamente. Eliminar el antiguo '
                             '__resource.lua ahora?',
                        '8': 'Novo fxmanifest.lua criado com sucesso. Excluir o antigo '
                             '__resource.lua agora?',
                        '9': '新しい fxmanifest.lua が正常に作成されました。古い __resource.lua を今すぐ削除しますか？',
                        '10': '새 fxmanifest.lua 가 성공적으로 생성되었습니다. 이전 __resource.lua 를 지금 삭제하시겠습니까?',
                        '11': 'fxmanifest.lua baru berhasil dibuat. Hapus __resource.lua lama '
                              'sekarang?'},
 'convert_deleted': {'1': 'Old __resource.lua deleted.',
                     '2': '旧的 __resource.lua 已删除。',
                     '3': '舊的 __resource.lua 已刪除。',
                     '4': 'Alte __resource.lua geloescht.',
                     '5': 'Старый __resource.lua удален.',
                     '6': 'Ancien __resource.lua supprime.',
                     '7': 'Antiguo __resource.lua eliminado.',
                     '8': 'Antigo __resource.lua excluido.',
                     '9': '古い __resource.lua を削除しました。',
                     '10': '이전 __resource.lua 가 삭제되었습니다.',
                     '11': '__resource.lua lama telah dihapus.'},
 'convert_kept': {'1': 'Old __resource.lua kept (not deleted).',
                  '2': '旧的 __resource.lua 已保留（未删除）。',
                  '3': '舊的 __resource.lua 已保留（未刪除）。',
                  '4': 'Alte __resource.lua behalten (nicht geloescht).',
                  '5': 'Старый __resource.lua сохранён (не удалён).',
                  '6': 'Ancien __resource.lua conserve (non supprime).',
                  '7': 'Antiguo __resource.lua conservado (no eliminado).',
                  '8': 'Antigo __resource.lua mantido (nao excluido).',
                  '9': '古い __resource.lua は保持されました（削除されていません）。',
                  '10': '이전 __resource.lua 가 유지되었습니다 (삭제되지 않음).',
                  '11': '__resource.lua lama disimpan (tidak dihapus).'},
 'mg_title': {'1': 'Mark Guard - Resource Health Scanner',
              '2': 'Mark 卫士 - 资源包健康扫描引擎',
              '3': 'Mark 衛士 - 資源包健康掃描引擎',
              '4': 'Mark Guard - Ressourcen-Gesundheitsscanner',
              '5': 'Mark Guard - Сканер здоровья пакетов',
              '6': 'Mark Guard - Scanner de sante des packs',
              '7': 'Mark Guard - Escaner de salud de paquetes',
              '8': 'Mark Guard - Scanner de integridade de pacotes',
              '9': 'Mark Guard - リソース健康スキャナー',
              '10': 'Mark Guard - 리소스 상태 스캐너',
              '11': 'Mark Guard - Pemindai Kesehatan Sumber Daya'},
 'mg_desc': {'1': 'Mark Guard scans your resource packs for common issues.\n'
                  '\n'
                  'Audio checks:\n'
                  '  - Wrong/incomplete suffixes in audioconfig/\n'
                  '  - Unexpected files in sfx/ subfolders\n'
                  '  - Missing audioconfig/ or sfx/ folder\n'
                  '  - Missing fxmanifest.lua  (auto-fix available)\n'
                  '\n'
                  'Vehicle checks:\n'
                  '  - Missing data/ folder or no .meta files\n'
                  '  - Missing or empty stream/ folder\n'
                  '  - Missing fxmanifest.lua  (auto-fix available)\n'
                  '  - Invalid characters in filenames\n'
                  '\n'
                  'Mark Guard asks before applying any fix.\n'
                  'For unfixable issues it reports clearly, changing nothing.',
             '2': 'Mark 卫士扫描您的资源包，检测常见问题。\n'
                  '\n'
                  '音频检查：\n'
                  '  - audioconfig/ 内后缀错误或不完整\n'
                  '  - sfx/ 内有非 .awc 文件\n'
                  '  - 缺少 audioconfig/ 或 sfx/ 文件夹\n'
                  '  - 缺少 fxmanifest.lua（可自动修复）\n'
                  '\n'
                  '载具检查：\n'
                  '  - 缺少 data/ 文件夹或其中没有 .meta 文件\n'
                  '  - 缺少 stream/ 文件夹或 stream/ 为空\n'
                  '  - 缺少 fxmanifest.lua（可自动修复）\n'
                  '  - 文件名中含有非法字符\n'
                  '\n'
                  'Mark 卫士修复前会询问您的确认。\n'
                  '不可修复的问题：只报告，不更改任何文件。',
             '3': 'Mark 衛士掃描您的資源包，偵測常見問題。\n'
                  '\n'
                  '音訊檢查：\n'
                  '  - audioconfig/ 內副檔名錯誤或不完整\n'
                  '  - sfx/ 內有非 .awc 檔案\n'
                  '  - 缺少 audioconfig/ 或 sfx/ 資料夾\n'
                  '  - 缺少 fxmanifest.lua（可自動修復）\n'
                  '\n'
                  '載具檢查：\n'
                  '  - 缺少 data/ 資料夾或其中沒有 .meta 檔案\n'
                  '  - 缺少 stream/ 資料夾或 stream/ 為空\n'
                  '  - 缺少 fxmanifest.lua（可自動修復）\n'
                  '  - 檔案名稱中含有非法字元\n'
                  '\n'
                  'Mark 衛士修復前會詢問您的確認。\n'
                  '不可修復的問題：只回報，不更改任何檔案。',
             '4': 'Mark Guard scannt Ihre Ressourcenpakete.\n'
                  '\n'
                  'Audio-Pruefungen:\n'
                  '  - Falsche Endungen in audioconfig/\n'
                  '  - Unerwartete Dateien in sfx/\n'
                  '  - Fehlende audioconfig/ oder sfx/ Ordner\n'
                  '  - Fehlende fxmanifest.lua  (automatisch behebbar)\n'
                  '\n'
                  'Fahrzeug-Pruefungen:\n'
                  '  - Fehlender data/ Ordner oder keine .meta Dateien\n'
                  '  - Fehlender oder leerer stream/ Ordner\n'
                  '  - Fehlende fxmanifest.lua  (automatisch behebbar)\n'
                  '  - Ungueltige Zeichen in Dateinamen\n'
                  '\n'
                  'Mark Guard fragt vor jeder Korrektur nach.\n'
                  'Fuer unloesbare Probleme wird nur gemeldet.',
             '5': 'Mark Guard сканирует ваши пакеты ресурсов.\n'
                  '\n'
                  'Проверка аудио:\n'
                  '  - Неправильные суффиксы в audioconfig/\n'
                  '  - Неожиданные файлы в sfx/\n'
                  '  - Отсутствуют audioconfig/ или sfx/\n'
                  '  - Отсутствует fxmanifest.lua (авто-исправление доступно)\n'
                  '\n'
                  'Проверка транспорта:\n'
                  '  - Отсутствует data/ или нет .meta файлов\n'
                  '  - Отсутствует или пуста stream/\n'
                  '  - Отсутствует fxmanifest.lua (авто-исправление доступно)\n'
                  '  - Недопустимые символы в именах файлов\n'
                  '\n'
                  'Mark Guard спрашивает перед исправлением.\n'
                  'Для неисправимых — только сообщает.',
             '6': 'Mark Guard analyse vos packs de ressources.\n'
                  '\n'
                  'Verifications audio :\n'
                  '  - Mauvaises extensions dans audioconfig/\n'
                  '  - Fichiers inattendus dans sfx/\n'
                  '  - audioconfig/ ou sfx/ manquants\n'
                  '  - fxmanifest.lua manquant (correction auto disponible)\n'
                  '\n'
                  'Verifications vehicule :\n'
                  '  - data/ manquant ou aucun fichier .meta\n'
                  '  - stream/ manquant ou vide\n'
                  '  - fxmanifest.lua manquant (correction auto disponible)\n'
                  '  - Caracteres invalides dans les noms\n'
                  '\n'
                  'Mark Guard demande confirmation avant correction.\n'
                  'Problemes non corrigeables : signalement uniquement.',
             '7': 'Mark Guard analiza sus packs.\n'
                  '\n'
                  'Comprobaciones de audio:\n'
                  '  - Extensiones incorrectas en audioconfig/\n'
                  '  - Archivos inesperados en sfx/\n'
                  '  - audioconfig/ o sfx/ no encontrados\n'
                  '  - fxmanifest.lua no encontrado (correccion automatica disponible)\n'
                  '\n'
                  'Comprobaciones de vehiculos:\n'
                  '  - data/ no encontrado o sin archivos .meta\n'
                  '  - stream/ no encontrado o vacio\n'
                  '  - fxmanifest.lua no encontrado (correccion automatica disponible)\n'
                  '  - Caracteres no validos en nombres\n'
                  '\n'
                  'Mark Guard pregunta antes de corregir.\n'
                  'Problemas sin correccion: solo informa.',
             '8': 'Mark Guard analisa seus packs.\n'
                  '\n'
                  'Verificacoes de audio:\n'
                  '  - Extensoes incorretas em audioconfig/\n'
                  '  - Arquivos inesperados em sfx/\n'
                  '  - audioconfig/ ou sfx/ ausentes\n'
                  '  - fxmanifest.lua ausente (correcao automatica disponivel)\n'
                  '\n'
                  'Verificacoes de veiculos:\n'
                  '  - data/ ausente ou sem arquivos .meta\n'
                  '  - stream/ ausente ou vazio\n'
                  '  - fxmanifest.lua ausente (correcao automatica disponivel)\n'
                  '  - Caracteres invalidos em nomes de arquivo\n'
                  '\n'
                  'Mark Guard pergunta antes de corrigir.\n'
                  'Problemas sem correcao: apenas relata.',
             '9': 'Mark Guard はリソースパックをスキャンします。\n'
                  '\n'
                  '音声チェック：\n'
                  '  - audioconfig/ の不正なサフィックス\n'
                  '  - sfx/ 内の予期しないファイル\n'
                  '  - audioconfig/ または sfx/ がない\n'
                  '  - fxmanifest.lua がない（自動修復可能）\n'
                  '\n'
                  '車両チェック：\n'
                  '  - data/ がないか .meta ファイルがない\n'
                  '  - stream/ がないか空\n'
                  '  - fxmanifest.lua がない（自動修復可能）\n'
                  '  - ファイル名に無効な文字\n'
                  '\n'
                  'Mark Guard は修復前に確認します。\n'
                  '修復不可能な問題：報告のみ。',
             '10': 'Mark Guard 는 리소스 팩을 스캔합니다.\n'
                   '\n'
                   '오디오 검사:\n'
                   '  - audioconfig/ 의 잘못된 접미사\n'
                   '  - sfx/ 의 예상치 못한 파일\n'
                   '  - audioconfig/ 또는 sfx/ 없음\n'
                   '  - fxmanifest.lua 없음 (자동 수정 가능)\n'
                   '\n'
                   '차량 검사:\n'
                   '  - data/ 없음 또는 .meta 파일 없음\n'
                   '  - stream/ 없음 또는 비어 있음\n'
                   '  - fxmanifest.lua 없음 (자동 수정 가능)\n'
                   '  - 파일 이름에 잘못된 문자\n'
                   '\n'
                   'Mark Guard 는 수정 전에 확인합니다.\n'
                   '수정 불가 문제: 보고만 합니다.',
             '11': 'Mark Guard memindai paket sumber daya Anda.\n'
                   '\n'
                   'Pemeriksaan audio:\n'
                   '  - Ekstensi salah di audioconfig/\n'
                   '  - File tidak terduga di sfx/\n'
                   '  - audioconfig/ atau sfx/ tidak ada\n'
                   '  - fxmanifest.lua tidak ada (perbaikan otomatis tersedia)\n'
                   '\n'
                   'Pemeriksaan kendaraan:\n'
                   '  - data/ tidak ada atau tidak ada file .meta\n'
                   '  - stream/ tidak ada atau kosong\n'
                   '  - fxmanifest.lua tidak ada (perbaikan otomatis tersedia)\n'
                   '  - Karakter tidak valid dalam nama file\n'
                   '\n'
                   'Mark Guard meminta konfirmasi sebelum memperbaiki.\n'
                   'Masalah yang tidak bisa diperbaiki: hanya dilaporkan.'},
 'mg_scan_path': {'1': 'Enter the path of the pack to scan',
                  '2': '请输入要扫描的资源包路径',
                  '3': '請輸入要掃描的資源包路徑',
                  '4': 'Pfad des zu scannenden Pakets eingeben',
                  '5': 'Введите путь к пакету для сканирования',
                  '6': 'Entrez le chemin du pack a scanner',
                  '7': 'Introduce la ruta del pack a escanear',
                  '8': 'Digite o caminho do pack a escanear',
                  '9': 'スキャンするパックのパスを入力してください',
                  '10': '스캔할 팩의 경로를 입력하세요',
                  '11': 'Masukkan path paket yang akan dipindai'},
 'mg_scanning': {'1': 'Scanning with Mark Guard...',
                 '2': 'Mark 卫士扫描中...',
                 '3': 'Mark 衛士掃描中...',
                 '4': 'Mark Guard scannt...',
                 '5': 'Mark Guard сканирует...',
                 '6': 'Mark Guard scanne...',
                 '7': 'Mark Guard escaneando...',
                 '8': 'Mark Guard escaneando...',
                 '9': 'Mark Guard スキャン中...',
                 '10': 'Mark Guard 스캔 중...',
                 '11': 'Mark Guard memindai...'},
 'mg_all_ok': {'1': 'No issues found. Pack is healthy.',
               '2': '未发现任何问题，资源包状态良好。',
               '3': '未發現任何問題，資源包狀態良好。',
               '4': 'Keine Probleme gefunden. Paket ist gesund.',
               '5': 'Проблем не обнаружено. Пакет в порядке.',
               '6': 'Aucun probleme detecte. Le pack est sain.',
               '7': 'No se encontraron problemas.',
               '8': 'Nenhum problema encontrado.',
               '9': '問題は見つかりませんでした。',
               '10': '문제가 없습니다.',
               '11': 'Tidak ada masalah ditemukan.'},
 'mg_found': {'1': 'Mark Guard found {n} issue(s):',
              '2': 'Mark 卫士发现 {n} 个问题：',
              '3': 'Mark 衛士發現 {n} 個問題：',
              '4': 'Mark Guard hat {n} Problem(e) gefunden:',
              '5': 'Mark Guard обнаружил {n} проблем(у):',
              '6': 'Mark Guard a trouve {n} probleme(s) :',
              '7': 'Mark Guard encontro {n} problema(s):',
              '8': 'Mark Guard encontrou {n} problema(s):',
              '9': 'Mark Guard が {n} 件の問題を発見しました：',
              '10': 'Mark Guard 가 {n} 개의 문제를 발견했습니다：',
              '11': 'Mark Guard menemukan {n} masalah:'},
 'mg_fix_ask': {'1': 'Fix this?  [1] Yes   [2] Skip',
                '2': '是否自动修复？  [1] 是   [2] 跳过',
                '3': '是否自動修復？  [1] 是   [2] 略過',
                '4': 'Beheben?  [1] Ja   [2] Ueberspringen',
                '5': 'Исправить?  [1] Да   [2] Пропустить',
                '6': 'Corriger ?  [1] Oui   [2] Ignorer',
                '7': 'Corregir?  [1] Si   [2] Omitir',
                '8': 'Corrigir?  [1] Sim   [2] Ignorar',
                '9': '修復しますか？  [1] はい   [2] スキップ',
                '10': '수정하시겠습니까？  [1] 예   [2] 건너뜀',
                '11': 'Perbaiki?  [1] Ya   [2] Lewati'},
 'mg_fixed': {'1': 'Fixed.',
              '2': '已修复。',
              '3': '已修復。',
              '4': 'Behoben.',
              '5': 'Исправлено.',
              '6': 'Corrige.',
              '7': 'Corregido.',
              '8': 'Corrigido.',
              '9': '修復しました。',
              '10': '수정되었습니다.',
              '11': 'Diperbaiki.'},
 'mg_no_fix': {'1': 'No automatic fix available.',
               '2': '此问题暂无自动修复方案。',
               '3': '此問題暫無自動修復方案。',
               '4': 'Keine automatische Korrektur verfuegbar.',
               '5': 'Автоматическое исправление недоступно.',
               '6': 'Aucune correction automatique disponible.',
               '7': 'No hay correccion automatica disponible.',
               '8': 'Nenhuma correcao automatica disponivel.',
               '9': '自動修復は利用できません。',
               '10': '자동 수정을 사용할 수 없습니다.',
               '11': 'Tidak ada perbaikan otomatis.'},
 'mg_merge_active': {'1': 'Mark Guard scanning: {p}',
                     '2': 'Mark 卫士正在扫描：{p}',
                     '3': 'Mark 衛士正在掃描：{p}',
                     '4': 'Mark Guard scannt: {p}',
                     '5': 'Mark Guard сканирует: {p}',
                     '6': 'Mark Guard scanne : {p}',
                     '7': 'Mark Guard escaneando: {p}',
                     '8': 'Mark Guard verificando: {p}',
                     '9': 'Mark Guard スキャン中: {p}',
                     '10': 'Mark Guard 스캔 중: {p}',
                     '11': 'Mark Guard memindai: {p}'},
 'mg_detecting': {'1': 'Mark Guard detecting model...',
                  '2': 'Mark 卫士正在识别模型名...',
                  '3': 'Mark 衛士正在識別模型名稱...',
                  '4': 'Mark Guard erkennt Modell...',
                  '5': 'Mark Guard определяет модель...',
                  '6': 'Mark Guard detecte le modele...',
                  '7': 'Mark Guard detectando modelo...',
                  '8': 'Mark Guard detectando modelo...',
                  '9': 'Mark Guard モデル検出中...',
                  '10': 'Mark Guard 모델 감지 중...',
                  '11': 'Mark Guard mendeteksi model...'},
 'mg_no_files': {'1': 'No game files found: {p}',
                 '2': '未找到游戏文件：{p}',
                 '3': '未找到遊戲檔案：{p}',
                 '4': 'Keine Spieldateien gefunden: {p}',
                 '5': 'Игровые файлы не найдены: {p}',
                 '6': 'Aucun fichier de jeu : {p}',
                 '7': 'Sin archivos de juego: {p}',
                 '8': 'Sem arquivos de jogo: {p}',
                 '9': 'ゲームファイルなし: {p}',
                 '10': '게임 파일 없음: {p}',
                 '11': 'Tidak ada file game: {p}'},
 'mg_copy_fail': {'1': 'Copy failed - {f}: {e}',
                  '2': '复制失败 - {f}：{e}',
                  '3': '複製失敗 - {f}：{e}',
                  '4': 'Kopieren fehlgeschlagen - {f}: {e}',
                  '5': 'Ошибка копирования - {f}: {e}',
                  '6': 'Echec copie - {f} : {e}',
                  '7': 'Error al copiar - {f}: {e}',
                  '8': 'Falha ao copiar - {f}: {e}',
                  '9': 'コピー失敗 - {f}: {e}',
                  '10': '복사 실패 - {f}: {e}',
                  '11': 'Salin gagal - {f}: {e}'},
 'mg_summary': {'1': '  Mark Guard: {ok} OK  {warn} warning(s)  {fail} failed',
                '2': '  Mark 卫士：{ok} 正常  {warn} 警告  {fail} 失败',
                '3': '  Mark 衛士：{ok} 正常  {warn} 警告  {fail} 失敗',
                '4': '  Mark Guard: {ok} OK  {warn} Warnung(en)  {fail} fehlgeschlagen',
                '5': '  Mark Guard: {ok} OK  {warn} предупреждений  {fail} ошибок',
                '6': '  Mark Guard : {ok} OK  {warn} avertissement(s)  {fail} echec(s)',
                '7': '  Mark Guard: {ok} OK  {warn} advertencia(s)  {fail} fallo(s)',
                '8': '  Mark Guard: {ok} OK  {warn} aviso(s)  {fail} falha(s)',
                '9': '  Mark Guard: {ok} OK  {warn} 警告  {fail} 失敗',
                '10': '  Mark Guard: {ok} OK  {warn} 경고  {fail} 실패',
                '11': '  Mark Guard: {ok} OK  {warn} peringatan  {fail} gagal'},
 'sum_success': {'1': '  Success : {n}/{t}',
                 '2': '  成功：{n}/{t}',
                 '3': '  成功：{n}/{t}',
                 '4': '  Erfolgreich : {n}/{t}',
                 '5': '  Успешно : {n}/{t}',
                 '6': '  Reussi : {n}/{t}',
                 '7': '  Exito : {n}/{t}',
                 '8': '  Sucesso : {n}/{t}',
                 '9': '  成功 : {n}/{t}',
                 '10': '  성공 : {n}/{t}',
                 '11': '  Berhasil : {n}/{t}'},
 'sum_skipped': {'1': '  Skipped (duplicate) : {n}',
                 '2': '  跳过（重复）：{n}',
                 '3': '  略過（重複）：{n}',
                 '4': '  Uebersprungen (Duplikat) : {n}',
                 '5': '  Пропущено (дубликат) : {n}',
                 '6': '  Ignore (doublon) : {n}',
                 '7': '  Omitido (duplicado) : {n}',
                 '8': '  Ignorado (duplicata) : {n}',
                 '9': '  スキップ（重複）: {n}',
                 '10': '  건너뜀 (중복) : {n}',
                 '11': '  Dilewati (duplikat) : {n}'},
 'sum_failed': {'1': '  Failed / Warning : {n}',
                '2': '  失败/警告：{n}',
                '3': '  失敗/警告：{n}',
                '4': '  Fehlgeschlagen / Warnung : {n}',
                '5': '  Ошибок / Предупреждений : {n}',
                '6': '  Echecs / Avertissements : {n}',
                '7': '  Fallidos / Advertencias : {n}',
                '8': '  Falhas / Avisos : {n}',
                '9': '  失敗 / 警告 : {n}',
                '10': '  실패 / 경고 : {n}',
                '11': '  Gagal / Peringatan : {n}'},
 'pack_fail_line': {'1': '     - {p} [{m}]: {r}',
                    '2': '     - {p} [{m}]：{r}',
                    '3': '     - {p} [{m}]：{r}',
                    '4': '     - {p} [{m}]: {r}',
                    '5': '     - {p} [{m}]: {r}',
                    '6': '     - {p} [{m}] : {r}',
                    '7': '     - {p} [{m}]: {r}',
                    '8': '     - {p} [{m}]: {r}',
                    '9': '     - {p} [{m}]: {r}',
                    '10': '     - {p} [{m}]: {r}',
                    '11': '     - {p} [{m}]: {r}'},
 'reason_no_files': {'1': 'No game files found',
                     '2': '未找到游戏文件',
                     '3': '未找到遊戲檔案',
                     '4': 'Keine Spieldateien',
                     '5': 'Игровые файлы не найдены',
                     '6': 'Aucun fichier de jeu',
                     '7': 'Sin archivos de juego',
                     '8': 'Sem arquivos de jogo',
                     '9': 'ゲームファイルなし',
                     '10': '게임 파일 없음',
                     '11': 'Tidak ada file game'},
 'reason_copy_fail': {'1': 'Copy failed ({n} file(s))',
                      '2': '复制失败（{n} 个文件）',
                      '3': '複製失敗（{n} 個檔案）',
                      '4': 'Kopieren fehlgeschlagen ({n} Datei(en))',
                      '5': 'Ошибка копирования ({n} файл(ов))',
                      '6': 'Echec de copie ({n} fichier(s))',
                      '7': 'Error al copiar ({n} archivo(s))',
                      '8': 'Falha ao copiar ({n} arquivo(s))',
                      '9': 'コピー失敗 ({n} ファイル)',
                      '10': '복사 실패 ({n} 개 파일)',
                      '11': 'Salin gagal ({n} file)'},
 'choose': {'1': 'Choose an option',
            '2': '请输入选项编号',
            '3': '請輸入選項編號',
            '4': 'Option auswaehlen',
            '5': 'Vyberte punkt menyu',
            '6': 'Choisir une option',
            '7': 'Elige una opcion',
            '8': 'Escolha uma opcao',
            '9': 'Bangou wo sentaku shite kudasai',
            '10': 'Beonho reul seontaeg haseyo',
            '11': 'Pilih opsi'},
 'folder_src_prompt': {'1': 'Enter the path of the folder containing resource packs to merge',
                       '2': '请输入要整合的资源包所在文件夹的路径',
                       '3': '請輸入要整合的資源包所在資料夾的路徑',
                       '4': 'Pfad des Ordners mit den zu zusammenfuehrenden Paketen eingeben',
                       '5': "Vvedite put' k papke s paketami dlya ob'yedineniya",
                       '6': 'Entrez le chemin du dossier contenant les packs a fusionner',
                       '7': 'Introduce la ruta de la carpeta con los paquetes a fusionar',
                       '8': 'Digite o caminho da pasta com os pacotes a mesclar',
                       '9': 'Toukei suru pakku ga aru forudaa no pasu wo nyuuryoku shite kudasai',
                       '10': 'Byeonghap hal peaki issneun poldeo gyeongroreul ibnlyeog haseyo',
                       '11': 'Masukkan path folder yang berisi paket sumber daya yang akan '
                             'digabung'},
 'folder_out_prompt': {'1': 'Enter the path where the merged pack will be saved',
                       '2': '请输入整合包的输出文件夹路径',
                       '3': '請輸入整合包的輸出資料夾路徑',
                       '4': 'Ausgabepfad eingeben',
                       '5': "Vvedite put' dlya sokhraneniya ob'yedinennogo paketa",
                       '6': 'Entrez le chemin du dossier de sortie',
                       '7': 'Introduce la ruta de la carpeta de salida',
                       '8': 'Digite o caminho da pasta de saida',
                       '9': 'Shutsuryoku saki forudaa no pasu wo nyuuryoku shite kudasai',
                       '10': 'Chullyeog poldeo gyeongroreul ibnlyeog haseyo',
                       '11': 'Masukkan path folder output'},
 'out_name_prompt': {'1': 'Enter name for the merged output folder',
                     '2': '请输入整合后输出文件夹的名称',
                     '3': '請輸入整合後輸出資料夾的名稱',
                     '4': 'Name des Ausgabeordners eingeben',
                     '5': 'Vvedite imya vyikhodnoy papki',
                     '6': 'Entrer un nom pour le dossier de sortie',
                     '7': 'Introduce un nombre para la carpeta de salida',
                     '8': 'Digite um nome para a pasta de saida',
                     '9': 'Shutsuryoku forudaa mei wo nyuuryoku shite kudasai',
                     '10': 'Chullyeog poldeo ireumeul ibnlyeog haseyo',
                     '11': 'Masukkan nama folder output'},
 'out_name_hint': {'1': '(e.g.  my_vehicles)',
                   '2': '（例如：my_vehicles）',
                   '3': '（例如：my_vehicles）',
                   '4': '(z.B.  my_vehicles)',
                   '5': '(naprimer:  my_vehicles)',
                   '6': '(ex :  my_vehicles)',
                   '7': '(ej:  my_vehicles)',
                   '8': '(ex:  my_vehicles)',
                   '9': '(rei:  my_vehicles)',
                   '10': '(ye:  my_vehicles)',
                   '11': '(mis:  my_vehicles)'},
 'delete_prompt': {'1': 'Copy files then delete original packs?',
                   '2': '复制完成后，是否删除原来的资源包文件夹？',
                   '3': '複製完成後，是否刪除原來的資源包資料夾？',
                   '4': 'Originale nach dem Kopieren loeschen?',
                   '5': "Udalit' originaly posle kopirovaniya?",
                   '6': 'Supprimer les originaux apres copie ?',
                   '7': 'Eliminar originales despues de copiar?',
                   '8': 'Excluir originais apos copiar?',
                   '9': 'Kopii go sakusei shita ato, genpon wo sakujo shimasu ka?',
                   '10': 'Bogsa hu wonbon poldeo reul sagjehagesseumnikka?',
                   '11': 'Hapus folder asli setelah menyalin?'},
 'delete_yes': {'1': '  [1] Yes - copy and delete originals',
                '2': '  [1] 是 — 复制后删除原文件夹',
                '3': '  [1] 是 — 複製後刪除原資料夾',
                '4': '  [1] Ja - kopieren und loeschen',
                '5': "[1] Da - skopirovat' i udalit'",
                '6': '  [1] Oui - copier et supprimer',
                '7': '  [1] Si - copiar y eliminar',
                '8': '  [1] Sim - copiar e excluir',
                '9': '  [1] Hai - kopii shite sakujo',
                '10': '  [1] Ye - bogsa hago sagje',
                '11': '  [1] Ya - salin dan hapus'},
 'delete_no': {'1': '  [2] No  - copy only, keep originals',
               '2': '  [2] 否 — 仅复制，保留原文件夹',
               '3': '  [2] 否 — 僅複製，保留原資料夾',
               '4': '  [2] Nein - nur kopieren, behalten',
               '5': "  [2] Net - tol'ko skopirovat'",
               '6': '  [2] Non - copier uniquement',
               '7': '  [2] No - solo copiar',
               '8': '  [2] Nao - apenas copiar',
               '9': '  [2] Iie - kopii nomii',
               '10': '  [2] Aniyo - bogsa man hagi',
               '11': '  [2] Tidak - salin saja'},
 'junk_warn': {'1': 'WARNING: Junk file cleanup will scan and DELETE files with extensions\n'
                    '         such as .txt .rpf .zip .exe .jpg .png etc.\n'
                    '         This tool CANNOT guarantee your important files are safe.\n'
                    '         If you have important files in the folder, do NOT enable this.\n'
                    '         Use this feature only on packs you are sure contain only game files.',
               '2': '警告：无关文件清理功能将扫描并删除以下类型的文件：\n'
                    '      .txt .rpf .zip .exe .jpg .png 等无关格式。\n'
                    '      本工具无法保证不会删除您的重要文件。\n'
                    '      如果文件夹内有重要文件，请不要开启此功能。\n'
                    '      仅在确认资源包内全部为游戏文件时使用。',
               '3': '警告：無關檔案清理功能將掃描並刪除以下類型的檔案：\n'
                    '      .txt .rpf .zip .exe .jpg .png 等無關格式。\n'
                    '      本工具無法保證不會刪除您的重要檔案。\n'
                    '      如果資料夾內有重要檔案，請不要開啟此功能。\n'
                    '      僅在確認資源包內全部為遊戲檔案時使用。',
               '4': 'WARNUNG: Die Junk-Bereinigung scannt und LOESCHT Dateien mit Endungen\n'
                    '         wie .txt .rpf .zip .exe .jpg .png usw.\n'
                    '         Dieses Tool kann NICHT garantieren, dass wichtige Dateien sicher '
                    'sind.\n'
                    '         Wenn wichtige Dateien im Ordner sind, NICHT aktivieren.\n'
                    '         Nur fuer Pakete verwenden, die ausschliesslich Spieldateien '
                    'enthalten.',
               '5': 'PREDUPREZHDENIE: Ochistka musornych faylov udalit fayly s rasshireniyami\n'
                    '                 .txt .rpf .zip .exe .jpg .png i dr.\n'
                    "                 Instrument NE garantiruyet bezopasnost' vazhnykh faylov.\n"
                    "                 Ne aktivirujte esli v papke yest' vazhnyye fayly.\n"
                    "                 Ispol'zuyte tol'ko dlya paketov s isklyuchitel'no igrovymi "
                    'faylami.',
               '6': 'AVERTISSEMENT: Le nettoyage supprimera les fichiers avec extensions\n'
                    '               .txt .rpf .zip .exe .jpg .png etc.\n'
                    '               Cet outil NE garantit PAS la securite de vos fichiers '
                    'importants.\n'
                    "               Ne l'activez pas si le dossier contient des fichiers "
                    'importants.\n'
                    '               Utilisez uniquement sur des packs contenant exclusivement des '
                    'fichiers de jeu.',
               '7': 'ADVERTENCIA: La limpieza eliminara archivos con extensiones\n'
                    '             .txt .rpf .zip .exe .jpg .png etc.\n'
                    '             Esta herramienta NO garantiza la seguridad de archivos '
                    'importantes.\n'
                    '             No activar si la carpeta tiene archivos importantes.\n'
                    '             Usar solo en packs que contengan exclusivamente archivos de '
                    'juego.',
               '8': 'AVISO: A limpeza vai EXCLUIR arquivos com extensoes\n'
                    '       .txt .rpf .zip .exe .jpg .png etc.\n'
                    '       Esta ferramenta NAO garante a seguranca de arquivos importantes.\n'
                    '       Nao ative se houver arquivos importantes na pasta.\n'
                    '       Use apenas em packs que contenham exclusivamente arquivos de jogo.',
               '9': 'KEIKOKU: Junk fairu no seiri wa kakuchoushi .txt .rpf .zip .exe .jpg .png '
                    'nado no\n'
                    '         fairu wo SAKUJO shimasu.\n'
                    '         Jyuuyou na fairu ga anzen dato hoshoo dekimasen.\n'
                    '         Jyuuyou na fairu ga aru baai wa yuukou ni shinai de kudasai.\n'
                    '         Geemu fairu dake no pakku ni nomi shiyou shite kudasai.',
               '10': 'GYEONGGGO: Jeongni gineung eun .txt .rpf .zip .exe .jpg .png deung hwakjang '
                     'jareul\n'
                     '            gajin paileul SAGJEHAMNIDA.\n'
                     '            Jungyo pail ui anjeon eul bojanghaji mos hamnida.\n'
                     '            Jungyo pail i issdamyeon hwaelseonghaji maseyo.\n'
                     '            Gereim paileom euro man ilueoijin peake man sayonghaseyo.',
               '11': 'PERINGATAN: Pembersihan akan MENGHAPUS file dengan ekstensi\n'
                     '            .txt .rpf .zip .exe .jpg .png dll.\n'
                     '            Alat ini TIDAK menjamin keamanan file penting Anda.\n'
                     '            Jangan aktifkan jika ada file penting di folder.\n'
                     '            Gunakan hanya untuk paket yang berisi file game saja.'},
 'junk_enable': {'1': '  [1] Yes - enable junk file cleanup',
                 '2': '  [1] 是 — 开启无关文件清理',
                 '3': '  [1] 是 — 開啟無關檔案清理',
                 '4': '  [1] Ja - Junk-Bereinigung aktivieren',
                 '5': "  [1] Da - vklyuchit' ochistku musornych faylov",
                 '6': '  [1] Oui - activer le nettoyage',
                 '7': '  [1] Si - activar limpieza',
                 '8': '  [1] Sim - ativar limpeza',
                 '9': '  [1] Hai - junk fairu seiri wo yuukou ni suru',
                 '10': '  [1] Ye - jeongni gineung hwalseonghwa',
                 '11': '  [1] Ya - aktifkan pembersihan file sampah'},
 'junk_disable': {'1': '  [2] No  - skip cleanup',
                  '2': '  [2] 否 — 跳过清理',
                  '3': '  [2] 否 — 略過清理',
                  '4': '  [2] Nein - Bereinigung ueberspringen',
                  '5': "  [2] Net - propustit' ochistku",
                  '6': '  [2] Non - ignorer le nettoyage',
                  '7': '  [2] No - omitir limpieza',
                  '8': '  [2] Nao - ignorar limpeza',
                  '9': '  [2] Iie - seiri wo skip suru',
                  '10': '  [2] Aniyo - jeongni geonneo-twigi',
                  '11': '  [2] Tidak - lewati pembersihan'},
 'junk_deleted': {'1': 'Deleted junk file: {f}',
                  '2': '已删除无关文件：{f}',
                  '3': '已刪除無關檔案：{f}',
                  '4': 'Junk-Datei geloescht: {f}',
                  '5': 'Musorniy fayl udalyon: {f}',
                  '6': 'Fichier inutile supprime : {f}',
                  '7': 'Archivo basura eliminado: {f}',
                  '8': 'Arquivo inutil excluido: {f}',
                  '9': 'Junk fairu wo sakujo shimashita: {f}',
                  '10': 'Jeongni pail sagjed: {f}',
                  '11': 'File sampah dihapus: {f}'},
 'tuning_warn': {'1': "NOTE: Tuning part organizer will move files from each vehicle's stream\n"
                      "      subfolder into a separate 'tuning parts' subfolder inside it.\n"
                      "      Files matching the vehicle's model name exactly (e.g. gxa90.yft,\n"
                      '      gxa90.ytd, gxa90_hi.yft) stay in place as the main model files.\n'
                      '      All other .yft .ytd .ydr files are treated as tuning parts and '
                      'moved.\n'
                      '      This tool CANNOT guarantee 100% accuracy in identifying tuning '
                      'parts.\n'
                      '      Recommended: backup your pack before using this feature.',
                 '2': '注意：改装件整理功能将把每辆车 stream 子文件夹中的改装件文件\n'
                      '      移动到该子文件夹内的一个新建子文件夹中。\n'
                      '      与车辆模型名完全匹配的文件（如 gxa90.yft、gxa90.ytd、gxa90_hi.yft）\n'
                      '      将原地保留作为主模型文件。\n'
                      '      其余 .yft .ytd .ydr 文件将被视为改装件并移动。\n'
                      '      本工具无法保证 100% 准确识别改装件。\n'
                      '      建议：使用此功能前先备份您的资源包。',
                 '3': '注意：改裝件整理功能將把每輛車 stream 子資料夾中的改裝件檔案\n'
                      '      移動到該子資料夾內的一個新建子資料夾中。\n'
                      '      與車輛模型名完全相符的檔案（如 gxa90.yft、gxa90.ytd、gxa90_hi.yft）\n'
                      '      將原地保留作為主模型檔案。\n'
                      '      其餘 .yft .ytd .ydr 檔案將被視為改裝件並移動。\n'
                      '      本工具無法保證 100% 準確識別改裝件。\n'
                      '      建議：使用此功能前先備份您的資源包。',
                 '4': 'HINWEIS: Der Tuning-Organizer verschiebt Dateien aus den '
                      'Stream-Unterordnern\n'
                      "         jedes Fahrzeugs in einen neuen 'Tuning-Teile' Unterordner.\n"
                      '         Dateien, die genau zum Modellnamen passen (z.B. gxa90.yft, '
                      'gxa90.ytd)\n'
                      '         bleiben als Hauptmodelldateien am Platz.\n'
                      '         Alle anderen .yft .ytd .ydr Dateien werden als Tuning-Teile '
                      'behandelt.\n'
                      '         Keine 100%ige Genauigkeit garantiert.\n'
                      '         Empfehlung: Sicherungskopie vor der Nutzung erstellen.',
                 '5': 'PRIMECHANIE: Organizator tiuning-zapchastey perenesot fayly iz\n'
                      '             stream-podpapok kazhdogo avtomobilya v novuyu podpapku.\n'
                      '             Fayly, tocno sovpadayushchiye s imenem modeli (naprimer '
                      'gxa90.yft)\n'
                      '             ostanutsya kak osnovnyye fayly modeli.\n'
                      "             Vse ostal'nyye .yft .ytd .ydr budut schitat'sya zapchastami.\n"
                      "             100% tochnost' ne garantiruetsya.\n"
                      '             Rekomendatsiya: sdelayte rezervnuyu kopiyu pered '
                      "ispol'zovaniyem.",
                 '6': "NOTE : L'organisateur de pieces de tuning deplacera les fichiers des\n"
                      '       sous-dossiers stream de chaque vehicule dans un nouveau '
                      'sous-dossier.\n'
                      '       Les fichiers correspondant exactement au nom du modele (ex. '
                      'gxa90.yft)\n'
                      '       resteront en place comme fichiers principaux.\n'
                      '       Tous les autres .yft .ytd .ydr seront traites comme pieces de '
                      'tuning.\n'
                      '       Aucune garantie de precision a 100%.\n'
                      '       Recommandation : sauvegardez votre pack avant utilisation.',
                 '7': 'NOTA: El organizador de piezas de tuning movera archivos de las\n'
                      '      subcarpetas stream de cada vehiculo a una nueva subcarpeta.\n'
                      '      Los archivos que coincidan exactamente con el nombre del modelo\n'
                      '      (ej. gxa90.yft) permanecen como archivos principales.\n'
                      '      Todos los demas .yft .ytd .ydr se tratan como piezas de tuning.\n'
                      '      No se garantiza precision al 100%.\n'
                      '      Recomendacion: haz una copia de seguridad antes de usar.',
                 '8': 'NOTA: O organizador de pecas de tuning moveraa arquivos das\n'
                      '      subpastas stream de cada veiculo para uma nova subpasta.\n'
                      '      Arquivos que correspondam exatamente ao nome do modelo (ex. '
                      'gxa90.yft)\n'
                      '      permanecerao como arquivos principais.\n'
                      '      Todos os outros .yft .ytd .ydr serao tratados como pecas de tuning.\n'
                      '      Nenhuma garantia de 100% de precisao.\n'
                      '      Recomendacao: faca backup do seu pack antes de usar.',
                 '9': 'CHUI: Chyuuningu buhinn seiri wa kaku sharyou no stream subfolder kara\n'
                      '      buhinn wo atarashii subfolder ni idou shimasu.\n'
                      '      Moderu mei to kanzen ni ichi suru fairu (rei: gxa90.yft) wa\n'
                      '      mein moderu fairu toshite genchi ni nokorimasu.\n'
                      '      Sono hoka no .yft .ytd .ydr wa chyuuningu buhinn toshite idou '
                      'saremasu.\n'
                      '      100% no seikaku-sei wa hoshoo dekimasen.\n'
                      '      Suikou: shiyou mae ni pakku no bakkuappu wo totte kudasai.',
                 '10': 'CHAMGO: Tyuning bupum jeongni gineung eun gak charyangui stream\n'
                       '        hawi poldeo eseo bupum paileul sae hawi poldeo ro idong simnida.\n'
                       '        Model myeong gwa jeongwihage ilchihaneun pail (ye: gxa90.yft) eun\n'
                       '        juyo model pail ro jarie namseumnida.\n'
                       '        Naeomeojiui .yft .ytd .ydr eun tyuning bupum euro cheori '
                       'doemnida.\n'
                       '        100% jeonghwakseong eul bojanghaji mos hamnida.\n'
                       '        Gwonjangsahang: sayong jeon peageul baegeobeob haseyo.',
                 '11': 'CATATAN: Pengorganisasi suku cadang tuning akan memindahkan file dari\n'
                       '         subfolder stream setiap kendaraan ke subfolder baru.\n'
                       '         File yang persis cocok dengan nama model (mis. gxa90.yft)\n'
                       '         tetap di tempat sebagai file model utama.\n'
                       '         Semua .yft .ytd .ydr lainnya diperlakukan sebagai suku cadang.\n'
                       '         Akurasi 100% tidak dijamin.\n'
                       '         Rekomendasi: backup pack Anda sebelum menggunakan fitur ini.'},
 'tuning_folder_prompt': {'1': 'Enter the name for the tuning parts subfolder',
                          '2': '请输入改装件子文件夹的名称',
                          '3': '請輸入改裝件子資料夾的名稱',
                          '4': 'Namen des Tuning-Teile-Unterordners eingeben',
                          '5': 'Vvedite nazvaniye podpapki dlya tiuning-zapchastey',
                          '6': 'Entrez le nom du sous-dossier des pieces de tuning',
                          '7': 'Introduce el nombre de la subcarpeta de piezas de tuning',
                          '8': 'Digite o nome da subpasta de pecas de tuning',
                          '9': 'Chyuuningu buhinn subfolder no namae wo nyuuryoku shite kudasai',
                          '10': 'Tyuning bupum hawi poldeo ireumeul ibnlyeog haseyo',
                          '11': 'Masukkan nama subfolder suku cadang tuning'},
 'tuning_folder_hint': {'1': '(e.g.  tuning_parts)',
                        '2': '（例如：tuning_parts）',
                        '3': '（例如：tuning_parts）',
                        '4': '(z.B.  tuning_parts)',
                        '5': '(naprimer:  tuning_parts)',
                        '6': '(ex :  tuning_parts)',
                        '7': '(ej:  tuning_parts)',
                        '8': '(ex:  tuning_parts)',
                        '9': '(rei:  tuning_parts)',
                        '10': '(ye:  tuning_parts)',
                        '11': '(mis:  tuning_parts)'},
 'tuning_pack_prompt': {'1': 'Enter the path of the merged vehicle pack (contains stream/ folder)',
                        '2': '请输入已整合载具包的路径（应包含 stream/ 文件夹）',
                        '3': '請輸入已整合載具包的路徑（應包含 stream/ 資料夾）',
                        '4': 'Pfad des zusammengefuehrten Fahrzeugpakets eingeben (enthaelt '
                             'stream/)',
                        '5': "Vvedite put' k ob'yedinennomu paketu transporta (soderzhit stream/)",
                        '6': 'Entrez le chemin du pack vehicules fusionne (contient stream/)',
                        '7': 'Introduce la ruta del pack de vehiculos fusionado (contiene stream/)',
                        '8': 'Digite o caminho do pack de veiculos mesclado (contem stream/)',
                        '9': 'Toukei sareta sharyou pakku no pasu wo nyuuryoku (stream/ ga '
                             'hitsuyou)',
                        '10': 'Byeonghap doen charyangpek gyeongroreul ibnlyeog (stream/ poldeo '
                              'pil.)',
                        '11': 'Masukkan path paket kendaraan yang sudah digabung (berisi stream/)'},
 'tuning_moved': {'1': 'Moved tuning part: {f}',
                  '2': '已移动改装件：{f}',
                  '3': '已移動改裝件：{f}',
                  '4': 'Tuning-Teil verschoben: {f}',
                  '5': "Zapchast' peremeshchena: {f}",
                  '6': 'Piece de tuning deplacee : {f}',
                  '7': 'Pieza de tuning movida: {f}',
                  '8': 'Peca de tuning movida: {f}',
                  '9': 'Chyuuningu buhinn wo idou shimashita: {f}',
                  '10': 'Tyuning bupum idong: {f}',
                  '11': 'Suku cadang tuning dipindahkan: {f}'},
 'tuning_done': {'1': 'Tuning parts organized. Total moved: {n}',
                 '2': '改装件整理完成，共移动 {n} 个文件。',
                 '3': '改裝件整理完成，共移動 {n} 個檔案。',
                 '4': 'Tuning-Teile organisiert. Gesamt verschoben: {n}',
                 '5': 'Tiuning-zapchasti organizovany. Vsego peremeshcheno: {n}',
                 '6': 'Pieces de tuning organisees. Total deplace : {n}',
                 '7': 'Piezas de tuning organizadas. Total movido: {n}',
                 '8': 'Pecas de tuning organizadas. Total movido: {n}',
                 '9': 'Chyuuningu buhinn no seiri ga kanryou shimashita. Idou: {n} ko.',
                 '10': 'Tyuning bupum jeongni wanlyo. Idong doen pail: {n} gae.',
                 '11': 'Suku cadang tuning diorganisir. Total dipindahkan: {n}'},
 'no_stream': {'1': 'No stream/ folder found in the selected path.',
               '2': '所选路径中未找到 stream/ 文件夹。',
               '3': '所選路徑中未找到 stream/ 資料夾。',
               '4': 'Kein stream/ Ordner im ausgewaehlten Pfad gefunden.',
               '5': 'Papka stream/ ne naydena v vybrannom puti.',
               '6': 'Aucun dossier stream/ trouve dans le chemin selectionne.',
               '7': 'No se encontro la carpeta stream/ en la ruta seleccionada.',
               '8': 'Nenhuma pasta stream/ encontrada no caminho selecionado.',
               '9': 'Sentaku sareta pasu ni stream/ forudaa ga miukarimasen.',
               '10': 'Seontaeg doen gyeongroi stream/ poldeo ga eopseumnida.',
               '11': 'Tidak ada folder stream/ di path yang dipilih.'},
 'scanning': {'1': 'Scanning...',
              '2': '正在扫描...',
              '3': '正在掃描...',
              '4': 'Wird gescannt...',
              '5': 'Skanirovaniye...',
              '6': 'Analyse en cours...',
              '7': 'Escaneando...',
              '8': 'Escaneando...',
              '9': 'Sukyan chuu...',
              '10': 'Seukaen jung...',
              '11': 'Memindai...'},
 'found_packs': {'1': 'Found {n} resource packs:',
                 '2': '发现 {n} 个资源包：',
                 '3': '發現 {n} 個資源包：',
                 '4': '{n} Ressourcenpakete gefunden:',
                 '5': 'Naydeno {n} resursnykh paketov:',
                 '6': '{n} packs trouves :',
                 '7': 'Se encontraron {n} paquetes:',
                 '8': '{n} pacotes encontrados:',
                 '9': '{n} ko no risousu pakku ga mitsukarimashita:',
                 '10': 'Risoseu peg {n} gae pal gyeon:',
                 '11': 'Ditemukan {n} paket sumber daya:'},
 'merging': {'1': 'Copying files...',
             '2': '正在复制文件...',
             '3': '正在複製檔案...',
             '4': 'Dateien werden kopiert...',
             '5': 'Kopirovaniye faylov...',
             '6': 'Copie des fichiers...',
             '7': 'Copiando archivos...',
             '8': 'Copiando arquivos...',
             '9': 'Fairu wo kopii chuu...',
             '10': 'Pail bogsa jung...',
             '11': 'Menyalin file...'},
 'writing_manifest': {'1': 'Writing fxmanifest.lua...',
                      '2': '正在写入 fxmanifest.lua...',
                      '3': '正在寫入 fxmanifest.lua...',
                      '4': 'fxmanifest.lua wird geschrieben...',
                      '5': "Zapis' fxmanifest.lua...",
                      '6': 'Ecriture de fxmanifest.lua...',
                      '7': 'Escribiendo fxmanifest.lua...',
                      '8': 'Escrevendo fxmanifest.lua...',
                      '9': 'fxmanifest.lua wo kakikomi chuu...',
                      '10': 'fxmanifest.lua jag seong jung...',
                      '11': 'Menulis fxmanifest.lua...'},
 'done_merge': {'1': 'Done! Merged pack created at:',
                '2': '完成！整合包已生成至：',
                '3': '完成！整合包已產生至：',
                '4': 'Fertig! Paket erstellt in:',
                '5': "Gotovo! Ob'yedinennyy paket sozdan v:",
                '6': 'Termine ! Pack fusionne cree dans :',
                '7': 'Listo! Paquete fusionado creado en:',
                '8': 'Concluido! Pacote mesclado criado em:',
                '9': 'Kanryou! Toukei pakku wo sakusei shimashita:',
                '10': 'Wanlyo! Byeonghap peg saengseong wichi:',
                '11': 'Selesai! Paket gabungan dibuat di:'},
 'done_manifest': {'1': 'Done! fxmanifest.lua written at:',
                   '2': '完成！fxmanifest.lua 已写入：',
                   '3': '完成！fxmanifest.lua 已寫入：',
                   '4': 'Fertig! fxmanifest.lua geschrieben in:',
                   '5': 'Gotovo! fxmanifest.lua zapisan v:',
                   '6': 'Termine ! fxmanifest.lua ecrit dans :',
                   '7': 'Listo! fxmanifest.lua escrito en:',
                   '8': 'Concluido! fxmanifest.lua escrito em:',
                   '9': 'Kanryou! fxmanifest.lua wo kakikomi shimashita:',
                   '10': 'Wanlyo! fxmanifest.lua jag seong wichi:',
                   '11': 'Selesai! fxmanifest.lua ditulis di:'},
 'audio_manifest_prompt': {'1': 'Enter path of audio pack root (must contain audioconfig/ and '
                                'sfx/)',
                           '2': '请输入音频包根目录路径（应包含 audioconfig/ 和 sfx/）',
                           '3': '請輸入音訊包根目錄路徑（應包含 audioconfig/ 和 sfx/）',
                           '4': 'Pfad des Audio-Stammordners eingeben (enthaelt audioconfig/ und '
                                'sfx/)',
                           '5': "Vvedite put' k kornevomu audio-paketu (soderzhit audioconfig/ i "
                                'sfx/)',
                           '6': 'Entrez le chemin du pack audio (contient audioconfig/ et sfx/)',
                           '7': 'Introduce la ruta del pack de audio (contiene audioconfig/ y '
                                'sfx/)',
                           '8': 'Digite o caminho do pack de audio (contem audioconfig/ e sfx/)',
                           '9': 'Oodio pakku no ruuto pasu wo nyuuryoku (audioconfig/ to sfx/ ga '
                                'hitsuyou)',
                           '10': 'Odio peg ruto gyeongroreul ibnlyeog (audioconfig/ mit sfx/ pil.)',
                           '11': 'Masukkan path root paket audio (harus berisi audioconfig/ dan '
                                 'sfx/)'},
 'vehicle_manifest_prompt': {'1': 'Enter path of vehicle pack root (must contain data/ and/or '
                                  'stream/)',
                             '2': '请输入载具包根目录路径（应包含 data/ 和/或 stream/）',
                             '3': '請輸入載具包根目錄路徑（應包含 data/ 和/或 stream/）',
                             '4': 'Pfad des Fahrzeug-Stammordners eingeben (enthaelt data/ '
                                  'und/oder stream/)',
                             '5': "Vvedite put' k paketu transporta (soderzhit data/ i/ili "
                                  'stream/)',
                             '6': 'Entrez le chemin du pack vehicules (contient data/ et/ou '
                                  'stream/)',
                             '7': 'Introduce la ruta del pack de vehiculos (contiene data/ y/o '
                                  'stream/)',
                             '8': 'Digite o caminho do pack de veiculos (contem data/ e/ou '
                                  'stream/)',
                             '9': 'Sharyou pakku no ruuto pasu wo nyuuryoku (data/ to/mataha '
                                  'stream/ ga hitsuyou)',
                             '10': 'Charyang peg ruto gyeongroreul ibnlyeog (data/ mit/tto stream/ '
                                   'pil.)',
                             '11': 'Masukkan path root paket kendaraan (harus berisi data/ '
                                   'dan/atau stream/)'},
 'warn_vehicle_merge': {'1': 'NOTE: Vehicle merge expects subfolders already in FiveM format\n'
                             '      (each containing data/ and/or stream/).\n'
                             '      Convert .rpf files first at: {url}en',
                        '2': '注意：载具整合模式要求子文件夹均已转换为 FiveM 格式\n'
                             '      （含 data/ 和/或 stream/）。\n'
                             '      使用 Akkariin ZeroDream Mod 转换 .rpf：{url}',
                        '3': '注意：載具整合模式要求子資料夾均已轉換為 FiveM 格式\n'
                             '      （含 data/ 和/或 stream/）。\n'
                             '      使用 Akkariin ZeroDream Mod 轉換 .rpf：{url}',
                        '4': 'HINWEIS: Fahrzeug-Modus erwartet Unterordner im FiveM-Format\n'
                             '         (mit data/ und/oder stream/).\n'
                             '         .rpf konvertieren unter: {url}en',
                        '5': 'PRIMECHANIE: Rezhim transporta ozhidayet podpapki v formate FiveM\n'
                             '             (s papkami data/ i/ili stream/).\n'
                             '             Konvertatsiya .rpf: {url}en',
                        '6': 'NOTE : Mode vehicule attend des sous-dossiers au format FiveM\n'
                             '       (avec data/ et/ou stream/).\n'
                             '       Convertir les .rpf : {url}en',
                        '7': 'NOTA: El modo vehiculo espera subcarpetas en formato FiveM\n'
                             '      (con data/ y/o stream/).\n'
                             '      Convertir .rpf en: {url}en',
                        '8': 'NOTA: O modo veiculo espera subpastas no formato FiveM\n'
                             '      (com data/ e/ou stream/).\n'
                             '      Converter .rpf em: {url}en',
                        '9': 'CHUI: Sharyou moodo wa FiveM keishiki no sub forudaa wo kitai shite '
                             'imasu\n'
                             '      (data/ oyobi/mataha stream/ wo fukumu).\n'
                             '      .rpf no henkan: {url}en',
                        '10': 'CHAMGO: Charyang modeu neun FiveM hyeongsig ui hawi poldeo reul '
                              'gidaeham\n'
                              '        (data/ mit/tto stream/ pil.).\n'
                              '        .rpf byeonhwan: {url}en',
                        '11': 'CATATAN: Mode kendaraan mengharapkan subfolder dalam format FiveM\n'
                              '         (dengan data/ dan/atau stream/).\n'
                              '         Konversi .rpf di: {url}en'},
 'duplicate_skip': {'1': 'Skipped duplicate: {f}',
                    '2': '跳过重复文件：{f}',
                    '3': '略過重複檔案：{f}',
                    '4': 'Duplikat uebersprungen: {f}',
                    '5': 'Dublikat propushchen: {f}',
                    '6': 'Doublon ignore : {f}',
                    '7': 'Duplicado omitido: {f}',
                    '8': 'Duplicata ignorada: {f}',
                    '9': 'Jufuku wo skip shimashita: {f}',
                    '10': 'Jungbok geonneo-twim: {f}',
                    '11': 'Duplikat dilewati: {f}'},
 'deleting': {'1': 'Deleting originals...',
              '2': '正在删除原文件夹...',
              '3': '正在刪除原資料夾...',
              '4': 'Originale werden geloescht...',
              '5': 'Udaleniye originalov...',
              '6': 'Suppression des originaux...',
              '7': 'Eliminando originales...',
              '8': 'Excluindo originais...',
              '9': 'Genpon wo sakujo chuu...',
              '10': 'Wonbon sagje jung...',
              '11': 'Menghapus aslinya...'},
 'press_enter': {'1': 'Press ENTER to return to menu...',
                 '2': '按 ENTER 返回主菜单...',
                 '3': '按 ENTER 返回主選單...',
                 '4': 'ENTER druecken, um zurueckzukehren...',
                 '5': 'Nazhmite ENTER dlya vozrata v menyu...',
                 '6': 'Appuyer sur ENTREE pour revenir au menu...',
                 '7': 'Pulsa ENTER para volver al menu...',
                 '8': 'Pressione ENTER para voltar ao menu...',
                 '9': 'ENTER wo oshite menyu ni modoru...',
                 '10': 'ENTER reul nulreo menyu ro dolaga...',
                 '11': 'Tekan ENTER untuk kembali ke menu...'},
 'confirm': {'1': 'Confirm?  [1] Yes   [2] No',
             '2': '确认操作？  [1] 确认   [2] 取消',
             '3': '確認操作？  [1] 確認   [2] 取消',
             '4': 'Bestaetigen?  [1] Ja   [2] Nein',
             '5': "Podtverdit'?  [1] Da   [2] Net",
             '6': 'Confirmer ?  [1] Oui   [2] Non',
             '7': 'Confirmar?  [1] Si   [2] No',
             '8': 'Confirmar?  [1] Sim   [2] Nao',
             '9': 'Kakunin shimasu ka?  [1] Hai   [2] Iie',
             '10': 'Hwakin hagesseumnikka?  [1] Ye   [2] Aniyo',
             '11': 'Konfirmasi?  [1] Ya   [2] Tidak'},
 'abort': {'1': 'Aborted.',
           '2': '已取消。',
           '3': '已取消。',
           '4': 'Abgebrochen.',
           '5': 'Otmeneno.',
           '6': 'Annule.',
           '7': 'Cancelado.',
           '8': 'Cancelado.',
           '9': 'Kyanseru shimashita.',
           '10': 'Chwiso doessseumnida.',
           '11': 'Dibatalkan.'},
 'no_packs_audio': {'1': 'No valid audio packs found (need audioconfig/ and sfx/).',
                    '2': '未找到有效的音频资源包（需含 audioconfig/ 和 sfx/）。',
                    '3': '未找到有效的音訊資源包（需含 audioconfig/ 和 sfx/）。',
                    '4': 'Keine gueltigen Audiopakete gefunden (benoetigen audioconfig/ und sfx/).',
                    '5': 'Dostupnye audio-pakety ne naydeny (nuzhny audioconfig/ i sfx/).',
                    '6': 'Aucun pack audio valide trouve (besoin de audioconfig/ et sfx/).',
                    '7': 'No se encontraron packs de audio validos (necesitan audioconfig/ y '
                         'sfx/).',
                    '8': 'Nenhum pack de audio valido encontrado (precisam de audioconfig/ e '
                         'sfx/).',
                    '9': 'Yuuryou na oodio pakku ga mitsukairimasen (audioconfig/ to sfx/ ga '
                         'hitsuyou).',
                    '10': 'Yuhyohan odio pegi eopseumnida (audioconfig/ mit sfx/ pil.).',
                    '11': 'Tidak ada paket audio valid (perlu audioconfig/ dan sfx/).'},
 'no_packs_vehicle': {'1': 'No valid vehicle packs found (need data/ or stream/).',
                      '2': '未找到有效的载具资源包（需含 data/ 或 stream/）。',
                      '3': '未找到有效的載具資源包（需含 data/ 或 stream/）。',
                      '4': 'Keine gueltigen Fahrzeugpakete gefunden (benoetigen data/ oder '
                           'stream/).',
                      '5': 'Pakety transporta ne naydeny (nuzhny data/ ili stream/).',
                      '6': 'Aucun pack vehicule valide trouve (besoin de data/ ou stream/).',
                      '7': 'No se encontraron packs de vehiculos validos (necesitan data/ o '
                           'stream/).',
                      '8': 'Nenhum pack de veiculos valido encontrado (precisam de data/ ou '
                           'stream/).',
                      '9': 'Yuuryou na sharyou pakku ga mitsukairimasen (data/ mataha stream/ ga '
                           'hitsuyou).',
                      '10': 'Yuhyohan charyangpegi eopseumnida (data/ tto stream/ pil.).',
                      '11': 'Tidak ada paket kendaraan valid (perlu data/ atau stream/).'},
 'err_no_audio_dirs': {'1': 'audioconfig/ or sfx/ not found in selected folder.',
                       '2': '所选文件夹内未找到 audioconfig/ 或 sfx/。',
                       '3': '所選資料夾內未找到 audioconfig/ 或 sfx/。',
                       '4': 'audioconfig/ oder sfx/ nicht gefunden.',
                       '5': 'audioconfig/ ili sfx/ ne naydeny.',
                       '6': 'audioconfig/ ou sfx/ introuvable.',
                       '7': 'audioconfig/ o sfx/ no encontrados.',
                       '8': 'audioconfig/ ou sfx/ nao encontrados.',
                       '9': 'audioconfig/ mataha sfx/ ga mitsukairimasen.',
                       '10': 'audioconfig/ tto sfx/ reul chatji mos haessseumnida.',
                       '11': 'audioconfig/ atau sfx/ tidak ditemukan.'},
 'err_no_vehicle_dirs': {'1': 'data/ or stream/ not found in selected folder.',
                         '2': '所选文件夹内未找到 data/ 或 stream/。',
                         '3': '所選資料夾內未找到 data/ 或 stream/。',
                         '4': 'data/ oder stream/ nicht gefunden.',
                         '5': 'data/ ili stream/ ne naydeny.',
                         '6': 'data/ ou stream/ introuvable.',
                         '7': 'data/ o stream/ no encontrados.',
                         '8': 'data/ ou stream/ nao encontrados.',
                         '9': 'data/ mataha stream/ ga mitsukairimasen.',
                         '10': 'data/ tto stream/ reul chatji mos haessseumnida.',
                         '11': 'data/ atau stream/ tidak ditemukan.'},
 'summary_amp': {'1': '  AUDIO_SYNTHDATA : {n}',
                 '2': '  AUDIO_SYNTHDATA：{n}',
                 '3': '  AUDIO_SYNTHDATA：{n}',
                 '4': '  AUDIO_SYNTHDATA : {n}',
                 '5': '  AUDIO_SYNTHDATA : {n}',
                 '6': '  AUDIO_SYNTHDATA : {n}',
                 '7': '  AUDIO_SYNTHDATA : {n}',
                 '8': '  AUDIO_SYNTHDATA : {n}',
                 '9': '  AUDIO_SYNTHDATA : {n}',
                 '10': '  AUDIO_SYNTHDATA : {n}',
                 '11': '  AUDIO_SYNTHDATA : {n}'},
 'summary_game': {'1': '  AUDIO_GAMEDATA  : {n}',
                  '2': '  AUDIO_GAMEDATA ：{n}',
                  '3': '  AUDIO_GAMEDATA ：{n}',
                  '4': '  AUDIO_GAMEDATA  : {n}',
                  '5': '  AUDIO_GAMEDATA  : {n}',
                  '6': '  AUDIO_GAMEDATA  : {n}',
                  '7': '  AUDIO_GAMEDATA  : {n}',
                  '8': '  AUDIO_GAMEDATA  : {n}',
                  '9': '  AUDIO_GAMEDATA  : {n}',
                  '10': '  AUDIO_GAMEDATA  : {n}',
                  '11': '  AUDIO_GAMEDATA  : {n}'},
 'summary_sounds': {'1': '  AUDIO_SOUNDDATA : {n}',
                    '2': '  AUDIO_SOUNDDATA：{n}',
                    '3': '  AUDIO_SOUNDDATA：{n}',
                    '4': '  AUDIO_SOUNDDATA : {n}',
                    '5': '  AUDIO_SOUNDDATA : {n}',
                    '6': '  AUDIO_SOUNDDATA : {n}',
                    '7': '  AUDIO_SOUNDDATA : {n}',
                    '8': '  AUDIO_SOUNDDATA : {n}',
                    '9': '  AUDIO_SOUNDDATA : {n}',
                    '10': '  AUDIO_SOUNDDATA : {n}',
                    '11': '  AUDIO_SOUNDDATA : {n}'},
 'summary_wave': {'1': '  AUDIO_WAVEPACK  : {n}',
                  '2': '  AUDIO_WAVEPACK ：{n}',
                  '3': '  AUDIO_WAVEPACK ：{n}',
                  '4': '  AUDIO_WAVEPACK  : {n}',
                  '5': '  AUDIO_WAVEPACK  : {n}',
                  '6': '  AUDIO_WAVEPACK  : {n}',
                  '7': '  AUDIO_WAVEPACK  : {n}',
                  '8': '  AUDIO_WAVEPACK  : {n}',
                  '9': '  AUDIO_WAVEPACK  : {n}',
                  '10': '  AUDIO_WAVEPACK  : {n}',
                  '11': '  AUDIO_WAVEPACK  : {n}'},
 'summary_vehicles': {'1': '  Vehicles merged : {n}',
                      '2': '  已整合载具数量：{n}',
                      '3': '  已整合載具數量：{n}',
                      '4': '  Fahrzeuge zusammengefuehrt : {n}',
                      '5': "  Transporta ob'yedineno : {n}",
                      '6': '  Vehicules fusionnes : {n}',
                      '7': '  Vehiculos fusionados : {n}',
                      '8': '  Veiculos mesclados : {n}',
                      '9': '  Toukei sharyou-suu : {n}',
                      '10': '  Byeonghap charyangsu : {n}',
                      '11': '  Kendaraan digabungkan : {n}'},
 'summary_data': {'1': '  data_file types : {n}',
                  '2': '  data_file 类型数：{n}',
                  '3': '  data_file 類型數：{n}',
                  '4': '  data_file Typen : {n}',
                  '5': '  Tipov data_file : {n}',
                  '6': '  Types data_file : {n}',
                  '7': '  Tipos data_file : {n}',
                  '8': '  Tipos data_file : {n}',
                  '9': '  data_file taipu-suu : {n}',
                  '10': '  data_file yuhyong-su : {n}',
                  '11': '  Tipe data_file : {n}'},
 'goodbye': {'1': 'Goodbye! - Ashveil',
             '2': '再见！— Ashveil',
             '3': '再見！— Ashveil',
             '4': 'Auf Wiedersehen! - Ashveil',
             '5': 'Do svidaniya! - Ashveil',
             '6': 'Au revoir ! - Ashveil',
             '7': 'Hasta luego! - Ashveil',
             '8': 'Ate logo! - Ashveil',
             '9': 'Sayonara! - Ashveil',
             '10': 'Annyeonghigyeseyo! - Ashveil',
             '11': 'Sampai jumpa! - Ashveil'},
 'continue': {'1': 'Press ENTER to continue...',
              '2': '按 ENTER 继续...',
              '3': '按 ENTER 繼續...',
              '4': 'ENTER druecken, um fortzufahren...',
              '5': 'Nazhmite ENTER dlya prodolzheniya...',
              '6': 'Appuyer sur ENTREE pour continuer...',
              '7': 'Pulsa ENTER para continuar...',
              '8': 'Pressione ENTER para continuar...',
              '9': 'ENTER wo oshite tsuzuku...',
              '10': 'ENTER reul nulreo gyesok...',
              '11': 'Tekan ENTER untuk melanjutkan...'},
 'overwrite_warn': {'1': 'fxmanifest.lua already exists - it will be overwritten.',
                    '2': 'fxmanifest.lua 已存在，将被覆盖。',
                    '3': 'fxmanifest.lua 已存在，將被覆寫。',
                    '4': 'fxmanifest.lua existiert bereits - wird ueberschrieben.',
                    '5': 'fxmanifest.lua uzhe sushchestvuyet - budet perezapisan.',
                    '6': 'fxmanifest.lua existe deja - il sera ecrase.',
                    '7': 'fxmanifest.lua ya existe - sera sobrescrito.',
                    '8': 'fxmanifest.lua ja existe - sera sobrescrito.',
                    '9': 'fxmanifest.lua wa sudeni sonzai shimasu - uwagaki saremasu.',
                    '10': 'fxmanifest.lua ga imi johnjaeham - deopyeosseumida.',
                    '11': 'fxmanifest.lua sudah ada - akan ditimpa.'},
 'model_found': {'1': 'Model name: {m}',
                 '2': '检测到载具模型名：{m}',
                 '3': '偵測到載具模型名稱：{m}',
                 '4': 'Modellname: {m}',
                 '5': 'Imya modeli: {m}',
                 '6': 'Nom de modele : {m}',
                 '7': 'Nombre de modelo: {m}',
                 '8': 'Nome do modelo: {m}',
                 '9': 'Moderu mei: {m}',
                 '10': 'Model myeong: {m}',
                 '11': 'Nama model: {m}'},
 'model_fallback': {'1': 'No vehicles.meta found, using folder name: {m}',
                    '2': '未找到 vehicles.meta，使用文件夹名：{m}',
                    '3': '未找到 vehicles.meta，使用資料夾名稱：{m}',
                    '4': 'Keine vehicles.meta gefunden, Ordnername wird verwendet: {m}',
                    '5': "vehicles.meta ne naydeno, ispol'zuetsya imya papki: {m}",
                    '6': 'Aucun vehicles.meta, nom du dossier utilise : {m}',
                    '7': 'No se encontro vehicles.meta, usando nombre de carpeta: {m}',
                    '8': 'Nenhum vehicles.meta encontrado, usando nome da pasta: {m}',
                    '9': 'vehicles.meta ga mitsukairimasen, forudaa mei wo shiyou: {m}',
                    '10': 'vehicles.meta reul chatji mos hae poldeo ireum sayong: {m}',
                    '11': 'Tidak ada vehicles.meta, menggunakan nama folder: {m}'},
 'gen_txt_prompt': {'1': 'Generate a vehicle model name list (.txt)?',
                    '2': '是否生成载具代码列表（.txt 文本文档）？',
                    '3': '是否產生載具代碼列表（.txt 文字文件）？',
                    '4': 'Eine Fahrzeugmodell-Namensliste (.txt) generieren?',
                    '5': "Sozdat' spisok nazvany modeley (.txt)?",
                    '6': 'Generer une liste de noms de modeles (.txt) ?',
                    '7': 'Generar lista de nombres de modelos (.txt)?',
                    '8': 'Gerar lista de nomes de modelos (.txt)?',
                    '9': 'Moderu mei risuto (.txt) wo seisei shimasu ka?',
                    '10': 'Model myeong mog lok (.txt) reul saengseong hagesseumnikka?',
                    '11': 'Buat daftar nama model kendaraan (.txt)?'},
 'gen_txt_name_prompt': {'1': 'Enter a name for the txt file (without extension)',
                         '2': '请输入 txt 文件名（不含扩展名）',
                         '3': '請輸入 txt 檔案名稱（不含副檔名）',
                         '4': 'Name der txt-Datei eingeben (ohne Endung)',
                         '5': 'Vvedite nazvanie txt-fayla (bez rasshireniya)',
                         '6': 'Entrez le nom du fichier txt (sans extension)',
                         '7': 'Introduce el nombre del archivo txt (sin extension)',
                         '8': 'Digite o nome do arquivo txt (sem extensao)',
                         '9': 'Txt fairu mei wo nyuuryoku (kakuchoushi nashi)',
                         '10': 'Txt pail ireumeul ibnlyeog (hwakjang ja jegoe)',
                         '11': 'Masukkan nama file txt (tanpa ekstensi)'},
 'gen_txt_done': {'1': 'Vehicle code list saved to: {p}',
                  '2': '载具代码列表已保存至：{p}',
                  '3': '載具代碼列表已儲存至：{p}',
                  '4': 'Fahrzeugliste gespeichert in: {p}',
                  '5': 'Spisok sohkranen v: {p}',
                  '6': 'Liste des modeles sauvegardee dans : {p}',
                  '7': 'Lista guardada en: {p}',
                  '8': 'Lista salva em: {p}',
                  '9': 'Risuto wo hozon shimashita: {p}',
                  '10': 'Mog lok i jegjang doessseumnida: {p}',
                  '11': 'Daftar disimpan di: {p}'},
 'ask_organize_tuning': {'1': 'Also organize tuning parts in the merged pack now?',
                         '2': '是否同时整理整合包中的改装件？',
                         '3': '是否同時整理整合包中的改裝件？',
                         '4': 'Tuning-Teile im zusammengefuehrten Paket jetzt organisieren?',
                         '5': "Organizovat' tiuning-zapchasti v ob'yedinennom pakete seychas?",
                         '6': 'Organiser les pieces de tuning dans le pack fusionne maintenant ?',
                         '7': 'Organizar piezas de tuning en el paquete fusionado ahora?',
                         '8': 'Organizar pecas de tuning no pacote mesclado agora?',
                         '9': 'Ima toukei shita pakku no chyuuningu buhinn wo seiri shimasu ka?',
                         '10': 'Jigeum byeonghap doen pakeji eseo tyuning bupum reul jeongni '
                               'hagesseumnikka?',
                         '11': 'Atur suku cadang tuning di paket yang digabung sekarang?'},
 'dedup_on': {'1': 'ON',
              '2': '开启',
              '3': '開啟',
              '4': 'AN',
              '5': 'ВКЛ',
              '6': 'ACTIF',
              '7': 'ON',
              '8': 'ON',
              '9': 'ON',
              '10': 'ON',
              '11': 'AKTIF'},
 'dedup_off_short': {'1': 'OFF',
                     '2': '关闭',
                     '3': '關閉',
                     '4': 'AUS',
                     '5': 'ВЫКЛ',
                     '6': 'INACTIF',
                     '7': 'OFF',
                     '8': 'OFF',
                     '9': 'OFF',
                     '10': 'OFF',
                     '11': 'NONAKTIF'},
 'status_lang': {'1': 'Lang',
                 '2': '语言',
                 '3': '語言',
                 '4': 'Sprache',
                 '5': 'Язык',
                 '6': 'Langue',
                 '7': 'Idioma',
                 '8': 'Idioma',
                 '9': '言語',
                 '10': '언어',
                 '11': 'Bahasa'},
 'status_dedup': {'1': 'Dedup',
                  '2': '去重',
                  '3': '去重',
                  '4': 'Duplikate',
                  '5': 'Дубликаты',
                  '6': 'Doublons',
                  '7': 'Duplicados',
                  '8': 'Duplicatas',
                  '9': '重複除去',
                  '10': '중복제거',
                  '11': 'Duplikat'},
 'menu_lang': {'1': '[L]  Switch Language',
               '2': '[L]  切换语言',
               '3': '[L]  切換語言',
               '4': '[L]  Sprache wechseln',
               '5': '[L]  Сменить язык',
               '6': '[L]  Changer de langue',
               '7': '[L]  Cambiar idioma',
               '8': '[L]  Mudar idioma',
               '9': '[L]  言語を切り替え',
               '10': '[L]  언어 변경',
               '11': '[L]  Ganti Bahasa'},
 'menu_dedup': {'1': '[D]  Toggle Duplicate Removal',
                '2': '[D]  切换去重开关',
                '3': '[D]  切換去重開關',
                '4': '[D]  Duplikat-Entfernung umschalten',
                '5': '[D]  Переключить удаление дубликатов',
                '6': '[D]  Basculer la suppression des doublons',
                '7': '[D]  Alternar eliminacion de duplicados',
                '8': '[D]  Alternar remocao de duplicatas',
                '9': '[D]  重複除去を切り替え',
                '10': '[D]  중복 제거 전환',
                '11': '[D]  Alihkan Penghapusan Duplikat'},
 'dedup_toggled_on': {'1': 'Duplicate removal is now ON.',
                      '2': '去重功能已开启。',
                      '3': '去重功能已開啟。',
                      '4': 'Duplikat-Entfernung ist jetzt AN.',
                      '5': 'Удаление дубликатов ВКЛЮЧЕНО.',
                      '6': 'Suppression des doublons ACTIVEE.',
                      '7': 'Eliminacion de duplicados ACTIVADA.',
                      '8': 'Remocao de duplicatas ATIVADA.',
                      '9': '重複除去が ON になりました。',
                      '10': '중복 제거가 켜졌습니다.',
                      '11': 'Penghapusan duplikat sekarang AKTIF.'},
 'cancel_hint': {'1': '(Enter or 0 to cancel)',
                 '2': '（直接回车或输入 0 返回）',
                 '3': '（直接 ENTER 或輸入 0 返回）',
                 '4': '(ENTER oder 0 zum Abbrechen)',
                 '5': '(ENTER или 0 для отмены)',
                 '6': '(ENTREE ou 0 pour annuler)',
                 '7': '(ENTER o 0 para cancelar)',
                 '8': '(ENTER ou 0 para cancelar)',
                 '9': '(ENTER または 0 でキャンセル)',
                 '10': '(ENTER 또는 0 으로 취소)',
                 '11': '(ENTER atau 0 untuk batal)'},
 'err_path_overlap': {'1': 'Output path cannot be identical to or nested inside source path.',
                      '2': '输出路径不能与源路径相同或相互嵌套。',
                      '3': '輸出路徑不能與來源路徑相同或相互巢狀。',
                      '4': 'Ausgabepfad darf nicht mit dem Quellpfad identisch oder verschachtelt '
                           'sein.',
                      '5': 'Путь вывода не может совпадать с исходным или находиться внутри него.',
                      '6': 'Le chemin de sortie ne peut pas etre identique ou inclus dans la '
                           'source.',
                      '7': 'La ruta de salida no puede ser igual ni estar dentro de la ruta '
                           'origen.',
                      '8': 'O caminho de saida nao pode ser igual ou estar dentro da origem.',
                      '9': '出力パスをソースパスと同一または内部に設定できません。',
                      '10': '출력 경로는 원본 경로와 같거나 내부에 있을 수 없습니다.',
                      '11': 'Path output tidak boleh sama atau berada di dalam path sumber.'},
 'mg_issue_escrow': {'1': 'Escrow encrypted resource (.fxap) detected - cannot be merged',
                     '2': '检测到 Escrow 加密资源（.fxap）— 无法整合',
                     '3': '偵測到 Escrow 加密資源（.fxap）— 無法整合',
                     '4': 'Escrow-verschluesselte Ressource (.fxap) erkannt - nicht '
                          'zusammenfuehrbar',
                     '5': 'Обнаружен зашифрованный ресурс Escrow (.fxap) — слияние невозможно',
                     '6': 'Ressource chiffree Escrow (.fxap) detectee - fusion impossible',
                     '7': 'Recurso cifrado Escrow (.fxap) detectado - no se puede fusionar',
                     '8': 'Recurso criptografado Escrow (.fxap) detectado - nao pode ser mesclado',
                     '9': 'Escrow 暗号化リソース (.fxap) を検出 — 統合不可',
                     '10': 'Escrow 암호화 리소스 (.fxap) 감지됨 — 병합 불가',
                     '11': 'Sumber daya terenkripsi Escrow (.fxap) terdeteksi - tidak dapat '
                           'digabung'},
 'mg_issue_bad_xml': {'1': 'Malformed XML in meta file: {f}',
                      '2': 'XML 语法损坏：{f}',
                      '3': 'XML 語法損壞：{f}',
                      '4': 'Fehlerhaftes XML in Meta-Datei: {f}',
                      '5': 'Повреждённый XML в файле: {f}',
                      '6': 'XML mal forme dans le fichier : {f}',
                      '7': 'XML danado en archivo meta: {f}',
                      '8': 'XML malformado no arquivo meta: {f}',
                      '9': 'XML 構文エラー: {f}',
                      '10': '손상된 XML 메타 파일: {f}',
                      '11': 'XML rusak pada file meta: {f}'},
 'mg_issue_oversize': {'1': 'Streaming asset exceeds 16 MiB ({mb:.1f} MB): {f}',
                       '2': '流式资产超过 16 MiB 警戒线（{mb:.1f} MB）：{f}',
                       '3': '串流資產超過 16 MiB 警戒線（{mb:.1f} MB）：{f}',
                       '4': 'Streaming-Datei ueberschreitet 16 MiB ({mb:.1f} MB): {f}',
                       '5': 'Файл превышает лимит 16 МиБ ({mb:.1f} МБ): {f}',
                       '6': 'Fichier de flux superieur a 16 Mio ({mb:.1f} Mo) : {f}',
                       '7': 'Archivo stream excede 16 MiB ({mb:.1f} MB): {f}',
                       '8': 'Arquivo stream excede 16 MiB ({mb:.1f} MB): {f}',
                       '9': 'ストリーム資産が 16 MiB 超過 ({mb:.1f} MB): {f}',
                       '10': '스트리밍 파일 16 MiB 초과 ({mb:.1f} MB): {f}',
                       '11': 'File stream melebihi 16 MiB ({mb:.1f} MB): {f}'},
 'mg_issue_modkit_dup': {'1': 'ModKit ID {id} conflict between: {cars}',
                         '2': 'ModKit ID {id} 冲突，涉及载具：{cars}',
                         '3': 'ModKit ID {id} 衝突，涉及載具：{cars}',
                         '4': 'ModKit-ID {id} Konflikt zwischen: {cars}',
                         '5': 'Конфликт ModKit ID {id} между: {cars}',
                         '6': 'Conflit ModKit ID {id} entre : {cars}',
                         '7': 'Conflicto de ModKit ID {id} entre: {cars}',
                         '8': 'Conflito de ModKit ID {id} entre: {cars}',
                         '9': 'ModKit ID {id} の競合: {cars}',
                         '10': 'ModKit ID {id} 충돌 차량: {cars}',
                         '11': 'Konflik ModKit ID {id} antara: {cars}'},
 'stream_conflict_warn': {'1': 'Stream filename conflict ({f}): {a} <-> {b} (different content)',
                          '2': '跨车流式文件名冲突（{f}）：{a} <-> {b}（内容不同，进服会互相覆盖）',
                          '3': '跨車串流檔案名稱衝突（{f}）：{a} <-> {b}（內容不同，進服會互相覆蓋）',
                          '4': 'Stream-Dateikonflikt ({f}): {a} <-> {b} (unterschiedlicher Inhalt)',
                          '5': 'Конфликт имён stream ({f}): {a} <-> {b} (разное содержимое)',
                          '6': 'Conflit de fichier stream ({f}) : {a} <-> {b} (contenu different)',
                          '7': 'Conflicto de archivo stream ({f}): {a} <-> {b} (contenido '
                               'diferente)',
                          '8': 'Conflito de arquivo stream ({f}): {a} <-> {b} (conteudo diferente)',
                          '9': 'ストリーム名競合 ({f}): {a} <-> {b} (内容が異なる)',
                          '10': '스트림 파일명 충돌 ({f}): {a} <-> {b} (내용 다름)',
                          '11': 'Konflik nama file stream ({f}): {a} <-> {b} (isi berbeda)'},
 'stream_conflict_same': {'1': 'Skipped cross-vehicle duplicate stream file ({f}): already in {a}',
                          '2': '跳过跨车相同流式文件（{f}）：已存在于 {a}',
                          '3': '略過跨車相同串流檔案（{f}）：已存在於 {a}',
                          '4': 'Identische Stream-Datei uebersprungen ({f}): bereits in {a}',
                          '5': 'Пропущен дубликат stream ({f}): уже есть в {a}',
                          '6': 'Fichier stream identique ignore ({f}) : deja dans {a}',
                          '7': 'Archivo stream duplicado omitido ({f}): ya existe en {a}',
                          '8': 'Arquivo stream duplicado ignorado ({f}): ja existe em {a}',
                          '9': '重複ストリームをスキップ ({f}): {a} に存在',
                          '10': '중복 스트림 파일 건너뜀 ({f}): {a} 에 존재',
                          '11': 'File stream duplikat dilewati ({f}): sudah ada di {a}'},
 'escrow_skip': {'1': 'Skipped Escrow encrypted pack (.fxap): {p}',
                 '2': '已跳过 Escrow 加密包（含 .fxap）：{p}',
                 '3': '已略過 Escrow 加密包（含 .fxap）：{p}',
                 '4': 'Escrow-Paket uebersprungen (.fxap): {p}',
                 '5': 'Пропущен зашифрованный пакет (.fxap): {p}',
                 '6': 'Pack chiffre Escrow ignore (.fxap) : {p}',
                 '7': 'Pack cifrado Escrow omitido (.fxap): {p}',
                 '8': 'Pack criptografado Escrow ignorado (.fxap): {p}',
                 '9': 'Escrow 暗号化パックをスキップ (.fxap): {p}',
                 '10': 'Escrow 암호화 팩 건너뜀 (.fxap): {p}',
                 '11': 'Paket terenkripsi Escrow dilewati (.fxap): {p}'},
 'elapsed_time': {'1': 'Elapsed time    : {t:.2f}s',
                  '2': '耗时：{t:.2f} 秒',
                  '3': '耗時：{t:.2f} 秒',
                  '4': 'Dauer           : {t:.2f}s',
                  '5': 'Затрачено       : {t:.2f}с',
                  '6': 'Temps ecoule    : {t:.2f}s',
                  '7': 'Tiempo          : {t:.2f}s',
                  '8': 'Tempo           : {t:.2f}s',
                  '9': '所要時間 : {t:.2f}秒',
                  '10': '소요 시간 : {t:.2f}초',
                  '11': 'Waktu proses    : {t:.2f}d'},
 'files_copied': {'1': 'Files processed : {n}',
                  '2': '已处理文件数：{n}',
                  '3': '已處理檔案數：{n}',
                  '4': 'Dateien         : {n}',
                  '5': 'Файлов          : {n}',
                  '6': 'Fichiers        : {n}',
                  '7': 'Archivos        : {n}',
                  '8': 'Arquivos        : {n}',
                  '9': '処理ファイル数 : {n}',
                  '10': '처리된 파일 수 : {n}',
                  '11': 'File diproses   : {n}'},
 'yes_no_inline': {'1': '  [1] Yes   [2] No',
                   '2': '  [1] 是   [2] 否',
                   '3': '  [1] 是   [2] 否',
                   '4': '  [1] Ja   [2] Nein',
                   '5': '  [1] Да   [2] Нет',
                   '6': '  [1] Oui   [2] Non',
                   '7': '  [1] Si   [2] No',
                   '8': '  [1] Sim   [2] Nao',
                   '9': '  [1] はい   [2] いいえ',
                   '10': '  [1] 예   [2] 아니오',
                   '11': '  [1] Ya   [2] Tidak'},
 'unexpected_err': {'1': 'An unexpected error occurred:',
                    '2': '程序运行遇到未预期的错误：',
                    '3': '程式執行遇到未預期的錯誤：',
                    '4': 'Ein unerwarteter Fehler ist aufgetreten:',
                    '5': 'Произошла непредвиденная ошибка:',
                    '6': 'Une erreur inattendue est survenue :',
                    '7': 'Ocurrio un error inesperado:',
                    '8': 'Ocorreu um erro inesperado:',
                    '9': '予期しないエラーが発生しました：',
                    '10': '예기치 않은 오류가 발생했습니다:',
                    '11': 'Terjadi kesalahan tak terduga:'},
 'out_path_preview': {'1': 'Final output folder: {p}',
                      '2': '最终生成的整合包路径：{p}',
                      '3': '最終產生的整合包路徑：{p}',
                      '4': 'Endgueltiger Ausgabeordner: {p}',
                      '5': 'Итоговая папка вывода: {p}',
                      '6': 'Dossier de sortie final : {p}',
                      '7': 'Carpeta de salida final: {p}',
                      '8': 'Pasta de saida final: {p}',
                      '9': '最終出力フォルダ: {p}',
                      '10': '최종 출력 폴더: {p}',
                      '11': 'Folder output akhir: {p}'},
 'confirm_out_path': {'1': 'Confirm this output path?  [1] Yes   [2] Re-enter',
                      '2': '请确认此输出路径是否有误？  [1] 确认无误   [2] 重新输入',
                      '3': '請確認此輸出路徑是否有誤？  [1] 確認無誤   [2] 重新輸入',
                      '4': 'Diesen Ausgabepfad bestaetigen?  [1] Ja   [2] Neu eingeben',
                      '5': 'Подтвердить этот путь вывода?  [1] Да   [2] Ввести заново',
                      '6': 'Confirmer ce chemin de sortie ?  [1] Oui   [2] Ressaisir',
                      '7': 'Confirmar esta ruta de salida?  [1] Si   [2] Volver a introducir',
                      '8': 'Confirmar este caminho de saida?  [1] Sim   [2] Digitar novamente',
                      '9': 'この出力パスでよろしいですか？  [1] はい   [2] 再入力',
                      '10': '이 출력 경로가 맞습니까?  [1] 확인   [2] 다시 입력',
                      '11': 'Konfirmasi path output ini?  [1] Ya   [2] Input ulang'},
 'err_invalid_folder_name': {'1': 'Invalid folder name. Enter a folder name only (not a full path).',
                             '2': '文件夹名称无效，请仅输入文件夹名（不要输入完整路径或非法字符）。',
                             '3': '資料夾名稱無效，請僅輸入資料夾名稱（不要輸入完整路徑或非法字元）。',
                             '4': 'Ungueltiger Ordnername. Bitte nur einen Ordnernamen eingeben.',
                             '5': 'Недопустимое имя папки. Введите только имя папки (не путь).',
                             '6': 'Nom de dossier invalide. Entrez uniquement le nom du dossier.',
                             '7': 'Nombre de carpeta no valido. Introduce solo el nombre.',
                             '8': 'Nome de pasta invalido. Digite apenas o nome da pasta.',
                             '9': 'フォルダ名が無効です。パスではなくフォルダ名のみ入力してください。',
                             '10': '잘못된 폴더 이름입니다. 경로가 아닌 폴더 이름만 입력하세요.',
                             '11': 'Nama folder tidak valid. Masukkan nama folder saja (bukan path).'}}


def get_lang(k):
    if k not in LANG_NAMES:
        k = "1"
    if k in _LANG_CACHE:
        return _LANG_CACHE[k]
    url = URL_ZH if k in LANG_IS_CHINESE else URL_EN
    built = {}
    for key, mapping in _LANG_TABLE.items():
        val = mapping[k]
        if "{url}" in val:
            val = val.replace("{url}", url)
        built[key] = val
    _LANG_CACHE[k] = built
    return built


def _get_app_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _get_config_path():
    return _get_app_dir() / "fivem_manager_config.json"


def load_config():
    cfg_path = _get_config_path()
    if not cfg_path.is_file():
        return None
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        lang_key = str(data.get("lang", ""))
        if lang_key not in LANG_NAMES:
            return None
        dedup = bool(data.get("dedup", True))
        return {"lang": lang_key, "dedup": dedup}
    except Exception:
        return None


def save_config(lang_key, dedup_enabled):
    try:
        cfg_path = _get_config_path()
        payload = {"lang": str(lang_key), "dedup": bool(dedup_enabled)}
        cfg_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _detect_unicode():
    enc = (getattr(sys.stdout, "encoding", None) or "").lower()
    if "utf" in enc:
        return True
    try:
        "╭─╮│╰─╯✔✘▲▸●○█░›".encode(enc or "ascii")
        return True
    except Exception:
        return False


def enable_ansi():
    global USE_UNICODE
    if sys.platform == "win32":
        try:
            kernel32 = ctypes.windll.kernel32
            kernel32.SetConsoleOutputCP(65001)
            kernel32.SetConsoleCP(65001)
            kernel32.SetConsoleTitleW("FiveM Resource Manager  |  Ashveil")
            handle = kernel32.GetStdHandle(-11)
            mode = ctypes.c_uint32()
            if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                kernel32.SetConsoleMode(handle, mode.value | 0x0004)
            else:
                kernel32.SetConsoleMode(handle, 7)
        except Exception:
            os.system("color")
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if hasattr(sys.stdin, "reconfigure"):
            sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    USE_UNICODE = _detect_unicode()


def _glyphs():
    if USE_UNICODE:
        return {
            "tl": "╭", "tr": "╮", "bl": "╰", "br": "╯",
            "h": "─", "hb": "━", "v": "│", "sep": "├", "sepr": "┤",
            "ok": "✔", "err": "✘", "warn": "▲", "info": "▸", "step": "»",
            "dot_on": "●", "dot_off": "○", "crumb": "›",
            "bar_full": "█", "bar_empty": "░",
        }
    return {
        "tl": "+", "tr": "+", "bl": "+", "br": "+",
        "h": "-", "hb": "=", "v": "|", "sep": "+", "sepr": "+",
        "ok": "OK", "err": "XX", "warn": "!!", "info": "->", "step": ">>",
        "dot_on": "*", "dot_off": "o", "crumb": ">",
        "bar_full": "#", "bar_empty": "-",
    }


def _strip_ansi(text):
    return _RE_ANSI.sub("", text)


def _char_width(ch):
    if unicodedata.combining(ch):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def _display_width(text):
    clean = _strip_ansi(text)
    return sum(_char_width(ch) for ch in clean)


def _truncate_visual(text, max_width):
    if _display_width(text) <= max_width:
        return text
    out = []
    width = 0
    i = 0
    n = len(text)
    has_ansi = False
    while i < n:
        if text[i] == "\033":
            m = _RE_ANSI.match(text, i)
            if m:
                out.append(m.group(0))
                has_ansi = True
                i = m.end()
                continue
        cw = _char_width(text[i])
        if width + cw > max_width:
            break
        out.append(text[i])
        width += cw
        i += 1
    if has_ansi:
        out.append(RESET)
    return "".join(out)


def _pad_visual(text, width):
    trimmed = _truncate_visual(text, width)
    gap = width - _display_width(trimmed)
    return trimmed + (" " * max(0, gap))


def clear():
    os.system("cls" if sys.platform == "win32" else "clear")


def box(text, color=CYAN, width=72):
    g = _glyphs()
    inner = width - 2
    print(f"  {color}{g['tl']}{g['h'] * width}{g['tr']}{RESET}")
    for line in text.split("\n"):
        padded = _pad_visual(line, inner)
        print(f"  {color}{g['v']}{RESET} {WHITE}{BOLD}{padded}{RESET} {color}{g['v']}{RESET}")
    print(f"  {color}{g['bl']}{g['h'] * width}{g['br']}{RESET}")


def _clean_crumb(text):
    return _RE_MENU_PREFIX.sub("", text).strip()


def render_header(L, breadcrumb=None, width=72):
    g = _glyphs()
    inner = width - 2
    title = L["welcome_title"]
    if breadcrumb:
        title_line = f"{BOLD}{WHITE}{title}{RESET}  {GRAY}{g['crumb']}{RESET}  {CYAN}{breadcrumb}{RESET}"
    else:
        title_line = f"{BOLD}{WHITE}{title}{RESET}"

    lang_label = LANG_NAMES.get(CURRENT_LANG_KEY, "English")
    if DEDUP_ENABLED:
        dedup_badge = f"{GREEN}{g['dot_on']} {L['dedup_on']}{RESET}"
    else:
        dedup_badge = f"{YELLOW}{g['dot_off']} {L['dedup_off_short']}{RESET}"

    status_line = (
        f"{GRAY}{L['status_lang']}: {WHITE}{lang_label}{RESET}"
        f"   {GRAY}{g['v']}{RESET}   "
        f"{GRAY}{L['status_dedup']}: {dedup_badge}"
        f"   {GRAY}{g['v']}{RESET}   "
        f"{GRAY}{L['welcome_author']}{RESET}"
    )

    print()
    print(f"  {CYAN}{g['tl']}{g['h'] * width}{g['tr']}{RESET}")
    print(f"  {CYAN}{g['v']}{RESET} {_pad_visual(title_line, inner)} {CYAN}{g['v']}{RESET}")
    print(f"  {GRAY}{g['sep']}{g['h'] * width}{g['sepr']}{RESET}")
    print(f"  {CYAN}{g['v']}{RESET} {_pad_visual(status_line, inner)} {CYAN}{g['v']}{RESET}")
    print(f"  {CYAN}{g['bl']}{g['h'] * width}{g['br']}{RESET}")


def render_summary_card(title, rows, color=GREEN, width=72):
    g = _glyphs()
    inner = width - 2
    print()
    print(f"  {color}{g['tl']}{g['h'] * width}{g['tr']}{RESET}")
    header_txt = f"{BOLD}{color}{g['ok']}  {title}{RESET}"
    print(f"  {color}{g['v']}{RESET} {_pad_visual(header_txt, inner)} {color}{g['v']}{RESET}")
    if rows:
        print(f"  {GRAY}{g['sep']}{g['h'] * width}{g['sepr']}{RESET}")
        for row in rows:
            print(f"  {color}{g['v']}{RESET} {_pad_visual(row, inner)} {color}{g['v']}{RESET}")
    print(f"  {color}{g['bl']}{g['h'] * width}{g['br']}{RESET}")


def divider(color=GRAY, width=74):
    g = _glyphs()
    print(f"  {color}{g['h'] * width}{RESET}")


def info(msg):
    g = _glyphs()
    print(f"  {CYAN}{g['info']}{RESET}  {msg}")


def ok(msg):
    g = _glyphs()
    print(f"  {GREEN}{g['ok']}{RESET}  {msg}")


def warn(msg):
    g = _glyphs()
    print(f"  {YELLOW}{g['warn']}{RESET}  {msg}")


def err(msg):
    g = _glyphs()
    print(f"  {RED}{g['err']}{RESET}  {msg}")


def step(msg):
    g = _glyphs()
    print(f"\n  {MAGENTA}{g['step']}{RESET}  {BOLD}{WHITE}{msg}{RESET}")


class ProgressBar:
    def __init__(self, total, bar_width=24):
        self.total = max(1, total)
        self.bar_width = bar_width
        self.current = 0
        self.is_tty = hasattr(sys.stdout, "isatty") and sys.stdout.isatty()
        self._last_len = 0

    def update(self, current, label=""):
        self.current = min(current, self.total)
        if not self.is_tty:
            return
        g = _glyphs()
        ratio = self.current / self.total
        filled = int(self.bar_width * ratio)
        bar = f"{CYAN}{g['bar_full'] * filled}{GRAY}{g['bar_empty'] * (self.bar_width - filled)}{RESET}"
        pct = int(ratio * 100)
        short_label = _truncate_visual(label, 28)
        line = f"  {CYAN}{g['info']}{RESET} [{bar}] {WHITE}{pct:3d}%{RESET} {GRAY}({self.current}/{self.total}){RESET} {short_label}"
        vis = _display_width(line)
        pad = " " * max(0, self._last_len - vis)
        self._last_len = vis
        sys.stdout.write(f"\r{line}{pad}")
        sys.stdout.flush()

    def clear_line(self):
        if not self.is_tty or self._last_len == 0:
            return
        sys.stdout.write("\r" + (" " * self._last_len) + "\r")
        sys.stdout.flush()
        self._last_len = 0


def ask(prompt, color=YELLOW):
    return input(f"\n  {color}?{RESET}  {prompt}: ").strip()


def pick(t, choices):
    lower_map = {c.lower(): c for c in choices}
    while True:
        v = ask(t).lower()
        if v in lower_map:
            return lower_map[v]
        g = _glyphs()
        print(f"  {RED}{g['err']}{RESET}  ", end="")


def browse_folder(L, key):
    raw = input(
        f"\n  {YELLOW}?{RESET}  {L[key]} {GRAY}{L['cancel_hint']}{RESET}: "
    ).strip().strip('"').strip("'").strip()
    if not raw or raw == "0":
        return None
    return raw


def _handle_rmtree_error(func, path, exc_info):
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception:
        pass


def safe_rmtree(path):
    target = Path(path)
    if not target.exists():
        return
    if sys.version_info >= (3, 12):
        shutil.rmtree(target, onexc=_handle_rmtree_error)
    else:
        shutil.rmtree(target, onerror=_handle_rmtree_error)


def is_path_overlap(path_a, path_b):
    ra = Path(path_a).resolve()
    rb = Path(path_b).resolve()
    return ra == rb or ra in rb.parents or rb in ra.parents


def _is_valid_folder_name(name):
    if not name or name in (".", ".."):
        return False
    if any(ch in name for ch in ("/", "\\", ":", "*", "?", '"', "<", ">", "|")):
        return False
    return True


def _is_merge_output_conflict(src_root, out_root, item_roots):
    r_src = Path(src_root).resolve()
    r_out = Path(out_root).resolve()
    if r_out == r_src or r_out in r_src.parents:
        return True
    for item in item_roots:
        if item is None:
            continue
        r_item = Path(item).resolve()
        if r_out == r_item or r_item in r_out.parents:
            return True
    return False


def _can_fast_move(src_path, dst_dir):
    try:
        return os.stat(src_path).st_dev == os.stat(dst_dir).st_dev
    except Exception:
        return False


def _strip_xml_comments(text):
    return _RE_XML_COMMENT.sub("", text)


def _file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fp:
        while True:
            chunk = fp.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _same_file_content(path_a, path_b):
    try:
        if os.path.getsize(path_a) != os.path.getsize(path_b):
            return False
        return _file_sha256(path_a) == _file_sha256(path_b)
    except Exception:
        return False


def _check_xml_valid(meta_path):
    if meta_path.suffix.lower() != ".meta":
        return None
    try:
        raw = meta_path.read_text(encoding="utf-8-sig", errors="ignore").strip()
        if not raw:
            return "empty file"
        ET.fromstring(raw)
        return None
    except ET.ParseError as e:
        return str(e)
    except Exception as e:
        return str(e)


def _extract_models_from_files(meta_files):
    models = []
    seen = set()
    for f in meta_files:
        if f.name.lower() == "vehicles.meta":
            try:
                text = _strip_xml_comments(f.read_text(encoding="utf-8", errors="ignore"))
                for m in _RE_MODEL_NAME.finditer(text):
                    name = m.group(1).strip().lower()
                    if name and name not in seen:
                        seen.add(name)
                        models.append(name)
            except Exception:
                pass
    return models


def _extract_modkit_ids(meta_files):
    kit_ids = set()
    for f in meta_files:
        if f.name.lower() != "carcols.meta":
            continue
        try:
            text = _strip_xml_comments(f.read_text(encoding="utf-8", errors="ignore"))
            for blk in _RE_KITS_BLOCK.finditer(text):
                for m in _RE_KIT_ID.finditer(blk.group(1)):
                    kit_ids.add(m.group(1))
        except Exception:
            pass
    return kit_ids


def _scan_pack_single_pass(pack_path):
    meta_files = []
    stream_files = []
    fxap_files = []
    oversize_files = []
    for root_dir, _, filenames in os.walk(pack_path):
        root_p = Path(root_dir)
        for fn in sorted(filenames):
            fp = root_p / fn
            ext = fp.suffix.lower()
            if ext == ".fxap" or fn.lower() == ".fxap":
                fxap_files.append(fp)
            elif ext in META_EXTENSIONS:
                meta_files.append(fp)
            elif ext in STREAM_EXTENSIONS:
                stream_files.append(fp)
                try:
                    sz = fp.stat().st_size
                    if sz > STREAM_WARN_BYTES:
                        oversize_files.append((fp, sz / (1024 * 1024)))
                except Exception:
                    pass
    return {
        "meta": meta_files,
        "stream": stream_files,
        "fxap": fxap_files,
        "oversize": oversize_files,
        "has_fxmanifest": (pack_path / "fxmanifest.lua").exists(),
        "has_old_resource": (pack_path / "__resource.lua").exists(),
    }


def extract_model_name(pack_path):
    scan = _scan_pack_single_pass(pack_path)
    models = _extract_models_from_files(scan["meta"])
    if models:
        return models[0]
    return pack_path.name.lower()


def scan_vehicle_data_types(data_dir):
    found_names = set()
    has_dat = False
    target_count = len(VEHICLE_DATA_MAP)
    if data_dir.is_dir():
        for _, _, filenames in os.walk(data_dir):
            for fn in filenames:
                low = fn.lower()
                if low in VEHICLE_DATA_MAP:
                    found_names.add(low)
                if low.endswith(".dat"):
                    has_dat = True
            if has_dat and len(found_names) == target_count:
                break
    ordered = [(dtype, fname) for fname, dtype in VEHICLE_DATA_MAP.items() if fname in found_names]
    return ordered, has_dat


def _extract_vehicle_stems(data_dir, folder_name):
    stems = {folder_name.lower()}
    car_data_dir = data_dir / folder_name if data_dir is not None else None
    if car_data_dir and car_data_dir.is_dir():
        for root_dir, _, filenames in os.walk(car_data_dir):
            rp = Path(root_dir)
            for fn in filenames:
                if fn.lower() == "vehicles.meta":
                    try:
                        text = _strip_xml_comments((rp / fn).read_text(encoding="utf-8", errors="ignore"))
                        for m in _RE_MODEL_NAME.finditer(text):
                            val = m.group(1).strip().lower()
                            if val:
                                stems.add(val)
                        for m in _RE_TXD_NAME.finditer(text):
                            val = m.group(1).strip().lower()
                            if val:
                                stems.add(val)
                    except Exception:
                        pass
    return stems


def is_vehicle_model_file(filename, model_stems):
    stem = Path(filename).stem.lower()
    ext = Path(filename).suffix.lower()
    if ext not in TUNING_EXTENSIONS:
        return False
    if isinstance(model_stems, str):
        bases = (model_stems.lower(),)
    else:
        bases = tuple(model_stems)
    for base in bases:
        if stem in (base, base + "_hi", base + "+hi", base + "+hidr"):
            return True
    return False


def cleanup_junk(target_dir, L):
    removed = 0
    for root_dir, _, filenames in os.walk(target_dir):
        root_p = Path(root_dir)
        for fn in filenames:
            fp = root_p / fn
            if fp.suffix.lower() in JUNK_EXTENSIONS:
                try:
                    fp.unlink()
                    ok(L["junk_deleted"].format(f=fp.name))
                    removed += 1
                except Exception as e:
                    err(f"Failed to delete {fp.name}: {e}")
    return removed


def write_audio_manifest(root):
    audioconfig = root / "audioconfig"
    sfx = root / "sfx"
    amp_names, game_names, sounds_names, sfx_dirs = [], [], [], []

    if audioconfig.is_dir():
        for f in sorted(audioconfig.iterdir()):
            if f.is_file():
                n = f.name
                if n.endswith("_amp.dat10.rel"):
                    amp_names.append(n.replace("_amp.dat10.rel", ""))
                elif n.endswith("_game.dat151.rel"):
                    game_names.append(n.replace("_game.dat151.rel", ""))
                elif n.endswith("_sounds.dat54.rel"):
                    sounds_names.append(n.replace("_sounds.dat54.rel", ""))

    if sfx.is_dir():
        sfx_dirs = sorted([d.name for d in sfx.iterdir() if d.is_dir()])

    lines = [
        "fx_version 'cerulean'",
        "game 'gta5'",
        "",
        "files {",
        "    'audioconfig/*.dat10.rel',",
        "    'audioconfig/*.dat151.rel',",
        "    'audioconfig/*.dat54.rel',",
        "    'audioconfig/*.nametable',",
        "    'sfx/**/*.awc',",
        "}",
        "",
    ]
    for n in sorted(set(amp_names)):
        lines.append(f"data_file 'AUDIO_SYNTHDATA' 'audioconfig/{n}_amp.dat'")
    if amp_names:
        lines.append("")
    for n in sorted(set(game_names)):
        lines.append(f"data_file 'AUDIO_GAMEDATA' 'audioconfig/{n}_game.dat'")
    if game_names:
        lines.append("")
    for n in sorted(set(sounds_names)):
        lines.append(f"data_file 'AUDIO_SOUNDDATA' 'audioconfig/{n}_sounds.dat'")
    if sounds_names:
        lines.append("")
    for d in sfx_dirs:
        lines.append(f"data_file 'AUDIO_WAVEPACK' 'sfx/{d}'")
    if sfx_dirs:
        lines.append("")

    (root / "fxmanifest.lua").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return {
        "amp":    len(set(amp_names)),
        "game":   len(set(game_names)),
        "sounds": len(set(sounds_names)),
        "wave":   len(sfx_dirs),
        "path":   str(root / "fxmanifest.lua"),
    }


def _scan_audio_disk(root):
    audioconfig = root / "audioconfig"
    sfx = root / "sfx"
    amp_names, game_names, sounds_names, sfx_dirs = set(), set(), set(), set()

    if audioconfig.is_dir():
        for f in audioconfig.iterdir():
            if f.is_file():
                n = f.name
                if n.endswith("_amp.dat10.rel"):
                    amp_names.add(n.replace("_amp.dat10.rel", ""))
                elif n.endswith("_game.dat151.rel"):
                    game_names.add(n.replace("_game.dat151.rel", ""))
                elif n.endswith("_sounds.dat54.rel"):
                    sounds_names.add(n.replace("_sounds.dat54.rel", ""))

    if sfx.is_dir():
        sfx_dirs = {d.name for d in sfx.iterdir() if d.is_dir()}

    return amp_names, game_names, sounds_names, sfx_dirs


def _parse_declared_audio(fxmanifest_path):
    amp_names, game_names, sounds_names, sfx_dirs = set(), set(), set(), set()
    if not fxmanifest_path.exists():
        return amp_names, game_names, sounds_names, sfx_dirs

    text = fxmanifest_path.read_text(encoding="utf-8", errors="ignore")
    for m in _RE_AUDIO_AMP.finditer(text):
        amp_names.add(m.group(1))
    for m in _RE_AUDIO_GAME.finditer(text):
        game_names.add(m.group(1))
    for m in _RE_AUDIO_SOUNDS.finditer(text):
        sounds_names.add(m.group(1))
    for m in _RE_AUDIO_WAVE.finditer(text):
        sfx_dirs.add(m.group(1))

    return amp_names, game_names, sounds_names, sfx_dirs


def write_vehicle_manifest(root):
    data_dir = root / "data"
    found_types, has_dat = scan_vehicle_data_types(data_dir)

    lines = [
        "fx_version 'cerulean'",
        "game 'gta5'",
        "",
        "files {",
        "    'data/**/*.meta',",
    ]
    if has_dat:
        lines.append("    'data/**/*.dat',")
    lines.extend(["}", ""])
    for dtype, fname in found_types:
        lines.append(f"data_file '{dtype}' 'data/**/{fname}'")
    if found_types:
        lines.append("")

    (root / "fxmanifest.lua").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return {"data_types": len(found_types), "path": str(root / "fxmanifest.lua")}


def _resolve_copy_target(dst, seen_dst):
    key = os.path.normcase(str(dst))
    if key not in seen_dst and not dst.exists():
        return dst, False

    if DEDUP_ENABLED:
        return dst, True

    stem, suffix = dst.stem, dst.suffix
    counter = 2
    while True:
        candidate = dst.with_name(f"{stem}_{counter}{suffix}")
        ckey = os.path.normcase(str(candidate))
        if ckey not in seen_dst and not candidate.exists():
            return candidate, False
        counter += 1


def _transfer_single(job, fast_move):
    src, dst = job
    dst.parent.mkdir(parents=True, exist_ok=True)
    if fast_move and _can_fast_move(src, dst.parent):
        try:
            os.replace(src, dst)
            return None
        except OSError:
            pass
    try:
        shutil.copy2(src, dst)
        return None
    except Exception as e:
        return (src.name, str(e))


def _execute_transfer_jobs(jobs, fast_move=False):
    if not jobs:
        return 0, []
    errors = []
    if fast_move or len(jobs) < 4:
        for job in jobs:
            res = _transfer_single(job, fast_move)
            if res is not None:
                errors.append(res)
        return len(jobs) - len(errors), errors

    workers = min(8, max(2, (os.cpu_count() or 4) * 2))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for res in pool.map(lambda j: _transfer_single(j, False), jobs):
            if res is not None:
                errors.append(res)
    return len(jobs) - len(errors), errors


def _has_invalid_chars(name):
    return any(c in INVALID_NAME_CHARS for c in name)


def _scan_existing_target_state(tgt_root):
    global_stream = {}
    modkit_owners = {}
    stream_dir = tgt_root / "stream"
    if stream_dir.is_dir():
        for car_dir in sorted(stream_dir.iterdir()):
            if not car_dir.is_dir():
                continue
            car_name = car_dir.name.lower()
            for root_dir, _, filenames in os.walk(car_dir):
                rp = Path(root_dir)
                for fn in filenames:
                    fp = rp / fn
                    if fp.suffix.lower() in STREAM_EXTENSIONS:
                        low = fn.lower()
                        if low not in global_stream:
                            global_stream[low] = (car_name, fp)
    data_dir = tgt_root / "data"
    if data_dir.is_dir():
        for car_dir in sorted(data_dir.iterdir()):
            if not car_dir.is_dir():
                continue
            car_name = car_dir.name.lower()
            mfiles = _collect_files_by_ext(car_dir, META_EXTENSIONS)
            for kid in _extract_modkit_ids(mfiles):
                modkit_owners.setdefault(kid, set()).add(car_name)
    return global_stream, modkit_owners


def _collect_files_by_ext(directory, exts):
    if not directory or not directory.is_dir():
        return []
    found = []
    for root_dir, _, filenames in os.walk(directory):
        rp = Path(root_dir)
        for fn in sorted(filenames):
            fp = rp / fn
            if fp.suffix.lower() in exts:
                found.append(fp)
    return found


def _has_fxap(path):
    for _, _, filenames in os.walk(path):
        for fn in filenames:
            low = fn.lower()
            if low == ".fxap" or low.endswith(".fxap"):
                return True
    return False


def _collect_vehicle_units(src_path, exclude_resolved=None):
    if exclude_resolved is not None and src_path.resolve() == exclude_resolved:
        return []

    data_dir = src_path / "data"
    stream_dir = src_path / "stream"
    has_data = data_dir.is_dir()
    has_stream = stream_dir.is_dir()

    if not has_data and not has_stream:
        direct_meta = [f for f in sorted(src_path.iterdir()) if f.is_file() and f.suffix.lower() in META_EXTENSIONS]
        direct_stream = [f for f in sorted(src_path.iterdir()) if f.is_file() and f.suffix.lower() in STREAM_EXTENSIONS]
        if direct_meta or direct_stream:
            models = _extract_models_from_files(direct_meta)
            model = models[0] if len(models) == 1 else src_path.name.lower()
            return [{
                "model": model,
                "has_vehicles_meta": any(f.name.lower() == "vehicles.meta" for f in direct_meta),
                "source_name": src_path.name,
                "meta_files": direct_meta,
                "stream_files": [(f, Path(f.name.lower())) for f in direct_stream],
                "check_root": src_path,
                "delete_target": src_path,
                "is_escrow": _has_fxap(src_path),
            }]
        units = []
        for sub in sorted(src_path.iterdir()):
            if sub.is_dir():
                if exclude_resolved is not None and sub.resolve() == exclude_resolved:
                    continue
                units.extend(_collect_vehicle_units(sub, exclude_resolved))
        return units

    if _has_fxap(src_path):
        return [{
            "model": src_path.name.lower(),
            "has_vehicles_meta": False,
            "source_name": src_path.name,
            "meta_files": [],
            "stream_files": [],
            "check_root": src_path,
            "delete_target": None,
            "is_escrow": True,
        }]

    stream_direct = [f for f in sorted(stream_dir.iterdir()) if f.is_file() and f.suffix.lower() in STREAM_EXTENSIONS] if has_stream else []

    data_subs = {}
    if has_data:
        for d in sorted(data_dir.iterdir()):
            if d.is_dir():
                mfiles = _collect_files_by_ext(d, META_EXTENSIONS)
                if mfiles:
                    data_subs[d.name.lower()] = (d, mfiles)

    stream_subs = {}
    if has_stream:
        for d in sorted(stream_dir.iterdir()):
            if d.is_dir():
                sfiles = _collect_files_by_ext(d, STREAM_EXTENSIONS)
                if sfiles:
                    stream_subs[d.name.lower()] = (d, sfiles)

    is_multi_merged = (
        len(data_subs) >= 2
        or (not stream_direct and len(stream_subs) >= 2)
    )

    if is_multi_merged:
        units = []
        all_keys = sorted(set(data_subs.keys()) | set(stream_subs.keys()))
        for key in all_keys:
            d_dir, mfiles = data_subs.get(key, (None, []))
            s_dir, sfiles = stream_subs.get(key, (None, []))
            models = _extract_models_from_files(mfiles)
            model = models[0] if len(models) == 1 else key
            stream_pairs = [
                (f, Path(*[p.lower() for p in f.relative_to(s_dir).parts]))
                for f in sfiles
            ] if s_dir else []
            units.append({
                "model": model,
                "has_vehicles_meta": any(f.name.lower() == "vehicles.meta" for f in mfiles),
                "source_name": f"{src_path.name}/{key}",
                "meta_files": mfiles,
                "stream_files": stream_pairs,
                "check_root": d_dir or s_dir or src_path,
                "delete_target": None,
                "is_escrow": False,
            })
        return units

    scan = _scan_pack_single_pass(src_path)
    meta_files = scan["meta"]
    stream_files = scan["stream"]
    models = _extract_models_from_files(meta_files)
    model = models[0] if models else src_path.name.lower()
    return [{
        "model": model,
        "has_vehicles_meta": any(f.name.lower() == "vehicles.meta" for f in meta_files),
        "source_name": src_path.name,
        "meta_files": meta_files,
        "stream_files": [(f, Path(f.name.lower())) for f in stream_files],
        "check_root": src_path,
        "delete_target": src_path,
        "is_escrow": False,
        "scan": scan,
    }]


def _allocate_vehicle_folder(tgt_root, base_model, used_models):
    data_exists = (tgt_root / "data" / base_model).exists()
    stream_exists = (tgt_root / "stream" / base_model).exists()
    if not data_exists and not stream_exists and base_model not in used_models:
        return base_model
    if DEDUP_ENABLED:
        return base_model
    counter = 2
    while True:
        candidate = f"{base_model}_{counter}"
        if (
            not (tgt_root / "data" / candidate).exists()
            and not (tgt_root / "stream" / candidate).exists()
            and candidate not in used_models
        ):
            return candidate
        counter += 1


def _mark_check_audio(root, L):
    issues = []
    if _has_fxap(root):
        issues.append(("no_fix", L["mg_issue_escrow"], None))

    ac = root / "audioconfig"
    sfx = root / "sfx"

    if not ac.is_dir():
        issues.append(("no_fix", L["mg_issue_no_ac"], None))
        return issues

    for f in sorted(ac.iterdir()):
        if not f.is_file():
            continue
        if _has_invalid_chars(f.name):
            issues.append(("no_fix", L["mg_issue_invalid_char"].format(f=f.name), None))
            continue
        matched = any(f.name.endswith(s) for s in AUDIO_VALID_SUFFIXES)
        if not matched:
            fixed = None
            for incomplete in ("_game.dat151", "_sounds.dat54", "_amp.dat10"):
                if f.name.endswith(incomplete):
                    fixed = f.name + ".rel"
                    break
            if fixed:
                issues.append(("rename", L["mg_issue_bad_suffix"].format(f=f.name, g=fixed), (f, ac / fixed)))
            else:
                issues.append(("no_fix", L["mg_issue_unexpected"].format(f=f.name), None))

    if not sfx.is_dir():
        issues.append(("no_fix", L["mg_issue_no_sfx"], None))
        return issues

    for dlc_dir in sorted(sfx.iterdir()):
        if not dlc_dir.is_dir():
            continue
        for f in sorted(dlc_dir.iterdir()):
            if f.is_file():
                if f.suffix.lower() != ".awc":
                    issues.append(("no_fix", L["mg_issue_unexpected"].format(f=f"{dlc_dir.name}/{f.name}"), None))
                if _has_invalid_chars(f.name):
                    issues.append(("no_fix", L["mg_issue_invalid_char"].format(f=f.name), None))

    if not (root / "fxmanifest.lua").exists():
        issues.append(("gen_audio", L["mg_issue_no_manifest"], root))

    return issues


def _mark_check_vehicle(root, L, pre_scan=None):
    issues = []
    scan = pre_scan if pre_scan is not None else _scan_pack_single_pass(root)
    meta_files = scan["meta"]
    stream_files = scan["stream"]

    if scan["fxap"]:
        issues.append(("no_fix", L["mg_issue_escrow"], None))

    if not meta_files and not stream_files:
        issues.append(("no_fix", L["mg_issue_no_both"], None))
        return issues

    if not meta_files:
        issues.append(("no_fix", L["mg_issue_no_data"], None))

    if not stream_files:
        issues.append(("no_fix", L["mg_issue_no_stream"], None))

    for f in meta_files + stream_files:
        if _has_invalid_chars(f.name):
            issues.append(("no_fix", L["mg_issue_invalid_char"].format(f=f.name), None))

    for f in meta_files:
        xml_err = _check_xml_valid(f)
        if xml_err:
            issues.append(("no_fix", L["mg_issue_bad_xml"].format(f=f"{f.name} ({xml_err})"), None))

    for fp, mb in scan["oversize"]:
        issues.append(("no_fix", L["mg_issue_oversize"].format(f=fp.name, mb=mb), None))

    data_dir = root / "data"
    if data_dir.is_dir():
        modkit_owners = {}
        for car_dir in sorted(data_dir.iterdir()):
            if not car_dir.is_dir():
                continue
            car_metas = _collect_files_by_ext(car_dir, META_EXTENSIONS)
            for kid in _extract_modkit_ids(car_metas):
                modkit_owners.setdefault(kid, set()).add(car_dir.name)
        for kid, cars in sorted(modkit_owners.items()):
            if len(cars) > 1:
                issues.append(("no_fix", L["mg_issue_modkit_dup"].format(id=kid, cars=", ".join(sorted(cars))), None))

    has_manifest = scan["has_fxmanifest"] or scan["has_old_resource"]
    if not has_manifest:
        if meta_files and stream_files:
            issues.append(("gen_vehicle", L["mg_issue_no_manifest"], root))
        else:
            issues.append(("no_fix", L["mg_issue_no_manifest_nofix"], None))
    elif scan["has_old_resource"] and not scan["has_fxmanifest"]:
        issues.append(("no_fix", L["mg_issue_old_manifest"], None))

    return issues


def _apply_issues(issues, L):
    for fix_type, description, fix_data in issues:
        print(f"\n  {YELLOW}{_glyphs()['warn']}{RESET}  {description}")

        if fix_type == "no_fix":
            print(f"     {GRAY}{L['mg_no_fix']}{RESET}")

        elif fix_type == "rename":
            src_f, dst_f = fix_data
            print(f"     {L['mg_fix_ask']}")
            if pick(L["choose"], ("1", "2")) == "1":
                try:
                    src_f.rename(dst_f)
                    ok(L["mg_fixed"])
                except Exception as e:
                    err(str(e))

        elif fix_type in ("gen_audio", "gen_vehicle"):
            pack_root = fix_data
            print(f"     {L['mg_fix_ask']}")
            if pick(L["choose"], ("1", "2")) == "1":
                try:
                    if fix_type == "gen_audio":
                        write_audio_manifest(pack_root)
                    else:
                        write_vehicle_manifest(pack_root)
                    ok(L["mg_fixed"])
                except Exception as e:
                    err(str(e))


def _organize_tuning_dirs(stream_dir, model_names, tuning_subfolder, verbose=False, L=None, data_dir=None):
    total_moved = 0
    if not stream_dir.is_dir():
        return 0
    resolved_data = data_dir if data_dir is not None else stream_dir.parent / "data"
    for model_name in model_names:
        vehicle_dir = stream_dir / model_name
        if not vehicle_dir.is_dir():
            continue
        base_stems = _extract_vehicle_stems(resolved_data, model_name)
        tuning_dst = vehicle_dir / tuning_subfolder
        moved_any = False
        for f in sorted(vehicle_dir.iterdir()):
            if not f.is_file():
                continue
            if f.suffix.lower() not in TUNING_EXTENSIONS:
                continue
            if is_vehicle_model_file(f.name, base_stems):
                continue
            if not moved_any:
                tuning_dst.mkdir(exist_ok=True)
                moved_any = True
            shutil.move(str(f), str(tuning_dst / f.name))
            if verbose and L is not None:
                ok(L["tuning_moved"].format(f=f.name))
            total_moved += 1
    return total_moved


def _process_vehicle_units(
    units,
    tgt_root,
    L,
    do_delete=False,
    global_stream_map=None,
    modkit_owners=None,
):
    (tgt_root / "data").mkdir(parents=True, exist_ok=True)
    (tgt_root / "stream").mkdir(parents=True, exist_ok=True)

    if global_stream_map is None:
        global_stream_map = {}
    if modkit_owners is None:
        modkit_owners = {}

    seen_dst = set()
    used_models = set()
    vehicle_count = 0
    total_files = 0
    all_models = []
    failed_packs = []
    skipped = []
    stream_conflicts = []
    cross_same_skips = []
    succeeded_delete_targets = []

    pbar = ProgressBar(len(units))

    for idx, unit in enumerate(units, 1):
        pbar.update(idx - 1, unit["source_name"])
        try:
            if unit.get("is_escrow"):
                pbar.clear_line()
                warn(L["escrow_skip"].format(p=unit["source_name"]))
                failed_packs.append((unit["source_name"], unit["model"], L["mg_issue_escrow"]))
                continue

            raw_model = unit["model"]
            found_meta = unit["meta_files"]
            found_stream = unit["stream_files"]

            if not found_meta and not found_stream:
                pbar.clear_line()
                reason = L["reason_no_files"]
                warn(L["mg_no_files"].format(p=unit["source_name"]))
                failed_packs.append((unit["source_name"], raw_model, reason))
                continue

            if unit["delete_target"] is not None:
                mg_issues = _mark_check_vehicle(unit["check_root"], L, pre_scan=unit.get("scan"))
                if mg_issues:
                    pbar.clear_line()
                    warn(L["mg_merge_active"].format(p=unit["source_name"]))
                    for _, desc, _ in mg_issues:
                        print(f"    {GRAY}  {_glyphs()['info']} {desc}{RESET}")

            model = _allocate_vehicle_folder(tgt_root, raw_model, used_models)
            dst_data = tgt_root / "data" / model
            dst_stream = tgt_root / "stream" / model

            jobs = []
            planned_stream_map = []

            for f, rel_sub in found_stream:
                fname_low = f.name.lower()
                if fname_low in global_stream_map:
                    prev_model, prev_path = global_stream_map[fname_low]
                    if prev_model != model:
                        if prev_path.exists() and _same_file_content(f, prev_path):
                            if DEDUP_ENABLED:
                                cross_same_skips.append((fname_low, prev_model))
                                continue
                        else:
                            stream_conflicts.append((fname_low, prev_model, model))

                candidate = dst_stream / rel_sub
                dst, do_skip = _resolve_copy_target(candidate, seen_dst)
                if do_skip:
                    skipped.append(f"{model}/{rel_sub.as_posix()}")
                else:
                    seen_dst.add(os.path.normcase(str(dst)))
                    jobs.append((f, dst))
                    planned_stream_map.append((fname_low, model, dst))

            for f in found_meta:
                candidate = dst_data / f.name.lower()
                dst, do_skip = _resolve_copy_target(candidate, seen_dst)
                if do_skip:
                    skipped.append(f"{model}/{f.name.lower()}")
                else:
                    seen_dst.add(os.path.normcase(str(dst)))
                    jobs.append((f, dst))

            unit_modkits = _extract_modkit_ids(found_meta)

            copied_n, copy_errors = _execute_transfer_jobs(jobs, fast_move=do_delete)
            total_files += copied_n

            for fname_low, owner_m, dst_p in planned_stream_map:
                if fname_low not in global_stream_map and dst_p.exists():
                    global_stream_map[fname_low] = (owner_m, dst_p)

            if copy_errors:
                pbar.clear_line()
                for fname, err_msg in copy_errors:
                    warn(L["mg_copy_fail"].format(f=fname, e=err_msg))
                reason = L["reason_copy_fail"].format(n=len(copy_errors))
                warn(L["mg_pack_warn"].format(p=unit["source_name"], r=reason))
                failed_packs.append((unit["source_name"], model, reason))
            else:
                vehicle_count += 1
                all_models.append(model)
                used_models.add(model)
                for kid in unit_modkits:
                    modkit_owners.setdefault(kid, set()).add(model)
                if unit["delete_target"] is not None:
                    succeeded_delete_targets.append(unit["delete_target"])
                pbar.clear_line()
                ok(f"{unit['source_name']}  {_glyphs()['info']}  {CYAN}{model}{RESET}  {GRAY}(meta:{len(found_meta)} stream:{len(found_stream)}){RESET}")

        except Exception as e:
            pbar.clear_line()
            reason = str(e)
            err(f"FAIL  {unit['source_name']}: {reason}")
            failed_packs.append((unit["source_name"], "unknown", reason))

        pbar.update(idx, unit["source_name"])

    pbar.clear_line()

    modkit_conflicts = [
        (kid, sorted(cars))
        for kid, cars in sorted(modkit_owners.items())
        if len(cars) > 1
    ]

    return {
        "vehicle_count": vehicle_count,
        "total_files": total_files,
        "all_models": all_models,
        "failed_packs": failed_packs,
        "skipped": skipped,
        "stream_conflicts": stream_conflicts,
        "cross_same_skips": cross_same_skips,
        "modkit_conflicts": modkit_conflicts,
        "succeeded_delete_targets": succeeded_delete_targets,
    }


def _print_vehicle_batch_report(L, total_units, result):
    print()
    print(f"  {GREEN}{L['sum_success'].format(n=result['vehicle_count'], t=total_units)}{RESET}")
    total_skips = len(result["skipped"]) + len(result["cross_same_skips"])
    if total_skips:
        print(f"  {YELLOW}{L['sum_skipped'].format(n=total_skips)}{RESET}")
    if result["failed_packs"]:
        print(f"  {RED}{L['sum_failed'].format(n=len(result['failed_packs']))}{RESET}")
        for pack_name, model_name, reason in result["failed_packs"]:
            print(f"  {RED}{L['pack_fail_line'].format(p=pack_name, m=model_name, r=reason)}{RESET}")

    if result["stream_conflicts"]:
        print()
        for fname, car_a, car_b in result["stream_conflicts"]:
            warn(L["stream_conflict_warn"].format(f=fname, a=car_a, b=car_b))

    if result["modkit_conflicts"]:
        print()
        for kid, cars in result["modkit_conflicts"]:
            warn(L["mg_issue_modkit_dup"].format(id=kid, cars=", ".join(cars)))

    if result["cross_same_skips"]:
        print()
        for fname, car_a in result["cross_same_skips"]:
            warn(L["stream_conflict_same"].format(f=fname, a=car_a))

    if result["skipped"]:
        print()
        for s in result["skipped"]:
            warn(L["duplicate_skip"].format(f=s))


def mode_merge(L, mode):
    is_audio = mode == "audio"
    clear()
    crumb = f"{L['audio_menu_title' if is_audio else 'vehicle_menu_title']} {_glyphs()['crumb']} {_clean_crumb(L['menu_1' if is_audio else 'menu_3'])}"
    render_header(L, crumb)
    print()

    if not is_audio:
        warn(L["warn_vehicle_merge"])
        print()

    src_raw = browse_folder(L, "folder_src_prompt")
    if src_raw is None:
        return
    src_root = Path(src_raw)
    if not src_root.is_dir():
        err(f"Path not found: {src_raw}")
        input(f"\n  {L['press_enter']}")
        return

    step(L["scanning"])
    if is_audio:
        packs = [
            s for s in sorted(src_root.iterdir())
            if s.is_dir() and (s / "audioconfig").is_dir() and (s / "sfx").is_dir()
        ]
        if not packs:
            err(L["no_packs_audio"])
            input(f"\n  {L['press_enter']}")
            return
        print(f"\n  {GREEN}{L['found_packs'].format(n=len(packs))}{RESET}")
        for p in packs:
            print(f"    {GRAY}{_glyphs()['info']}{RESET}  {p.name}")
    else:
        units = _collect_vehicle_units(src_root)
        if not units:
            err(L["no_packs_vehicle"])
            input(f"\n  {L['press_enter']}")
            return
        print(f"\n  {GREEN}{L['found_packs'].format(n=len(units))}{RESET}")
        for u in units:
            print(f"    {GRAY}{_glyphs()['info']}{RESET}  {u['source_name']}")

    source_item_roots = packs if is_audio else [u["check_root"] for u in units]

    while True:
        out_raw = browse_folder(L, "folder_out_prompt")
        if out_raw is None:
            return
        out_parent = Path(out_raw)
        if not out_parent.is_dir():
            err(f"Path not found: {out_raw}")
            continue

        out_name = ask(f"{L['out_name_prompt']}  {GRAY}{L['out_name_hint']}{RESET}")
        if not out_name or out_name == "0":
            warn(L["abort"])
            input(f"\n  {L['press_enter']}")
            return
        if not _is_valid_folder_name(out_name):
            err(L["err_invalid_folder_name"])
            continue

        out_root = out_parent / out_name
        if _is_merge_output_conflict(src_root, out_root, source_item_roots):
            err(L["err_path_overlap"])
            continue

        print()
        info(L["out_path_preview"].format(p=f"{CYAN}{out_root}{RESET}"))
        print(f"  {YELLOW}{L['confirm_out_path']}{RESET}")
        if pick(L["choose"], ("1", "2")) == "1":
            break

    print(f"\n  {YELLOW}{L['delete_prompt']}{RESET}")
    print(L["delete_yes"])
    print(L["delete_no"])
    do_delete = pick(L["choose"], ("1", "2")) == "1"

    print(f"\n  {YELLOW}{L['junk_warn']}{RESET}")
    print(L["junk_enable"])
    print(L["junk_disable"])
    do_junk = pick(L["choose"], ("1", "2")) == "1"

    do_gen_txt = False
    txt_file_name = "vehicle_codes"
    do_tuning = False
    tuning_subfolder = "tuning_parts"

    if not is_audio:
        print(f"\n  {YELLOW}{L['gen_txt_prompt']}{RESET}")
        print(L["yes_no_inline"])
        if pick(L["choose"], ("1", "2")) == "1":
            do_gen_txt = True
            txt_file_name = ask(L["gen_txt_name_prompt"]) or "vehicle_codes"

        print(f"\n  {YELLOW}{L['ask_organize_tuning']}{RESET}")
        print(L["yes_no_inline"])
        if pick(L["choose"], ("1", "2")) == "1":
            do_tuning = True
            tuning_subfolder = ask(
                f"{L['tuning_folder_prompt']}  {GRAY}{L['tuning_folder_hint']}{RESET}"
            ) or "tuning_parts"

    print(f"\n  {YELLOW}{L['confirm']}{RESET}")
    if pick(L["choose"], ("1", "2")) != "1":
        warn(L["abort"])
        input(f"\n  {L['press_enter']}")
        return

    t0 = time.perf_counter()
    step(L["merging"])
    total_files = 0
    succeeded_delete_targets = []

    if is_audio:
        (out_root / "audioconfig").mkdir(parents=True, exist_ok=True)
        (out_root / "sfx").mkdir(parents=True, exist_ok=True)
        skipped = []
        failed_packs = []
        seen_dst = set()
        pbar = ProgressBar(len(packs))

        for idx, pack in enumerate(packs, 1):
            pbar.update(idx - 1, pack.name)
            if _has_fxap(pack):
                pbar.clear_line()
                warn(L["escrow_skip"].format(p=pack.name))
                failed_packs.append((pack.name, "audio", L["mg_issue_escrow"]))
                continue

            jobs = []
            ac = pack / "audioconfig"
            if ac.is_dir():
                for f in sorted(ac.iterdir()):
                    if f.is_file():
                        dst, do_skip = _resolve_copy_target(out_root / "audioconfig" / f.name, seen_dst)
                        if do_skip:
                            skipped.append(f.name)
                        else:
                            seen_dst.add(os.path.normcase(str(dst)))
                            jobs.append((f, dst))
            sfx = pack / "sfx"
            if sfx.is_dir():
                for d in sorted(sfx.iterdir()):
                    if d.is_dir():
                        dst_d = out_root / "sfx" / d.name
                        for root_dir, _, filenames in os.walk(d):
                            rp = Path(root_dir)
                            rel = rp.relative_to(d)
                            for fn in sorted(filenames):
                                fp = rp / fn
                                candidate = dst_d / rel / fn
                                dst, do_skip = _resolve_copy_target(candidate, seen_dst)
                                if do_skip:
                                    skipped.append(f"{d.name}/{fn}")
                                else:
                                    seen_dst.add(os.path.normcase(str(dst)))
                                    jobs.append((fp, dst))

            copied_n, copy_errors = _execute_transfer_jobs(jobs, fast_move=do_delete)
            total_files += copied_n
            pbar.clear_line()
            if copy_errors:
                for fn, em in copy_errors:
                    warn(L["mg_copy_fail"].format(f=fn, e=em))
                failed_packs.append((pack.name, "audio", L["reason_copy_fail"].format(n=len(copy_errors))))
            else:
                succeeded_delete_targets.append(pack)
                ok(f"{pack.name}  {GRAY}({copied_n}){RESET}")
            pbar.update(idx, pack.name)

        pbar.clear_line()
        if skipped:
            print()
            for s in skipped:
                warn(L["duplicate_skip"].format(f=s))
    else:
        res = _process_vehicle_units(units, out_root, L, do_delete=do_delete)
        _print_vehicle_batch_report(L, len(units), res)
        vehicle_count = res["vehicle_count"]
        all_models = res["all_models"]
        total_files = res["total_files"]
        succeeded_delete_targets = res["succeeded_delete_targets"]

    if do_junk:
        step(L["scanning"])
        cleanup_junk(out_root, L)

    if not is_audio and do_gen_txt:
        txt_path = out_root / f"{txt_file_name}.txt"
        txt_path.write_text("\n".join(all_models) + "\n", encoding="utf-8")
        ok(L["gen_txt_done"].format(p=str(txt_path)))

    if not is_audio and do_tuning and all_models:
        step(L["menu_5"])
        total_moved = _organize_tuning_dirs(out_root / "stream", all_models, tuning_subfolder)
        ok(L["tuning_done"].format(n=total_moved))

    step(L["writing_manifest"])
    summary = write_audio_manifest(out_root) if is_audio else write_vehicle_manifest(out_root)

    if do_delete and succeeded_delete_targets:
        step(L["deleting"])
        for pack in succeeded_delete_targets:
            if pack.exists():
                safe_rmtree(pack)
                ok(f"Deleted: {pack.name}")

    elapsed = time.perf_counter() - t0
    rows = [f"{CYAN}{out_root}{RESET}"]
    if is_audio:
        rows.extend([
            L["summary_amp"].format(n=summary["amp"]).strip(),
            L["summary_game"].format(n=summary["game"]).strip(),
            L["summary_sounds"].format(n=summary["sounds"]).strip(),
            L["summary_wave"].format(n=summary["wave"]).strip(),
        ])
    else:
        rows.extend([
            L["summary_vehicles"].format(n=vehicle_count).strip(),
            L["summary_data"].format(n=summary["data_types"]).strip(),
        ])
    rows.append(L["files_copied"].format(n=total_files))
    rows.append(f"{GRAY}{L['elapsed_time'].format(t=elapsed)}{RESET}")
    render_summary_card(L["done_merge"], rows, GREEN)
    input(f"\n  {L['press_enter']}")


def mode_manifest(L, mode):
    is_audio = mode == "audio"
    clear()
    crumb = f"{L['audio_menu_title' if is_audio else 'vehicle_menu_title']} {_glyphs()['crumb']} {_clean_crumb(L['menu_2' if is_audio else 'menu_4'])}"
    render_header(L, crumb)

    prompt_key = "audio_manifest_prompt" if is_audio else "vehicle_manifest_prompt"
    err_key = "err_no_audio_dirs" if is_audio else "err_no_vehicle_dirs"

    raw = browse_folder(L, prompt_key)
    if raw is None:
        return
    root = Path(raw)
    if not root.is_dir():
        err(f"Path not found: {raw}")
        input(f"\n  {L['press_enter']}")
        return

    if is_audio:
        valid = (root / "audioconfig").is_dir() or (root / "sfx").is_dir()
    else:
        valid = (root / "data").is_dir() or (root / "stream").is_dir()

    if not valid:
        err(L[err_key])
        input(f"\n  {L['press_enter']}")
        return

    if (root / "fxmanifest.lua").exists():
        warn(L["overwrite_warn"])
        print(f"\n  {YELLOW}{L['confirm']}{RESET}")
        if pick(L["choose"], ("1", "2")) != "1":
            warn(L["abort"])
            input(f"\n  {L['press_enter']}")
            return

    t0 = time.perf_counter()
    step(L["writing_manifest"])
    summary = write_audio_manifest(root) if is_audio else write_vehicle_manifest(root)
    elapsed = time.perf_counter() - t0

    rows = [f"{CYAN}{summary['path']}{RESET}"]
    if is_audio:
        rows.extend([
            L["summary_amp"].format(n=summary["amp"]).strip(),
            L["summary_game"].format(n=summary["game"]).strip(),
            L["summary_sounds"].format(n=summary["sounds"]).strip(),
            L["summary_wave"].format(n=summary["wave"]).strip(),
        ])
    else:
        rows.append(L["summary_data"].format(n=summary["data_types"]).strip())
    rows.append(f"{GRAY}{L['elapsed_time'].format(t=elapsed)}{RESET}")
    render_summary_card(L["done_manifest"], rows, GREEN)
    input(f"\n  {L['press_enter']}")


def mode_organize_tuning(L):
    clear()
    crumb = f"{L['vehicle_menu_title']} {_glyphs()['crumb']} {_clean_crumb(L['vm_sub_3'])}"
    render_header(L, crumb)
    print()
    warn(L["tuning_warn"])

    raw = browse_folder(L, "tuning_pack_prompt")
    if raw is None:
        return
    root = Path(raw)
    if not root.is_dir():
        err(f"Path not found: {raw}")
        input(f"\n  {L['press_enter']}")
        return

    stream_dir = root / "stream"
    if not stream_dir.is_dir():
        err(L["no_stream"])
        input(f"\n  {L['press_enter']}")
        return

    tuning_folder_name = ask(
        f"{L['tuning_folder_prompt']}  {GRAY}{L['tuning_folder_hint']}{RESET}"
    ) or "tuning_parts"

    print(f"\n  {YELLOW}{L['confirm']}{RESET}")
    if pick(L["choose"], ("1", "2")) != "1":
        warn(L["abort"])
        input(f"\n  {L['press_enter']}")
        return

    t0 = time.perf_counter()
    model_dirs = [d.name for d in sorted(stream_dir.iterdir()) if d.is_dir()]
    total_moved = _organize_tuning_dirs(stream_dir, model_dirs, tuning_folder_name, verbose=True, L=L)
    elapsed = time.perf_counter() - t0

    render_summary_card(
        L["tuning_done"].format(n=total_moved),
        [f"{CYAN}{stream_dir}{RESET}", f"{GRAY}{L['elapsed_time'].format(t=elapsed)}{RESET}"],
        GREEN,
    )
    input(f"\n  {L['press_enter']}")


def _run_mark_scan(L, is_audio):
    clear()
    title = L["mg_sub_1"] if is_audio else L["mg_sub_2"]
    crumb = f"{L['mg_title_menu']} {_glyphs()['crumb']} {_clean_crumb(title)}"
    render_header(L, crumb)

    raw = browse_folder(L, "mg_scan_path")
    if raw is None:
        return
    root = Path(raw)
    if not root.is_dir():
        err(f"Path not found: {raw}")
        input(f"\n  {L['press_enter']}")
        return

    t0 = time.perf_counter()
    step(L["mg_scanning"])
    issues = _mark_check_audio(root, L) if is_audio else _mark_check_vehicle(root, L)
    elapsed = time.perf_counter() - t0

    if not issues:
        render_summary_card(
            L["mg_all_ok"],
            [f"{CYAN}{root}{RESET}", f"{GRAY}{L['elapsed_time'].format(t=elapsed)}{RESET}"],
            GREEN,
        )
    else:
        print(f"\n  {RED}{L['mg_found'].format(n=len(issues))}{RESET}")
        _apply_issues(issues, L)
        print()
        divider(GREEN)
    input(f"\n  {L['press_enter']}")


def mode_mark_guard(L):
    while True:
        clear()
        render_header(L, L["mg_title_menu"])
        print()
        for line in L["mg_desc"].split("\n"):
            print(f"  {GRAY}{line}{RESET}")
        print()
        divider()
        print()
        print(f"    {CYAN}{L['mg_sub_1']}{RESET}")
        print(f"    {CYAN}{L['mg_sub_2']}{RESET}")
        print()
        print(f"    {GRAY}{L['mg_sub_3']}{RESET}")
        print()
        divider()
        choice = pick(L["choose"], ("1", "2", "3"))
        if choice == "1":
            _run_mark_scan(L, True)
        elif choice == "2":
            _run_mark_scan(L, False)
        elif choice == "3":
            return


def select_language():
    global CURRENT_LANG_KEY
    clear()
    print()
    box("FiveM Resource Manager  -  Select Language", CYAN, 72)
    print()
    keys = list(LANG_NAMES.keys())
    mid = (len(keys) + 1) // 2
    left, right = keys[:mid], keys[mid:]
    for i in range(max(len(left), len(right))):
        lk = left[i] if i < len(left) else None
        rk = right[i] if i < len(right) else None
        ls = _pad_visual(f"{CYAN}[{lk:>2}]{RESET}  {WHITE}{LANG_NAMES[lk]}{RESET}", 32) if lk else " " * 32
        rs = f"{CYAN}[{rk:>2}]{RESET}  {WHITE}{LANG_NAMES[rk]}{RESET}" if rk else ""
        print(f"    {ls}  {rs}")
    print()
    divider()
    choice = pick("Select / Input number", tuple(LANG_NAMES.keys()))
    CURRENT_LANG_KEY = choice
    save_config(CURRENT_LANG_KEY, DEDUP_ENABLED)
    return get_lang(choice)


def welcome(L):
    global DEDUP_ENABLED
    clear()
    render_header(L)
    print()
    for line in L["welcome_desc"].split("\n"):
        print(f"  {WHITE}{line}{RESET}")
    print()
    divider()
    print()
    print(f"  {YELLOW}{L['dedup_notice']}{RESET}")
    print()
    v = input(f"  {GRAY}> {RESET}").strip()
    if v == "1":
        DEDUP_ENABLED = False
        warn(L["dedup_off"])
        save_config(CURRENT_LANG_KEY, DEDUP_ENABLED)
        time.sleep(0.8)
    else:
        save_config(CURRENT_LANG_KEY, DEDUP_ENABLED)


def mode_fill_missing_audio(L):
    clear()
    crumb = f"{L['audio_menu_title']} {_glyphs()['crumb']} {_clean_crumb(L['am_sub_3'])}"
    render_header(L, crumb)

    raw = browse_folder(L, "fill_audio_prompt")
    if raw is None:
        return
    root = Path(raw)
    if not root.is_dir():
        err(f"Path not found: {raw}")
        input(f"\n  {L['press_enter']}")
        return

    fxmanifest_path = root / "fxmanifest.lua"
    if not fxmanifest_path.exists():
        err(L["fill_audio_no_manifest"])
        input(f"\n  {L['press_enter']}")
        return

    t0 = time.perf_counter()
    step(L["fill_audio_scanning"])
    declared_amp, declared_game, declared_sounds, declared_sfx = _parse_declared_audio(fxmanifest_path)
    disk_amp, disk_game, disk_sounds, disk_sfx = _scan_audio_disk(root)

    new_amp = sorted(disk_amp - declared_amp)
    new_game = sorted(disk_game - declared_game)
    new_sounds = sorted(disk_sounds - declared_sounds)
    new_sfx = sorted(disk_sfx - declared_sfx)

    total_new = len(new_amp) + len(new_game) + len(new_sounds) + len(new_sfx)

    if total_new == 0:
        print()
        ok(L["fill_audio_none_new"])
        input(f"\n  {L['press_enter']}")
        return

    print(f"\n  {GREEN}{L['fill_audio_found_new'].format(n=total_new)}{RESET}")
    for n in new_amp:
        print(L["fill_audio_new_item"].format(t="AUDIO_SYNTHDATA", f=n))
    for n in new_game:
        print(L["fill_audio_new_item"].format(t="AUDIO_GAMEDATA", f=n))
    for n in new_sounds:
        print(L["fill_audio_new_item"].format(t="AUDIO_SOUNDDATA", f=n))
    for n in new_sfx:
        print(L["fill_audio_new_item"].format(t="AUDIO_WAVEPACK", f=n))

    step(L["fill_audio_writing"])
    write_audio_manifest(root)
    elapsed = time.perf_counter() - t0

    render_summary_card(
        L["fill_audio_done"].format(n=total_new),
        [f"{CYAN}{fxmanifest_path}{RESET}", f"{GRAY}{L['elapsed_time'].format(t=elapsed)}{RESET}"],
        GREEN,
    )
    input(f"\n  {L['press_enter']}")


def mode_audio_menu(L):
    while True:
        clear()
        render_header(L, L["audio_menu_title"])
        print()
        for line in L["audio_menu_desc"].split("\n"):
            print(f"  {GRAY}{line}{RESET}")
        print()
        divider()
        print()
        print(f"    {CYAN}{L['am_sub_1']}{RESET}")
        print(f"    {CYAN}{L['am_sub_2']}{RESET}")
        print(f"    {CYAN}{L['am_sub_3']}{RESET}")
        print()
        print(f"    {GRAY}{L['am_sub_4']}{RESET}")
        print()
        divider()
        choice = pick(L["choose"], ("1", "2", "3", "4"))
        if choice == "1":
            mode_merge(L, "audio")
        elif choice == "2":
            mode_manifest(L, "audio")
        elif choice == "3":
            mode_fill_missing_audio(L)
        elif choice == "4":
            return


def mode_generate_vehicle_list(L):
    clear()
    crumb = f"{L['vehicle_menu_title']} {_glyphs()['crumb']} {_clean_crumb(L['vm_sub_list_names'])}"
    render_header(L, crumb)

    raw = browse_folder(L, "list_names_prompt")
    if raw is None:
        return
    root = Path(raw)
    if not root.is_dir():
        err(f"Path not found: {raw}")
        input(f"\n  {L['press_enter']}")
        return

    data_dir = root / "data"
    stream_dir = root / "stream"
    names = set()
    if data_dir.is_dir():
        names |= {d.name for d in data_dir.iterdir() if d.is_dir()}
    if stream_dir.is_dir():
        names |= {d.name for d in stream_dir.iterdir() if d.is_dir()}

    if not names:
        err(L["list_names_none"])
        input(f"\n  {L['press_enter']}")
        return

    names = sorted(names)
    print(f"\n  {GREEN}{L['list_names_found'].format(n=len(names))}{RESET}")
    for n in names:
        print(f"    {GRAY}{_glyphs()['info']}{RESET}  {n}")

    txt_file_name = ask(f"{L['gen_txt_name_prompt']}  {GRAY}{L['out_name_hint']}{RESET}") or "vehicle_codes"
    txt_path = root / f"{txt_file_name}.txt"
    txt_path.write_text("\n".join(names) + "\n", encoding="utf-8")

    render_summary_card(
        L["gen_txt_done"].format(p=str(txt_path)),
        [L["list_names_found"].format(n=len(names))],
        GREEN,
    )
    input(f"\n  {L['press_enter']}")


def _parse_old_resource_lua(text):
    refs = set()
    for m in _RE_OLD_DATA_FILE.finditer(text):
        refs.add(m.group(1))
    files_block = _RE_OLD_FILES_BLOCK.search(text)
    if files_block:
        for m in _RE_QUOTED.finditer(files_block.group(1)):
            refs.add(m.group(1))
    return refs


def _ref_exists(pack, ref):
    clean = ref.lstrip("/").replace("\\", "/")
    if "*" in clean or "?" in clean:
        return any(pack.glob(clean))
    return (pack / clean).exists()


def mode_convert_resource_lua(L):
    clear()
    crumb = f"{L['vehicle_menu_title']} {_glyphs()['crumb']} {_clean_crumb(L['vm_sub_convert'])}"
    render_header(L, crumb)

    raw = browse_folder(L, "convert_prompt")
    if raw is None:
        return
    src_root = Path(raw)
    if not src_root.is_dir():
        err(f"Path not found: {raw}")
        input(f"\n  {L['press_enter']}")
        return

    step(L["scanning"])
    if (src_root / "__resource.lua").exists():
        packs = [src_root]
    else:
        packs = [p for p in sorted(src_root.iterdir()) if p.is_dir() and (p / "__resource.lua").exists()]

    if not packs:
        err(L["convert_no_old"])
        input(f"\n  {L['press_enter']}")
        return

    print(f"\n  {GREEN}{L['found_packs'].format(n=len(packs))}{RESET}")
    for p in packs:
        print(f"    {GRAY}{_glyphs()['info']}{RESET}  {p.name}")

    print(f"\n  {YELLOW}{L['convert_delete_ask']}{RESET}")
    print(L["delete_yes"])
    print(L["delete_no"])
    delete_all_old = pick(L["choose"], ("1", "2")) == "1"

    print(f"\n  {YELLOW}{L['confirm']}{RESET}")
    if pick(L["choose"], ("1", "2")) != "1":
        warn(L["abort"])
        input(f"\n  {L['press_enter']}")
        return

    t0 = time.perf_counter()
    converted = 0
    kept_old = 0
    all_missing_refs = []

    for pack in packs:
        print()
        divider()
        info(pack.name)

        old_manifest = pack / "__resource.lua"

        step(L["convert_writing"])
        summary = write_vehicle_manifest(pack)
        if not (pack / "fxmanifest.lua").exists():
            err(f"Failed to write fxmanifest.lua for {pack.name}")
            continue
        ok(L["done_manifest"])
        print(f"    {CYAN}{summary['path']}{RESET}")
        print(L["summary_data"].format(n=summary["data_types"]))

        try:
            old_text = old_manifest.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            old_text = ""
        refs = _parse_old_resource_lua(old_text)
        missing_refs = [r for r in sorted(refs) if not _ref_exists(pack, r)]

        if missing_refs:
            for r in missing_refs:
                warn(L["convert_missing_ref"].format(f=r))
                all_missing_refs.append(f"{pack.name}: {r}")
        else:
            ok(L["convert_all_refs_ok"])

        if delete_all_old:
            old_manifest.unlink()
            ok(L["convert_deleted"])
            converted += 1
        else:
            kept_old += 1

    elapsed = time.perf_counter() - t0
    rows = [
        L["sum_success"].format(n=converted + kept_old, t=len(packs)).strip(),
        f"Deleted __resource.lua : {converted}",
        f"Kept __resource.lua    : {kept_old}",
        f"{GRAY}{L['elapsed_time'].format(t=elapsed)}{RESET}",
    ]
    render_summary_card(L["done_manifest"], rows, GREEN)
    if all_missing_refs:
        print(f"\n  {YELLOW}Missing references ({len(all_missing_refs)}):{RESET}")
        for m in all_missing_refs:
            print(f"    {GRAY}{_glyphs()['info']}{RESET}  {m}")
    input(f"\n  {L['press_enter']}")


def mode_add_vehicle(L):
    clear()
    crumb = f"{L['vehicle_menu_title']} {_glyphs()['crumb']} {_clean_crumb(L['vm_sub_4'])}"
    render_header(L, crumb)

    src_raw = browse_folder(L, "add_vehicle_prompt")
    if src_raw is None:
        return
    src_root = Path(src_raw)
    if not src_root.is_dir():
        err(f"Path not found: {src_raw}")
        input(f"\n  {L['press_enter']}")
        return

    tgt_raw = browse_folder(L, "add_vehicle_target_prompt")
    if tgt_raw is None:
        return
    tgt_root = Path(tgt_raw)
    if not tgt_root.is_dir():
        err(f"Path not found: {tgt_raw}")
        input(f"\n  {L['press_enter']}")
        return

    src_res = src_root.resolve()
    tgt_res = tgt_root.resolve()
    if src_res == tgt_res or tgt_res in src_res.parents:
        err(L["err_path_overlap"])
        input(f"\n  {L['press_enter']}")
        return

    step(L["scanning"])
    units = _collect_vehicle_units(src_root, exclude_resolved=tgt_res)
    if not units:
        err(L["no_packs_vehicle"])
        input(f"\n  {L['press_enter']}")
        return

    print(f"\n  {GREEN}{L['found_packs'].format(n=len(units))}{RESET}")
    for u in units:
        print(f"    {GRAY}{_glyphs()['info']}{RESET}  {u['source_name']}")

    can_delete = any(u["delete_target"] is not None for u in units)
    do_delete = False
    if can_delete:
        print(f"\n  {YELLOW}{L['delete_prompt']}{RESET}")
        print(L["delete_yes"])
        print(L["delete_no"])
        do_delete = pick(L["choose"], ("1", "2")) == "1"

    do_tuning = False
    tuning_subfolder = "tuning_parts"
    print(f"\n  {YELLOW}{L['ask_organize_tuning']}{RESET}")
    print(L["yes_no_inline"])
    if pick(L["choose"], ("1", "2")) == "1":
        do_tuning = True
        tuning_subfolder = ask(
            f"{L['tuning_folder_prompt']}  {GRAY}{L['tuning_folder_hint']}{RESET}"
        ) or "tuning_parts"

    print(f"\n  {YELLOW}{L['confirm']}{RESET}")
    if pick(L["choose"], ("1", "2")) != "1":
        warn(L["abort"])
        input(f"\n  {L['press_enter']}")
        return

    t0 = time.perf_counter()
    step(L["merging"])
    global_stream_map, modkit_owners = _scan_existing_target_state(tgt_root)
    res = _process_vehicle_units(
        units,
        tgt_root,
        L,
        do_delete=do_delete,
        global_stream_map=global_stream_map,
        modkit_owners=modkit_owners,
    )
    _print_vehicle_batch_report(L, len(units), res)

    all_models = res["all_models"]
    if do_tuning and all_models:
        step(L["menu_5"])
        total_moved = _organize_tuning_dirs(tgt_root / "stream", all_models, tuning_subfolder)
        ok(L["tuning_done"].format(n=total_moved))

    step(L["writing_manifest"])
    summary = write_vehicle_manifest(tgt_root)

    if do_delete and res["succeeded_delete_targets"]:
        step(L["deleting"])
        for pack in res["succeeded_delete_targets"]:
            if pack.exists():
                safe_rmtree(pack)
                ok(f"Deleted: {pack.name}")

    elapsed = time.perf_counter() - t0
    rows = [
        f"{CYAN}{tgt_root}{RESET}",
        L["summary_vehicles"].format(n=res["vehicle_count"]).strip(),
        L["summary_data"].format(n=summary["data_types"]).strip(),
        L["files_copied"].format(n=res["total_files"]),
        f"{GRAY}{L['elapsed_time'].format(t=elapsed)}{RESET}",
    ]
    render_summary_card(
        L["add_vehicle_done"].format(m=", ".join(all_models) if all_models else "-"),
        rows,
        GREEN,
    )
    input(f"\n  {L['press_enter']}")


def mode_vehicle_menu(L):
    while True:
        clear()
        render_header(L, L["vehicle_menu_title"])
        print()
        for line in L["vehicle_menu_desc"].split("\n"):
            print(f"  {GRAY}{line}{RESET}")
        print()
        divider()
        print()
        print(f"    {CYAN}{L['vm_sub_1']}{RESET}")
        print(f"    {CYAN}{L['vm_sub_2']}{RESET}")
        print(f"    {CYAN}{L['vm_sub_3']}{RESET}")
        print(f"    {CYAN}{L['vm_sub_4']}{RESET}")
        print(f"    {CYAN}{L['vm_sub_convert']}{RESET}")
        print(f"    {CYAN}{L['vm_sub_list_names']}{RESET}")
        print()
        print(f"    {GRAY}{L['vm_sub_5']}{RESET}")
        print()
        divider()
        choice = pick(L["choose"], ("1", "2", "3", "4", "5", "6", "7"))
        if choice == "1":
            mode_merge(L, "vehicle")
        elif choice == "2":
            mode_manifest(L, "vehicle")
        elif choice == "3":
            mode_organize_tuning(L)
        elif choice == "4":
            mode_add_vehicle(L)
        elif choice == "5":
            mode_convert_resource_lua(L)
        elif choice == "6":
            mode_generate_vehicle_list(L)
        elif choice == "7":
            return


def main():
    global DEDUP_ENABLED, CURRENT_LANG_KEY
    enable_ansi()
    cfg = load_config()
    if cfg is not None:
        CURRENT_LANG_KEY = cfg["lang"]
        DEDUP_ENABLED = cfg["dedup"]
        L = get_lang(CURRENT_LANG_KEY)
    else:
        L = select_language()
        welcome(L)

    while True:
        clear()
        render_header(L, L["menu_title"])
        print()
        print(f"    {CYAN}{L['menu_audio']}{RESET}")
        print(f"    {CYAN}{L['menu_vehicle']}{RESET}")
        print(f"    {CYAN}{L['menu_mark_entry']}{RESET}")
        print()
        divider()
        print()
        print(f"    {YELLOW}{L['menu_lang']}{RESET}")
        print(f"    {YELLOW}{L['menu_dedup']}{RESET}")
        print(f"    {GRAY}{L['main_menu_exit']}{RESET}")
        print()
        divider()
        choice = pick(L["choose"], ("1", "2", "3", "4", "l", "d"))
        if choice == "1":
            mode_audio_menu(L)
        elif choice == "2":
            mode_vehicle_menu(L)
        elif choice == "3":
            mode_mark_guard(L)
        elif choice == "l":
            L = select_language()
        elif choice == "d":
            DEDUP_ENABLED = not DEDUP_ENABLED
            save_config(CURRENT_LANG_KEY, DEDUP_ENABLED)
            if DEDUP_ENABLED:
                ok(L["dedup_toggled_on"])
            else:
                warn(L["dedup_off"])
            time.sleep(0.8)
        elif choice == "4":
            clear()
            print(f"\n  {GREEN}{L['goodbye']}{RESET}\n")
            time.sleep(0.8)
            sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n  {YELLOW}Interrupted.{RESET}\n")
        sys.exit(0)
    except Exception:
        L_err = get_lang(CURRENT_LANG_KEY)
        print(f"\n  {RED}{L_err['unexpected_err']}{RESET}\n")
        traceback.print_exc()
        try:
            input(f"\n  {L_err['press_enter']}")
        except Exception:
            pass
        sys.exit(1)
